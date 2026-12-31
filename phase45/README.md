# Phase 45 · Socket and delivery timing

[Findings](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/PHASE45.md) · [Hosted runs](https://github.com/Alex-Pennington/mARScom/actions/runs/50536519803) · [Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6)

## Reproduce

Use Linux with CPUs 0–3, schedstat, GNU ld, dynamically linked SQLite, development headers, 100 µs scheduling slice support and the [workflow dependencies](https://github.com/Alex-Pennington/mARScom/blob/main/.github/workflows/admission45.yml). From the index checkout, choose a new destination. These commands operate on disposable simulated stations.

```sh
index=$PWD
bash prepare-admission45.sh /tmp/admission45
cd /tmp/admission45
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core test_core test_bbs_migrate -j4
ctest --test-dir bP -R '^(test_core|test_bbs_migrate)$' --output-on-failure
cc -Wall -Wextra -Werror mARScom-apps/appliance/packaging/short-slice.c -o short-slice
python3 -B mARScom-audit/phase45/probe.py . probe
python3 -B mARScom-audit/phase45/collect.py . mARScom-apps/appliance "$index/shared-host.sh" ./short-slice probe > sample.jsonl
```

The preparation script pins the collector. In the final Audit checkout run `python3 -B phase45/test_results.py` and `python3 -B phase45/verify.py`. Add `--check-candidate` to enforce the direct release and replay gates or `--strict` to include the original client. The index also checks native and browser results, replay outcomes and source contracts. Keep independent runs separate from the archive.

## Timing method

The [Phase 44 workload](../phase44/README.md) runs unchanged for qualification. Each rotation contains control, direct, direct and control status clients. All sends use the same client. Each release batch is followed by a separately linked diagnostic pair with explicit readiness checks, thread samples and transaction markers. Treat these as independent runs. Extra instrumentation changes timing.

The collector requires a unique match by command, socket endpoints and monotonic interval. It joins the three downstream transactions by the generated message ID before discarding it. The driver checks body, service, ID, precedence and final state. No radio access or changes to station code are needed.

## Reading the evidence

Each raw JSONL row contains the uninstrumented batch plus probe.calls with 100 status calls and 100 sends cycling Z/O/P/R. Each call has an offset from the first call. Client and server checkpoints record elapsed nanoseconds from request start, thread CPU nanoseconds, Linux schedstat runnable wait nanoseconds and involuntary switches. The latter three counters are relative to that thread's first sample. The elapsed server origin may be negative. The partition clips listener work before client start. Counter sampling is sequential, so CPU and wait need not sum exactly to wall time.

- Client intervals cover socket preparation including client address setup, connect, encode, wait for writable, sendall, wait for readable, read through the full line, decode and close. Readiness uses select with a four-second timeout. Readable means that data or EOF is available. A partial reply can require more reads. The read interval includes stream construction for the original client. The write-to-ready estimate clips negative gaps to zero since a client can wake before the worker returns from send.
- The [verifier](verify.py) names intervals between adjacent server samples in order. The listener, entry and status points follow Phase 44. On send, route_for, policy checks and service_address are timed independently. Address refers to the station identity for the service. It does not measure DNS. After mutex acquisition the probe splits setup, entry into Store::atomic, rendering, sequence allocation plus insert and event recording, transaction return, wakeup, and remaining work through response construction. The commit interval includes wrapper overhead and any scheduling delay. It is not an isolated device flush.
- Delivery timestamps use the same monotonic origin. From enqueue transaction return, dispatch_gap includes notification and sender scheduling. attempt_tx runs from the start of the sending transaction to modem handoff. to_receiver includes transport and receiver processing before the receiver transaction. receiver_tx covers that transaction. to_ack includes receiver processing, ACK transport and callback work before the ACK transaction. ack_tx covers the ACK transaction. Client observation lag includes polling. The driver checks inbox before ACK, so ACK observation can include waiting for inbox. These paths can overlap the send reply. Never add the entire enqueue response to the downstream path.
- Competing writer intervals span the measured requests through the final send reply. Their overlap flag refers only to the client call. Worker and client timelines overlap too. No exact attribution to an OS, hypervisor or storage device follows from a long elapsed interval alone.

summary.json and delivery.json score the release. prior.json reconstructs all 34 Phase 44 delivery misses. calls.json contains diagnostic distributions in ns and release status exceedances in ms. Positions and batches are one-based within a client arm. The timing object reports per-stage peaks. Its downstream lists partition O deliveries beyond the corresponding p95 limit. Slow sends use O and P enqueue limits. These screens identify individual examples and do not count as failed release batches. The verifier checks complete paths, ordering, writer coverage and archived values.

Run `python3 -B phase45/pooled.py` to regenerate the report tables (median, p95 and maximum in ms) and inspect counters on selected peak calls. This pools both clients and combines the two hosted samples.
