# Phase 21 · Bounded line API workers

[Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6) · [Hosted job](https://github.com/Alex-Pennington/mARScom/actions/runs/50391118997) · [Raw measurements](evidence) · [Recomputed results](evidence/summary.json)

## Changes and limits

[Apps](https://github.com/Alex-Pennington/mARScom-apps/commit/57dc96c5b4c7790b528807dbe74f01e91e52e878) replaces one thread per accepted socket with eight workers and a 16-socket FIFO per line listener. An accepted socket beyond that queue is closed before handling. An idle connection still occupies its worker. Eight long-lived clients can therefore delay other clients. Size deployments accordingly. Shutdown closes queued sockets, interrupts active socket I/O and joins the workers. It does not interrupt an executing application command.

Each worker processes one connection at a time. The line buffer and KeyConnection live inside a single invocation. Disconnect destroys the authorization context and drops held confirmation dialogs. Form arrays are scoped to their loops. The operations pointer and import service are restored on return. The [lifecycle test](https://github.com/Alex-Pennington/mARScom-apps/blob/57dc96c5b4c7790b528807dbe74f01e91e52e878/verification/workers.py) checks 128 sequential connections twice, distinct connection IDs, pipelining, partial lines, exception cleanup, eight simultaneous workers, queue saturation and recovery, a blocked write and restart.

[Network](https://github.com/Alex-Pennington/mARScom-network/commit/c7ad5b77406a67fb8428119ce96d995738aa61bc) reads the message, receipt and reception under one core lock for API get. A missing message on running instant loopback can wait up to one nominal 2 ms poll interval, releasing the mutex. A successful inbound commit advances the generation and notifies waiters. They check the requested ID again against a fixed deadline. Scheduling and lock reacquisition can extend elapsed time. A truly missing ID can now take an extra 2 ms. Existing messages and non-instant links bypass that wait. The external client still opens a socket per call and sleeps 2 ms after unsuccessful polls. No polling interval, authorization rule, ACK condition, SQLite synchronization setting or gate was relaxed.

## Methods

The live comparison uses Phase 20 as prior and Phase 21 as candidate. The first status comparison and first traces overlapped compilation and simulated browser work. The later local status, crossover, storage and trace runs followed native and browser completion. The network replay followed native tests and could overlap the browser. The hosted run built both releases in the same job. Background load changes over time, so the comparisons cannot isolate one code change.

- Status uses fresh sockets and 12 fresh pairs, with 100 requests per pair in three repetitions of prior, candidate, candidate, prior. A competing writer shares CPU 1 with the pair on CPUs 0 and 1. Reported medians are medians of the six batch p95 values. The status limits are 1.6435 ms for the median and 1.946039 ms for p95.
- Direct delivery uses the same writer, three fresh pairs per group in prior, candidate, candidate, prior order. Each pair executes 25 Z/O/P/R cycles. Each ACP127-O gate uses rank 24 of 25 independently by milestone. Limits for enqueue, inbox and frame ACK remain 9.309444, 20.819561 and 27.851160 ms. The storage controls use CPU 2 for the competitor and one shared filesystem.
- Separate diagnostic crossovers use the same order once with no writer and once with the writer. Each release contributes 400 deliveries in each comparison. The trace verifies payload and milestone order. Read counts include all inbox and ACK lookups. Lock entries are instrumented main mutex acquisition sites on these API reads. The initial unique lock is measured. Internal condition-variable reacquisition and deliberate waiting are excluded from the lock counter and included in wall time. The sleep count covers additional client polls. Instrumentation overhead is excluded from release timing decisions.

## Release timing

Fresh status calls, with a writer sharing CPU 1. The table shows the median of six batch p95 values in ms and the number of p95 checks within the 1.946 ms threshold. Each batch has 100 calls.

| Workload | Phase 20 | Phase 21 | Passed, 20 → 21 |
| --- | ---: | ---: | ---: |
| During build and simulation | 26.273 | 7.869 | 0/6 → 0/6 |
| After other jobs | 2.918 | 1.398 | 1/6 → 4/6 |
| GitHub-hosted | 1.201 | 0.819 | 6/6 → 6/6 |

Direct loopback, worst ACP127-O batch p95 in ms. Passed counts include six batches each for enqueue, inbox and ACK.

| Run | Enqueue | Inbox | ACK | Passed |
| --- | ---: | ---: | ---: | ---: |
| Local shared CPU · Phase 20 | 8.021 | 25.648 | 36.987 | 15/18 |
| Local shared CPU · Phase 21 | 6.105 | 19.152 | 28.044 | 17/18 |
| Hosted shared CPU · Phase 20 | 2.596 | 9.084 | 10.389 | 18/18 |
| Hosted shared CPU · Phase 21 | 2.321 | 6.988 | 10.501 | 18/18 |
| CPU only · Phase 21 | 7.176 | 13.752 | 37.614 | 17/18 |
| Same disk · Phase 21 | 4.487 | 11.335 | 16.981 | 18/18 |

## Polling and core locks

Separate diagnostic runs with 400 deliveries per version and condition. Each cell shows Phase 20 → 21. Lock measurements cover initial guard acquisitions and exclude reacquisition within the condition-variable wait. The interval spent waiting is included in end-to-end timings.

| Run | Client poll sleeps | Measured read lock acquisitions | Lock acquisition p95 per read (ms) |
| --- | ---: | ---: | ---: |
| Concurrent | 360 → 84 | 3956 → 1768 | 5.299 → 2.329 |
| After other jobs | 382 → 50 | 3976 → 1700 | 2.003 → 1.237 |

## Interpretation

The median batch p95 for fresh status calls fell by 70% under simultaneous compilation, browser simulation and competing I/O. Every Phase 21 median check passed in that run, while all six p95 checks remained above the 1.946 ms threshold. With only the competing writer added locally, p95 passes improved from one to four of six. The hosted comparison cleared all six on both releases. Its median status p95 improved, but the worst status p95 rose from 1.231 to 1.331 ms. Hosted worst ACK p95 also rose slightly.

The live Phase 1 network replay matched all 418 outcomes across 17 profiles with no timing reviews. ACP127-O p95 measured 3.736 ms to enqueue, 11.433 ms to inbox and 15.757 ms to ACK. Status p95 measured 0.538 ms. The baseline replay, controlled comparisons and diagnostic traces cover different workloads.

All 73 native tests, four queue tests, dispatch rollback, worker lifecycle, parallel readers and five simulated browser cases passed. Eight readers checked four messages held under EMCON, then received their own messages after release. A missing ID stayed missing. The worker test checked connection-local authorization, partial lines, exceptions, saturation, blocked writes and restart. Contract checks covered native layers, API bindings, 47 guide pages, controller, scanner and SIS.

The storage controls passed 35/36. CPU-only ACK p95 peaked at 37.614 ms. Same-disk checks passed 18/18. The local and hosted comparisons plus storage controls cleared all 24 candidate inbox p95 checks. Ten reviews remain across the full set of candidate runs, eight for fresh status p95 and two for frame ACK p95.

**Keep Network #6 open.** The local shared-CPU comparison improved from 15/18 to 17/18. Worst inbox p95 fell from 25.648 to 19.152 ms, although median batch p95 rose from 11.978 to 12.989 ms. The last candidate batch missed the ACK threshold at 28.044 ms versus 27.851 ms. Trial 11 reached inbox at 12.473 ms and ACK at 28.044 ms. Trial 12 reached inbox at 87.681 ms and ACK at 113.280 ms. Rank 24 determines the gate, so an individual spike can exceed the limit even when the batch passes. There was no quota increment during that comparison. The timings alone cannot identify the cause. Next, trace the receiver's ACK scheduling and the sender's completion path together under writer load.

Strict timing qualification failed. The default release check verifies the archived results and functional evidence, including the recorded misses. Physical validation remains with the bench agent.

## Reproduction

Use the [index workflow](https://github.com/Alex-Pennington/mARScom/blob/main/.github/workflows/workers.yml) for matching Phase 20 and 21 Release builds. The index assembly preserves the old source as phase20-host. Both roots need P, contracts and bP/appliance-core. Run from the assembly with the Phase 21 audit checkout. Use a fresh output directory and a common lock directory for cooperating jobs. The diagnostic builds require Linux and the default CMake static libraries with Unix Makefiles. No station or radio services are required.

```bash
d=mARScom-audit
python3 -B mARScom-apps/verification/workers.py candidate
python3 -B "$d/phase21/test_views.py" candidate
python3 -B "$d/phase19/test_dispatch.py" candidate
python3 -B "$d/phase9/queue_test.py" candidate
taskset -c 0,1 python3 -B "$d/phase21/status_load.py" prior candidate > status.jsonl
python3 -B "$d/phase16/shared.py" prior candidate 1 > shared.jsonl
python3 -B "$d/phase20/build.py" prior trace-before
python3 -B "$d/phase20/build.py" candidate trace-after
taskset -c 0,1 python3 -B "$d/phase21/crossover.py" trace-before trace-after > trace.jsonl
python3 -B "$d/phase19/status.py" --check status.jsonl prior candidate
python3 -B "$d/phase16/shared.py" shared.jsonl
```

The final two commands are independent strict checks. For one-volume controls use the Phase 17 storage procedure with `--controls-only`. To validate the archived data run the network replay verifier and `python3 -B mARScom-audit/phase21/verify.py`. Add `--strict` to reject any candidate timing reviews, including the saturated run. The default verifier recomputes each measurement and checks the recorded outcome and test evidence. The [summary](evidence/summary.json) keeps individual batches, including misses.
