# Phase 15 · ACP127-O timing

[Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6) · [Dedicated job](https://github.com/Alex-Pennington/mARScom/actions/runs/50363604175) · [Raw batches](evidence/hosted.jsonl) · [Concurrent diagnostic](evidence/shared.jsonl) · [Network replay](evidence/replay/comparison.csv)

## Dedicated result

All six candidate batches passed each of the three original p95 gates. Times are milliseconds from the same send request. Each row reports an end-to-end milestone. The intervals overlap.

| Milestone | Phase 14 median p95 | Phase 15 median p95 | Phase 15 worst p95 | Review above |
| --- | ---: | ---: | ---: | ---: |
| Enqueue | 1.931 | 1.372 | 1.652 | 9.309444 |
| Inbox | 5.226 | 5.067 | 5.222 | 20.819561 |
| Frame ACK | 6.645 | 5.800 | 5.877 | 27.851160 |

The hosted VM also passed on the previous release. The experiment shows lower overhead on this runner. It cannot attribute every previous outlier to the changed writes. In a separate traced pass of 300 messages per build, fdatasync calls fell from [4,548](evidence/prior.count) to [3,668](evidence/candidate.count), a 19.3% reduction. These counts include setup and teardown. No trace ran during the timed comparison.

## Method

The [workflow](https://github.com/Alex-Pennington/mARScom/blob/fc4933b686572332975403f287f31da800298bba/.github/workflows/loopback.yml) verified Phase 14, assembled the candidate and finished both Release builds before measuring. One Ubuntu GitHub-hosted VM ran a single comparison job on CPUs 0 and 1. Four blocks ran in previous, candidate, candidate, previous order. Each block ran three fresh station pairs. The job log emitted each row under TIMING_DATA and the diagnostic counters under SYNC_COUNT. The archived rows come from those log entries.

Each batch runs the original 100 status probes and 100 messages in Z, O, P, R order. Each trial checks the body, ID, precedence, service and ACK state. For each milestone, the O p95 is the 24th ordered value from 25. The limit is the lowest review threshold for that metric from the Phase 10 catalog. Every batch must pass independently. No trial is dropped and no polling interval is changed.

## Load sensitivity

The same sequence in the shared workspace overlapped compilation and browser simulation. Median batch p95 moved from 22.69 to 20.09 ms for enqueue, 48.68 to 41.22 ms for inbox and 71.48 to 51.52 ms for frame ACK. Both builds exceeded all three limits under contention. One candidate inbox batch reached 73.16 ms. These local samples document a remaining deployment risk. The dedicated gates assess repeatable performance under isolation.

## Verification

The release verifier checks the [native test set](evidence/native.csv), [browser and simulated station evidence](evidence/runs/browser.json), all network outcomes against Phase 1 and both timing series. The isolated runner can be repeated from the index using the Phase 15 isolated loopback workflow. Keep any new run separate from this evidence.

The clean release build passed all 73 native cases, including serial rollback, early ACK ordering, multipart delivery and busy revocation. Four separate queue checks passed. The application workflow fixture matched byte for byte. A clean reassembly of the published Apps and Network revisions matched the tested sources, and the API, 47 guide pages, station, scanner, SIS and layer rules passed. All timing and controller work here is software-only.

All five simulated browser cases passed. The two-way case completed 20 steps. The relay exercised machine, routing, automatic QSL and ALE grants. Protected traffic covered held release, missing-part requests, retransmission and card exchange. The simulator was stopped before collecting the separate network replay.

All 418 outcomes across 17 profiles matched Phase 1 and no hard limit failed. The [separate replay](evidence/replay/comparison.csv) on this shared workspace flagged O p95 at 12.34 ms for enqueue, 34.23 ms for inbox and 47.09 ms for frame ACK. The O trials crossing the respective limits were 11 and 18, 18 and 20, and 18 through 20. O trial 18 was slow at every milestone. Trial 20 cleared enqueue before a later delay. Stopping the simulator did not eliminate the spikes. The data cannot distinguish host scheduling delays from disk stalls in individual trials.
