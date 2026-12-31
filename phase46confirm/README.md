# Phase 46 · Consecutive uninstrumented release checks

[Hosted workflow](https://github.com/Alex-Pennington/mARScom/actions/runs/50546284084) · [Candidate](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/WRITES46.md) · [Local launcher](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/confirm46.sh)

Each session has two consecutive 32-batch passes on a single release binary. A pass uses the same eight control/direct/direct/control rotations as Phase 46. Each batch includes 100 fresh-socket status requests, then 25 rounds of Z, O, P and R deliveries. The foreground runs on CPUs 2 and 3. Two unpaced batch-policy writers at nice 19 run on CPUs 0 and 1. There is no instrumented replica or fixed responder. No scored trial is retried or dropped.

The inherited probe field carries session and placement-window metadata only. The parent process samples cumulative Linux steal ticks on CPUs 2 and 3 before writer startup and after the trial process exits. The report shows their sum divided by the clock rate and by twice the elapsed window duration, as a percentage. This includes startup, the quiet throughput interval and the traffic workload. It cannot attribute a delay to a particular request. Other counters and units follow [the original audit](../phase46/README.md).

The verifier checks order and completeness, session IDs, separate nonoverlapping windows, one binary per session, the local binary against the replay manifest, and all original release gates. It counts individual status exceedances separately even if both batch percentiles pass. No results are averaged across passes for qualification. Session IDs and timestamps check consistency, not authenticity.

From Audit run the following commands.

```sh
python3 -B phase46confirm/test_confirm.py
python3 -B phase46confirm/verify.py
python3 -B phase46confirm/verify.py --strict
```

The first two commands check consistency. Strict mode exits 1 if any archived run failed. For a fresh session use the launcher in the index with a new directory on durable storage. It preserves measurements.jsonl and decisions.txt on that host. To rescore locally supply --run measurements.jsonl --binary bP/appliance-core. Live scoring always enforces the gates. A fresh session never replaces this archive.

The fresh session was a separate end-to-end launcher test on the same shared local VM. It used the same assembled source and system SQLite library. A custom CMake library search path added a RUNPATH entry, so this executable is scored against its own hash. Its results stay separate from the local release binary matched to the replay manifest.
