# mARScom offline performance baselines

[Phase 13 inbox investigation](phase13/README.md) · [Network replay](phase13/evidence/replay/comparison.csv) · [End-to-end results](phase13/evidence/runs/browser.json)

[Phase 12 isolated timing](phase12/README.md) · [Network replay](phase12/evidence/replay/comparison.csv) · [Controller cases](phase12/evidence/runs/browser.json)

[Phase 11 follow-up](phase11/README.md) · [Timing investigations](phase11/report/reviews.csv) · [Coverage](phase11/report/inventory.csv)

[Phase 10 automated audits](phase10/README.md) · [Decisions](phase10/report/measurements.csv) · [Inventory coverage](phase10/report/coverage.csv) · [Layer totals](phase10/report/layers.csv)

[Phase 9 loopback investigation](phase9/README.md) · [Replay](phase9/replay/comparison.csv) · [Repeat](phase9/repeat/comparison.csv) · [Controller tests](phase9/runs/browser.json)

[Phase 8 integrated controller tests](phase8/README.md) · [Fresh comparison](phase8/replay/comparison.csv) · [Repeat](phase8/repeat/comparison.csv)

[Phase 3 modem and link extraction](phase3/README.md) · [Timing comparison](phase3/comparison.csv)

## Phase 1 reference

[Parent index](https://github.com/Alex-Pennington/mARScom) · [Contracts](https://github.com/Alex-Pennington/mARScom-contracts/tree/effe483367bea0bcb7e43208eca92d50540f915d) · [Method](METHOD.md) · [Reproduce](REPRODUCE.md) · [Audit follow-up](status.md)

Greybeard at 9e790b61 and Phoenix at f1e2d402 exchanged six ACP 127 messages through two simulated STANAG 5066 nodes. Every receiver returned the formatted body exactly and each sender observed a frame ACK. The median time to the inbox was **1.640 seconds**. This is an offline reference for direct SIS with a simulated channel. Controller, radio and operator receipt time remain unmeasured.

[117 summary rows](baseline/summary.csv) · [725 timed observations](baseline/samples.jsonl) · [Build and run manifest](baseline/manifest.json) · [Functional checks](checks.csv)

## Phoenix and integrated path

| Observation | Trials | Median | p95 |
|---|---:|---:|---:|
| Local status with fresh TCP connection | 100 | 0.515 ms | 0.757 ms |
| ACP 127 enqueue reply | 100 | 3.21 ms | 9.49 ms |
| Instant loopback to verified inbox | 100 | 62.55 ms | 94.83 ms |
| Instant loopback to observed frame ACK | 100 | 102.02 ms | 113.52 ms |
| Direct SIS to verified inbox | 6 | 1,639.82 ms | — |
| Direct SIS to observed frame ACK | 6 | 2,538.53 ms | — |

Loopback totals pool 25 sequential messages per precedence. The [summary](baseline/summary.csv) keeps them separate. SIS used Routine only. The three local message timestamps overlap. Each was measured from the same request start. A frame ACK does not establish an operator QSL.

## Greybeard

- **Channelizer** processed five seconds of synthetic 8 MS/s input in a median 220 ms across ten runs.
- **Waveforms** recovered 64 bytes exactly in 39/39 standard 110A, 93/93 Appendix C and 165/165 Appendix D trials. That covers all 99 data profiles three times on clean inputs. All 24 D8/D9 trials passed. The historical directional failures still need impaired-path testing.
- **2G ALE** recovered 478, 462, 331 and 100 of 480 transmitted words at −4, −6, −7 and −8 dB respectively. No unexpected words appeared in those signal-bearing fixtures. The −6 and −7 dB counts match the historical T3 rows. [SNR sweep](baseline/ale.json)
- **Cold ARQ** transferred 768 bytes at 1,490 bit/s useful throughput on the clean 2,400 bit/s channel and 1,173 bit/s with 10% configured loss. Each of the three impaired trials repeated the same seed and recovered one lost frame. This is one controlled loss pattern.

### Link establishment and reuse

[Five matched rounds](link-series/transfers.csv) · [Separate manifest](link-series/manifest.json)

| 128-byte transfer | Median far indication | Median node confirmation |
|---|---:|---:|
| Non-ARQ | 1,325 ms | Not requested |
| First ARQ | 2,167 ms | 2,457 ms |
| Repeat ARQ on same link | 837 ms | 1,127 ms |

In each paired ARQ round, reusing the link reduced the time to far indication. The first request includes setup. Treat the difference as an observed change in transfer time, not a direct timer on CAS alone.

## Validation and limits

All 725 timed observations passed their checks. ALE detection counts are separate. The functional checks passed 13 top-level Greybeard CTests, seven selected Phoenix CTests and three standalone node tests. One Wireshark check was skipped because tshark was unavailable. The controller stand requires an active user systemd manager. The web API and guide copy differences identified in Phase 0 remain open.

These are single-host references. The first release budgets should follow repeated runs on a representative station. Use the raw records to review outliers before selecting thresholds.

## Checks on a pull request

Every pull request and push to main starts the `suite` workflow. It assembles the suite from the index pins with your commit in place of this repository's pin, and runs what `tools/harness.py select` picks for the changed paths. Audit changes always run the path map check and the harness tests. A check that fails runs again on the base commit: only a failure the base does not have turns the run red, and the others are listed by name as KNOWN. A change that needs a second repository names it in the pull request body, for example `Suite-With: mARScom-contracts@pull/12`. To run one part by hand, see [Pull requests in the harness guide](https://github.com/Alex-Pennington/mARScom-station/blob/main/docs/harness.md#pull-requests).
