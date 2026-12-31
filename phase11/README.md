# Phase 11 · Audit follow-up

[92 timing investigations](report/reviews.csv) · [60 former gaps](report/coverage.csv) · [410 inventory entries](report/inventory.csv) · [Network replay](evidence/replay/comparison.csv) · [Final browser checks](evidence/final/browser.json)

## How to reproduce

From the [index](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/PHASE11.md), use a fresh short destination for each invocation.

```sh
bash verify-phase11.sh /tmp/m11-check
GALE_CHROME=/usr/bin/chromium PHASE11_FULL=1 bash verify-phase11.sh /tmp/m11-live
```

The default verifies the pinned historical stack and references, overlays the Network and Station fixes, checks contracts, validates replay outcomes, runs negative tests and regenerates the archived report byte for byte. Full mode builds the release and runs the [Phase 10 workloads](../phase10/README.md) followed by [the additional probes](live.sh). See the index workflow for dependencies including Qt 5, SerialPort and matplotlib. Inspect report/extension alongside the base report. Set PHASE11_STRICT=1 for a nonzero exit on live timing reviews. Missing workloads and failed functional checks stop the run regardless of strict mode.

The first observations in evidence provide references for 52 new timed rows. Future reviews use the same rule of 125% of reference time plus 1 ms. Changes to operation counts invalidate comparison. A different voice codec context is labeled separately. Six group rows point to their modules and two wideband directions remain outside the pinned 3 kHz profile. Neither receives an artificial duration.

## What each probe measures

* [Module workloads](evidence/scopes.csv) cover day logs, deployment parsing, tuner frames, harness waits, channel lists, propagation dependencies, coordinate projection, two CMake configurations and six channel frequency offsets. Timings include process startup for external commands. Projection checks 10,000 WGS84 round trips. Predictions and real device response are outside these tests.
* [Qt workloads](legacy.cpp) run 1,000 iterations per component from the pinned legacy source. They cover XML construction, Baudot conversion, queue operations, headless roster lookup and modem object lifecycle. The adapter result only times construction and destruction.
* [Link directions](directions.py) cover 24 ARQ paths with real nodes and simulated radio bursts, plus six ALE, AQC and follow-on paths. Both directions share a pair. Setup can affect the first direction. The ARQ fixture checks mode selection and confirmation with nominal 2400 bit/s burst simulation. The slow 75L case exceeded the initial short budget. The complete matrix then ran with the upstream slow-mode 20 s transmit budget and 40 s confirmation timeout. These timings cannot predict RF throughput.
* [Voice transport](voice_transport.py) checks two frames per clip, both directions at 600, 1200 and 2400 bit/s, malformed clip rejection, byte equality, SIS indication and ARQ confirmation. The archived run used synthetic frames because the optional MELPe codec was unavailable. Elapsed time ends at far indication. The station simulation module uses the median of those six observations. Audio quality and codec performance remain unverified.

## Timing investigation

[Original decisions](../phase10/report/measurements.csv) determine the selection. The first recheck used the pre-fix appliance, three decodes per mode and one serial CTest per selected registration. Receiver and native workers ran on separate CPU sets on a shared machine. Four browser steps and one ACP127-O frame ACK p95 were measured in two runs spanning the host fix. The p95 is observation 24 of 25 sorted values. The other eight cases still above threshold on first repeat received five extra trials each after the fix with competing test jobs stopped. The follow-up column uses their median.

A cleared row was within its original limit on every repeat. Variable means the repeat and follow-up disagreed. Reproduced means both remained above the limit. A blank follow-up means only the first recheck was required. These are workload observations. Build contention, CPU scheduling, browser startup and timer resolution can affect them. The tests do not isolate a causal code change. Keep the original limits and retest persistent rows on a dedicated runner before adjusting budgets.

To repeat the historical selections on a fully built workspace, run these from its root. The release workflow measures the complete catalog independently.

```sh
python3 -B mARScom-audit/phase11/recheck.py decode .
python3 -B mARScom-audit/phase11/recheck.py ctest .
python3 -B mARScom-audit/phase11/confirm.py .
```

## Integration findings

An instant loopback ACK could beat the send completion callback. The direct browser walk once missed the completed send on its second leg and passed on retry. A deterministic test held completion until receipt and failed two assertions on the previous host. The revised Network host records the send before accepting that early ACK and avoids counting it twice. Three consecutive direct walks then passed all 20 steps each. Compare the [first](evidence/runs/browser.json) and [final](evidence/final/browser.json) simulated controller runs.

The full deployment suite initially encountered privileged host process checks and two missing payload helper entries. [The isolated runner](deploy.py) supplies a private process table while identity tests supply their own populated fixtures. Station now includes the modem helper in both maps. The verifier stages those maps and the verified helper only in a disposable local fixture. This validates deployment logic without accessing a running station.

## Disposition

83 cleared, six varied and three reproduced. C6400VL and C8000VS delivered the expected bytes with follow-up medians of 1,387.22 and 140.54 ms. Both appc_tx and appc_rx SHA-256 values matched the [Phase 1 manifest](../baseline/manifest.json). That rules out a changed decoder executable for these samples. The audio-level test median was 42.58 ms against 26 ms. A separate [ten-round control](evidence/audio.csv) pinned one CPU and alternated build order each round. Both medians exceeded 26 ms, with 32.51 ms before and 30.05 ms after the host fix. The host fix does not explain the original slowdown. Use `python3 audio_pair.py OLD_BUILD NEW_BUILD` to collect another control.

The [nine zero readings](report/resolution.csv) are separate from the 92. Eight short tests now use unrounded JUnit measurements as first references for subsequent live comparisons. The second browser leg [deliberately skips address book setup](https://github.com/Alex-Pennington/mARScom-web/blob/32de45fdc57f9cf7448a2995df64e47db33ca2b0/e2e-roundtrip/roundtrip.ts#L1037). The base report retains its original zero readings for traceability.
