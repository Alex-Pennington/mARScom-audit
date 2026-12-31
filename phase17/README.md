# Network #6 · SQLite WAL and storage contention

[Probe](storage.py) · [Report](report.py) · [Measurements](evidence/controls.json) · [Summary](evidence/summary.json) · [Baseline replay](evidence/replay/comparison.csv)

## Scope

**Independent storage comparison completed. Strict timing qualification failed at 53/54.** The [decision table](evidence/independent/decisions.csv) and [diagnostic summary](evidence/independent/storage-summary.json) publish the verified results without machine identifiers or raw private logs. All four original file checksums matched. Regenerating the summary reproduced it byte for byte. Collection exited 0 and strict reporting exited 1.

| Writer placement | Enqueue | Inbox | Frame ACK | Checks passed |
| --- | ---: | ---: | ---: | ---: |
| CPU only | 3.691 / 3.956 | 17.182 / 21.106 | 18.650 / 22.326 | 17/18 |
| Same disk | 3.915 / 4.121 | 15.987 / 20.775 | 17.880 / 22.030 | 18/18 |
| Separate disk | 3.744 / 4.598 | 16.920 / 18.121 | 18.324 / 19.416 | 18/18 |

Times are median / worst batch p95 in milliseconds. Both databases and WALs stayed on the primary NVMe. Moving the writer to a separate SATA SSD reduced worst inbox and ACK p95 by 12.8% and 11.9%. Both medians increased slightly. Independent storage remains optional. The two drives have different performance characteristics.

The final CPU-only batch was the sole miss. Its O inbox p95 was 21.105891 ms against 20.819561 ms. Enqueue for that observation took 1.776373 ms. Across all conditions, 35 of the 36 slowest two O inbox deliveries per batch fell within trials 16–22. This is a retrospective finding. The traces came from separate batches and cannot identify the cause of the failed observation.

## Design

The database directory stays fixed for the entire run. The original zero-bps loopback pair uses CPUs 0 and 1. A competitor on CPU 2 hashes a 64 KiB buffer for 20 ms per cycle. In the storage conditions it also overwrites one 64 KiB block in a temporary file and calls fdatasync each cycle. The CPU control omits those writes. This matches the hashing interval, though a blocked writer can complete fewer cycles.

The runner executes CPU, same disk, separate disk and then the reverse order. Controls omit the third condition explicitly. Each uninstrumented group contains three fresh pairs. The six batches per condition each run 100 status requests and 25 Z/O/P/R cycles, validating IDs, contents, precedence, service, delivery and ACK. For ACP127-O the p95 is rank 24 of 25 in each batch. The three original Phase 10 limits apply separately. No priority, durability, SQLite or polling changes are used.

A second pass runs one instrumented batch per group. The Linux hook is confined to the disposable pair. It uses the actual descriptor name and device to identify A.db-wal and B.db-wal. It records the wall time of fdatasync and the calling thread's scheduler wait from schedstat. Those counters bracket the syscall and can include sampling overhead. Wall time includes runnable delay, filesystem work and storage wait. It is not a direct measure of device service time.

Each trace starts at the first send. Timings in the raw arrays use monotonic nanoseconds. Trial columns are start, enqueue elapsed, inbox elapsed, ACK elapsed and change in the cgroup throttle count. WAL columns are station, start, duration and runnable wait. Writer columns are start and duration for its sync calls. Syncs are retained if they started before the last ACK and at or after the first send. Summary arrays give median, p95 and maximum in milliseconds. Concurrent means at least one writer sync overlaps a WAL sync. Longer operations are more likely to overlap, so overlap alone cannot establish causation. Parallel syncs are never summed for message latency.

## Reproduction

Use an idle Linux runner with cgroup v2, CPUs 0 through 2, schedstat, a C compiler and the Phase 16 build dependencies. Choose two operator-confirmed durable local ext4 or XFS volumes on distinct disks. The check rejects shared devices, sibling partitions, memory filesystems and unknown or virtual backing stacks. Separate guest devices alone cannot prove independent physical storage. Verify the mapping with the runner owner. Use writable directories without spaces and a temporary directory that permits loading the compiled probe.

In a verified Phase 17 workspace with the Release appliance built at bP/appliance-core, run the following commands. The strict report exits nonzero for a timing miss while retaining all measurements.

```bash
audit=mARScom-audit/phase17
python3 -B "$audit/test_storage.py"
python3 -B "$audit/storage.py" . "$DB_DIR" --writer-dir "$WRITER_DIR" > crossover.json
python3 -B "$audit/report.py" crossover.json --strict
```

For an explicitly partial run, replace the writer option with --controls-only and supply --controls-only to the report too. The release verifier recomputes the control statistics separately from the independent-volume acceptance test.

## Control findings

All 12 uninstrumented batches completed. The CPU control passed 15/18 O checks. The same-disk writer passed 14/18. Median batch p95 for enqueue, inbox and frame ACK rose from 3.47, 14.11 and 15.95 ms to 5.10, 16.25 and 24.88 ms respectively. The worst batch was in the CPU control. No cgroup throttling was recorded.

Across 1,764 CPU-control and 1,753 same-disk WAL syncs, sender p95 changed from 2.437 to 2.631 ms and receiver p95 from 2.435 to 2.784 ms. In the same-disk run, 140 syncs overlapped a writer sync. Their p95 was 11.724 ms versus 2.485 ms for the other 1,613. The longest receiver sync took 22.997 ms, with 0.127 ms of runnable wait. It began around 11.14 ms before a competing sync that lasted 11.92 ms, during the first same-disk diagnostic's Z trial 16. The second same-disk diagnostic peaked at just 5.20 ms. These traces do not establish a consistent storage penalty.

The Phase 16 release binary was reused and hash-checked. The [index](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/PHASE17.md) documents verification and the separate-disk handoff. The archive check recomputes each result, including failed timing gates. A clean archive verification is separate from a strict live timing pass.
