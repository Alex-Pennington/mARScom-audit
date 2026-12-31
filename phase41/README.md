# Phase 41 · Status startup and SQLite steps

[Findings](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/PHASE41.md) · [Hosted runs](https://github.com/Alex-Pennington/mARScom/actions/runs/50507450159) · [Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6)

## Reproduction

Use Linux with CPUs 0–3, schedstat, per-thread rusage, 100 µs slice support and the [workflow dependencies](https://github.com/Alex-Pennington/mARScom/blob/main/.github/workflows/steps.yml). From the index checkout with a fresh destination, run the following outside competing test windows.

```sh
index=$PWD
bash prepare-steps.sh /tmp/steps41
cd /tmp/steps41
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core test_core -j4
ctest --test-dir bP -R '^test_core$' --output-on-failure
cc -Wall -Wextra -Werror mARScom-apps/appliance/packaging/short-slice.c -o short-slice
python3 -B mARScom-audit/phase41/probe.py . probe
python3 -B mARScom-audit/phase41/collect.py . mARScom-apps/appliance "$index/shared-host.sh" ./short-slice probe > sample.jsonl
```

The preparation script pins the collector before publication. From the final Audit checkout, run `python3 -B phase41/test_results.py` and `python3 -B phase41/verify.py`. Add `--check-candidate` to enforce the direct release and replay gates or `--strict` to include the original client. Ordinary verification recomputes the archive and prints both client results. The index also validates replay identities and outcomes.

## Reading the evidence

Eight rotations of original, direct, direct, original per host use the [Phase 38 workload](../phase38/README.md). Each batch uses the unchanged release on CPUs 2,3 with two unpaced writers on 0 and 1. The release runs 100 fresh connections and 25 Z/O/P/R delivery rounds. Release calls are measured after readiness. The separate probe repeats status under the same placement and load. Each side's first successful status reply during readiness is cold. A retry is any subsequent successful readiness reply on that side. Readiness always uses the original client. First and later refer to request 1 and requests 2–100 on A after both stations report ready. Failed connection attempts have no reply and no SQL sample. Startup offsets in nanoseconds start before creating the pair and include polling sleeps.

The [first 48 integers](../phase39/README.md) retain the client, server and bucket layout. Positions 48 and 49 (zero based) are handler involuntary and voluntary context switch counts. Ten groups of six follow. Each contains a query ID, elapsed ns, thread CPU ns, runnable wait ns, involuntary switches and voluntary switches. The IDs are 1 queue states, 2 receipts, 3 unacknowledged, 4 part requests, 5 BBS settings (row and completion), 6 BBS auto count, 7 duty, 8 current net, 9 schedules. Only numeric IDs leave the probe. The verifier checks the step order, elapsed sums, nested counters, connection order and readiness boundaries. Query distributions, every slow diagnostic and release exceedances are in evidence/calls.json.

Step wall time brackets sqlite3_step. Thread CPU, getrusage and schedstat measurements use progressively wider intervals. Their sampling overhead is inside the handler. A context switch near a boundary may fall outside the timed call. Runnable wait and CPU overlap the reported wall interval and must not be added to it. A voluntary switch does not prove a disk stall. Listener wait may predate the request. Client and server times are joined on the same diagnostic socket and clock interval. A diagnostic call cannot explain a separate release spike, even when the trial numbers match. The 1.946039 ms threshold flags diagnostic examples for analysis only.
