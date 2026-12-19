# Phase 31 · Two-CPU placement crossover

The release, API client and SQLite settings stay fixed. Reproduce on Linux with logical CPUs 0 and 1 available, using the index [workflow](https://github.com/Alex-Pennington/mARScom/blob/688f857/.github/workflows/reserve.yml). The [two hosted jobs](https://github.com/Alex-Pennington/mARScom/actions/runs/50426634355) built fresh copies. Earlier attempts failed at writer startup due to a duplicate command separator. They supplied no measurements. The local run used the unchanged Phase 30 release with a fresh diagnostic build.

| Variant | Foreground logical CPUs | Writer logical CPUs | Policy |
| --- | --- | --- | --- |
| idle | 0,1 | one each on 0 and 1 | SCHED_IDLE |
| compact | 0 | both on 1 | normal |
| reserve | 0,1 | both on 1 | SCHED_BATCH, nice at least 10 |
| compact-idle | 0 | both on 1 | SCHED_IDLE |

The first comparison covers idle, compact and reserve. The [follow-up](https://github.com/Alex-Pennington/mARScom/actions/runs/50427070317) uses the [updated workflow](https://github.com/Alex-Pennington/mARScom/blob/8fa88ab/.github/workflows/reserve.yml) with `--followup`, replacing reserve with compact-idle and repeating both controls. Its files have the follow- prefix. The second comparison tests isolation while preserving the idle policy. The two hosted workers in each run can differ in underlying hardware. Compare policies within runs. Locally the collector used the pinned Apps launcher directly. The reused local core source directory had an older packaging script, so launcher tests used a clean assembly after verifying that only this script differed and its replacement matched Apps.

Each six-block run uses all permutations of the three placements. Each batch starts two independent writers, performs 100 fresh status calls and 25 Z/O/P/R rounds, then repeats on a separate instrumented pair. Both writers must progress during status, delivery and probe intervals. Each repeats about 20 ms of CPU work, a 64 KiB overwrite and fdatasync. Comparing sync counts alone cannot establish equal throughput or CPU work.

Run `python3 -B phase31/test_results.py` and `python3 -B phase31/verify.py` from Audit. Use `--write` to rebuild the JSON tables. Use `--strict` to reject any timing review across both comparisons and replay. The index also verifies the raw replay. Strict scoring includes both historical configurations even if the replacement passes. Preserve the original Phase 30 evidence to reproduce the nine historical reviews.

## Interpretation

* Each JSONL batch has release status and cumulative delivery times in ms. Only the release scores gates. For each batch compare status median, status p95 and three priority O delivery p95 values to the existing Phase 10 limits. The nearest-rank p95 is the 95th of 100 or the 24th of 25.
* exceptions.json lists failed p95 batches, every contributing trial above its limit and the elapsed increments between client observations. The same trial can exceed two gates. An observation interval includes polling. It cannot identify a mutex holder or device.
* Probe client entries are [status wall time, runnable delay] in ns from the caller around a fresh status request, including schedstat reads. Exclude readiness. Probe samples use [Phase 28 transaction fields](../phase28/). Status and delivery probes use independent requests from the release. They cannot assign causes to historical requests.
* The probe section of summary.json counts individual status and priority O observations above their corresponding batch limits for diagnosis. For delivery, largest counts the longest path component per slow observation. WAL and runnable delays overlap path components. The half-duration counters can overlap and must not be added. An absence of quota throttling does not rule out hypervisor or storage delays.
