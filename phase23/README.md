# Phase 23 · CPU placement and modem timing

[Report](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/PHASE23.md) · [Hosted job](https://github.com/Alex-Pennington/mARScom/actions/runs/50399081828) · [Evidence](evidence)

## Experiment

Use a Linux host with logical CPUs 0 through 3 available, Linux thread scheduling statistics, Python 3.12 with jsonschema and a CMake Release build using Unix Makefiles. The workflow builds the release first. A separate diagnostic binary relinks just the core and instant loopback modem. No RF or private codec is involved.

The release process and its API client always run on CPUs 0 and 1. Two independent Phase 16 writers hash blocks, overwrite 64 KiB and call fdatasync approximately every 20 ms. In shared batches the writers run on 0 and 1. In split batches they run on 2 and 3. Each set of four batches follows shared, split, split, shared. Repeat three times per host. Each batch collects 100 fresh status samples and 100 release deliveries before a separate instrumented pair runs 100 more deliveries. Both writer counters must advance during each stage. Counter progress measures work completed, not constant I/O volume. CPU placement can change writer throughput.

Status uses the Phase 10 median and p95 limits. Delivery uses the Phase 15 ACP127-O policy, rank 24 among 25 messages per batch. All four precedences contribute to diagnostics. The strict check rejects any baseline replay review or missed split-placement gate on either host. Shared controls remain visible. This qualifies only the measured deployment layout.

## Reading the data

Release status and delivery samples are in milliseconds. Diagnostic timestamps are integer microseconds since the client's send request. Every synthetic message ID is matched to its inbound ACK before being discarded. The ordering within the transport is post, wake, enter, seen and commit.

* Post follows enqueue under the modem lock. Wake is the first stamp after the condition wait and mutex reacquisition. The posted work may already be available.
* Enter follows channel and receiving port acquisition, just before seven-byte delivery. The modem worker directly calls the sender's receive handler. Seen is where the handler recognizes the ACK. Locks sums elapsed time obtaining the core mutex across chunks. Commit follows the sender's SQLite transaction. Frame ACK is the client's first successful poll, which can include time finishing inbox polling.
* Wake wait and RX wait use differences in field two of Linux thread schedstat before parking, after waking and at recognition. They measure runnable delay across these boundaries, including probe overhead. These intervals can overlap lock waits and extend outside the associated wall-time stamps. Do not subtract percentiles or treat zeros as proof of no contention. The throttle count is a cgroup-wide delta.

## Reproduce

Use the [index preparation script](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/prepare-placement.sh) to fetch the pinned collector. From a new workspace run the commands below after installing the workflow dependencies. Use a fresh output path. To check published evidence, use this Audit checkout and run `python3 -B phase23/test_results.py` and `python3 -B phase23/verify.py --strict`. The index also verifies every raw replay observation.

```sh
bash prepare-placement.sh work23
cd work23
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core -j4
python3 -B mARScom-audit/phase23/probe.py . probe
python3 -B mARScom-audit/phase23/collect.py mARScom-apps/appliance/packaging/cpu-plan.py . probe > result.jsonl
```

## Local status follow-up

The separate `status.py` run fixes the two writers on 2 and 3 and alternates the client and core between CPU 0 alone and CPUs 0 and 1 together. It alternates fresh and persistent connections inside each placement. Each group has six batches of 100 requests. The Phase 20 client validates the status usage schema. Raw samples in status.jsonl are nanoseconds. This follow-up is diagnostic and does not override any original timing decision.

Run `python3 -B mARScom-audit/phase23/status.py . > status.jsonl` from the prepared workspace with the final Audit revision.

A second diagnostic used six batches of the single-CPU layout with the full release sequence. Each batch measures 100 fresh status calls before sending 100 messages, as in the main comparison. Run `python3 -B mARScom-audit/phase23/compact.py . mARScom-apps/appliance/packaging/cpu-plan.py > compact.jsonl`. The release results are in milliseconds. This follow-up used fixed writers on 2 and 3 and placed the core and client together on 0. The earlier status-only result did not hold across batches, so a single CPU is not recommended as a general fix.
