# Phase 48 · Durable delivery under writer load

The historical [12 delivery misses](../phase47/isolated.json) have batch boundaries only. The new trace measures fresh messages and cannot retroactively identify individual flushes in that earlier run.

## Release and diagnostic boundary

The candidate changes only the two synthetic writers' Linux I/O class to idle. The collector reads the class back on both PIDs before each batch. It leaves the hash loop, write size, sync calls, foreground workload, CPU masks, scheduler slice and original limits in place. This policy is specific to cooperating background jobs. Linux may accept the request without the block scheduler enforcing it.

The two release passes run first. Each contains 32 batches, with 100 status calls and 100 deliveries per batch. The scorer requires one binary and session, the original rotation and 100 µs slice, excludes diagnostic fields and enforces the declared writer class. The original default scorer still rejects I/O-treated rows. The independent checker sorts every batch and reproduces decisions.txt. The official exit is 1 if any of 384 batch checks or 6,400 individual status calls miss.

A second stage compares 32 adjacent pairs in alternating order with the same two client types. Only the disposable application child loads sync.c. The probe calls the actual Linux fsync and fdatasync operations, preserves their results, and logs to a memory file. It classifies transaction types by fixed SQL prefixes and station database filenames, without logging query text or payloads. The program records monotonic sync intervals, thread CPU and scheduler wait around the syscall, and cumulative runnable wait from BEGIN IMMEDIATE to the sync observation. It includes additional syncs, including main database flushes. No live service loads the probe.

## Reading a miss

For each sequential delivery, the checker reconstructs submission from the enqueue endpoint and measured duration. It requires sender insertion, dispatch, receiver insertion and ACK state commits in order before the final observation. The sent callback can race the ACK. Additional flushes on the same transaction can occur during checkpoints. AW and BW are unclassified WAL flushes. AD and BD are main database syncs. A timestamp inside a message window establishes temporal association only.

The ledger retains the 24th sorted sample of each failing 25-message priority group. It clips sync intervals to the observed stage and takes their union to avoid double-counting simultaneous flushes. A writer overlap is reported for the full sync interval. Client scheduler wait spans the complete message through ACK. Scheduler counter reads bracket the timestamps and can include additional delay. Do not add those metrics or infer time blocked on physical storage by subtraction. The release runs have no such instrumentation.

## Recheck the VM archive

From the audit root, with Python and jsonschema installed, run the following commands.

```sh
python3 -B phase48/test48.py
python3 -B phase46confirm/test_confirm.py
d=phase48/evidence/vm
rc=0
python3 -B phase48/review48.py "$d" 50447bd10eb95b56685eb811a4f89ecade650d7e0c15df4ddf32885ad417cbeb "$d/SHA256SUMS" > checked.json || rc=$?
test "$rc" = 1 && cmp checked.json "$d/report.json"
python3 -B phase48/ledger.py "$d/trace.json" | cmp - "$d/ledger.json"
```

The VM failed qualification. A report matching the archive verifies the observed failure. Invalid inputs cause a separate verification error. Baseline replay and browser summaries are in [evidence](evidence).

## Isolated Gangleri

[Derived measurements](evidence/gangleri.json) cover the two uninstrumented passes and the separate 32 diagnostic pairs. With the six restricted files from the bench in one directory, reproduce this export from the audit root.

```sh
python3 -B phase48/gangleri48.py "$handoff" | cmp - phase48/evidence/gangleri.json
```

A matching export reproduces a failed qualification. The five published hashes are pinned in gangleri.sha256. The placement log hash is computed locally. The log contains one initial isolation snapshot and 17 periodic samples. The exporter checks masks, service continuity and restoration without publishing process IDs. The rank comparison groups the 24th sorted observation of each 25-message priority subset by metric and outcome across both diagnostic arms. Outside time is the per-observation complement of the clipped WAL interval union. Passing and failing ranks can refer to the same delivery across metrics.
