# Phase 42 · Status locks, SQLite cursor work and BBS startup

[Findings](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/PHASE42.md) · [Hosted runs](https://github.com/Alex-Pennington/mARScom/actions/runs/50525280624) · [Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6)

## Reproduction

Use Linux with CPUs 0–3, schedstat, per-thread rusage, 100 µs slice support and the [workflow dependencies](https://github.com/Alex-Pennington/mARScom/blob/main/.github/workflows/locks.yml). From the index checkout with a fresh destination, run the following outside competing test windows.

```sh
index=$PWD
bash prepare-locks.sh /tmp/locks42
cd /tmp/locks42
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core test_core -j4
ctest --test-dir bP -R '^test_core$' --output-on-failure
cc -Wall -Wextra -Werror mARScom-apps/appliance/packaging/short-slice.c -o short-slice
python3 -B mARScom-audit/phase42/probe.py . probe
python3 -B mARScom-audit/phase42/collect.py . mARScom-apps/appliance "$index/shared-host.sh" ./short-slice probe > sample.jsonl
```

The preparation script pins the collector before publication. From the final Audit checkout, run `python3 -B phase42/test_results.py` and `python3 -B phase42/verify.py`. Add `--check-candidate` to enforce the direct release and replay gates or `--strict` to include the original client. Ordinary verification recomputes the archive and prints both client results. The index also validates replay identities and outcomes.

## Reading the evidence

The [Phase 41 design](../phase41/README.md) still applies to release calls, readiness, client selection, CPU placement, writers, port matching and the first 110 trace integers. The diagnostic build recompiles core, store and BBS from the assembled sources alongside the instrumented server and status handler. It requires the Unix Makefiles CMake generator. Source anchors must be unique. Release code, binaries and station deployment are unaffected.

Each trace appends these counters in nanoseconds, except call counts.

| Zero-based offsets | Contents |
|---|---|
| 110–133 | Six groups of four for status, counts, part requests, BBS registry, BBS settings and the hourly auto count. Each holds acquisition elapsed, acquisition thread CPU, runnable wait around acquisition and elapsed time inside the lock. |
| 134–160 | Three groups for head, usage and tail. Each contains three triples for reset, clear bindings and column reads. A triple holds call count, wall time and thread CPU. |

The count lock is inside the core status lock. The part request, registry, settings and auto locks are sequential in usage. The part request and status sites share the core mutex. Settings and auto share the engine mutex. The held interval starts after acquisition and ends before unlock, including the probe's post-acquisition counter reads. CPU and wait sampling bracket a slightly wider interval than the elapsed timer. A long acquisition can include scheduling and does not identify a lock holder. SQLite reset includes cursor release. Column timing includes text, byte-count and int64 calls, excluding C++ string copies and JSON. The empty fixture has no queue-state rows, part requests or active duty. Count expectations apply only to this fixture. Do not sum nested critical sections or add their times to SQLite and scheduler intervals.

Each probe.init row records the construction start and end offsets from the pair origin, CPU and runnable wait for one BBS engine, in A then B startup order. It times allocation and construction inside the registry lock before the station starts its API. The verifier checks each end against the matching accept and separately counts completions before the client starts the request. Background BBS processing may still hold the settings lock after startup.

For a synthetic control, compile and run the following from Audit.

```sh
c++ -std=c++17 -O2 -Wall -Wextra -Werror -pthread phase42/test_lock.cpp -o /tmp/lock42
/tmp/lock42
```

The first thread owns the mutex for at least 20 ms after the waiter starts timing. The waiter then spends at least 5 ms inside. A separate uncontended acquisition holds for at least 20 ms. No upper bound is imposed on a shared host.

The archive stores individual slow calls and distributions by host, client and phase of startup. The majority counts in breakdown.json use half of handler wall time as the denominator for each slow diagnostic. Keep these examples separate from the uninstrumented release gates.

For the first station A readiness handler, overlaps reports the intersection with station B engine construction. A's registry acquisition lies inside A's handler. Subtracting the time outside the intersection from acquisition elapsed, floored at zero, gives a conservative lower bound on concurrent time. Other registry work can extend beyond construction. The interval does not establish behavior in separate processes.

The windows array reports the longest competing writer pwrite plus fdatasync that completed between the delivery start and end markers and the delivery gates missed in that batch. The sample can start before the window. It does not measure a station WAL flush or pair an individual ACK with a particular writer operation.
