# Phase 24 · ACK observation and status under writer load

Use a disposable Linux build with CPUs 0–3 available, a recent Python with jsonschema, GCC and the Phase 24 Apps and Network pins. From a fresh main index checkout, run the following commands. The assembly script pins the collector as used by the hosted job. Run the verifier separately from the audit checkout containing this report.

```sh
bash prepare-observation.sh release24
cd release24
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core -j4
python3 -B mARScom-audit/phase24/probe.py . probe
python3 -B mARScom-audit/phase24/collect.py mARScom-apps/appliance/packaging/cpu-plan.py . probe > result.jsonl
```

## Design

Each of the six permutations of shared, split and batch runs once. Each condition has six batches. Every batch starts two CPU-bound writers that issue durable 64 KiB writes. Both must advance across status, delivery and probe windows. Shared uses CPUs 0 and 1 for everything. Split moves writers to 2 and 3. Batch keeps writers on 0 and 1 at SCHED_BATCH with nice at least 10. Only cooperating jobs change. Sync counts are progress checks. They vary with elapsed time and scheduling and do not imply equal throughput.

The uninstrumented executable handles 100 fresh TCP status calls and 100 messages per batch. The Phase 23 evaluator applies the original status median and nearest-rank p95 limits and the ACP127-O p95 limits on 25 messages per batch. The prior local release used the original two-condition crossover before the rebuild. Its probe logged the same valid requests before the blank-line check. Comparisons across builds are descriptive because their time windows differ. Treatment comparisons on one build keep both binaries constant.

## Reading the probe

The second executable runs a separate 100 deliveries per batch. The synthetic message ID links the durable ACK event and modem handoff. Each fresh poll is joined to its worker by the ephemeral client port in serial request order. IDs and ports stay out of the published rows. The API handler runs once. Its trace is emitted before writing the reply, so the response interval includes probe overhead. All poll timestamps and the commit timestamp are monotonic microseconds relative to the send wrapper. The outer enqueue, inbox and frame_ack elapsed values include time before that wrapper. Use the final decoded poll end for the exact observation endpoint.

The verifier partitions the time from commit to observation, clipping intervals that straddle the commit. Receiver covers time through the final receiver reply. Gap covers time until the next sender poll, including any retry sleep. Admission runs from the sender call to worker entry, including connection setup. Read runs until handler entry. Handler includes locks, SQLite and reply construction. Response covers the rest through JSON decoding and socket close. The client and worker runnable waits come from thread schedstat counters around entire calls or handler windows. They can include time before commit. Never add them to elapsed spans or infer SQL time by subtraction.

## Check evidence

From the final audit checkout, run `python3 -B phase24/test_results.py` and `python3 -B phase24/verify.py --strict`. The main index verifier also replays the original functional outcomes. Strict mode counts baseline replay and both deployment options. The untreated shared control and prior release remain visible separately. See evidence/summary.json for individual batch scores, the slowest observed poll chain and its partition for each group.

## Isolating query preparation

Run `bash phase24/counts.sh PRIOR_ROOT CURRENT_ROOT` from the audit checkout with two Linux release builds. Each must have its own matching P headers and bP static libraries. The probe measures thread CPU time over 5,000 validated reads after one warmup, first on an empty store and then with 100 queued messages. Each invocation uses a new database. The two builds alternate in ABBA order twice. The CSV records nanoseconds per read. CPU time excludes most waiting and provides no wall-clock guarantee.
