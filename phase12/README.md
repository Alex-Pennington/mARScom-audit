# Phase 12 · Isolated measurements

[Hosted workflow](https://github.com/Alex-Pennington/mARScom/actions/runs/50350964752) · [VM 1](evidence/vm1.json) · [VM 2](evidence/vm2.json) · [Local control](evidence/local.json) · [Phase 11 flags](../phase11/report/reviews.csv)

| Case | Review above, ms | VM 1 median | VM 2 median | Shared workspace median |
| --- | ---: | ---: | ---: | ---: |
| C6400VL | 1,124.573 | 750.09 | 929.14 | 1,105.22 |
| C8000VS | 117.419 | 78.64 | 96.95 | 99.93 |
| Audio levels | 26.000 | 18.40 | 21.10 | 30.03 |
| Audio levels with scratch files in memory | Control | 5.43 | 7.55 | 9.27 |

All six hosted medians passed. One of 30 hosted C6400VL trials and five of 30 audio trials exceeded the corresponding median thresholds individually. The largest audio duration was 107.64 ms. Keep the limits and monitor the tails.

## What the controls establish

The two jobs each used a fresh GitHub-hosted Ubuntu 24.04 VM for this investigation. They shared no build or test processes. Physical host exclusivity is unknown. Each job verified the pinned assembly, built the release targets, then pinned the serial test process and its children to one logical CPU. Both jobs produced identical hashes for all three executables. The CPUs differed, as recorded in each file. The local control used the original Phase 1 decoder binaries and overlapped browser tests. Compiler versions, load and filesystem behavior differ across environments.

Each series drops one warm-up, alternates forward and reverse case order and retains 15 trials. Each sample is a pair of elapsed and child CPU milliseconds. Decoder timing starts after waveform generation and verifies decoded bytes, mode and end of message. Decoder CPU medians were within 2 ms of elapsed medians on both VMs. Slower wall times on the second VM tracked increased CPU time. This does not establish a decoder code regression.

The audio test uses a fake controller and creates a temporary core and store. CTest JUnit time measures the executable. Child CPU time also includes the CTest process, so subtracting the two would give an invalid I/O estimate. Switching only TMPDIR from /tmp to /dev/shm reduced the median on every runner. This identifies a storage-sensitive fixture. Retain the disk-backed gate. The control says nothing about radio latency.

## Reproduce

Run the [Isolated timing workflow](https://github.com/Alex-Pennington/mARScom/actions/workflows/isolate.yml) manually for two fresh reports. The workflow pins the original measurement scripts. Each runner emits timing.json in its log and artifact. The retained JSON files came from the two job logs. The local equivalent is `bash mARScom-audit/phase12/bench.sh` inside a fresh verified Phase 12 assembly on Linux. A local run alone cannot demonstrate dedicated VM behavior.

The release verifier checks historical medians, binary consistency, native coverage, [simulated controller walks](evidence/runs/browser.json), [network outcomes](evidence/replay/comparison.csv) and hard loopback limits. It rejects incomplete or changed evidence. The [station procedure](https://github.com/Alex-Pennington/mARScom-station/blob/1c6fcfb8f5847017d540939dd902510cf640ddd8/verification/HIL.md) separates simulated acceptance from physical testing. The [hardware preflight](evidence/preflight.json) failed because this environment had no bench. No physical acceptance is claimed.

## Network p95 follow-up

[All 73 native tests](evidence/native.csv), four queue checks and five controller cases passed. The new network replay matched 418 baseline outcomes. Two p95 values crossed Phase 9 review limits. The first replay overlapped a queue check. [Three further loopback runs](evidence/tails.jsonl) followed native testing, each with 25 messages per precedence, the original payload checks and the second-highest sample as p95.

| Metric | Review above, ms | Initial | Repeat 1 | Repeat 2 | Repeat 3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| ACP127-O inbox | 20.82 | 21.90 | 22.67 | 21.09 | 14.44 |
| ACP127-Z frame ACK | 46.02 | 46.78 | 29.09 | 28.14 | 14.91 |

The ACK flag cleared on all repeats. Keep the variable O inbox latency under review. All values remained below the respective hard limits of 86.76 and 113.52 ms. To repeat on a built assembly use `taskset -c 0,1 python3 -B mARScom-audit/phase12/tails.py .` on two available logical CPUs.
