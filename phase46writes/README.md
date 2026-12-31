# Phase 46 follow-up · Durable writes

[Decisions](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/WRITES46.md) · [Hosted runs](https://github.com/Alex-Pennington/mARScom/actions/runs/50543828094) · [Independent control](../phase46host/README.md) · [Trace layout](../phase46/README.md)

Run the [pinned workflow](https://github.com/Alex-Pennington/mARScom/blob/main/.github/workflows/writes46.yml) or use prepare-writes46.sh in the index with the Phase 46 build and collection commands. In the additional local crossover, pass the build from prepare-reads46.sh as prior and the build from prepare-writes46.sh as candidate to [paired.py](../phase46reads/paired.py). The previous release ran the same synthetic fixtures, service contracts, writer placement and foreground slices. No threshold, delivery order, synchronization mode or workload changes.

From the Audit checkout run `python3 -B phase46writes/verify.py` to reconstruct all archived decisions. Add --check-candidate to enforce the direct status client plus replay, or --strict to include the original client. Both include the additional paired run for the new build. Prior failures remain visible without being scored against the candidate.

- summary.json scores the release batches. delivery.json contains ranked exceptions. calls.json separates individual release status spikes from diagnostic calls.
- profile.json contains request, route and transaction profiles for the diagnostic replica. transactions.json compares previous and candidate distributions per host in nanoseconds. Each sample is a separate deployment of a disposable software pair. The two hosted labels do not imply the same physical machine between revisions.
- comparison.json scores the 64 interleaved uninstrumented release batches. Each of 32 client positions tests both builds. No fixed responder or instrumented binary runs in this crossover.
- prior.json reconstructs the previous seven delivery misses. replays.json reports any timing reviews among the baseline profiles. Functional replay verification is separate.
- WAL sync time measures elapsed time in fsync or fdatasync on the selected WAL file during COMMIT. CPU, scheduling and device delays may all contribute. A diagnostic outlier cannot be attributed to an individual release failure.

The release verifier retains every scored batch including noisy hosts. The separate host control and prior candidate remain independently reproducible from their respective directories.
