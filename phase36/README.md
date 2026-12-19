# Phase 36 · Unpaced shared CPUs

[Initial hosted comparison](https://github.com/Alex-Pennington/mARScom/actions/runs/50476557019) · [Batch comparison](https://github.com/Alex-Pennington/mARScom/actions/runs/50476994188) · [Spread confirmation](https://github.com/Alex-Pennington/mARScom/actions/runs/50477518673) · [Nice 19](https://github.com/Alex-Pennington/mARScom/actions/runs/50477716760) · [Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6)

## Reproduce

Use a disposable Linux workspace with CPUs 0 and 1 available, cgroup v2, custom fair scheduling slices (Linux 6.12 or newer with sched_setattr permitted), C and C++17 compilers, CMake, SQLite headers, Python 3.12, jsonschema and util-linux. From the Phase 36 index run the following outside any competing builds.

```sh
index=$PWD
bash prepare-slice.sh sample
cd sample
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core test_core -j4
ctest --test-dir bP -R '^test_core$' --output-on-failure
cc -Wall -Wextra -Werror mARScom-apps/appliance/packaging/short-slice.c -o short-slice
python3 -B mARScom-apps/verification/test_slice.py ./short-slice
bash "$index/test-unpaced.sh" mARScom-apps/appliance ./short-slice
for experiment in collect confirm low; do
    python3 -B "mARScom-audit/phase36/$experiment.py" . mARScom-apps/appliance "$index/shared-host.sh" ./short-slice > "$experiment.jsonl"
done
```

The minimal checkout pins the collector. For archived evidence use the final Audit checkout. Run `python3 -B phase36/test_results.py` and `python3 -B phase36/verify.py`. Use `--write` to regenerate the summaries, `--check-candidate` for the final intervention and replay, or `--strict` for all experiments including controls. The index separately verifies all replay observations. The initial experiment is preserved in evidence/first and scored separately.

## Interpretation

Each crossover uses eight balanced four-batch blocks. The foreground client and loopback server inherit CPUs 0 and 1. Each batch includes 100 fresh TCP status requests and 25 Z/O/P/R rounds. Every writer computes continuously in 20 ms windows, writes 64 KiB and syncs. Neither condition uses Phase 35 sleeps. Each writer must make progress during status and delivery. Hash throughput counts blocks processed per second and excludes disk bytes.

| Evidence key | Writer CPUs | Scheduling |
|---|---|---|
| idle-control | 0 and 1 | SCHED_IDLE, default foreground |
| idle-short | 0 and 1 | spread candidate |
| reserve-control | both on 1 | SCHED_BATCH, nice at least 10, default slices |
| reserve-short | both on 1 | reserve candidate |

In the initial experiment the spread candidate changed only the foreground slice. Idle writers cannot use the same custom slice. In the second crossover both candidates use normal foreground and batch writers at nice 10 or lower priority with a requested 100 µs slice for both roles. The launcher reads the kernel setting back before exec and fails on mismatch. The slice is a scheduling request, not a wall-time guarantee. The log records the requested setting after successful launch. It does not sample every descendant thread.

The status median and p95, O enqueue, inbox and ACK p95, and P enqueue p95 retain their original limits. Six calls above the p95 limit among 100 fail a batch. Summary slow_calls counts individual exceedances separately. Phase 35 misses are reconstructed directly from its raw logs. The hosted jobs used different machines, so compare each treatment with its own controls.

## Confirmation and selection

The second crossover selected spread for a separate 16-batch check per runner in `confirm/` at nice 10. After the local status misses in that check, `low/` tests the same spread masks and 100 µs slice at nice 19. Both series use the idle-short evidence key to keep the initial CPU placement identifier. The verifier checks the actual batch policy, CPU and nice value for both writers. Each series contains new processes and samples.

The nice 19 local pilot set the Apps planner’s batch nice floor directly to 19 in a scratch copy. The final launcher uses the unmodified batch planner and GNU nice before short-slice. The pilot is preserved separately and included in the candidate gate. The earlier six local exploratory reserve batches used a scheduling request on the parent process and were not part of the controlled comparisons. The measured controls and unsuccessful alternatives are retained for strict reporting. All timing thresholds come from the existing audit. Changes between runner instances prevent assigning a causal effect to nice alone.

The exploratory rows are in `exploratory-reserve.jsonl`. They predate the launcher and do not identify individual inherited slices. The final launcher runs passed 288/288 checks, with 26 individual status calls above the p95 reference across 4,800 requests. The separate pilot passed 96/96 checks. Strict mode also includes 22 misses from the initial hosted experiment, 18 in the second crossover and four during nice 10 confirmation. These are separate experiments and include repeated controls.
