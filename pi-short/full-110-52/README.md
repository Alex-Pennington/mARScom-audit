# Pi short workload verification

[Modem 0b815b7](https://github.com/Alex-Pennington/mARScom-modem/tree/0b815b7f7cd5ca82fa38e40ed5570984657f7009) · [Cluster workload cb703cf](https://github.com/Alex-Pennington/greybeard-pi-cluster/tree/cb703cfa294757076502448b2cf0069df7b24495/workloads/mars-suite/modem-110-short) · [Tyr's submission](https://github.com/Alex-Pennington/greybeard-pi-cluster/pull/1#issuecomment-7890418885)

This review covers offline x86-64 behavior. ARM64 admission, cluster execution and full-length conformance remain separate.

The clean modem checkout contains a7594169, 26c8ceb7, c0cf6147 and ee3b5c3. Its conformance directory matches 3ca1b7b. The updated receiver incorporates the speed and quality changes from a242658. The native Release build reused unchanged CMake objects and rebuilt changed targets. See the seven binary hashes and the eight workload file hashes.

The manifest, verifier constant and checkout instructions agree. Regeneration reproduced both files byte for byte with 91 unique runnable rows from 116 table entries. The row and verifier suites passed 7 and 85 tests respectively, including 183 historical records. The independent [matrix](matrix.json) and [reference](reference.json) each agreed on 456 valid and 455 invalid examples. The [CLI challenges](cli.txt) included a substituted table SNR. The checker rejected it and accepted all 182 valid later failures in the matrix.

## Reproduction

Use a clean checkout of the linked modem as src and the linked workload directory as jobnew. Run in a scratch copy of this directory with the sibling step-review directory available. Use an available CPU in run.sh if logical CPU 1 is unavailable. Compare regenerated row files before testing.

```sh
set -e
sha256sum -c workload.sha256
export MODEM_SRC="$PWD/src"
mkdir -p regen
python3 -IB jobnew/gen_rows.py "$MODEM_SRC" regen/rows.txt
cmp regen/rows.txt jobnew/rows.txt
cmp regen/row_table.tsv jobnew/row_table.tsv
python3 -IB jobnew/test_rows.py
python3 -IB jobnew/test_verify_task.py
python3 -IB ../step-review/matrix.py jobnew src
python3 -IB ../step-review/test_ref.py jobnew src
python3 -IB ../step-review/challenge.py jobnew
bash build.sh
CONF_BUILD="$PWD/build" python3 -IB src/tests/test_conformance_runner.py -v
bash run.sh smoke 110B-C-3200VL-awgn rerun jobnew
bash run.sh knownbad 110B-C-3200VL-awgn rerun jobnew
bash run.sh knownbad 110A-2400L-2f-2ms-5hz rerun jobnew
```

## Native results

All [38 runner tests](runner-tests.txt) passed. Each local attempt used one CPU, 30 seconds of payload, seeds 1/1 and the 512 MiB process-group limit. Each negative control should fail decoding. Its task succeeds when the first such failure is recorded correctly.

| Row | Check | Errors / bits | First failing offset | Peak MiB |
|---|---|---:|---:|---:|
| 110B-C-3200VL-awgn | Smoke | 0 / 96,000 | — | 106.0 |
| 110B-C-3200VL-awgn | Negative control | 62,187 / 96,000 | 10 dB | 127.3 |
| 110A-2400L-2f-2ms-5hz | Negative control | 3,041 / 72,000 | 20 dB | 412.5 |

The serial row has a 30 dB table SNR. The receiver made zero errors at 20 dB and 3,041 at 10 dB against a limit of 72. The runner stopped there. The published checker accepted all three [saved attempts](attempts) on replay. Use the corresponding group and row directory names with seeds 1/1 and pass the a1 directory to verify_task.py.
