# Phase 46 · Loopback timing control

[Hosted runs](https://github.com/Alex-Pennington/mARScom/actions/runs/50543324024) · [Release](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/READS46.md) · [Evidence](evidence/results.json)

The unmodified phase46reads release runs first with the original writers, scheduling policy, status clients, 25 Z/O/P/R rounds and limits. Only this workload scores release qualification. For every release batch, the same writers then continue during an independent 100-call control on CPUs 2 and 3. A C responder serves the same bytes captured from a disposable synthetic station's successful status reply over a new loopback socket per call. No API worker, live database lookup or status construction runs in this responder. The original clients still parse every reply. The harness checks the parsed object outside the timer. No payloads are published.

The first control call can include process startup. Results keep all 100 calls, distinguishing call 1 from 2–100. Window ticks are Linux /proc/stat steal ticks on CPUs 2 and 3 over the control window. These counters are coarse and only describe the whole window. Zero ticks do not exclude interference. Independent calls cannot identify the cause of any particular scored release miss.

| Host | Release batch misses | Individual release misses | Fixed responder misses, first | Fixed responder misses, later | Later peak ms |
|---|---:|---:|---:|---:|---:|
| Local | 13/192 | 38/3,200 | 2/32 | 11/3,168 | 11.612 |
| Hosted | 1/192 | 0/3,200 | 0/32 | 0/3,168 | 0.667 |
| Repeat | 1/192 | 0/3,200 | 1/32 | 0/3,168 | 1.161 |

Nine of the eleven later local control misses occurred in windows with nonzero steal ticks. The remaining two also crossed 1.946039 ms without a database or application handler. This does not establish a hard minimum or an exact cause. It demonstrates that application optimizations alone cannot guarantee this wall-clock target on every observed host.

For reproduction follow [the pinned workflow](https://github.com/Alex-Pennington/mARScom/blob/main/.github/workflows/host46.yml) with prepare-host46.sh. From Audit run `python3 -B phase46host/test_control.py` and `python3 -B phase46host/verify.py`. Adding --strict enforces release limits. The control never changes a release score.
