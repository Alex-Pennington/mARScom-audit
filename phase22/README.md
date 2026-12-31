# Phase 22 · ACK and status under writer load

[Release report](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/PHASE22.md) · [Hosted comparison](https://github.com/Alex-Pennington/mARScom/actions/runs/50396176669) · [Raw evidence](evidence)

## Reproduce

Use the [hosted build procedure](https://github.com/Alex-Pennington/mARScom/blob/main/.github/workflows/ack.yml) with this Audit revision. Both Release builds use the same host. The sample commands assume Linux, Unix Makefiles, CPU IDs 0 and 1, the checkout names from the workflow and a new output directory. Use the Phase 16 window wrapper for each quiet comparison. The writer shares CPU 1 with the pair, hashes 64 KiB blocks for about 20 ms, then overwrites and syncs a temporary file. No existing databases or radios are used.

```sh
d=mARScom-audit
mkdir out
python3 -B "$d/phase22/probe.py" candidate out/probe
window() { python3 -B "$d/phase16/window.py" out time "$@"; }
window taskset -c 0,1 python3 -B "$d/phase21/status_load.py" prior candidate > out/status.jsonl
window python3 -B "$d/phase16/shared.py" prior candidate 1 > out/shared.jsonl
window taskset -c 0,1 python3 -B "$d/phase22/collect.py" out/probe > out/trace.jsonl
window taskset -c 0,1 python3 -B "$d/phase20/collect.py" candidate status > out/reuse.jsonl
python3 -B "$d/phase19/status.py" --check out/status.jsonl prior candidate
python3 -B "$d/phase16/shared.py" out/shared.jsonl
```

The two final commands are independent strict gates. The published busy, loaded and concurrent files repeat status, trace and connection reuse respectively while other jobs run. Background builds, tests and simulation progress independently. These are stress observations, with no guarantee that two batches see identical competition. The status reuse comparison uses the existing Python client to isolate transport differences. The CLI also has separate correctness tests.

## Read the trace

The probe relinks a copy of core.cpp into a separate executable. It logs only synthetic message IDs, event names and monotonic timestamps locally. The collector matches them to the direct loopback client before discarding IDs. Each row uses microseconds since the start of its send request, with trial number, batch and precedence. Each of six batches has 25 trials of Z, O, P and R. The server and Python clocks share Linux CLOCK_MONOTONIC. The hook overhead and host contention make these diagnostic timings unsuitable for release gates.

* Received marks a completed inbound transaction. Queued follows insertion and wakeup. Selected precedes policy checks. Submitted follows modem acceptance.
* Observed follows the sender's ACK lookup. Committed follows its transaction. Frame ACK measures the client's first successful read. The last gap includes any time spent finishing the inbox poll.
* TX callback marks entry to the original data send completion. TX locked follows the mutex acquisition and frame copy. This callback may race the ACK. Selection to observation includes submission and can overlap it. Never sum these percentiles or assume that submission returns before observation.

Run `python3 -B phase22/test_trace.py` and `python3 -B phase22/verify.py` from Audit. Strict mode also fails on any replay, shared delivery or fresh status review. Diagnostic reuse runs and traced builds are separate. The index verifies the raw Phase 1 replay before checking the report.
