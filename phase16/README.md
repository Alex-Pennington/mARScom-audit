# Phase 16 · Shared-host loopback timing

[Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6) · [Controlled run](https://github.com/Alex-Pennington/mARScom/actions/runs/50366632254) · [Replay](evidence/replay/comparison.csv)

## What changed

A diagnostic stack trace located bursts of SQLite syncs in the BBS event scan. It used to insert a seen marker before checking direction. The scanner now joins events to inbound messages while retaining every event row for cursor advancement. Inbound claims still precede processing. The native test checks both directions after forwarding.

Instant loopback now validates the draft, checks admission policy and renders the final serials in the queue transaction. It commits both counters, the sequence, message and event together before waking dispatch. An insert fault exercises rollback and the next three serials. Normal radio and controller submission keep their existing reservation path. SQLite durability, ACK semantics, service validation, precedence, polling and review limits are unchanged.

## Measurement method

Each comparison uses two CPUs and four groups of three fresh pairs in prior, candidate, candidate, prior order. Each batch checks 100 status calls and 25 Z/O/P/R cycles. Timings start at the send request. The O p95 is observation 24 of 25 after sorting each stage independently. The release gate checks all 18 candidate values against the Phase 10 limits. The prior is Phase 15.

On the [hosted VM](evidence/hosted.jsonl), a separate process shares CPU 1, continuously hashing for 20 ms then overwriting and syncing a 64 KiB private file. Each group records its competing sync count on all three rows. The two Release builds finish first. The job emits raw data to its log and counts system calls separately under strace over three batches per version. Counts include initialization, both stations and shutdown.

## Saturated workspace

The [unrestricted run](evidence/shared.jsonl) overlapped a three-job build and a simulated browser stand. This workspace allowed five logical CPUs with a quota equivalent to four. The pair used CPUs 0 and 1. Competing work varied over time, so the differences cannot be attributed to code alone.

| O milestone | Prior median p95, ms | Candidate median p95, ms | Candidate worst p95, ms | Passed |
| --- | ---: | ---: | ---: | ---: |
| Enqueue | 17.543 | 10.389 | 22.293 | 1/6 |
| Inbox | 45.073 | 42.709 | 53.806 | 0/6 |
| Frame ACK | 50.171 | 51.180 | 59.223 | 0/6 |

Separate [prior](evidence/prior-pressure.csv) and [candidate](evidence/candidate-pressure.csv) probes correlate each message with syncs and quota events. In the candidate probe, 38 of 100 messages across all precedences overlapped cgroup throttling by ACK. All 38 exceeded 27.85 ms, as did 23 of the other 62. Median ACK was 50.48 ms with throttling and 24.45 ms without. A 33.71 ms sync overlapped 29.31 ms of runnable wait. This implicates CPU contention alongside storage and other delays. It does not assign all wait to one cause.

The Linux probe interposes fdatasync on the disposable pair only. Each row counts starts across threads and reports the longest overlap with a sync. Runnable wait is the schedstat delta around that whole call, which can extend beyond the interval. Quota counters are cgroup-wide. Instrumented timings include observer overhead and are excluded from release gates.

## Controlled co-load

All 18 candidate checks passed. The Phase 15 control passed too. Independent sync counts fell from 3,588 to 3,098 (13.7%). The competing writer completed 228, 221, 220 and 220 syncs during the four groups. ACK median improved slightly while its worst p95 rose by 1.27 ms.

| O milestone | Prior median p95, ms | Candidate median p95, ms | Candidate worst p95, ms | Review above, ms |
| --- | ---: | ---: | ---: | ---: |
| Enqueue | 2.393 | 1.960 | 2.344 | 9.309444 |
| Inbox | 7.484 | 7.062 | 7.881 | 20.819561 |
| Frame ACK | 9.243 | 8.979 | 10.871 | 27.851160 |

## Coordinating shared runs

Use a common local directory on Linux with cgroup v2 mounted at the workload root. Wrap each competing build or simulator in busy mode. The time mode takes the same directory lock exclusively, waits for one second with two CPU equivalents free and no new throttling, and starts the command once. It fails admission after 60 seconds of capacity checks. Lock acquisition can wait longer while a cooperating job finishes. Other tenants can still preempt a run. No trial is excluded and the command's exit code propagates.

From the verified release workspace, after building both variants as in the index script, run these commands. Use the same locks directory for every cooperating job.

```bash
mkdir -p locks
audit=mARScom-audit/phase16
python3 -B "$audit/window.py" locks busy cmake --build candidate/bP -j2 --target appliance-core
python3 -B "$audit/window.py" locks time python3 -B "$audit/shared.py" prior candidate > comparison.jsonl
python3 -B "$audit/shared.py" comparison.jsonl
taskset -c 0,1 python3 -B "$audit/probe.py" candidate > pressure.csv
```

The probe also requires a C compiler, Linux schedstat and permission to read the workload's CPU counters. Use it only with a disposable local pair. For unattended comparisons, the index workflow uses one fresh VM per job and starts the CPU and storage competitor only after both binaries are built.

## Same-machine comparison

After the build and simulated stations finished, the [coordinated comparison](evidence/bounded.jsonl) ran with the same CPU 1 competitor as the hosted job. Cgroup throttling stayed at zero. The candidate passed all six enqueue checks, four inbox checks and five ACK checks. Worst p95 values were 7.26, 26.80 and 28.36 ms. The control passed 17 of 18. Median inbox and ACK p95 increased from 14.38 and 16.53 ms to 18.32 and 22.18 ms. The changes reduce writes but cannot guarantee a tail improvement on this host.

Moving only the writer to [CPU 2](evidence/placed.jsonl) left 14 of 18 candidate checks passing. The worst batch reached 12.94, 54.28 and 61.15 ms. Both processes still shared storage. Zero throttle events were recorded. CPU placement alone did not resolve the spikes. Set WORKER_CPU=2 when running the index shared-check.sh on a machine with that CPU available to repeat this diagnostic.

The [network replay](evidence/replay/comparison.csv) without the competitor matched 418 outcomes in 17 profiles and had no timing reviews. O p95 reached 2.75, 13.12 and 19.48 ms. All 73 native tests, four separate queue tests and five simulated end-to-end browser cases passed. The application workflow matched its reference.

Keep Network #6 open. Before attributing the remaining spikes to disk latency, compare the same competitor using separate durable volumes and trace WAL flush completion alongside scheduler delays. The controlled hosted job is a reproducible regression check. Its pass does not guarantee behavior on a saturated workstation.
