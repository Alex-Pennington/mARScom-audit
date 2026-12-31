# Phase 8 controller audit

[Release and commands](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/PHASE8.md) · [Native tests](native.csv) · [Executable hashes](binaries.sha256)

## Separating the measurements

* [Replay](replay/comparison.csv) and [repeat](repeat/comparison.csv) use the Phase 1 requests, synthetic service, trial counts and seeded channel. The network verifier checks sample hashes, schema, per-trial results and timing order. Each run covers 418 outcomes over 17 profiles. Times are milliseconds. The affinity mask for two CPUs is recorded with each run.
* [Pair](results/pair/summary.json) records the time Playwright spent at each of 20 steps across both directions. Each leg calls its sender A. The physical roles swap for the second leg. A step includes polling and rendering. The elapsed time includes the separate grant-revocation test.
* [Relay](results/relay/summary.json) reports the simulated key events from the forwarding station. The test requires the forwarded copy at C, automatic QSL at B and an answered ALE call. It then checks that EMCON clears the grants. The harness verifies queue cleanup and reads the actual key log.
* [Protected traffic](results/traffic/summary.json) exercises held-message release, a missing-part request, inbox retransmission and CARD_SEND. The fixture seeds cards and holds messages through the API. The browser approves sends after checking the message ID, service, channel and station identification against the host. Each delivery is read back from the peer.

The key event durations are in seconds and describe simulated bursts from station A only. They exclude dwell, queueing and browser waits. The Phase 1 direct SIS measurements and Phase 7 API loopback walk do not include this simulated audio path.

## Environment and boundaries

Linux x86-64, Python 3.12, pyserial 3.5, Node 24.22.3 and Chromium 156. The published run reused the pinned modem, link and Apps binaries from the extraction builds and the Phase 7 browser bundle. The parent verifier includes clean build commands.

The runner uses the assembled rt_stand fixture. It substitutes local process groups for transient systemd units. The simulated receiver reads a private PID table for the core. The fake keying process uses its test peer environment inside the private fixture. This does not validate production peer authentication. Production code is unchanged. The stand runs real signal processing with synthetic stations, a fake CAT interface and radio head, a fake PTT file, simulated audio and host-local multicast. No physical station or external transmission is required.

The verifier fails if a selected Playwright case skips, fails or has a flaky result. Only summaries and synthetic timing records are archived. Browser traces, generated station keys, databases and audio stay out of Git.

## Reading the evidence

The [browser report](results/browser.json) records five passing cases with no retries. The fourth protected traffic step includes transmitting the station card, with no card contents retained. [check.py](check.py) checks native test names against Apps, both legs of the walk, operator and automatic key events, and the expected browser cases. [Negative tests](test_check.py) cover missing evidence and incorrect grants. The published timings use single runs of each browser scenario. Performance conclusions require repeated observations under comparable load.

The full verifier uses the station child repository's rt_stand and rt_air fixtures in the disposable assembled station and the Web operator overlay for relay cleanup. The test supervisor runs the fixture processes in their own sessions. Use a dedicated non-root test account with local Chromium. The fixed ports and synthetic names are reserved for this harness during a run.
