# Phase 19 · Shared-host dispatch

[Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6) · [Dispatch change](https://github.com/Alex-Pennington/mARScom-network/commit/ab89b6009d601595c84c067c1239290d4e6e7b9e) · [Hosted comparison](https://github.com/Alex-Pennington/mARScom/actions/runs/50385411457) · [Evidence](evidence)

## What changed

Instant loopback used to commit the sending state and attempt count, hand off bytes and then commit the event while holding the core lock. The event now describes the attempt. It commits with the state before handoff. Failure to persist the attempt rolls back both writes and prevents transmission. A refusal schedules a retry and records the refusal. A new test reads the transaction from another connection inside a refusing modem. The early ACK test still checks successful completion exactly once.

This removes a sync while the sender holds the lock. It preserves SQLite FULL synchronization, WAL, receipt and ACK rules, routing, retry deadlines, polling, and normal controller and radio behavior. It cannot bound the time an unrelated tenant takes away from the VM.

## Matched controls

The original Phase 17 storage harness ran with one shared overlay filesystem, a four-core quota and five CPUs visible. CPU 2 ran a hashing loop, optionally syncing a 64 KiB overwrite every 20 ms. CPUs 0 and 1 ran fresh simulated pairs. For each binary the group order was CPU, same disk, same disk, CPU. The binaries ran sequentially. Each group had three 25-cycle batches in Z/O/P/R order. Each stage gates rank 24 of 25 O measurements per batch, starting at the send request. Values below are median / worst batch p95 in ms.

| Condition | Version | Enqueue | Inbox | Frame ACK | Passed |
| --- | --- | ---: | ---: | ---: | ---: |
| CPU | 18 | 3.321 / 3.773 | 11.357 / 19.775 | 14.349 / 22.091 | 18/18 |
| CPU | 19 | 2.071 / 3.251 | 8.568 / 14.739 | 12.459 / 15.998 | 18/18 |
| Same disk | 18 | 2.610 / 4.739 | 10.132 / 12.580 | 13.054 / 15.168 | 18/18 |
| Same disk | 19 | 2.174 / 4.111 | 10.095 / 13.479 | 13.305 / 18.823 | 18/18 |

The original limits are 9.309444, 20.819561 and 27.851160 ms respectively. The old binary also passed this window despite the earlier 13/18 and 14/18 results. Same-disk worst inbox and ACK increased. A single run cannot establish a universal tail improvement.

In separate instrumented groups, sender syncs fell from 2,022 to 1,623 across 400 deliveries. Receiver counts were 1,213 and 1,214. Individual inbox observations across all precedences above 20.820 ms fell from 10 to 6, yet the longest grew from 52.147 to 82.896 ms. At least 46.056 ms of one candidate inbox request lay outside all measured station WAL sync intervals. The analyzer clips and merges overlapping wall-clock intervals. A sync can include scheduler delay, and overlap alone cannot prove blocking.

## Writer sharing CPU 1

The [local crossover](evidence/shared.jsonl) put the writer on a CPU used by the pair. We measured Phase 18, 19, 19, 18 in groups of three. Phase 18 passed 17/18 with one ACK miss at 31.749 ms. Phase 19 passed 18/18. Median inbox p95 went from 13.453 to 10.530 ms, and median ACK p95 from 18.576 to 13.542 ms.

On the hosted runner both releases passed 18/18. Worst batch p95 fell from 3.289 to 2.250 ms for enqueue, 8.192 to 7.846 ms for inbox and 13.501 to 10.043 ms for ACK. Median inbox and ACK p95 rose from 7.030 to 7.427 ms and 9.241 to 9.550 ms. The [raw batches](evidence/hosted.jsonl) use their own release builds.

## Host pressure

[host.py](host.py) runs two cycles of CPU, same disk, same disk, CPU. The pair and competitor use the original affinities. A different CPU samples Linux steal counters every 2 ms. Each group has 100 requests covering all four precedences. The counter at the beginning and end of a request identifies cgroup throttling through ACK. For other requests, the timestamp of a sampled increase in either station CPU's steal counter marks possible hypervisor interference. It cannot identify the affected thread. Longer requests also have more opportunity to overlap an event. These diagnostic counts compare individual ACKs with the numerical p95 limit for context only.

During the three-job build and simulated browser stand, 124/158 requests with a throttle increment took over 27.851 ms to ACK. Of the remaining 642 requests, 8/81 with observed steal and 10/561 without either signal exceeded that duration. The longest ACK was 91.617 ms. See [busy probes](evidence/busy.jsonl).

## Baselines and status

The [Phase 1 network replay](evidence/replay/comparison.csv) matched all 418 outcomes in 17 profiles. O p95 measured 3.051 ms to enqueue, 11.672 ms to inbox and 16.053 ms to ACK. The only replay review was status p95 at 2.916 ms against 1.946 ms. Median status was 0.577 ms. Status runs first, before any dispatch. No quota event was recorded in that replay.

The [busy status comparison](evidence/status-busy.jsonl) used 100 status requests with usage schema validation on each of 12 fresh pairs. Three cycles of prior, candidate, candidate, prior produced three p95 reviews on Phase 18 and two on Phase 19. All median checks passed. This reproduces the symptom on both builds without dispatch.

## After compilation and native tests

The new three-CPU admission check ran while the simulated traffic browser test was still active on CPUs 2–4. Status waited four seconds and the host probe waited eight. The [status comparison](evidence/status.jsonl) had no Phase 18 reviews and one Phase 19 p95 review (2.953 ms). The [host probe](evidence/admitted.jsonl) saw three cgroup throttle events. Of 800 requests, five exceeded the numerical ACK limit, down from 142 during compilation. One of three with a quota increment, two of 88 with only a steal increment and two of 709 with neither signal exceeded it. One ACK took 69.624 ms. The load changed between runs, so this measures the difference between operating conditions and does not isolate a code effect.

The [uninstrumented confirmation batches and separate probes](evidence/confirmation.json) ran while the simulated browser stand was still active. CPU-only passed 18/18. Same-disk passed 15/18 with two inbox reviews and one ACK review. The worst inbox and ACK p95 values were 45.126 and 48.966 ms. The slowest two O inbox requests in the affected batches came from trials 5 and 24, then 13 and 24. Trial 5 already took 13.39 ms to enqueue. The window recorded two throttling events across both collection stages. Those aggregate counters cannot attribute a specific uninstrumented miss to CPU or disk.

## Functional verification

All 73 native tests, the four queue cases and the five simulated browser cases passed. The latter cover protected-send refusal without a controller, bidirectional receipts, grant revocation, relay and protected traffic. An additional [fault test](test_dispatch.py) forced an abort inserting the dispatch event. The sender remained queued with zero attempts and sends, and the receiver had no message. Removing the fault led to one attempt, one send and one ACK. The original layer, API, guide (47 pages), controller, scanner and SIS checks passed.

## Final comparison after the simulator stopped

The final runner exited 1. All 36 CPU and same-disk checks passed, with worst inbox p95 of 11.778 and 14.412 ms respectively. All six Phase 19 status batches passed both limits. The shared-CPU comparison passed 17/18 on Phase 19 and 18/18 on Phase 18. In the fifth candidate batch the inbox p95 was 23.183 ms against 20.820 ms. Trial 25 spent 17.282 ms reaching enqueue. Trial 7 reached enqueue in 3.728 ms but took 29.875 ms to reach inbox. The window recorded no quota throttling. These were uninstrumented timings, so the individual causes remain unproven.

Keep Network #6 open. The next diagnostic should time API queueing, core lock acquisition and persistence separately on the same slow requests. Keep diagnostic overhead out of release timing checks.

See [final samples](evidence/acceptance) and [window counters](evidence/windows.json). The archive has six outstanding Phase 19 timing reviews across the replay, post-build status, confirmation and final crossover. The verifier requires the final failed check to reproduce. The live runner and strict verifier return nonzero.

## Verification and reproduction

Use a fresh release checkout made by the index `verify-phase19.sh` script. Set `prior` and `candidate` to separate Release workspaces with `G`, `contracts`, `P` and `bP/appliance-core` as built by the index dispatch workflow. The comparison requires a Linux cgroup v2 workload root, CPUs 0–2 and SQLite. Host diagnostics also need CPU 3. The supplied scratch directory must be on disk. Only disposable stations are used.

```bash
audit=mARScom-audit
mkdir locks
# Use the same locks directory for cooperating builds and simulators.
python3 -B "$audit/phase16/window.py" locks busy cmake --build "$candidate/bP" -j3
python3 -B "$audit/phase19/test_dispatch.py" "$candidate"
python3 -B "$audit/phase9/queue_test.py" "$candidate"
bash "$audit/phase19/run.sh" locks "$prior" "$candidate" results "$scratch"
```

The runner records each comparison once in a new directory. It checks status, shared-writer and single-volume storage controls. Use `host.py` separately for diagnosis. The storage mode checks for three CPU equivalents available over one second including the competitor. The lock coordinates participating jobs only. Admission cannot reserve resources or prevent subsequent throttling. No system quota, scheduling policy or station setting is changed.

For archived results run `python3 -B mARScom-audit/phase19/verify.py` after the pinned network replay verifier. Add `--strict` to make outstanding timing reviews fail the command. The normal verifier validates the recorded measurements, comparison integrity and functional tests. The status review stays visible even if a later run passes.
