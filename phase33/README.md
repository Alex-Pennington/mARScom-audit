# Phase 33 · CPU isolation and priority P replay

[Hosted crossover](https://github.com/Alex-Pennington/mARScom/actions/runs/50432229299) · [Workflow](https://github.com/Alex-Pennington/mARScom/blob/7dd4159/.github/workflows/isolation.yml)

Use the Phase 33 index and Audit main revisions named in the release report. Run from an unused Linux directory with CPUs 0–3 available, a C++17 toolchain, CMake, GNU ld, SQLite development files, Python 3.12 and jsonschema. These checks need no radio, operator identity or live station.

```sh
bash /path/to/mARScom/prepare-isolation.sh sample
cd sample
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core test_core -j4
bash /path/to/mARScom/test-reserve.sh P/src/appliance-core
python3 -B mARScom-audit/phase33/collect.py . mARScom-apps/appliance /path/to/mARScom/shared-host.sh > run.jsonl
python3 -B /path/to/mARScom-audit/phase33/qualify.py run.jsonl --cpus 3
python3 -B mARScom-audit/phase28/probe.py . probe
taskset -c 0,1 python3 -B /path/to/mARScom-audit/phase33/trace.py . probe > trace.jsonl
```

The minimal build pins the collector used in CI. Use the final Audit checkout for qualification, diagnostics and evidence verification. From that checkout run `python3 -B phase33/test_results.py` and `python3 -B phase33/verify.py`. Add `--strict` to reject any review. Use `--write` to regenerate derived files after changing evidence. The index separately verifies the replay against all Phase 1 profiles.

## Experiment

Eight blocks use a Williams square. Every layout occupies each position once and follows each other layout once inside blocks. All eight use the same release binary within a run and the same two [Phase 32 writers](../phase32/README.md). The time spent hashing, 64 KiB durable overwrites, message order, status connections, durability and limits are unchanged. The two new dual3 layouts put foreground work on CPUs 0 and 1 and both writers on CPU 2. Only dual3-idle requests SCHED_IDLE. The comparison against split3 swaps which role gets two CPUs. The comparison against split keeps two foreground CPUs and consolidates the writers.

Each batch scores status median and nearest-rank p95 across 100 calls and priority O enqueue, inbox and ACK p95 across 25 messages each. An additional check applies the existing priority P enqueue p95 limit to the 25 P samples. It takes the second largest value. Keep these six gates separate from the full 418-outcome replay and eight no-writer P checks. Raw samples are synthetic. Times in release observations are milliseconds, and probe and writer events use nanoseconds.

The trace alternates a release pair with a separately linked [transaction probe](../phase28/README.md). Only release times count for qualification. No probes ran in the Phase 32 replay. The new measurements cannot recover the original two stalled requests. The worst diagnostic enqueue per precedence records time before the core lock, mutex acquisition, work, commit and client observation. WAL and scheduler counters overlap other durations and must not be added to them.

## Selection

Supply complete local runs from the target configuration to qualify.py. A layout must pass every check in every run, have no quota throttles and meet both optional writer floors (`--min-syncs` and `--min-cpu-mib`). The CPU count restricts recommendations after collection. The full experiment still requires four logical CPUs. Shared CPU controls are ineligible. Use `--allow-idle` only for work that can tolerate starvation. An empty result exits nonzero. The selector does not change any process or service. Never use idle scheduling for interlocks, station services or tasks holding a lock required by foreground work.

For the optional [index launcher](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/qualified-host.sh) use a fresh log on the intended software host and the matching binary. The launcher calls the selector with `--require` and `--binary`, then starts only the requested process. It cannot attest the log’s host or freshness. Keep both roles on the same layout and use the same log. The launcher checks timing and throttling. Apply any additional throughput floors separately with qualify.py before launch. For split3 or split, pin the two background workers individually inside their mask to reproduce the measured writer placement.

## Phase 33 confirmation

[Two additional hosted jobs](https://github.com/Alex-Pennington/mARScom/actions/runs/50433922070) repeated the same pinned crossover. The follow-up uses a separate local series and a fresh 418-outcome replay. The original three runs and the original 47-case reconstruction are retained. See `confirmation/assessment.json` for per-layout miss counts and the intersection across both series. The eight no-writer probe pairs in the initial series remain the diagnostic reference.

Run `python3 -B phase33/confirm_results.py` after verifying both replay directories with the Network verifier. Add `--strict` to count every new timing review. The index runs both verifiers and the tests. The follow-up check uses the same six limits for all eight layouts. Each run must satisfy all six metrics in all eight blocks to qualify a layout. Disjoint placement and zero quota throttling remain required.

Use `--confirm-replay` on the selector with two distinct complete crossover logs from the target build. The index wrapper accepts the second log and the replay directory before its usual arguments.

```sh
python3 -B ../mARScom-audit/phase33/qualify.py --binary sample/bP/appliance-core --confirm-replay replay first.jsonl second.jsonl
bash qualified-host.sh --confirm second.jsonl replay ../mARScom-audit sample first.jsonl dual3 background python3 -c 'import os; print(os.sched_getaffinity(0))'
```

The selector checks the appliance binary digest in every batch and the replay, rejects duplicated status and enqueue vectors, verifies the sample digest and all 418 Phase 1 outcome identities, and evaluates the priority P median and p95 before selecting a layout. This check complements Network's full replay verifier. It does not attest the host, timestamp or provenance of user-supplied files. Only use trusted measurements from the intended host. Omitting confirmation preserves the original one-run behavior.

Confirmation also intersects the passing local layouts with those that survived all six archived runs in `confirmation/assessment.json`. This prevents a clean local result alone from selecting a layout that regressed on the independent runners. Rates and optional throughput floors still use the target host’s own measurements.
