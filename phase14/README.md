# Phase 14 · Safety and authorization checks

[Issue dispositions](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/PHASE14.md) · [Native results](evidence/native.csv) · [Browser cases](evidence/runs/browser.json) · [Concurrent replay](evidence/replay/comparison.csv) · [Idle replay](evidence/idle/comparison.csv)

## Software evidence

| Boundary | Exercise | Result |
| --- | --- | --- |
| Network and Apps | Release CTest with real host and fake keyer, including receipt ID prefix, broadcast, unlisted station, busy revoke and EMCON | 73 passed |
| Operator ALE | Separate PNA_ALE_ONLY build, malformed confirmation, held text and controller JSON | 2 passed |
| Startup packs | Ground-zero, Forms and multipart tests with made-up channels, damaged paper input, missing parts, wrong box, unchecked issuer and conflicting plan | Passed within native suite |
| Station receive and service attribution | Heard, UnitAleGrant, ArqRadio, LiveRxLog and BurstSeam on the assembled stack | 101 passed |
| Additional Station coverage | Appendix C, then 11 targeted tuner and decode cases in the integration environment | 38 and 11 passed |
| Hardware-line behavior | Fake-port watchdog and unkey selection | 7 passed, 2 retired terminal cases skipped |
| Simulated hardware harness | Driver tests and ten synthetic read pairs | 5 tests and simulation passed |
| Delivery | Queue regressions and file workflow fixture comparison | 4 passed and workflow output matched |
| Browser and controller | No controller, bidirectional delivery, EMCON, three-station relay and protected traffic | 5 passed |

An exploratory run of the full Station receiver suite was interrupted after failures in the general Python environment. The affected cases passed in the integration environment. The table reports selected coverage only. The tests use simulated radios. Physical acceptance is tracked by [Station #34](https://github.com/Alex-Pennington/mARScom-station/issues/34).

## Performance

The historical release check validated the Phase 1 catalog of 725 observations across 117 profiles. Each fresh network replay compares all 418 outcomes in its 17 profiles with the baseline. The checker prints every Phase 10 timing review and rejects a hard limit breach. The binaries match across both new runs. The comparisons below are local observations on a shared host.

The [first replay](evidence/replay/comparison.csv) overlapped the browser simulator. Eight p95 comparisons exceeded review thresholds across enqueue, receipt and inbox. In the [separate concurrent inbox batches](evidence/shared.jsonl), ACP127-O p95 was 10.73, 11.72 and 40.09 ms against the 20.819561 ms limit. The last batch requires review.

After stopping the simulator, Phase 14 recorded [12.96, 18.66 and 14.73 ms](evidence/inbox.jsonl). The [Phase 13 comparison](evidence/prior.jsonl) recorded 15.33, 11.91 and 14.75 ms on the same CPUs. All six idle batches met the original limit. Each batch exercised 100 synthetic messages, 25 per precedence, and used the 24th ordered O observation. These measurements do not establish a latency bound under competing workloads.

The broader [repeat replay](evidence/idle/comparison.csv) still flagged three O p95 values. Enqueue reached 15.96 ms, frame ACK 46.56 ms and inbox 41.26 ms. The inbox review appeared in both replays, so simulator load alone cannot explain it. No hard failure limit was crossed. Keep [Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6) under review. The idle label means the browser and native suite were stopped. No exclusive VM was reserved.

Run the index verifier for pinned inputs, replay checks, contract checks and simulation evidence. The published evidence contains timings, hashes and test outcomes only. It excludes operational plans, private keys, station stores and browser traces.
