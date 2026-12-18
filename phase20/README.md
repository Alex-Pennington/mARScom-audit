# Phase 20 · Request-level loopback diagnosis

[Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6) · [Derived results](evidence/summary.json) · [Raw timings](evidence) · [Network baseline](evidence/replay/comparison.csv)

The production binaries are unchanged from Phase 19. A separate build measures the timing of each local API connection and handler. The request samples show different sources of delay, sometimes within one request. No single component explains the remaining tail.

## Selected observations

Values are individual diagnostic measurements in ms. Group numbers and trials are one-based within each file. Inbox spans include enqueue and all receiver polls up to the first exact delivery. The client checks message ID, body, precedence and service.

| File | Group / ACP127-O trial | Inbox | Observation |
| --- | --- | ---: | --- |
| [polls](evidence/polls.jsonl) | 2 / 13 | 21.345 | 13.851 from connect completion to server handoff across calls, 0.001 acquiring core locks |
| polls | 3 / 5 | 20.662 | 14.148 acquiring core locks, 1.951 in SQLite |
| polls | 2 / 12 | 36.180 | 21.834 in SQLite including 2.325 in sync, 15.443 runnable handler wait |
| [concurrent](evidence/concurrent.jsonl) | 2 / 25 | 55.906 | 17.150 in SQLite including 8.950 in sync, 5.840 acquiring core locks |
| concurrent | 3 / 23 | 162.134 | 71.466 between calls, 13.576 starting workers, 26.692 handling requests |

The concurrent group 1 trial 4 enqueue took 55.062 ms. Only 0.800 ms was in synchronous flushes on its handler. It spent 31.773 ms from handler completion through client return and 20.795 ms runnable on the client during the call. In the separate poll probe, 386 requested 2 ms sleeps had a 2.105 ms median and 2.855 ms p95. The longest took 12.961 ms including 10.878 ms of runnable wait. The 71.466 ms gap was recorded without sleep instrumentation and cannot be attributed to that mechanism alone.

## Status is separate

Fresh connections create a new worker in LineServer. Status reads queue counts and usage before any send. In concurrent group 2, status 43 took 134.714 ms including 32.521 ms client and 46.210 ms handler runnable wait. Status 64 took 111.656 ms with 98.933 ms client wait. Neither required a synchronous write on the handler. The read-only SQL wall time on call 43 was 45.762 ms and can include preemption.

The uninstrumented [status comparison](evidence/status-busy.jsonl) opens a fresh pair for each 100-call batch. Within each load group it runs fresh, reused, reused, fresh. Reuse establishes a connection before the first timed call and times sending and reading the same JSON lines through that connection. Every reply passes the usage schema and readiness checks. This is a diagnostic alternative. The release still times a new connection per request. Connection-local state, including key dialogs, must remain isolated across clients.


Each cell shows median batch p95 in ms and batches within both status thresholds. Each batch contains 100 calls. The p95 review threshold is 1.946 ms.

| Workload | New connection per call | Reused connection |
| --- | ---: | ---: |
| Simulator running | 1.117 · 4/4 | 0.655 · 3/4 |
| Simulator and writer | 5.271 · 0/4 | 0.663 · 4/4 |
| After simulation | 0.698 · 4/4 | 0.396 · 4/4 |
| After simulation with writer | 3.412 · 0/4 | 0.303 · 4/4 |

The writer shares CPU 1 with the clients and servers. The repeated difference implicates the per-connection path under load, including worker creation and scheduling. Reuse also removes TCP setup and teardown, so this comparison cannot isolate thread creation alone. Reuse is experimental. Production clients and release gates still use fresh connections.

## Storage and verification

| Uninstrumented storage controls | CPU only | Same disk | Worst inbox p95 | Throttle increments |
| --- | ---: | ---: | ---: | ---: |
| Overlapping browser simulation | 11/18 | 9/18 | 86.571 ms | 20 |
| After simulator exit | 18/18 | 18/18 | 19.675 ms | 0 |

