# Phase 1 measurement protocol

## Scope

This is an offline engineering reference at the [pinned revisions](pins.json). The test host is a shared Linux cloud VM. More precise clocks do not make results portable across processors. Use the [manifest](baseline/manifest.json) to compare build hashes, CPU model and quota, affinity, fixture and runner digests, software versions and run windows. Clock values are those of the test host. The stored records contain no real traffic or radio settings.

No source code was changed in either implementation. The Phase 0 browser API and guide parity failures remain open. This run uses only the JSON line API and test service fixture, without loading gale-web. The runner validates the returned status.usage block against the proposed typed contract for every status trial. This establishes a narrow compatibility result for the measured API path. It does not certify all 186 commands or resolve document drift.

## Timed series

Each timed series starts afresh. The runner writes per-trial observations, then writes the manifest after all steps finish. A missing manifest means the run is incomplete. Failed comparisons remain in the denominator. A process error, timeout, unavailable service or invalid response aborts the series. Do not silently merge partial runs. The report rejects missing groups, duplicate trials, inconsistent IDs, changed files and incompatible revisions.

The Linux scheduler limits the timed runner and its children to the first two allowed logical CPUs. Two independent ALE accuracy workers use the next two. Only receiver correctness counts are taken from those workers. They add background load. The separate supplementary transport series ran on logical CPU 4 during the initial measurement attempt. Its data stands alone. The main series was then collected from scratch with a 900-second process limit after the initial 120-second limit interrupted the ALE workers. No observations from the interrupted main series were included. Retain the manifests when comparing times.

| Series | Inputs | Observation boundary |
|---|---|---|
| Channelizer | 10 invocations, 8 million complex samples/s for five synthetic seconds, seed 1 | Existing bench_channel internal loop. Its percentage is rounded to 0.1 points, so reconstructed elapsed times have 5 ms resolution. This measures wall time, not a CPU counter. |
| ALE | Four SNR settings in white noise, three seeds, 40 transmissions of four words per seed | Greybeard snr_sweep.py counts ordered matches by longest common subsequence. False words were absent from the transmitted set. No noise-only duration was used. |
| 110A | 13 modes, clean 48 kHz RRC audio, converted to complex IQ by the upstream test helper | Receiver process and output parsing. Validate one message, reported success, mode, EOM and exact bytes. |
| Appendix C | 31 modes, synthetic 48 kHz WAV, default test waveform and padding | Receiver process through output capture, then verify one clean burst, detected mode, EOM and binary payload. |
| Appendix D | 55 profiles at 3 kHz, default 48 kHz WAV | Receiver process through output capture, then verify WID, interleaver, EOM and text equality. U in this table denotes ultra-short. |
| Phoenix API | 100 loopback status requests | One new loopback TCP connection per call through parsed JSON response. Schema validation follows the timer. |
| Phoenix pair | 25 rounds of Z, O, P, R in sequence, instant simulated airtime | One outstanding ACP 127 message at a time. Enqueue reply, receiver inbox content and sender frame ACK are three observations from the same start. |
| Joint pair | Six R messages on one direct SIS pair, zero application TX gap | Two independent Phoenix processes with two Greybeard nodes and a clean simulator. Client confirmation requested. The first transfer includes initial link setup. |
| ARQ | 768 bytes, three fresh node pairs per loss setting | Both the far indication and node confirmation must match the payload. Goodput is successful unique bits divided by total elapsed seconds, including CAS setup. Retransmits count repeated data sequence numbers. Loss counts both directions. |

All modem profiles carry the same synthetic 64 bytes. Each input is generated once and decoded three times using new processes. Generation and IQ conversion are outside the timers. Different modes have different waveform lengths and front ends. Compare a profile to itself. These observations measure local decoder work, with no inference of actual RF reliability, throughput or bit error rate. Repeating one fixture measures timing variation, not independent channel trials.

Both Phoenix paths use a fresh temporary database, the repository's synthetic service tables and a common ACP 127 template. Generated timestamps, counters and precedence fields can differ. Each result is compared with the exact formatted body the sender produced. Inbox means visible through the receiving store API. A separate restart test would be necessary to demonstrate crash durability. Poll sleeps are 2 ms locally and 20 ms over the simulator. Frame ACK is observed after inbox verification, so timings include polling and observation order. The endpoints overlap. Never sum them. Sequential sends cannot measure priority scheduling under contention.

## Link controls

The main and [supplementary](link-series/transfers.csv) simulations use a 2,400 bit/s half-duplex channel, 50 ms one-way delay and 100 ms turnaround. The main loss probes use fixed seeds 1 (clean) and 10 (10% requested loss), replaying one impairment pattern. The supplementary series uses five fresh node pairs per type and a fixed 128-byte payload. Non-ARQ and ARQ order alternates between rounds. Each ARQ pair sends twice before teardown. The second request reuses the link. All transfers time the exact indication at the far client. Only ARQ requests node confirmation. The extra 300 ms check for an unexpected non-ARQ answer is outside the measurement. A blank confirmation is intentional.

The host's user systemd manager was offline. The full controller stand in G/tests/rt_stand.py needs transient user units for peer checks. Its latency is excluded. Phoenix test_sis_controller covers controller refusal, non-ARQ, ARQ, restart, timeout and late-answer logic with stand-ins. Direct SIS bypasses controller, radio, ALE and waveform processing. Hardware, on-air traffic, external MELPe, operator QSL and browser latency remain separate future measurements.

## Statistics

Use milliseconds unless specified. Summary rows contain attempts by scenario and mode, successful median, minimum and maximum. Nearest-rank p95 is shown only with at least 20 successes. A small sample maximum is no substitute for a tail estimate. No p99 or regression thresholds are inferred from a single host session. The raw sample key is run ID, scenario, mode and trial. The report keeps the three loopback observations per message separate. The two SIS observations are also paired.
