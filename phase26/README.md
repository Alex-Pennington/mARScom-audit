# Phase 26 · Enqueue, inbox setup and receiver wakeups

## Reproduction

Use a fresh mARScom checkout on a disposable Linux host with CPUs 0–3, GNU ld, SQLite development files, GCC and Python with jsonschema. The pinned collector adds admission timestamps to the Phase 25 handler probe when it detects the targeted arrival wait. No probe runs on an operational station.

```sh
bash prepare-admission.sh release26
cd release26
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core -j4
python3 -B mARScom-audit/phase25/calibrate.py
python3 -B mARScom-audit/phase25/probe.py . probe
python3 -B mARScom-audit/phase24/collect.py mARScom-apps/appliance/packaging/cpu-plan.py . probe > measured.jsonl
```

Set SQLITE_INCLUDE if sqlite3.h is outside the usual include path. The index script pins the collector used by CI. Use the final audit checkout for `python3 -B phase26/test_results.py` and `python3 -B phase26/verify.py --strict`. The index verifier checks the replay against Phase 1 as well.

## Admission records

The release process measures 100 fresh status requests and 100 messages per batch. A second instrumented executable handles another 100 deliveries. The client joins its send and get requests to worker events using ephemeral client ports and serial request order. Published rows contain relative times and synthetic trial positions. They omit ports, message IDs and payloads.

In each diagnostic sample, admission is the send request. Polls retain the Phase 25 format. Event times are microseconds relative to the client send wrapper. Worker and client waits come from Linux thread schedstat. Stages store wall nanoseconds, thread CPU nanoseconds, voluntary context switches and call counts. A transaction must contain one BEGIN IMMEDIATE and one COMMIT. Each is measured in its own sqlite3_exec interval. Other SQL covers statement preparation, stepping and finalization. Dispatch includes validation, rendering, event handling and response construction outside the nested stages. Mutex measures direct application acquisitions. Admission request time includes connect and initial worker scheduling. Response time runs from handler return through diagnostic logging, TCP reply, decode and close.

The stage wall times must partition the handler. Wait counters cover wider intervals and overlap those measurements. High COMMIT time can reflect scheduler delay and other storage activity. It cannot establish a specific device fault. The separate release process retains the original fresh connections and timing gates. A slow diagnostic request and a release miss are different requests.

Every poll must show zero schema statements, including the first successful read on a fresh station. The arrival span now covers the wait for the requested ID and condition lock reacquisition. The lookup after a successful wake occurs outside that span. Comparisons to Phase 25 must account for this change. Only the uninstrumented release determines qualification.

## Serial allocation control

Run `bash phase26/serials.sh PRIOR_ROOT CURRENT_ROOT` in the audit checkout with two complete release builds. The probe links each version against its matching headers and static libraries. Each invocation uses a new disposable database and one warmup. Four interleaved runs per build measure thread CPU time over 12,000 triplets of channel, station and message sequence allocations inside a transaction. Every value and both wrap boundaries are checked. Timer boundaries exclude the durable commit to isolate allocation CPU costs. Release admission always includes durability.

## Gates

Both hosts run six permutations of shared, split and batch writer placement. The verifier checks progress from both writers, executable identity, message order, exact sample counts, the unchanged Phase 24 status and delivery thresholds, browser coverage and native test outcomes. Strict mode counts baseline replay, split and batch. Untreated shared controls are reported separately.
