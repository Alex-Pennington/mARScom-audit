# Phase 34 · Priority P under sustained writer load

The [two hosted jobs](https://github.com/Alex-Pennington/mARScom/actions/runs/50465127354) and one local run use the Phase 33 eight-layout Williams square and its unchanged two-writer workload. The [workflow](https://github.com/Alex-Pennington/mARScom/blob/c72a50c/.github/workflows/loaded.yml) pins the collector. Use the final Phase 34 Audit revision for evaluation and launch.

## Repeat

Use a disposable Linux build, logical CPUs 0–3, CMake, GNU ld, C++17, dynamically linked SQLite with headers, Python 3.12 and jsonschema. From the Phase 34 index checkout, run the following commands with two fresh output filenames. Collect in separate idle windows with the same release and no competing builds.

```sh
index=$PWD
bash prepare-loaded.sh sample
cd sample
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core test_core -j4
ctest --test-dir bP -R '^test_core$' --output-on-failure
python3 -B mARScom-audit/phase28/probe.py . probe
python3 -B mARScom-audit/phase34/collect.py . mARScom-apps/appliance "$index/shared-host.sh" probe > first.jsonl
```

The minimal build covers loaded measurements. A full 418-observation Network replay additionally requires the matching link tools and baseline assets. Use the same appliance-core executable in both loaded runs and the unloaded replay. From the final Audit checkout run `python3 -B phase34/test_results.py` and `python3 -B phase34/verify.py`. Use `--write` to regenerate derived summaries and `--strict` to return nonzero on any timing review, including controls. The index runs the full archived replay checker separately.

## Reading the data

The release pair runs first in each batch. It measures 100 fresh status sockets and 25 Z/O/P/R rounds. Gates cover status median and p95, O enqueue, inbox and ACK p95, and P enqueue p95. Each p95 uses nearest rank. Writer progress, rates and throttling counters describe the release window. Both writers remain active while a second, separately linked probe pair runs on the same CPU mask. Probe progress is measured by growth in each writer event log. Probe requests are separate messages. Do not assign their timings to a particular release request.

The probe retains status elapsed and client scheduler wait in nanoseconds plus the [three transaction traces](../phase28/README.md) for all 25 P messages. Verification checks order, masks, digests, monotonicity and nested sync and scheduler accounting. In analysis.json durations are milliseconds. For enqueue, gap, mutex, work, commit and observation partition the request. WAL and scheduler counters are nested. A slow status is one call beyond the status p95 threshold. The client_wait_half count includes those where measured client runnable wait was at least half of elapsed time. Neither individual slow calls nor probe measurements enter the release gate.

## Placement

The software-only launcher uses disjoint masks and normal scheduling. It remaps two-CPU writer interference to compact, and split and dual3-idle to dual3, keeping two foreground CPUs where possible. It preserves compact, split3 and dual3 when eligible. It refuses a destination with a miss in any of the nine archived runs, a local review, an invalid replay, an unsupported CPU mask or insufficient measured writer throughput. It leaves other processes unchanged. Apply the same inputs to both roles. The command cannot authenticate the source host or age of supplied measurements.

## Launch example

From the index checkout with the final Audit checkout alongside it, two complete crossover logs, and the corresponding replay directory, verify the foreground and background separately.

```sh
bash isolated-host.sh ../mARScom-audit sample first.jsonl second.jsonl replay idle foreground --check-services sample/P/src/appliance-core/tests/fixtures/services --services-unlocked
bash isolated-host.sh ../mARScom-audit sample first.jsonl second.jsonl replay idle background python3 -c 'import os; print(os.sched_getaffinity(0))'
```

Set MARSCOM_MIN_SYNCS or MARSCOM_MIN_CPU_MIB to enforce minimum aggregate active writer rates on the two local runs. For split3 bind the workers separately to 1 and 2 within the permitted mask. Measurements cannot attest the physical host or log age. Keep the two local runs independent and avoid concurrent builds. The launcher never changes station defaults. Avoid applying CPU restrictions to safety interlocks or station control services.
