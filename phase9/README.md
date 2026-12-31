# Phase 9 · Loopback inbox latency

[Run from the index](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/PHASE9.md) · [First control](control.csv) · [Second control](reference.csv) · [Replay](replay/comparison.csv) · [Repeat](repeat/comparison.csv) · [Native checks](native.csv)

## What changed

The [Phase 8 runs](../phase8/README.md) showed slower inbox observations across all four ACP127 precedences, while frame ACK medians stayed near 102 ms. The scheduler already slept for 100 ms after each pass in Phase 1. Each new submission in [the benchmark](../pairs.py) follows the preceding ACK. With two independently polling stations, the position of that ACK within the sender's sleep determines how much of the next interval is spent waiting for dispatch. This explains how the split between inbox and ACK time can move even with similar round-trip times. The measurements do not establish which host or workload change shifted the clocks.

[Network](https://github.com/Alex-Pennington/mARScom-network/blob/666586fe42e57ff54a366a5343c86ec6de0ab712/host/dispatch.inc) wakes the scheduler for ready work, including frame ACKs, release, requeue, completion of a transmission and lifting radio silence. A pending flag under the queue mutex preserves arrivals between passes. The normal dispatch checks still decide what may go out. Idle maintenance and retries keep a 100 ms fallback. [Apps](https://github.com/Alex-Pennington/mARScom-apps/blob/2c3132bf495842ddd3faa3c7066713915745e20a/appliance/src/main.cpp) enables this only for a pair with zero simulated airtime. The default 600 bps pair, controller links and physical radios keep their existing schedule.

## Paired measurements

The same [Phase 8 executable](https://github.com/Alex-Pennington/mARScom-audit/blob/8857145fd151764d0bcd6452c4ff2084145ec45e/phase8/binaries.sha256) reproduced the slowdown in the first control. Its second run gave much lower inbox medians, while p95 still exceeded 105 ms for every precedence. Varying when the next message arrived moved the old median from 46.4 to 96.1 ms across five offsets. With the fix those medians ranged from 9.9 to 12.1 ms.

Times below are median / p95 in milliseconds, measured from submission. Each entry covers 25 messages.

| Event | Phase 1 | Old host A | Old host B | New host A | New host B |
| --- | ---: | ---: | ---: | ---: | ---: |
| Inbox Z | 63.2 / 95.4 | 95.6 / 101.5 | 30.2 / 106.6 | 7.7 / 12.7 | 10.5 / 32.4 |
| Inbox O | 62.1 / 86.8 | 97.5 / 108.3 | 28.7 / 105.9 | 8.2 / 14.4 | 9.5 / 15.9 |
| Inbox P | 60.8 / 92.6 | 96.7 / 104.5 | 28.1 / 105.5 | 9.0 / 13.8 | 10.1 / 43.2 |
| Inbox R | 63.9 / 94.8 | 95.8 / 99.4 | 29.3 / 148.8 | 8.5 / 13.9 | 10.5 / 27.1 |
| Frame ACK Z | 101.5 / 113.5 | 101.9 / 109.2 | 102.9 / 201.8 | 10.7 / 18.4 | 13.9 / 36.0 |
| Frame ACK O | 102.4 / 111.0 | 102.7 / 110.1 | 101.8 / 203.9 | 10.4 / 16.9 | 12.2 / 21.5 |
| Frame ACK P | 101.9 / 116.2 | 102.1 / 108.1 | 102.6 / 205.2 | 11.7 / 18.5 | 13.7 / 49.1 |
| Frame ACK R | 102.0 / 108.6 | 101.3 / 106.3 | 102.5 / 210.3 | 10.6 / 16.7 | 12.7 / 37.6 |

Each time starts before the submit call. Inbox means the first API read confirming the peer's received copy. ACK means the first sender read confirming acknowledgement. Both include database work and observation delay. The unchanged observer sleeps 2 ms after unsuccessful reads. Each run interleaves Z, O, P and R for 25 trials apiece. The 95th percentile is observation 24 in sorted order. These are small samples on a shared Linux host with two CPUs selected, so compare the ranges across both runs.

[Offset probe](offsets.py) · [Old binary](control-offsets.csv) · [New binary](candidate-offsets.csv)

After one warmup, the probe varied the delay between ACK and next submission over five rounds. For requested delays of 0, 20, 40, 60 and 80 ms, median inbox times were 96.1, 67.5, 46.6, 46.4 and 86.8 ms on the old executable. With wakeups they were 9.9, 10.1, 10.8, 11.8 and 12.1 ms. Each point has just five trials. This diagnostic is separate from the frozen workload.

## What the checks cover

* Each replay verifies 418 outcomes across 17 profiles against Phase 1, including direct SIS and seeded ARQ. The two runs have independent IDs and the same binary hashes. [Timing checks](check.py) require each loopback inbox and ACK median and p95 to meet both the [Phase 1](../baseline/summary.csv) and [Phase 8 repeat](../phase8/repeat/comparison.csv) values. [Negative tests](test_check.py) exercise slow results and duplicate runs. Other profiles retain their outcome checks. This check applies only to the measured workload.
* [Queue tests](queue_test.py) cover a 16-message backlog, sender and receiver radio silence, hold, cancellation, release, requeue and a configured one-second turnaround. File, form and BBS results matched the [Apps fixture](https://github.com/Alex-Pennington/mARScom-apps/blob/2c3132bf495842ddd3faa3c7066713915745e20a/verification/workflows.json).
* [Browser cases](runs/browser.json) include missing-controller refusal, [two-way delivery and grant revocation](runs/pair/summary.json), [relay and ALE](runs/relay/summary.json) and [protected traffic](runs/traffic/summary.json). The [Phase 8 harness](../phase8/README.md) uses simulated interfaces, audio and process identities. Some controller tests overlapped native work. These durations document functional tests only. The first control preceded the build. The second control, offset probe and both replays ran after the suite stopped.
* A separate Chromium walk exercised the new instant pair in both directions. Both receipt legs passed and the harness checked 32 API calls against the schema.
