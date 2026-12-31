# Phase 44 · API admission and worker scheduling

[Findings](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/PHASE44.md) · [Hosted runs](https://github.com/Alex-Pennington/mARScom/actions/runs/50530470713) · [Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6)

## Reproduce

Use Linux with CPUs 0–3, schedstat, GNU ld, dynamically linked SQLite, development headers, 100 µs scheduling slice support and the [workflow dependencies](https://github.com/Alex-Pennington/mARScom/blob/main/.github/workflows/admission44.yml). From the index checkout, choose a new destination. These commands operate on disposable simulated stations.

```sh
index=$PWD
bash prepare-admission44.sh /tmp/admission44
cd /tmp/admission44
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core test_core test_bbs_migrate -j4
ctest --test-dir bP -R '^(test_core|test_bbs_migrate)$' --output-on-failure
cc -Wall -Wextra -Werror mARScom-apps/appliance/packaging/short-slice.c -o short-slice
python3 -B mARScom-audit/phase44/probe.py . probe
python3 -B mARScom-audit/phase44/collect.py . mARScom-apps/appliance "$index/shared-host.sh" ./short-slice probe > sample.jsonl
```

The preparation script pins the collector. In the final Audit checkout run `python3 -B phase44/test_results.py` and `python3 -B phase44/verify.py`. Add `--check-candidate` to enforce the direct release and replay gates or `--strict` to include the original client. The index also checks native and browser results, replay outcomes and source contracts. Keep independent runs separate from the archive.

## Timing method

The release workload and all gates are inherited from [Phase 43](../phase43/README.md). Each batch first runs the unchanged release with two unpaced writers. A separately linked replica repeats the workload under the same placement and writers. Only the release determines qualification. The probe rebuilds line_server, api_server, api_station and core from the assembled sources. Use the default Unix Makefiles generator. No instrumentation is installed on a station.

Each diagnostic series starts after both stations report ready. It includes 100 status requests on fresh TCP sockets using the assigned original or direct client and 100 send_acp127 requests using the common send client. Send position 1–100 cycles through Z, O, P and R for 25 rounds. The underlying driver validates the receiver body, service, precedence, message identity and sender completion. Only the two measured commands produce matched traces. Local and peer TCP ports, command kind and the handler's monotonic interval identify exactly one match. Connection identifiers and message data are discarded.

## Trace layout

Every checkpoint is [wall ns, thread CPU ns, runnable wait ns, involuntary context switches]. Wall time is relative to the start of the client request. Worker CPU, wait and switches are relative to the worker loop sample. Client counters start at the first client sample. CPU and runnable wait are sampled near each wall boundary. They can overlap other measurements and must not be added to wall times.

- The six client points are start, connected, encoded, sent, reply read and decoded/closed.
- Worker points start at worker iteration, listener mutex acquired, poll start, poll return, accept return, client-loop entry and complete line. A queued request omits the three poll and accept points. Its first measured interval includes the pending queue and transfer to the worker. It cannot isolate accept time.
- Both paths then mark entry to handle, entry to handle_call and command dispatch. The status path continues with head complete, start and end of usage lookup and start of the final fields. The send path continues with submit_acp127 entry, start of admission following initial ACP rendering, route lookup start, service address resolved, immediately before the enqueue mutex and just after acquisition. Both finish with response built and send complete.
- The critical path clips worker timestamps before request start to zero for elapsed partitions. It ends at client close. The response-to-client span starts when the handler finishes building the response. The server write may finish after the client reads, so it is shown separately. Listener counters cover the full sampled intervals, possibly starting before the client. The residual poll-after-send value is ordering evidence only.
- The diagnostic writers array contains both competing write and sync timelines relative to the first request. Each positive interval intersection flags concurrency. No causality is implied. Scheduling counters cover the sampled threads and do not identify the owner of a contended mutex or hypervisor delays.

## Evidence

prior.json reconstructs the historical direct status peak, nearby calls and batch context. Its window also includes time outside individual calls such as pair startup and validation. The historical release has no per-request worker stamps. calls.json reports current release exceedances and separate diagnostic distributions. Slow status examples use the existing 1.946039 ms reference. For enqueue, O and P examples use the corresponding batch p95 thresholds as screening cutoffs. The five longest pre-lock paths include all precedences. These examples do not change a batch decision. delivery.json and summary.json record uninstrumented decisions.

The split field compares the first five status calls in each diagnostic batch with calls 6–100. For send requests it groups time to the enqueue mutex by precedence. Worker counters summarize CPU, runnable wait and involuntary switches for each stage.
