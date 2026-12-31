# Phase 46 follow-up · Single-message reads

[Results](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/READS46.md) · [Hosted jobs](https://github.com/Alex-Pennington/mARScom/actions/runs/50540897695) · [Phase 46 trace definitions](../phase46/README.md)

Use the Linux dependencies and collection commands from Phase 46, substituting prepare-reads46.sh for prepare-admission46.sh and a fresh directory. The collector is unchanged. Run the following commands from this Audit checkout, substituting the two assembled roots containing P, contracts and the corresponding release bP. Use the same CPU placement, shared-host launcher and short-slice binary as Phase 46.

```sh
for target in "$prior" "$candidate" "$candidate" "$prior" "$candidate" "$prior" "$prior" "$candidate"; do
    python3 -B phase46reads/lookup.py "$target"
done > ab.jsonl
python3 -B phase46reads/paired.py "$prior" "$candidate" "$apps/appliance" "$index/shared-host.sh" "$tool" > paired.jsonl
python3 -B phase46reads/verify.py
```

The last command checks the committed archive. The live commands write independent evidence to the current directory. Use --check-candidate to enforce direct-client and replay limits or --strict to include the original client. Both switches also score the candidate in paired.jsonl. The prior release is included for comparison only.

Each lookup run creates a disposable station pair. It verifies fresh address aliases, exact-name precedence, QSL ordering, forwarded receipt state and flag changes across independent commits. It times 30 GETs before and after adding 5,000 unrelated rows each to inbox_flags, bbs_qsl and frame_acks. Every read must return the expected inbox entry and message body. comparison.json reports medians of the four run medians per build in ns. This exercise tests scaling and has no release threshold.

The additional local writer-load comparison runs both uninstrumented binaries at each of the 32 original client positions. Build order reverses within and across rotations. Each batch gets fresh stations and writers. The probe field contains build and client labels only. The verifier checks both release hashes, order, individual calls and batch gates. Separate local, hosted and repeat files retain the original release-plus-diagnostic workload and never substitute a diagnostic latency for a release result.
