# Phase 28 · Correlating three durable commits with a single delivery

## Reproduce

Use the Phase 28 index checkout on disposable Linux with logical CPUs 0–3, GNU ld, GCC, CMake, dynamically linked SQLite with headers, Python and jsonschema. Do not point the probe at a live station. Each batch creates temporary databases for A and B.

```sh
bash prepare-delivery.sh comparison
cd comparison
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core test_core -j4
ctest --test-dir bP -R '^test_core$' --output-on-failure
python3 -B mARScom-audit/phase28/probe.py . probe
python3 -B mARScom-audit/phase28/collect.py mARScom-apps/appliance/packaging/cpu-plan.py . probe > measured.jsonl
```

The workflow pins the collector revision. The final Audit checkout includes the verifier, raw measurements and tests. From its root run `python3 -B phase28/test_results.py` and `python3 -B phase28/verify.py --strict`. Omit `--strict` to report timing exceptions while still rejecting invalid evidence. Use the index verifier for the independent Phase 1 replay check. The delivery workflow reruns live measurement.

## Two measurements per batch

The Phase 24 driver runs all six orderings of shared, split and lower-priority batch writers. Two competing writers each hash a block for about 20 ms, overwrite 64 KiB and call fdatasync. Foreground CPUs are 0 and 1. Split writers use CPUs 2 and 3. Batch writers share the foreground CPUs with SCHED_BATCH and increased niceness. The verifier checks writer progress during both runs.

Each uninstrumented release and subsequent diagnostic pair serves 100 fresh status connections and 25 rounds of Z, O, P and R messages. The client validates message content, ID, service, precedence and final state. Only the uninstrumented results qualify the release. The priority O delivery gate uses the 24th sorted value among 25 observations per batch. A single high sample need not fail that gate. Split and batch enter strict scoring alongside replay. Shared controls are reported separately.

## Trace and data dictionary

Only the diagnostic executable relinks Core. The send, receive and ACK transaction scopes surround the existing atomic operations. The diagnostic uses thread-local state to time the actual SQLite COMMIT and checks for an A, B and A database WAL sync respectively. The fsync and fdatasync wrappers forward the original calls to Linux. Missing, duplicate, out-of-sequence or unrecognized transactions invalidate collection. Only synthetic sequence positions survive publication.

* In each JSONL row, status and delivery contain release times in milliseconds. Samples are **separate diagnostic requests**. Use host, policy, batch, trial and mode as the join key within a stream. No correspondence between release and probe messages is assumed.
* Diagnostic timestamps and durations are nanoseconds, except batch, trial and sync counts. All timestamps share the original monotonic client send origin. The three observations mark send reply, first matching receiver state and first matching sender ACK state. client_wait reads cumulative runnable delay from Linux thread schedstat around those observations.
* For each transaction, lock and acquired bracket the core mutex. start precedes the atomic operation. begin and end bracket SQLite COMMIT. cpu is commit thread CPU. wait spans the worker from just before the mutex through the transaction. commit_wait is nested within that span. wal, wal_cpu and wal_wait cover WAL synchronization. calls counts WAL syncs and other is non-WAL sync duration. Scheduler snapshots bracket the clocks and can have boundary skew.
* Each observation partitions into the gap from the preceding commit (or client start), mutex acquisition, work before COMMIT and COMMIT for each transaction up to that milestone, plus the time from its commit to observation. Gaps include unmeasured application, scheduling and transport work. Observation includes polling and can overlap later transactions. The three cumulative observation times cannot be added. Worker and client waits overlap. WAL waits are part of both commit wait and WAL wall time. Never sum nested counters.
* The exception CSV has one row per diagnostic priority O message above any reference. Durations are milliseconds. The largest field identifies the longest disjoint interval up to each milestone. A long gap alone cannot establish scheduler delay. The comparison JSON gives pooled medians and matched differences. Each slow observation is compared to the median within-limit priority O observation in the same batch and metric. Unmatched cases are excluded from matched counts. Differences are descriptive. They cannot identify physical disk latency or explain a particular uninstrumented sample.

The diagnostic CSV also includes begin and end times for each COMMIT in milliseconds from send start. The overlap column measures how much of the ACK commit occurred before inbox observation. The receiver transaction has already completed by then. Overlap alone cannot prove blocking. The separate release-exceptions.csv lists all priority O release messages above a reference, including isolated samples in passing batches. Its trial positions belong only to the release process.
