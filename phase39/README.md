# Phase 39 · API handler attribution

[Hosted jobs](https://github.com/Alex-Pennington/mARScom/actions/runs/50495199465) · [Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6) · [Decisions](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/PHASE39.md)

Reproduce on Linux with logical CPUs 0–3, 100 µs slice support and the [workflow dependencies](https://github.com/Alex-Pennington/mARScom/blob/main/.github/workflows/handler.yml). Run from the index checkout with a new destination.

```sh
index=$PWD
bash prepare-handler.sh /tmp/handler39
cd /tmp/handler39
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core test_core -j4
ctest --test-dir bP -R '^test_core$' --output-on-failure
cc -Wall -Wextra -Werror mARScom-apps/appliance/packaging/short-slice.c -o short-slice
python3 -B mARScom-audit/phase39/probe.py . probe
python3 -B mARScom-audit/phase38/collect.py . mARScom-apps/appliance "$index/shared-host.sh" ./short-slice probe > sample.jsonl
```

Use the final Audit checkout for verification. The preparation script pins the collector before evidence publication.

```sh
python3 -B phase39/test_results.py
python3 -B phase39/verify.py
python3 -B phase39/verify.py --check-candidate
python3 -B phase39/verify.py --strict
```

The [Phase 38 crossover](../phase38/README.md) uses fresh TCP connections, CPU 2 and 3 for the foreground, two unpaced writers on 0 and 1, 16 batches per arm per host, 100 status requests and 25 Z/O/P/R delivery rounds per batch. The diagnostic replica then runs 100 separate status requests using the same placement and client. Control uses the original Python client. Direct uses the numeric loopback client. The paired ports and time range identify a single request inside the diagnostic run. No probe value is used to qualify a release request.

## Trace layout

The first nine integers in each probe.calls row are the Phase 38 client and server timeline through client runnable wait. All times are nanoseconds. The next four are poll return to accept return, duration of the successful listener poll, worker runnable wait around that poll, and worker runnable wait around the handler. An idle worker can enter poll before the request starts. The report derives the residual positive delays after connect and after send by subtracting client timestamps from poll return. They are bounds on observed ordering. Neither establishes exactly when the socket became readable or when the kernel woke the thread. The poll-to-accept interval includes reading schedstat.

Five consecutive groups of seven integers follow. Each contains wall time, thread CPU, prepare count, step count, prepare wall, step wall and combined SQLite CPU. Linker wrappers observe calls to sqlite3_prepare_v2 and sqlite3_step made by linked application code on this thread. Bind, reset, finalize and other operations remain outside these measurements. Query text, sockets and station identifiers are discarded.

| Group | Work |
|---|---|
| dispatch | Line handler entry through dispatch to status_reply |
| head | status_head including queue counts |
| fields | Initial JSON fields and usage serialization outside usage_sources |
| usage | usage_sources including part requests and BBS queries |
| tail | Advisor, link, clock, keying, radio and duty views, final JSON and return through newline construction |

Group wall times partition the handler exactly. SQLite, CPU and scheduler samples overlap the wall intervals. The tail includes data lookups and serialization. The fields group isolates a portion of construction. A long step can include preemption. These counters do not identify a disk wait or an individual SQL statement.

calls.json contains all slow release calls, slow diagnostic calls and nearest-rank p95, median and maximum per metric. The original six batch gates and individual 1.946039 ms limit remain in force. Candidate checks direct and replay. Strict adds control. Archive verification reports the decision even when qualification fails.
