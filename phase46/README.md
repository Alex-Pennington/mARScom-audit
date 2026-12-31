# Phase 46 · Polling, route selection and SQLite

[Findings](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/PHASE46.md) · [Hosted runs](https://github.com/Alex-Pennington/mARScom/actions/runs/50538813579) · [Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6)

## Reproduce

Use Linux with CPUs 0–3, schedstat, GNU ld, dynamically linked SQLite, development headers, 100 µs scheduling slice support and the [workflow dependencies](https://github.com/Alex-Pennington/mARScom/blob/main/.github/workflows/admission46.yml). From the index checkout, choose a new destination. These commands operate on disposable simulated stations.

```sh
index=$PWD
bash prepare-admission46.sh /tmp/admission46
cd /tmp/admission46
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core test_core test_bbs_migrate -j4
ctest --test-dir bP -R '^(test_core|test_bbs_migrate)$' --output-on-failure
cc -Wall -Wextra -Werror mARScom-apps/appliance/packaging/short-slice.c -o short-slice
python3 -B mARScom-audit/phase46/probe.py . probe
python3 -B mARScom-audit/phase46/collect.py . mARScom-apps/appliance "$index/shared-host.sh" ./short-slice probe > sample.jsonl
```

The preparation script pins the collector. In the final Audit checkout run `python3 -B phase46/test_results.py` and `python3 -B phase46/verify.py`. Add `--check-candidate` to enforce the direct release and replay gates or `--strict` to include the original client. The index also checks native and browser results, replay outcomes and source contracts. Keep independent runs separate from the archive.

## Timing method

The [Phase 45 workload and release gates](../phase45/README.md) are unchanged. A diagnostic build runs separately after every release batch under the same writer and CPU placement. The probe instruments copies of the source and links wrappers only in this executable. The server and client share the same Linux monotonic clock. Identifiers are used for correlation in memory and discarded before publication. No station is installed or keyed.

Use summary.json for release gates, delivery.json for failed delivery checks, prior.json for the reconstructed Phase 45 failures, calls.json for the Phase 45 request breakdown and profile.json for the Phase 46 diagnostic results. Durations in profile.json are nanoseconds. Batches are numbered 1–32 in collection order per host. Send positions 1–100 cycle Z/O/P/R. Each host profile combines both client arms. The two arms differ only in their status client. Each peak is one actual sample ranked by transaction elapsed time, route CPU or observation lag. Individual metric maxima may occur in different samples.

## Raw send extensions

All times are relative to the client request start unless a field represents duration. The base checkpoints and delivery stamps retain the [Phase 45 layout](../phase45/README.md).

### Polls

polls is the sequence of message GET calls. Each array contains client start and return, client CPU and runnable wait, worker handler entry, message view completion, handler return, worker CPU and runnable wait. Unsuccessful calls append the start, end and runnable wait of the requested 2 ms sleep. The client completes inbox polling before starting ACK polling. Calls are matched in sequence for the generated ID and must enclose their server interval.

For each observation the partition starts at transaction completion and clips earlier work. Prior is the remainder of the preceding operation (send for inbox, inbox for ACK). Entry includes connection and request processing before handler entry. View covers message_view. Reply covers remaining handler work. Read includes worker response transmission through client return. Sleep is actual sleep overlap. Other includes time between calls, validation and measurement overhead. The long histogram counts the largest of those seven spans for lags above 5 ms, a diagnostic screen only. Sleep excess and scheduler counters cover whole attempts, including portions before commit. They overlap elapsed times.

### Routing

route contains four triples of wall timestamp, thread CPU and runnable wait. The latter two are relative to route entry. The existing route return stamp closes the final interval. Setup includes the active service snapshot and resolver entry. Normalize cleans the destination and tests broadcast. Book includes the destination lookup and result handling. Service includes service validation, channel checks if applicable and return. These measurements are for send admission only. The later service_address call remains a separate measurement.

### SQLite

sql maps enqueue, attempt, rx and ack to arrays of start, end, thread CPU, runnable wait, BEGIN, prepare_v2, step, other exec, COMMIT, WAL sync wall time, WAL sync CPU, WAL runnable wait and WAL sync count. The probe wraps application calls to SQLite. It excludes SQLite internal calls inside the shared library from separate prepare and step totals. Remaining time includes application logic, binding, finalization and instrumentation. The attempt span ends at modem handoff.

The Linux probe forwards fsync and fdatasync to the kernel with unchanged arguments. Within COMMIT it identifies the expected A or B database WAL by the descriptor path. The verifier requires at least one successful matching sync per transaction, accounts for multiple calls and subtracts WAL time from COMMIT before adding intervals. Sync time includes scheduling delays. It cannot identify media service time. The instrumentation itself adds overhead and the observation times are from simulated stations.
