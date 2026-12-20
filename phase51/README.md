# Phase 51 · Testing whether WAL allocation explains long syncs

This experiment uses the existing synthetic Network #6 pair and the same release binary for each run. It changes no service, process priority outside the workload, durability setting or acceptance threshold. Only a separate diagnostic child loads the probe. Never preload it into station services.

## Verify the archive

From the Audit root run `python3 -B phase51/archive.py`. It checks the hashes, rescoring both release sessions and the three separate synthetic diagnostics. Verification can succeed when qualification fails. To reproduce the baseline comparison from the samples use `python3 -B "$NETWORK/verification/replay.py" "$ROOT" . phase51/evidence/replay` with the original build. The [release evidence](evidence/default/release.json) and [idle I/O comparison](evidence/idle/release.json) identify the binary. [Browser summaries](evidence/browser) cover simulated operation only.

## Run on Linux

Use the Phase 50 assembled tree, its short-slice helper, CPU placement and dependencies. Set NETWORK to the Network checkout, ROOT to the integration directory with bP and bG, APPS to the Apps appliance directory, INDEX to the mARScom checkout and STAT to the appropriate whole-device Linux stat file. Use a clean writable output directory on durable storage. From the audit root run these steps in order.

```bash
gcc -O2 -Wall -Werror -fPIC -shared phase51/probe.c -ldl -pthread -o "$OUT/probe.so"
python3 -B phase51/test51.py
python3 -B phase51/recovery.py "$OUT/probe.so" "$STAT"
python3 -B "$NETWORK/verification/replay.py" "$ROOT" . "$OUT/replay" --collect
python3 -B phase46confirm/run.py "$ROOT" "$APPS" "$INDEX/shared-host.sh" "$ROOT/short-slice" > "$OUT/release.jsonl"
python3 -B phase51/confirm.py "$OUT" > "$OUT/release.json"
```

Keep the release result even if qualification fails. The scorer exits 1 on a missed gate. A missing or invalid input also raises an exception. Inspect stderr and require a complete JSON report. Run the following separately.

```bash
python3 -B phase51/experiment.py "$ROOT" "$APPS" "$INDEX/shared-host.sh" "$ROOT/short-slice" "$OUT/probe.so" "$STAT" > "$OUT/trace.jsonl"
python3 -B phase51/review.py "$OUT/trace.jsonl" > "$OUT/diagnostic.json"
```

The commands above use default I/O. To reproduce the idle I/O experiment in a separate output directory, substitute `phase48/collect48.py` for `phase46confirm/run.py` and append `--candidate` to the collector arguments. Append `--idle-io` to the confirm and experiment arguments. The second idle diagnostic repeats the entire schedule independently. Collectors use the same local writable filesystem for databases and competing files. The local sessions ran under phase16/window.py with time admission.

Both runs use two unpaced batch writers at nice 19 on CPUs 0 and 1. Clients use CPUs 2 and 3. The diagnostic balances adjacent pairs in both orders across both clients. Each treatment reserves 4 MiB at the first sync on each station WAL with Linux FALLOC_FL_KEEP_SIZE. The probe checks that the file length stays fixed and calls the original sync syscall. The recovery test exits with an uncommitted insert and checks database integrity and both rows’ visibility after reopening. This tests process exit only, without simulating loss of electrical power.

The sync duration excludes reservation and counter reads. End-to-end intervals still include any probe overhead during traffic. Growth means a larger logical length than at the previous observed sync. Reuse includes all other WAL observations. Neither length nor reservation proves that a particular write allocated physical blocks. Read the reservation costs separately. Marker gaps stay visible and never remove a timing decision.

## Device timing

The probe records device-wide counts and cumulative milliseconds for writes and flushes immediately around each sync (Linux fields 5, 8, 16, 17). A completion can include earlier work or a competing writer. Milliseconds are quantized and requests overlap. Subtracting these counters from wall time would yield a misleading filesystem estimate.

For a separately available Linux kernel trace, use CLOCK_MONOTONIC (`mono`) with block_rq_issue, block_rq_complete and block_rq_requeue on one whole device. Capture must enclose the entire diagnostic with complete request boundaries. Keep the trace and text report private. Supply `trace-cmd report -t` output with timestamps in seconds, device major,minor and standard sector + length fields.

```bash
python3 -B phase51/block.py "$OUT/trace.jsonl" "$PRIVATE_REPORT" "$MAJOR,$MINOR"
```

This optional reader measures the union of observed request activity clipped to each long sync. It rejects reported loss, requeues, error completions, unmatched extents and incomplete windows. It counts concurrent requests on identical extents without assigning identities. Time without observed device requests may include scheduling, filesystem, virtualization or other delays. Overlap cannot establish which request a particular thread waited for. Only synthetic event streams were available to test this reader on the development VM.
