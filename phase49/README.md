# Phase 49 · Independent storage

[Launcher](https://github.com/Alex-Pennington/mARScom/blob/8232a63389b4f7b70026880b4186b69cf928f857/confirm49.sh) · [Bench scope](https://github.com/Alex-Pennington/mARScom/issues/1#issuecomment-7886833137) · [Release limits](../phase46confirm/gangleri.py)

Use only designated disposable scratch roots on two independent local disks. No station files, services, hardware or persistent settings are needed. The launcher checks the destination filesystems before building. The runner checks Linux sysfs for direct, distinct devices, rejects memory filesystems and multiple partitions on one disk, and compares the underlying device links to reject shared NVMe namespaces on one controller. Verify the physical topology with the host owner as well. This procedure assumes no hidden storage virtualization.

The fresh run directory holds the build, output, writer progress logs and station temporary directory. Each pair process checks the temporary directory device before creating its databases. Both writers report the device obtained by fstat on their open temporary files. Only these two 64 KiB files move in the split condition. Each writer still hashes for 20 ms and performs pwrite and fdatasync, with no added pause or ionice treatment. Changes in storage latency may change the amount of completed work. Inspect syncs and hashes per second alongside latency.

## Scoring

1. Both uninstrumented passes use split placement. Each scores 32 batches of 100 status calls and 100 deliveries. Every batch must meet four delivery and two status limits. Every individual status call must meet the original p95 threshold. A completed failure is retained.
2. A separate set of 32 adjacent pairs alternates which device placement runs first within each client type. Only the synthetic application loads the Phase 48 probe. Each arm has 3,200 messages. Verify the seven published file digests before using the result. A valid handoff must contain a complete diagnostic even when the release failed.
3. Compare the actual 24th ranked observation of 25 per priority, metric and batch. Clip and merge WAL intervals as in [Phase 48](../phase48). Pair deltas subtract same-device time from split-device time. The median of differences can differ from the difference of medians. Simultaneous flushes can include other transactions. Duration inside a sync call does not by itself measure physical device service time.

From the audit checkout, pass a local restricted handoff directory and a checksum list obtained from the bench report.

```sh
python3 -B phase49/test49.py
python3 -B phase49/compare49.py "$handoff" "$published_checksums" > verified.json
```

A zero verifier exit means the evidence is consistent. Inspect release.passed separately. The verifier regenerates the bench report, recomputes gate decisions, checks both writer devices in every batch and computes paired comparisons. The tests use simulated device IDs and archived timing data solely to exercise validation logic.

## Munin partial diagnostic

[Bench return](https://github.com/Alex-Pennington/mARScom/issues/1#issuecomment-7887074158) · [Derived observations](evidence/munin.json)

The release decision was failure (exit 1). The later strict analyzer stopped on a missing marker (launcher exit 2). No valid report.json was generated. Use the six independently hashed files and the dedicated verifier below for this run.

```sh
python3 -B phase49/munin.py "$handoff" | cmp - phase49/evidence/munin.json
```

The default analyzer still rejects any incomplete marker sequence. The recovery path is restricted to the six pinned digests. It retains all measurements and enumerates 29 incomplete sequences. It checks the order of observed markers and rejects any incomplete message selected for a delivery rank. All 256 delivery ranks had complete sequences. No missing sync duration is inferred. The export cannot establish full trace completeness. Missing instrumentation tags alone cannot establish a lost commit.
