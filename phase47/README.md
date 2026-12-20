# Phase 47 shared-host investigation

Run `python3 -B phase47/reconstruct.py HANDOFF_DIR` from the audit root with the original Gangleri measurements and decisions. Compare the result with [windows.json](windows.json). The input hash, reported executable hash, ordering and scores are checked first. Each delivery miss identifies the priority-specific 24th sorted sample of 25. A status index starts at one. Writer peaks are elapsed pwrite plus fdatasync times for operations finishing in the same window. The second window includes teardown. The handoff lacks per-call timestamps, so window associations cannot prove overlap or causation.

The separate pilot runs eight adjacent pairs in both orders, split evenly across the two clients. It changes only writer I/O class between the two arms, preserving CPU placement, writer loop, scheduling slice and durable commits. Linux may accept idle I/O priority without enforcing it on the underlying device. Record the device scheduler. The pilot records client endpoints using the same monotonic clock as the client, before status schema validation. It reconstructs each measured interval from that endpoint and its duration. Enqueue, inbox and ACK times all start at submission. A writer operation still in progress at the final sample can be missing from the log. Overlap means temporal coincidence only.

Use `python3 -B phase47/score.py pilot.jsonl` to inspect the diagnostic. Delivery records show the rank that missed, indexed from one in the 100-message batch. Compare writer cycles and hash work per active second alongside the misses. A successful diagnostic exit means the report was generated. Only the original consecutive release scorer can qualify a candidate. It rejects diagnostic records.

## Verification

Run from the audit repository root with Python and jsonschema installed.

```sh
python3 -B phase16/test_window.py
python3 -B phase46confirm/test_confirm.py
python3 -B phase47/test_host.py
python3 -B phase47/test_pilot.py
python3 -B phase47/check_local.py
python3 -B phase47/check_local.py --strict
```

The local evidence contains the development VM results only. The paired pilot ran first on this VM. On Gangleri the two release passes run first. The two types of measurement never share samples. The archive check verifies consistency. Strict mode also requires every release check to pass.

For a new handoff, use `python3 -B phase47/handoff.py HANDOFF_DIR MEASUREMENTS_SHA256 BINARY_SHA256`. Supply the SHA-256 of the raw measurements and the independently reported executable digest. This checks the handoff against the release verifier, recalculates all six metrics from the sorted observations, compares decisions and exit status, and regenerates the diagnostic report. The executable digest is checked for consistency only unless the executable is separately supplied and hashed. A complete report with exit 1 indicates a release failure. Invalid inputs cannot qualify.

## Gangleri follow-up

The [station handoff](https://github.com/Alex-Pennington/mARScom/issues/1#issuecomment-7885361699) completed on the same executable digest. Raw station files stay with the restricted handoff. With the original files in HANDOFF_DIR, reproduce the derived [summary](gangleri-summary.json) from the audit root.

```sh
rc=0
python3 -B phase47/handoff.py HANDOFF_DIR cdd1874b706865289e8adefa43a58907a9a953889fec9592c7ff8ba84600eaf3 ac6d083a3dc06df3f237ff7bdf6309564942cc1c9c878706958bea933ee904d1 > checked.json || rc=$?
test "$rc" = 1 && cmp checked.json phase47/gangleri-summary.json
```

Both uninstrumented passes failed. All five diagnostic delivery misses overlapped a logged competing write operation, four in batch 4. None of the three diagnostic status spikes overlapped one. This distinction does not identify a cause for any particular release miss.

## Extended diagnostic

The extended pilot uses four complete copies of the balanced plan, 32 batches per I/O policy. It records Linux thread scheduler wait and thread CPU counters around each of the 100 status intervals. The counter reads bracket the timer and include their own overhead. Counter deltas can exceed the measured interval and must not be subtracted to infer server time. Zero scheduler wait may also reflect unavailable scheduler accounting. The client timestamps, policy and order remain checked, and any record containing diagnostic fields is ineligible for release scoring.

`python3 -B phase47/extended.py extended.jsonl` regenerates the diagnostic summary. Checks on the unmodified release still use phase46confirm/verify.py.

For the local VM run, execute `python3 -B phase47/paired.py phase47/evidence/extended.jsonl phase47/evidence/extended.json` and compare to [paired.json](evidence/paired.json). This verifies the complete diagnostic summary before counting which arm had fewer status spikes in each adjacent pair. The 1 ms counter breakdown is descriptive only. Pass and fail decisions use the original 1.946039 ms status limit. Use `python3 -B phase47/test_extended.py` for malformed counters, incomplete input and rotation checks.

## Gangleri extended check

The [extended run](https://github.com/Alex-Pennington/mARScom/issues/1#issuecomment-7885593217) used the same reported executable digest as the two qualification passes. Against the restricted handoff, verify both hashes then regenerate the paired summary.

```sh
printf '%s  %s\n' de062ef286da6b2f41ab36d45a534eb8ddfd3985cfe79276fa223ecf91d3eba5 extended.jsonl 6bc6c9356521cd63c33dfba4179542da8ecaf7a716a3e57ed90e8bbcf9a1da08 extended.json | sha256sum -c -
python3 -B /path/to/mARScom-audit/phase47/paired.py extended.jsonl extended.json > comparison.json
cmp comparison.json /path/to/mARScom-audit/phase47/gangleri-paired.json
```

The derived files contain aggregate counters and missed observations only. The raw run remains restricted. Five of seven status spikes had at least 1 ms of client wait in the surrounding counter interval. Four intervals had CPU plus scheduler time greater than call latency, so these counters cannot partition the measured call exactly. The two remaining spikes under idle I/O were early in the batch (indices 1 and 3) with little measured client wait. Additional server-side evidence would be required for attribution.

## Gangleri service isolation

[Source report](https://github.com/Alex-Pennington/mARScom/issues/1#issuecomment-7886170276) · [Derived evidence](isolated.json)

Using the restricted handoff directory containing measurements.jsonl, decisions.txt and placement.log, run these commands from the audit root.

```sh
rc=0
python3 -B phase47/isolation.py HANDOFF_DIR > verified.json || rc=$?
test "$rc" = 1 && cmp verified.json phase47/isolated.json
```

The complete report reproduces the failed latency verdict. Invalid data cannot produce the matching report. The checker compares both published file hashes, the reported executable digest across 64 batches, the six metrics per batch, all 6,400 status observations and the exit code. The placement log digest is computed locally. We compared all ten service main PIDs, masks, activity and restart counts across the initial isolation snapshot and 11 periodic samples, then compared the final service and slice snapshot to the original. Sampling cannot establish continuous exclusion of interrupts or kernel threads. No raw host logs are included.
