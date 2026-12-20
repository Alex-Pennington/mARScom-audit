# Phase 50 · Device and host pressure timing

The [launcher](https://github.com/Alex-Pennington/mARScom/blob/708f15266c6fda64479ae9522b6efd7c9b2d91ee/confirm50.sh) uses the same disposable application, placement, writer workload and thresholds as Phase 49. Release and trace each have their own CPU 4 sampler. Release never loads a syscall probe. Only the diagnostic synthetic pair loads the existing sync tracer. The sampler retains counters in memory until each stage ends. Compression runs after measurement.

## Recheck a bench return

Use the eight private files under one directory and a separate copy of the eight SHA-256 lines published in issue 1. Decode any base64 transfer wrapping before verifying. The two compressed files are hashed as gzip bytes.

```sh
python3 -B phase50/test50.py
python3 -B phase50/review.py "$handoff" "$checksums" > checked.json
```

A successful verifier checks the evidence. The qualification result is release.passed. Check diagnostic.marker_gaps independently before interpreting the union of observed WAL calls. If a ranked observation is incomplete, its complete field is false. Its timing decision still counts. Do not infer missing sync durations.

## Counters and alignment

Each row starts with the monotonic timestamps before and after the four reads. Whole-device Linux block stat fields 9, 11, 7 and 5 record requests currently in flight, weighted I/O milliseconds, sectors written and completed writes for the station disk, then the writer disk. The last three fields are system PSI cumulative microseconds for I/O some, I/O full and CPU some. All samples in both conditions use the same physical devices. In the same-device diagnostic, the competing files reside on NVMe and the SATA observations describe background activity.

The origin in each batch is the same monotonic reading used to convert endpoints and sync events into relative offsets. The release report associates device activity only with entire status and delivery intervals. The diagnostic associates host samples with observed sync calls and missed ranks. It merges overlapping WAL intervals within each observation. The complete per-thread wait counter can straddle the sync timestamps. Client wait runs through ACK. These measurements overlap.

The sampler targets 2 ms. Each window uses the nearest sample midpoints enclosing the event and reports excess coverage and maximum gap. Short operations can share host samples. Queue peaks are sampled Linux in-flight requests, not controller queue occupancy. The pressure percentages divide the change in host totals by elapsed sample time. Accounting can be delayed or bursty. They are neither per-thread wait nor a breakdown of sync time.

The three duration bands cover WAL calls starting in the delivery window below 5 ms, from 5 to under 20 ms, and at least 20 ms. The pre-flush comparison uses up to 10 ms of prior observations with reads completed before the call. It omits this auxiliary measurement when fewer than two usable samples exist. Each statistic reports its own count. The comparison mitigates the greater opportunity for a long operation to observe a high peak. It cannot establish causality.

## Munin disk mapping and queue depth

The first eight-file export is [nvme.json](evidence/nvme.json). Use [nvme.sha256](nvme.sha256) as the independently recorded manifest. The reviewer maps Munin's 259:0 to NVMe and 8:0 to SATA, regardless of which device hosts the pair. It rejects unknown device IDs. For the two physical roles the raw file always lists the pair disk first. The verifier normalizes these columns before assigning labels.

Instantaneous in-flight request counts were zero throughout the initial capture. This channel provided no usable depth readings. The fallback estimate of mean outstanding requests divides the change in Linux weighted I/O milliseconds by elapsed milliseconds. It includes all disk activity. Millisecond accounting and completions crossing window boundaries can distort short windows. Use it as a window average and interpret alongside the coverage data. A high value can be a consequence of a long request. Do not treat it as hardware queue occupancy or a causal threshold.

Reproduce the first burst chart with Matplotlib installed using the verified NVMe handoff.

```sh
MPLBACKEND=Agg python3 -B phase50/plot.py "$handoff"
```

The [reversed placement](evidence/sata.json) uses [sata.sha256](sata.sha256). For each handoff the verifier also checks the 64 expected pair and writer placements, the shared executable digest within the run, the release decisions and exit, and the host data bounds. The two runs used the same binary. Both queue-depth fallback series use the physical names after column normalization.
