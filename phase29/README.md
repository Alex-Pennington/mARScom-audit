# Phase 29 · Two-way dispatch and callback timing

## Reproduce

Use the Phase 29 index on disposable Linux with logical CPUs 0–3, GNU ld, GCC, CMake, dynamically linked SQLite with headers, Python and jsonschema. Use temporary loopback pairs only. The workflow pins the collector and creates no radio connections.

```sh
bash prepare-handoff.sh comparison
cd comparison
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core test_core -j4
ctest --test-dir bP -R '^test_core$' --output-on-failure
python3 -B mARScom-audit/phase28/probe.py . probe --handoff
python3 -B mARScom-audit/phase29/collect.py mARScom-apps/appliance/packaging/cpu-plan.py . probe > measured.jsonl
```

From the final Audit checkout run `python3 -B phase29/test_results.py` and `python3 -B phase29/verify.py --strict`. Omit strict to report timing reviews while rejecting inconsistent evidence. The release and diagnostic executables are different. Only the release enters qualification. See Phase 28 for queue controls, original transaction counters and timing thresholds.

## Experimental design

Both hosts run all six orders of shared, split and batch writers. Each batch runs 100 fresh status calls and 100 deliveries on each executable in independent processes. Priority O makes up 25 of those deliveries. Each diagnostic trace joins the synthetic message to both handoffs and four SQLite commits in order. They record sender admission, a sender attempt marked before modem submission, receiver storage with pending ACK and sender acceptance of the ACK. Only source copies for the probe are relinked. Every SQLite sync call is forwarded to Linux.

The collector verifies synthetic ID order and requires exactly one leg per direction. The core passes its message ID to the modem probe at selection. A slot associated with each modem links post to dequeue. On the receiving thread, the timestamp of the final chunk's lock attempt must match the transaction trace for that ID and direction. Unknown IDs, duplicate events and incomplete transactions stop collection or verification.

## Read the evidence

In each raw JSONL batch, release durations are milliseconds. Diagnostic clocks and durations are nanoseconds relative to the client send origin or measured over the named interval. The handoffs CSV uses milliseconds. Join by host, policy, batch, trial and mode within the diagnostic stream. The inbox leg ends at the receiver lock attempt. The frame_ack leg ends at the sender lock attempt on receipt of the ACK.

The following intervals exactly partition each leg from the preceding commit end through the lock attempt on the last callback chunk.

| CSV column | Interval |
| --- | --- |
| notify | Preceding commit end to the scheduling signal mark under the core lock |
| wake | Signal mark to first subsequent scheduler tick holding that lock |
| select | Tick to selection of this message or ACK |
| prepare | Message selection to start of the send-attempt COMMIT |
| attempt | Sender's send-attempt COMMIT |
| finish | COMMIT end to modem call, or ACK selection to modem call |
| submit | Modem call to queue insertion mark under the queue mutex |
| modem | Insertion mark to dequeue under the same mutex |
| port | Dequeue to the start of peer callback delivery |
| callbacks | Start of delivery through earlier chunks and up to the last core lock attempt |

ACK prepare and attempt are zero. The final lock acquisition and ACK commit remain in the Phase 28 transaction fields. The earlier lock total excludes the final lock. Gaps include probe overhead. Timestamps for COMMIT and WAL come from distinct nested scopes.

The five runnable-wait columns cover scheduler wake, dispatch to insertion, modem dequeue, peer access and chunk delivery. The probe samples Linux schedstat for the target thread near each handoff and the active thread at later boundaries. These counters can include boundary skew, especially on short spans. Their sum omits work before the signal. Attempt WAL and its waits overlap dispatch. A long sync can include kernel, scheduling and storage waits. No device diagnosis follows from wall time alone.

The 10 ms handoff cutoff is descriptive. Summary p95 values are ranked independently. The matched file compares each priority O milestone above its reference against within-limit priority O peers in the same batch and reports median differences. Handoff time is specific to that leg. Milestone time is cumulative from send. Earlier Phase 28 exception and comparison files retain the original broad gap definition. Do not join a diagnostic trace to an uninstrumented request with the same ordinal.

The hosted run produced no handoffs of 10 ms or longer. To describe slower paths even in groups without such cases, the summary also reports the 30 longest of 600 observations per direction, host and policy. This exploratory comparison weights each group equally. Its counts do not change any qualification decision.
