# Phase 3 extraction evidence

[Build inputs](build-inputs.json) map each executable to its producing revision. The unchanged Phase 1 runner records the source **fixture** pins under revisions, including the legacy G and P test helpers and contracts v1. Its historical build.sh digest identifies the harness checkout. Phase 3 built the waveform and link binaries from the child repositories. The Phoenix integration executable was reused from the Phase 2 build with its expanded guide. Its digest differs from Phase 1.

* [Comparison by profile](comparison.csv) gives the percentage change in median elapsed time. Positive means slower. Inspect counts before latency.
* [Repeat summary](repeat/summary.csv), [raw observations](repeat/samples.jsonl), [ALE sweep](repeat/ale.json) and [manifest](repeat/manifest.json) retain the profile, binary hashes and sample evidence.
* [Additional link series](link-result/transfers.csv) uses the original 128-byte far-indication endpoint. Its [manifest](link-result/manifest.json) records the simulator parameters. Keep these timings separate from 768-byte ARQ goodput.

## Results

All 725 observations passed across 117 groups. All 11 measured child executables matched their Phase 1 hashes. The four ALE sweeps matched exactly, and ARQ loss and retransmission counts matched. All six integrated messages reached the intended inbox and returned a frame acknowledgement. The 15 supplemental transfers passed. Their median far-indication times were 1,318.648 ms without ARQ, 2,167.205 ms for first ARQ and 701.036 ms for repeat ARQ.

69 of 99 decoder profiles had slower median times. The median percentage change across profiles was +11.19% overall, +14.98% for 110A, +20.42% for Appendix C and +5.88% for Appendix D. These are equally weighted per-profile changes, with three trials per profile. The identical binary hashes and concurrent workloads preclude attributing the difference to a code change. Repeat on an idle host before setting latency budgets.

## Verify

With the contracts checkout named contracts beside this audit repository, install requirements.txt and run `python3 -B phase3/verify.py`. The verifier compares every non-timing outcome, the ALE sweep, fixture hashes and the published modem/link hashes. It checks both transfer series and regenerates the comparison in memory. To verify a new run, pass the directory containing repeat, comparison.csv and link-result. Local rebuilds may have different hashes on another compiler.

Use the [index replay script](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/verify-phase3.sh) to rebuild. The published measurements used the same CPU allocation for the primary series as Phase 1. The supplementary link run began during build preparation. Some builds and correctness tests overlapped the replay, with later checks on logical CPU 4 sharing the host quota. The reproduction script runs these sequentially to reduce interference. Three decoder trials per profile support functional comparisons. Timing changes are descriptive and have no predefined acceptance threshold. No radio, real operator receipt or external reference codec was measured.
