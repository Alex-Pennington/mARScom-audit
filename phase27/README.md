# Phase 27 · Fresh status, scheduling and durable commit traces

## Reproduce

Run on a disposable Linux build host with logical CPUs 0–3, GNU ld, dynamically linked SQLite with its headers, CMake, GCC, Python and jsonschema. Use the Phase 27 index checkout. No operational database or radio is required.

```sh
bash prepare-startup.sh comparison
cd comparison
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core test_core -j4
ctest --test-dir bP -R '^test_core$' --output-on-failure
python3 -B mARScom-audit/phase25/calibrate.py
python3 -B mARScom-audit/phase25/probe.py . probe --timing
python3 -B mARScom-audit/phase24/collect.py mARScom-apps/appliance/packaging/cpu-plan.py . probe --timing > measured.jsonl
taskset -c 0,1 python3 -B mARScom-audit/phase27/startup.py probe > idle.jsonl
```

The workflow pins the collector. Use the final audit checkout for the archived tests and verifier. From its root run `python3 -B phase27/test_results.py` and `python3 -B phase27/verify.py --strict`. Use the index verifier to compare raw replay data against Phase 1 as well. The separate startup workflow runs live timing. The default index workflow verifies published measurements.

## Sampling

Each host runs all six permutations of shared, split and batch placement. The foreground pair uses CPUs 0 and 1. Each competing writer hashes for roughly 20 ms then overwrites and synchronizes 64 KiB. Shared uses the foreground CPUs. Split places writers on CPUs 2 and 3. Batch shares the foreground CPUs using SCHED_BATCH and increased niceness for writers. Six additional diagnostic starts follow without injected writers. Idle describes this control only. It does not guarantee an otherwise idle host.

Every loaded batch starts a release pair, then a diagnostic pair. Only the release is scored under Phase 26 gates. Both run 100 fresh status calls then 100 synthetic deliveries in Z, O, P, R order. Only priority O enters the delivery gate. The verifier checks both writer progress counters, binary identity, order, exact counts, original delivery and status thresholds, native and browser results. Strict mode includes replay, split and batch. Shared controls remain visible separately.

## Raw diagnostics

* The client and worker use the same monotonic clock. Requests are serial. A peer port match and event order associate workers with clients before identifiers are discarded. Successful readiness calls to both stations precede the 100 measured status requests. Failed connection attempts before startup are outside these measurements. Startup here means first requests on a fresh pair after readiness. Process launch duration is outside scope.
* In readiness and requests, connected, entered, ready, done and end are nanoseconds from wrapper entry to client connect return, worker client loop entry, handler start, handler end and client completion. Connect may overlap worker entry. The four disjoint intervals are entry, read, handler and reply. Entry includes client work and kernel handoff. Reply includes probe logging. Handler CPU, mutex and SQL are nested. Client and worker wait are Linux schedstat runnable delays in nanoseconds. Worker sampling begins after entering the client loop. Boundary reads can skew short intervals. Never add overlapping waits.
* Early denotes trials 1–11, selected from Phase 26 before this comparison. Later trials are 12–100. Individual requests above the existing status p95 reference are counted descriptively. They are not individual release failures.
* Each commits array follows admission order. Its six values are commit runnable wait, A.db-wal sync wall, WAL sync thread CPU, WAL sync runnable wait, WAL sync count and other sync wall. Durations are nanoseconds. The dynamically linked diagnostic executable forwards fsync and fdatasync to Linux, collecting counters only inside that worker's SQLite COMMIT. A missing WAL sync invalidates the trace. The enclosing commit includes instrumentation, SQLite bookkeeping and scheduling. WAL wall includes time off CPU. Scheduler counters overlap these spans and cannot establish physical media latency.
* Five milliseconds selects diagnostic commit tails. The half-duration counts overlap. One-based worst positions index the concatenated samples for that group in collection order. Early and late positions use their own filtered sequences. Summary durations are milliseconds except inherited fields marked in microseconds. See Phase 26 for polling and admission units.
