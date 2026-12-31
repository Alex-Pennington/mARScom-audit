# Phase 38 · Matching client and API status requests

[Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6) · [Hosted runs](https://github.com/Alex-Pennington/mARScom/actions/runs/50492439333) · [Decision](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/PHASE38.md)

## Reproduce

Use Linux with CPUs 0 through 3 available, support for the requested 100 µs slice and the build dependencies in the [workflow](https://github.com/Alex-Pennington/mARScom/blob/main/.github/workflows/correlated.yml). From the index checkout run the following in a fresh directory. The preparation script pins the original collector.

```sh
index=$PWD
bash prepare-correlated.sh /tmp/m38
cd /tmp/m38
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core test_core -j4
ctest --test-dir bP -R '^test_core$' --output-on-failure
cc -Wall -Wextra -Werror mARScom-apps/appliance/packaging/short-slice.c -o short-slice
python3 -B mARScom-audit/phase38/probe.py . probe
python3 -B mARScom-audit/phase38/collect.py . mARScom-apps/appliance "$index/shared-host.sh" ./short-slice probe > sample.jsonl
```

Run these from the final Audit checkout to check archived evidence. Python requires jsonschema. Use the index verifier for the full replay cross-check.

```sh
python3 -B phase38/test_results.py
python3 -B phase38/verify.py
python3 -B phase38/verify.py --check-candidate
python3 -B phase38/verify.py --strict
```

## Measurement boundaries

Each runner alternates control, direct, direct, control eight times. Both foreground processes can run on CPUs 2 and 3. The two unpaced writers run on 0 and 1 at nice 19 with batch scheduling. Per batch the release binary serves 100 individually timed fresh status connections and 25 rounds of Z/O/P/R deliveries. The direct audit client uses numeric IPv4, the identical pre-encoded status line and a bounded newline reader. It keeps the four-second socket timeout, JSON decoding, socket closure and external usage validation. All delivery calls use the original client.

A separate replica then serves 100 traced status calls under continuing writer load. Only the replica relinks line_server.cpp. The collector matches the listening and ephemeral ports plus the monotonic accept interval, rejects ambiguous or missing matches and discards both ports before publication. Readiness precedes the measured series. A worker taking a pending overflow socket lacks a direct accept stamp and fails correlation. No changes to the wire protocol or station binaries are required.

Each probe.calls row contains nanoseconds relative to the start of one client call, in this order.

1. Client connect return
2. Client send return
3. Complete line read (including stream wrapper closure for the control)
4. Client completion after JSON decoding, peer identification and socket closure
5. Worker accept return
6. Handler entry after line extraction
7. Handler return including newline construction
8. Server send return
9. Client runnable wait delta from schedstat sampled just outside the call

Server send may return after the client reads. Client connect may return after worker accept. The five consecutive spans in calls.json add to client elapsed time. They include scheduling and preemption. Ready-to-receive includes socket transfer and client wakeup. Wait counters may overlap spans and must never be added to the elapsed time. No trace is paired with a different release request.

The report retains every release call above 1.946039 ms alongside the six original gates. Candidate qualification checks release direct calls, batch gates and replay reviews. Strict mode also checks release controls. Diagnostic timings are reported separately. Ordinary verification validates the archive even when qualification fails.

## Local scheduling follow-up

The local host exposes five logical CPUs and four CPUs of quota. The follow-up keeps both writers and the direct client fixed. It alternates foreground masks 2,3 and 2,3,4 in the same balanced order. This tests whether one more eligible CPU reduces interruptions without increasing quota. To reproduce with CPUs 0 through 4 available, use the **final** Audit checkout for both commands below in the same build directory.

```sh
python3 -B "$audit/phase38/probe.py" . cpu --cpu
python3 -B "$audit/phase38/collect.py" . mARScom-apps/appliance "$index/shared-host.sh" ./short-slice cpu --wide > wide.jsonl
```

Here audit is the absolute path to that checkout. Two additional fields record worker thread CPU time and runnable wait around the handler, in nanoseconds. These counters bracket a slightly wider interval than handler wall time. The wait reading after handler completion adds instrumentation before the reply is written. Low runnable wait cannot distinguish blocking, virtualization delays and unsampled scheduling time. Candidate qualification includes both follow-up masks. Strict mode also includes the original control.
