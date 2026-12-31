# Phase 43 · Delivery commit timing

[Findings](https://github.com/Alex-Pennington/mARScom/blob/main/history/phases/PHASE43.md) · [Hosted runs](https://github.com/Alex-Pennington/mARScom/actions/runs/50527810971) · [Network #6](https://github.com/Alex-Pennington/mARScom-network/issues/6)

## Reproduce

Use Linux with CPUs 0–3, schedstat, GNU ld, dynamically linked SQLite, development headers, 100 µs scheduling slice support and the [workflow dependencies](https://github.com/Alex-Pennington/mARScom/blob/main/.github/workflows/commits.yml). From the index checkout, choose a new destination. These commands operate on disposable simulated stations.

```sh
index=$PWD
bash prepare-commits.sh /tmp/commits43
cd /tmp/commits43
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target appliance-core test_core test_bbs_migrate -j4
ctest --test-dir bP -R '^(test_core|test_bbs_migrate)$' --output-on-failure
cc -Wall -Wextra -Werror mARScom-apps/appliance/packaging/short-slice.c -o short-slice
python3 -B mARScom-audit/phase43/probe.py . probe
python3 -B mARScom-audit/phase43/collect.py . mARScom-apps/appliance "$index/shared-host.sh" ./short-slice probe > sample.jsonl
python3 -B mARScom-audit/phase43/receipts.py mARScom-network/src/store.cpp
```

The preparation script pins the collector. In the final Audit checkout run `python3 -B phase43/test_results.py` and `python3 -B phase43/verify.py`. Add `--check-candidate` to enforce the direct release and replay gates or `--strict` to include the original client. The index also checks native and browser results, replay outcomes and source contracts. Keep independent runs separate from the archive.

## Evidence

- prior.json replays all 43 historical delivery gate decisions from the [Phase 42 archive](../phase42/evidence). Each entry identifies the host label, client, batch within client, gate, precedence, trial at rank 24 of 25, threshold, observed p95 and peak competing write plus sync completed in that window. Ties break by trial number. Repeat fields compare the corresponding batch position on a new run. A runner label does not guarantee the same hardware.
- delivery.json lists all new release delivery misses. summary.json also includes release status and writer throughput. Each host alternates original, direct, direct, original eight times. Two unpaced writers run on CPUs 0 and 1. Foreground runs on 2 and 3. Each release batch serves 100 status requests and 25 rounds of Z/O/P/R deliveries. Priority P has a separate enqueue gate. The three other delivery gates use O.
- Each JSONL probe repeats the delivery workload after the release on a separate binary, with the same writers still running. Its batch number is the position in the 32-batch rotation. It uses the common Phase 28 client for diagnostics in both arms. See the [transaction dictionary](../phase28/README.md). Within samples, transaction times are nanoseconds relative to send start. Offset, flushes and writer intervals are nanoseconds relative to the first synthetic send. Each writer includes one completion beyond the final ACK. A writer cycle may begin before the first send.
- The verifier checks ordered IDs at collection, message order, three transactions, A/B/A WAL identity at collection, flush count, interval nesting, exact WAL duration and writer coverage. Overlap means a positive intersection of a station WAL sync and either competing pwrite plus fdatasync. Endpoint contact alone is excluded. The same flush may overlap both writers. Longer operations have more opportunity to overlap. This association cannot establish causation.
- calls.json reports per-stage WAL and commit distributions in milliseconds by overlap, the diagnostic p95 samples and their largest elapsed component, and individual release status exceedances. Only uninstrumented measurements qualify. A diagnostic sample cannot explain an individual historical or release miss.
- receipts.json compares the actual SQL extracted from Store with the old SQL. It uses in-memory synthetic tables, the relevant indexes, inbound and orphan filters and duplicated receipt IDs. Median times use 20 executions per query with alternating order. The SQLite progress handler counts VM instructions separately. Empty, sparse and dense workloads should be evaluated separately. The query plan can vary by SQLite version.
