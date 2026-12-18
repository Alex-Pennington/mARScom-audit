# Phase 18 · Periodic inbox delays

[Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6) · [Phase 17 independent results](../phase17/evidence/independent) · [Hosted comparison](https://github.com/Alex-Pennington/mARScom/actions/runs/50375651697) · [Network replay](evidence/replay/comparison.csv)

## Independent two-disk verification

**Phase 18 passed 54/54 checks in one idle-window comparison.** Phase 17 passed 53/54. Both phases kept the original 9.309444, 20.819561 and 27.851160 ms limits for enqueue, inbox and frame ACK. Each condition used six batches of 25 O deliveries, with rank 24 setting the batch p95. Both station databases and WALs stayed on the primary disk.

Worst batch p95 in milliseconds, Phase 17 → Phase 18

| Competition | Enqueue | Inbox | Frame ACK | Passed |
| --- | ---: | ---: | ---: | ---: |
| CPU only | 3.956 → 4.221 | 21.106 → 14.422 | 22.326 → 18.173 | 17 → 18 |
| Same disk | 4.121 → 5.016 | 20.775 → 16.311 | 22.030 → 17.452 | 18 → 18 |
| Separate disk | 4.598 → 4.615 | 18.121 → 15.622 | 19.416 → 16.945 | 18 → 18 |

The previous concentration did not recur. Counting the two slowest O inbox deliveries per batch, trials 16–22 accounted for 35/36 in Phase 17 and 5/36 in Phase 18. Counts by condition fell from 12, 11 and 12 to 1, 3 and 1. The slowest individual Phase 18 O inbox delivery was 17.496525 ms, CPU-only batch 5, trial 1. All 450 O inbox observations cleared the limit.

Worst inbox p95 improved by 31.7%, 21.5% and 13.8% respectively. Worst enqueue p95 rose in every condition, most on the same disk (+21.7%), with all values still under the limit. Diagnostic station WAL syncs fell from 5,226 to 4,860 (−7.0%). Individual passive insert syncs fell from 178 to zero in ordinary probes and 214 to zero in paced probes. These separate traces support the batching explanation but cannot identify the cause of a particular uninstrumented delay.

We verified all 22 checksum entries across the two archives, regenerated both summaries byte for byte, reproduced strict exits 1 and 0, and independently reconstructed 108 decisions, 72 ranked deliveries and all 93 comparison rows. The [Phase 18 decisions](evidence/independent/decisions.csv), [summary](evidence/independent/storage-summary.json) and [comparison](evidence/independent/phase17-vs-phase18.csv) contain measurement results only. Machine details and raw traces remain private. The release verifier checks the published ranks, decisions, summaries and strict outcomes.

Keep Network #6 open for the separate shared-host failures. Repeat in another idle window and trace enqueue stalls under contention. Neither writer placement failed in either phase, so the evidence does not justify requiring a second disk.

## Why trials 16–22

In the Phase 17 independent comparison, 35 of the 36 slowest and second-slowest O inbox deliveries across 18 batches occurred in this window. The failed batch was CPU-only. Message position and elapsed time track each other in a repeated loopback test. A count-based SQLite checkpoint and a time-based BBS scan could both produce a cluster. The earlier WAL diagnostics came from different batches and could not identify the cause of an individual miss.

The BBS worker runs a scan, then waits about a second. In Phase 17 it attempted a durable seen marker for each new inbound ID before classifying the message, even with automatic functions disabled. This creates a burst of SQLite commits on the receiver while it is handling new traffic.

## Change

The scanner checks for a previously processed ID and evaluates service restrictions and command eligibility. It claims an ID durably before issuing a refusal, handling a command or processing traffic with machine mode or routing enabled. An unsettled encrypted message stays eligible for the decipher event. With both automatic functions disabled, the remaining passive IDs are deduplicated in memory and committed with the event cursor. No Core calls occur during that write transaction. The original 500-event limit bounds a batch.

The regression test injects a failed cursor update after three passive messages, each referenced by two events. It checks that all markers roll back and a second scan commits exactly three IDs. Existing tests cover machine mode changes, routing, QSLs and refusal. SQLite FULL durability, WAL mode, traffic priority, polling and review limits are unchanged.

## How to read the measurements

The [hosted comparison](evidence/hosted.jsonl) uses the Phase 16 competing CPU and synchronous writer on CPU 1. The pair runs on CPUs 0 and 1. Both binaries finish building before timing. The four groups run in previous, candidate, candidate, previous order with three fresh pairs per group. Each batch includes 100 status checks and 25 Z/O/P/R cycles. Rank 24 of the 25 O values determines each stage's p95. The hosted job checks all 18 candidate limits independently. The raw rows are preserved in the job log and the archive.

The separate Phase 17 controls keep the CPU worker on CPU 2 and use the same local filesystem for the writer. The [summary](evidence/summary.json) includes all timing misses. Neither control repeats the bench's two-disk experiment.

### Diagnostic traces

The Linux probe wraps sqlite3_step and fdatasync only in the disposable appliance process. The claims field records marker insert attempts. The claim_syncs field counts fdatasync calls made on the same thread inside those inserts. The candidate still syncs at batch commit, outside the individual inserts. The db field records main-database syncs as a proxy for checkpoint work. It does not time the entire checkpoint. All intervals are milliseconds relative to the first send. Inbox intervals include polling. No request bodies or SQL parameters are logged.

The hosted diagnostic shifts the first readiness poll by 0, 400, 650 and 0 ms. Fast batches can finish before the first periodic sweep. The local matched comparison introduces a minimum send interval of 12 ms, waiting only after ACK, and optionally waits 400 ms after the final status request. Slow messages are retained. The two offsets each run in previous, candidate, candidate, previous order. The diagnostic runs are deliberately separate from every release timing gate.

## Hosted outcome

All 18 candidate checks passed on the [fresh VM](https://github.com/Alex-Pennington/mARScom/actions/runs/50375651697). The previous release missed the inbox check in its final batch. Each cell below gives median / worst p95 in ms.

| Milestone | Phase 17 | Phase 18 | Limit |
| --- | ---: | ---: | ---: |
| Enqueue | 1.784 / 2.700 | 1.448 / 3.480 | 9.309444 |
| Inbox | 7.391 / 24.254 | 6.880 / 10.966 | 20.819561 |
| Frame ACK | 12.018 / 26.528 | 9.490 / 14.313 | 27.851160 |

In the [prior diagnostic](evidence/prior.scan), inserts started in trials 18, 15 and 10 as startup shifted. They issued 71, 57 and 40 individual syncs. [Candidate inserts](evidence/candidate.scan) issued zero in all three observed scans. The fourth pair on each build finished the request window before the scan was observed. These zero-activity runs are retained. The slowest individual diagnostic requests can still occur elsewhere. Taking the two slowest O inbox deliveries from each batch, four of twelve fell within trials 16–22 on the control and two on the candidate. The VM did not reproduce the strength of the previous bench cluster.

## Reproduce

Use the [release comparison workflow](https://github.com/Alex-Pennington/mARScom/actions/workflows/scan.yml) to assemble both variants. With prior and candidate pointing to the two build trees and a Linux host with CPUs 0–2, run these checks separately when other jobs are idle.

```bash
audit=mARScom-audit
taskset -c 0,1 python3 -B "$audit/phase18/paced.py" prior candidate > paced.jsonl
python3 -B "$audit/phase17/storage.py" candidate /tmp --controls-only > controls.json
python3 -B "$audit/phase17/report.py" controls.json --controls-only --strict
```

The trace requires a dynamically linked SQLite library, /proc, schedstat, cgroup v2, a C compiler and a temporary directory that permits loading the observer. Use disposable station pairs only. The release verifier checks the recorded timings and expected marker behavior. The strict report above flags any local timing miss.

## Local contention

The CPU-only condition passed 13/18 checks and the same-disk condition passed 14/18. Both passed 4/6 inbox gates. Median batch inbox p95 was 11.677 ms and 13.630 ms, respectively. Worst batch inbox p95 reached 31.449 and 56.247 ms. The earlier local Phase 17 controls passed 15/18 and 14/18 in different time windows. These runs do not show a consistent shared-host pass-rate improvement.

Three of twelve CPU-only and six of twelve same-disk top-two inbox observations fell in trials 16–22. The CPU-only inbox misses came from trials 24/25 and 12/5. The same-disk misses came from trials 5/3 and 18/19. Both messages in the latter pair already exceeded the enqueue threshold individually. One CPU-only request at trial 5 spent 102.06 ms reaching enqueue and 260.18 ms reaching inbox. The host reported no quota throttling during the control run. Instrumentation ran separately and cannot explain that specific delay.

Both local diagnostic conditions recorded 1,620 WAL syncs across their two batches. The earlier controls recorded 1,764 and 1,753. These totals are descriptive. Use the matched scan traces for evidence about the eliminated insert syncs.

## Matched send intervals

In the [paced comparison](evidence/paced.jsonl), the first prior marker inserts began 887 and 940 ms after the first send. Waiting 400 ms before the first send moved those starts to 517 and 539 ms. Individual claim syncs fell from 59, 65, 41 and 44 to zero in each corresponding candidate run. The first through last insert spanned 53.51–161.47 ms previously and 0.35–4.05 ms after batching. Those spans exclude the final group commit and are not inbox timings.

The independent replay matched 418 outcomes in 17 profiles with no timing reviews. All 73 native and five simulated browser cases passed.
