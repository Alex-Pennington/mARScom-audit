# Phase 30 · Core mutex ownership and CPU placement

Reproduce with the pinned [owner workflow](https://github.com/Alex-Pennington/mARScom/actions/runs/50422719030) and [two-CPU workflow](https://github.com/Alex-Pennington/mARScom/actions/runs/50423513190) on disposable Linux runners. Use their preparation and build steps with CPUs 0–3 and 0–1 respectively. No radio is involved.

Run `python3 -B phase30/test_results.py` and `python3 -B phase30/verify.py` from this checkout. Use `--write` to regenerate derived tables and `--strict` to fail on any replay or non-control timing review including idle. Shared controls remain visible. The index verifier independently checks replay samples.

Each line covers 100 fresh status connections then 25 Z/O/P/R rounds. Only uninstrumented releases decide timing. Score priority O delivery per batch. Independent diagnostic pairs alternate prior and candidate first by repetition. Each variant has six batches per host. Each competing writer loops for about 20 ms, overwrites 64 KiB and calls fdatasync. Require both writers to advance during status, delivery and the combined probe interval. Progress does not guarantee equal throughput.

* Shared places normal writers alongside the pair and client on CPUs 0 and 1. Split moves writers to 2 and 3.
* Batch and idle use 0 and 1 with SCHED_BATCH and increased nice or SCHED_IDLE. Idle may starve. Avoid it for time-critical services or holders of foreground resources.
* A separate release-only comparison alternates shared and compact in ABBA order three times. Compact confines foreground to 0 and both writers to 1. Both binary slots refer to the release. The hosted job builds independently.

The probe records 512 completed critical sections per mutex. Timers end before unlock. Only observed locked portions of message_view count. ACK rows contain chunk, wall wait and overlap with handle_tx_done, tick, message_view and other observed holders in ns. Multiple holders can contribute. Missing scopes, instrumentation, scheduling, handoff and discarded history can all contribute to unattributed time.

Check all six callbacks, sums and final wait against the transaction. In owners.json, through_lock spans callback start through final acquisition including earlier waits, in milliseconds. Do not add wait to through_lock. The [Phase 29](../phase29/) handoff ends just before final acquisition. A wait can move between these boundaries. Probe ordinals identify matched scenarios, never the same live request.
