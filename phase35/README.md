# Phase 35 · Cooperating writers on shared CPUs

[Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6) · [Hosted jobs](https://github.com/Alex-Pennington/mARScom/actions/runs/50473913779) · [Apps helper](https://github.com/Alex-Pennington/mARScom-apps/blob/7708b2d004d5de7d58bd8008baddd45a70741e34/appliance/packaging/cooperative.py)

## Reproduce the comparison

Use a disposable Linux workspace with CPUs 0 and 1 available, cgroup v2, Python 3.12, jsonschema, CMake, a C++17 compiler and SQLite development headers. Start in the mARScom index containing prepare-paced.sh. Keep other builds outside the measurement window.

```sh
index=$PWD
bash prepare-paced.sh sample
cd sample
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core test_core -j4
ctest --test-dir bP -R '^test_core$' --output-on-failure
python3 -B mARScom-apps/verification/test_cooperative.py
python3 -B mARScom-audit/phase35/collect.py . mARScom-apps/appliance "$index/shared-host.sh" > run.jsonl
```

The preparation script pins the collection revision. Use the final Audit checkout for evidence verification. Run `python3 -B phase35/test_results.py` and `python3 -B phase35/verify.py`. Pass `--write` to regenerate summary.json and prior.json. The index additionally runs the Network verifier on all raw replay observations.

## Measurement design

Recompute the Phase 34 misses from the release samples. In each new run use eight blocks of four batches in a balanced order. Every block contains both writer policies with and without checkpoints. All foreground processes keep CPUs 0 and 1. Idle pins one SCHED_IDLE writer to each CPU. Reserve pins both SCHED_BATCH writers to CPU 1 at nice 10 or lower priority. This compares each policy with its own control. The two policies also differ in placement.

Each writer hashes 64 KiB blocks during a 20 ms wall-clock window then writes and syncs 64 KiB. When pacing is enabled it checks the clock after each hash and requests 100 µs of sleep after 350 µs of work. Both writers must signal that at least 100 sleeps returned. This marker is a lower bound. The writer logs retain completed iterations and syncs. Throughput includes pauses and scheduler delays. CPU MiB/s counts bytes hashed. It does not measure disk bandwidth.

Each batch uses 100 fresh status connections and 25 Z/O/P/R rounds. Six gates cover status median and nearest-rank p95, O enqueue, inbox and ACK p95, and P enqueue p95. Individual requests beyond the status limit are counted separately. Unpaced batches remain visible in strict mode. No retries, warm-up exclusions or threshold changes are applied to scored samples.

## Using the helper

For a deferrable Python job put the Apps appliance/packaging directory on its import path. Create one budget per worker and call it between short independent units.

```python
from cooperative import WorkBudget

budget = WorkBudget()
for item in background_items:
    process_one(item)
    budget.checkpoint()
```

Do not sleep inside locks, transactions, radio callbacks, safety paths or deadline-sensitive work. Long units can exceed the budget. This cannot control unrelated processes. Check local background throughput and latency before adoption. The Phase 34 disjoint launcher remains available where jobs cannot cooperate.

## Published result

All 48 paced batches passed all six timing gates. None of the 4,800 paced status calls exceeded the p95 reference. Nine unpaced batches missed status p95, six on hosted idle and three on local reserve. The controls had 151 individual calls over the reference. Use `--check-paced` to enforce the intervention and baseline replay, or `--strict` to include every control (exit 1 for this evidence). The helper trades background compute throughput for more frequent scheduling opportunities. It leaves the foreground binary unchanged.
