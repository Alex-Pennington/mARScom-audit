# Phase 13 · Instant-loopback inbox latency

[Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6) · [Before](evidence/old/hosted.jsonl) · [After](evidence/new/hosted.jsonl) · [Hosted comparison](https://github.com/Alex-Pennington/mARScom/actions/runs/50354703992) · [Network replay](evidence/replay/comparison.csv) · [Simulated controller](evidence/runs/browser.json)

## Decision

The original ACP127-O inbox review threshold is 20.819561 ms. Every candidate batch on the [dedicated VM](https://github.com/Alex-Pennington/mARScom/actions/runs/50354703992) and in the local untraced check passed. Each p95 is the 24th sorted observation out of 25. No outliers were dropped or pooled. Each batch also sent all three other precedences and checked message content and ACK state.

| Environment | Batches per revision | Previous median p95 | Revised median p95 | Worst revised p95 |
| --- | ---: | ---: | ---: | ---: |
| Fresh hosted VM | 6 | 4.27 ms | 4.04 ms | 4.33 ms |
| Local shared workspace | 3 | 16.16 ms | 12.23 ms | 17.73 ms |
| Local syscall tracing | 3 | 19.56 ms | 15.45 ms | 18.05 ms |
| Same trace with 2 ms delay on each fdatasync exit | 3 | 60.68 ms | 38.79 ms | 40.78 ms |

On the hosted runner both revisions were built before timing. Two logical CPUs ran the original Phase 12 driver in blocks of three trials in previous, revised, revised, previous order. Each trial used new stores. The previous revision also passed on the idle VM. The local maximum without tracing rose from 16.35 to 17.73 ms even as the median fell. The release gate applies to ordinary workloads. Artificial disk delays can still exceed the limit. This evidence supports reducing sensitivity to storage stalls and does not guarantee a latency bound on overloaded machines.

## Why batching helps

The old sender separately committed the sequence number, queue row and event. The receiver separately committed the message, event and initial ACK metadata. Both held the station mutex across these writes. In instant loopback the sender now commits its admission before wakeup, and the receiver commits its row and ACK intent before publishing an ACK. Exceptions roll back the batch. The regression test forces the ACK insert to fail and verifies rollback, successful retry and visibility on a second connection.

SQLite WAL and FULL synchronous durability remain enabled. Sender and receiver have separate stores and transactions. No transaction spans a modem send. The radio, paced loopback, precedence policy, polling cadence and 100 ms housekeeping fallback retain their behavior.

Across 300 messages the traced fdatasync count fell from 5,837 to 4,653. With slow storage injected the counts were 5,865 and 4,630. Counts include startup, all precedences, ACKs, maintenance and shutdown. The traced workloads are diagnostic. The system call tracer itself perturbs timing.

## Attribution

[stages.py](stages.py) links a separate diagnostic executable with monotonic timestamps. No instrumentation ships in the appliance. The columns in each stages.csv are milliseconds, measured from the locked admission section to the successful inbox read. Admission includes sequence and queue persistence, scheduler runs from admission completion to the dispatch decision, mark_sending covers the state write, transport runs to receive processing, receipt covers the locked receive work through ACK bookkeeping, and visibility includes lock release, polling, socket and client overhead. The scheduler interval includes policy checks. Visibility cannot isolate sleep alone. The stage totals exclude request parsing and administrative work before admission. Percentiles of the individual stages cannot be added to obtain the end-to-end p95.

## Reproduce

Use a Linux release build with the repository's CMake Unix Makefiles generator, SQLite and the documented Phase 12 dependencies. Keep the two builds separate. From the index use the [comparison workflow](https://github.com/Alex-Pennington/mARScom/actions/workflows/inbox.yml) for both release revisions. The hosted files here were extracted from its INBOX_DATA log records. In a built workspace with bP/appliance-core use the following for the direct fixture and optional diagnostics.

```sh
taskset -c 0,1 python3 -B mARScom-audit/phase12/tails.py . > inbox.jsonl
python3 -B mARScom-audit/phase13/verify.py inbox.jsonl
bash mARScom-audit/phase13/sync.sh . /tmp/new-sync-results
python3 -B mARScom-audit/phase13/stages.py . build /tmp/new-probe
taskset -c 0,1 python3 -B mARScom-audit/phase13/stages.py /tmp/new-probe measure > stages.csv
```

Use a fresh path for the probe and trace outputs. The trace requires Linux strace with seccomp and delay injection support. The trace count records calls including unfinished entries exactly once. File stems 0 and 2 denote the injected delay in milliseconds. The live verifier returns a nonzero exit for any direct batch exceeding the inherited p95 limit.

### Stage checks on the shared machine

The table uses the O messages from 100-message runs pinned to the same two CPUs after the other test workloads ended. The second pair of probes was compiled before these measurements. Columns give medians in milliseconds from [previous](evidence/old/stages.csv) and [revised](evidence/new/stages.csv) timing records.

| Stage | Previous | Revised |
| --- | ---: | ---: |
| Admission | 1.63 | 0.49 |
| Scheduler | 0.34 | 0.34 |
| Mark sending | 0.66 | 0.54 |
| Transport to receiver | 0.53 | 0.51 |
| Receive processing | 2.14 | 0.66 |
| Visibility to API client | 2.42 | 2.45 |

The largest savings occurred at the two transaction boundaries. The scheduler and client observation medians barely changed. Earlier probes under concurrent build and test load are retained in busy.csv. For example, the revised visibility p95 there reached 32.22 ms. This is why the release measurements run separately from instrumented builds. Timing probes log only synthetic message IDs to a private subprocess pipe. Published stage files contain only precedence and durations.

## Full network replays

The [first replay](evidence/replay/comparison.csv) overlapped native tests on separate CPU sets. The [repeat](evidence/repeat/comparison.csv) ran after those tests, using the same three binaries and fixture. Each independently matched 418 Phase 1 outcomes across 17 profiles. Both O inbox p95 values passed. Four other soft limits were exceeded on the first run and cleared on the repeat. No hard ceiling failed.

| p95 in ms | First | Repeat | Review above |
| --- | ---: | ---: | ---: |
| O inbox | 16.68 | 12.26 | 20.82 |
| R inbox | 61.09 | 11.69 | 34.83 |
| Z inbox | 43.23 | 21.53 | 41.50 |
| R frame ACK | 71.51 | 17.50 | 48.06 |
| Z frame ACK | 48.48 | 25.70 | 46.02 |

All [73 native cases](evidence/native.csv), the standalone Network tests, four queue scenarios and application workflow comparison passed. The simulated controller suite passed missing-controller refusal, both directions of operator messaging, EMCON revocation, standing relay and protected traffic. Bench hardware was outside this software run.
