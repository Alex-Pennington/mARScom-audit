# Phase 25 · Where a GET poll spends time

Run on a disposable Linux build with logical CPUs 0–3, GNU ld, a C++17 compiler, SQLite development files and Python with jsonschema. From a fresh mARScom index checkout use the following commands. The assembly script pins the same probe and collector as the hosted experiment.

```sh
bash prepare-handlers.sh release25
cd release25
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core -j4
python3 -B mARScom-audit/phase25/calibrate.py
python3 -B mARScom-audit/phase25/probe.py . probe
python3 -B mARScom-audit/phase24/collect.py mARScom-apps/appliance/packaging/cpu-plan.py . probe > result.jsonl
```

Set SQLITE_INCLUDE if sqlite3.h is outside the normal include path. In the final audit checkout, run `python3 -B phase25/test_results.py` and `python3 -B phase25/verify.py --strict` for the published data. The index verifier separately checks replay samples against Phase 1.

## Study design

Each host runs all six permutations of the three Phase 24 writer policies. In every batch, the unchanged release handles 100 fresh status requests and 100 deliveries across Z, O, P and R. A separately linked probe handles another 100 deliveries. Each writer must advance during each segment. No payload, source port or message ID is saved. The collector joins worker timestamps by local client port in serial request order, and modem and commit events by synthetic ID. A receiver poll precedes a sender poll. All retries are retained. The Phase 24 timeline and release gate calculations run on the same underlying fields.

## Measurement boundaries

Every get poll in evidence/*.jsonl has a stages object. Each value is an array of wall nanoseconds, thread CPU nanoseconds, voluntary context switches and call count. Other poll times and counters use the Phase 24 microsecond units. The thread-local meter charges each instant to one stage. A nested call suspends its enclosing stage. Wall spans must sum exactly to handler elapsed time before rounding. Calibration forces SQLite busy timeout and mutex contention in a disposable database and process. Tests also reject missing stages, inconsistent clocks and incomplete final replies.

| Field | Measured interval |
| --- | --- |
| dispatch, view | Request dispatch and message lookup outside the nested steps below |
| arrival | Instant-loopback wait for an absent message, including condition-variable lock reacquisition and predicate work outside the measured SQLite calls |
| message, extras, finish | Message construction, inbox enrichment and final response serialization outside wrapped calls. A miss builds an error reply in message. |
| mutex | Direct application pthread_mutex_lock acquisition, including the core lock. It excludes lock hold time and locks internal to dynamically linked libraries. |
| open_db | sqlite3_open |
| schema, purge, receipts, index_check | sqlite3_exec for the inbox flags table, purge table, receipts table and receipts index. The first bucket also includes any unrecognized exec. |
| prepare, step, cleanup | sqlite3_prepare_v2, sqlite3_step, then sqlite3_finalize and sqlite3_close |

The SQLite total includes those eight wrapped stages. Binding and column extraction stay with their callers. The handler timer ends before trace output and socket write. Meter reads add overhead, especially to short spans. Thread CPU and monotonic reads are sequential. The off-CPU estimate is the nonnegative difference between wall and thread CPU time per category per poll. It includes preemption and blocking. Voluntary switches support identifying blocking but cannot establish why it occurred. Worker scheduler counters cover a wider interval and must never be subtracted from individual stages.

Each host and layout has six fresh process pairs. The first complete response on each side of each pair is separated from subsequent schema checks. This distinguishes startup costs without assuming the first GET created every table. A 10 ms handler cutoff is descriptive only. Slow leaders count the largest wall category per slow request. SQLite subleaders identify the largest wrapped SQLite stage when that category led. All p95 values use nearest rank over individual polls, including retries. Category percentiles need not occur in the same poll.

## Release checks

The original status and delivery limits remain in force. Strict mode counts Phase 1 replay reviews and both mitigated writer policies. The normal shared-CPU control is shown separately. Diagnostic poll times never decide release qualification. The probe must stay off operational stations.
