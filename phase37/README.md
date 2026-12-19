# Phase 37 · Individual status requests

[Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6) · [Shared versus separate](https://github.com/Alex-Pennington/mARScom/actions/runs/50479756053) · [Two versus three CPUs](https://github.com/Alex-Pennington/mARScom/actions/runs/50480302711) · [Four CPUs](https://github.com/Alex-Pennington/mARScom/actions/runs/50480806220)

## What counts

The historical status p95 limit is 1.946039 ms. The individual check flags **every** fresh status request above this reference, even when p95 passes. The six existing gates still score the status median and p95, O enqueue, inbox and frame ACK p95, and P enqueue p95. A passing p95 is insufficient for individual qualification.

Each treatment has 16 batches per runner. A batch uses 100 status calls on new TCP connections and 25 Z/O/P/R rounds. Writers compute continuously in 20 ms windows, write and sync 64 KiB, and repeat without voluntary sleeps. They use batch policy at nice 19. All launchers request a 100 µs scheduling slice. Foreground means both the status client and the server. CPU numbers are Linux logical IDs, with no claim of exclusive physical cores.

| Label | Foreground | Writers | Evidence |
|---|---|---|---|
| spread | 0,1 | 0 and 1 | first crossover |
| separate | 2 | 0 and 1 | both crossovers |
| compact | 1 | 0 and 0 | follow-up |
| dual | 2,3 | 0 and 1 | final standalone run |

The first two experiments use repeated ABBA blocks. Pair comparisons within a run. Separate hosted jobs can run on different hardware. The last experiment gives the foreground more CPUs. Attribute differences to the tested setup as a whole.

## Reproduce

Use a disposable Linux workspace with four accessible logical CPUs numbered 0–3, cgroup v2, procfs scheduler statistics, support for custom fair slices, util-linux, Python 3.12 with jsonschema, C and C++17 compilers, CMake and SQLite headers. Run from the index outside competing builds.

```sh
index=$PWD
bash prepare-tail.sh sample
cd sample
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core test_core -j4
ctest --test-dir bP -R '^test_core$' --output-on-failure
cc -Wall -Wextra -Werror mARScom-apps/appliance/packaging/short-slice.c -o short-slice
bash "$index/test-separated.sh" mARScom-apps/appliance ./short-slice
runner=mARScom-audit/phase37
set -- . mARScom-apps/appliance "$index/shared-host.sh" ./short-slice
python3 -B "$runner/collect.py" "$@" > first.jsonl
python3 -B "$runner/collect.py" "$@" --follow > follow.jsonl
python3 -B "$runner/dual.py" "$@" > dual.jsonl
```

The preparation script pins the collector. Use the final Audit checkout for `python3 -B phase37/test_results.py` and `python3 -B phase37/verify.py`. The latter compares regenerated results with committed evidence. Use `--write` only to regenerate summaries. The index also verifies each of the 418 raw replay observations.

## Reading the evidence

- prior.json lists all 26 Phase 36 calls from the three final runs. The separate pilot was excluded from that original count.
- calls.json lists release and probe exceedances separately by runner, layout, one-based batch within layout and trial. Window maximum sync describes a competing write that completed between the pre-start and post-status markers. It cannot establish overlap with a particular request.
- After release scoring the same writers continue while a new loopback pair handles 100 diagnostic calls. Each probe row stores nanoseconds for connect, serialization/send, stream setup/read, decode/close and the change in client scheduler wait. Wait spans the request with adjacent counter reads and can overlap any stage. Never add it to the four intervals. Read time includes server and transport delays. These requests cannot explain any specific earlier release call.
- summary.json includes writer progress, quota events, timing decisions, single-call counts and peaks. CPU MiB/s measures hash input. Syncs/s counts completed writes with fdatasync.

## [Matched scheduler measurements](https://github.com/Alex-Pennington/mARScom/actions/runs/50481206628)

A fourth ABBA series compares joint (both foreground processes on CPUs 2,3 as in dual) and split (server on 3, client on 2 after readiness). The workload still uses the same fresh socket function. The timing wrapper takes client scheduler snapshots immediately before and after each measured interval, outside the elapsed time. This adds a small amount of work between trials. Keep this series distinct from the original release. Each counter triple is the change in runnable wait in ns, involuntary switches and client thread CPU time in ns. Counter windows can include adjacent accounting overhead. They do not measure server queueing. Throttles are cgroup quota events, not a measure of all hypervisor interference.

```sh
python3 -B "$runner/split.py" "$@" > split.jsonl
```

From the final Audit checkout use the following commands with the log paths from collection.

```sh
python3 -B phase37/qualify.py separate first.jsonl follow.jsonl
python3 -B phase37/qualify.py compact follow.jsonl
python3 -B phase37/qualify.py dual dual.jsonl
python3 -B phase37/qualify.py joint split.jsonl
python3 -B phase37/qualify.py split split.jsonl
```

Qualification fails for any batch miss or individual status exceedance in the selected layout across **all** supplied logs. It prints the batch, trial and duration of every slow status request. Check all available runs of a layout. The tool validates recorded policy, masks and workload but cannot authenticate host provenance. For the archived measurements, verify.py --check-replay enforces baseline replay and evidence consistency, --check-candidate applies the individual and batch gates to both dual and joint, and --strict includes all layouts. A successful replay does not imply individual qualification.

## Published decision

Qualification failed. The dual uninstrumented series had four local exceedances, although every batch gate passed. The matched joint control used the same placement, added scheduler counters and recorded ten local exceedances. Neither result supports a per-request guarantee. The independent split series had seven local exceedances. All three of these series had zero hosted exceedances.

The original baseline replay used CPUs 0,1 and the follow-up used 2,3 and the short slice. Both matched 418 outcomes. The original O frame ACK p95 exceeded the Phase 9 review reference. Both results and that review are retained in replays.json. Normal archive verification checks the stored decisions, while --check-replay, --check-candidate and --strict each return 1 on this archive.