The first window waited 38 seconds for three available CPU equivalents. Load rose again after admission. The throttle counts span timing and subsequent diagnostic collection. The comparison supports keeping latency checks separate from background simulations. It does not prove which resource caused an individual miss. Both runs use one shared filesystem. These are software controls, separate from the two-volume bench comparison.

The live replay matched 418 outcomes in 17 profiles with zero timing reviews. All 73 native, four queue, one dispatch rollback and five browser cases passed. Strict verification reports 16 missed storage gates and eight fresh status batches for review. The fresh status review counts batches exceeding either limit. Reused sessions and instrumented runs do not replace those results.

## Measurement boundaries

The first instrumented run overlapped native and simulated browser tests. The extra sleep trace, first status comparison, network replay and first storage controls ran during the browser suite. The second trace, status comparison and storage controls started after the suite exited. The [window counters](evidence/windows.json) record usage on admission and subsequent cgroup-wide throttling for each coordinated run. The counters cover the whole command. They cannot attribute a specific request to quota exhaustion.

Each trace has four groups with no added writer, writer, writer, no added writer. The writer hashes on CPU 1 and overwrites and synchronizes a private 64 KiB file roughly every 20 ms. The client and pair share CPUs 0 and 1. Every group uses a new pair for 100 pre-send status calls followed by 25 Z/O/P/R cycles. Fresh ephemeral client ports plus monotonic containment correlate every call to exactly one server handler. The published data omit ports, SQL and message payloads. Group order is fixed, host load varies and longer calls have more opportunity to overlap a stall.

Each JSON line contains a binary digest, competitor progress and the following data in nanoseconds relative to the first measured call.

- The calls array contains command class, client start, connected, sent, returned, server handoff, worker entry, line ready, handler start, handler end, client and handler runnable-wait deltas, core lock acquisition time, SQLite time, synchronous flush time, lock count, SQL count and flush count.
- Deliveries contain precedence and start, enqueue, inbox and ACK timestamps. Syncs are process-wide fdatasync start and end pairs. Polls contain sleep start, end and runnable wait in the extra probe.
- The disjoint client timeline splits at the earlier of connect completion and handoff. Dispatch is the positive gap from connect completion through acceptance and acquisition of the server client-list lock, ending immediately before thread creation. It approximates API queueing. Startup ends at worker entry. Read includes line parsing and probe setup. Response includes tracing overhead, writing the reply, client I/O and JSON decoding. Between-call time includes polling and harness activity.
- Core lock measurements cover the standard guard sites on the main mutex in core.cpp. SQLite spans cover direct prepare, step and exec calls. Sync time can be inside SQLite. The process-wide sync union is clipped to each milestone and includes background work. Scheduler waits come from Linux thread schedstat around the client call and handler. They overlap other spans and exclude blocked time. Never sum these overlapping counters to infer a cause. Diagnostic samples include observer overhead and are excluded from release decisions.

## Reproduce

In a disposable Linux x86-64 checkout built by the index release procedure, build the Release appliance with CMake using the default static libraries and Unix Makefiles. Use a new output directory, a shared lock directory, disk-backed scratch storage and CPUs 0–2 with Linux schedstat and cgroup v2. The trace build relinks two generated translation units and the pinned libraries. It leaves the production executable untouched. Use only the disposable local loopback pair.

```bash
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core -j3
mkdir locks
bash mARScom-audit/phase20/run.sh "$PWD" locks run20 "$scratch"
```

The runner retains all groups and exits nonzero for fresh status or storage timing reviews. Wrap cooperating builds and browser stands with `python3 -B mARScom-audit/phase16/window.py locks busy PROGRAM ...`. Storage now takes an exclusive lock like other timing runs. A second file descriptor tests exclusion for both modes. Independent workloads remain outside this coordination.

After replay verification, run `python3 -B mARScom-audit/phase20/verify.py` to validate the archive. Add `--strict` to fail on replay reviews, storage misses or fresh status reviews. Reuse, sleep and trace results remain diagnostic.
