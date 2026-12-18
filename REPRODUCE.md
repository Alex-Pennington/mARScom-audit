# Reproduce or verify

Use Linux with Python 3.12, Git, CMake, GNU C++ with C++20 support, taskset, standard build tools and development headers for SQLite3, OpenSSL 3, zlib and Expat. Allow four logical CPUs for the primary runner. The supplementary series used an additional logical CPU. Run in a disposable workspace without station configurations. Only synthetic inputs and localhost services are needed.

## Verify the published evidence

From an empty directory, clone sibling checkouts with these names.

```bash
git clone https://github.com/Alex-Pennington/mARScom-audit.git audit
git clone https://github.com/Alex-Pennington/mARScom-contracts.git contracts
git -C contracts checkout --detach "$(python3 -c 'import json; print(json.load(open("audit/pins.json"))["contracts"])')"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r audit/requirements.txt
python -B contracts/test_contracts.py
python -B audit/test_report.py
python -B audit/report.py audit/baseline
git -C audit diff --exit-code -- baseline/summary.csv
```

## Build and repeat

```bash
git clone https://github.com/Alex-Pennington/greybeard-ale-public.git G
git clone -b feat/appliance-core https://github.com/Alex-Pennington/phoenix_nest_mars.git P
for d in G P; do
  git -C "$d" checkout --detach "$(python -c 'import json,sys; print(json.load(open("audit/pins.json"))[sys.argv[1]])' "$d")"
done
bash audit/build.sh
bash audit/checks.sh
OPENBLAS_NUM_THREADS=1 python -B audit/run.py repeat
python -B audit/report.py repeat
python -B audit/compare.py audit/baseline repeat > comparison.csv
taskset -c 4 python -B audit/transfer.py repeat-link
```

The scripts expect sibling bG, bP and bM build directories. Start with clean source checkouts and new output paths. The build script refuses an existing build tree. For the original measurement, CMake 4.5.1 configured release builds using the checked-out build files. Phoenix used a locally extracted matching SQLite development header and the system shared library. Greybeard defaults to Release. The modem build uses its own release flags. The user may need to choose an available logical CPU instead of 4. The commands above run the supplementary series separately. The published link series overlapped an earlier decoder sweep on separate logical CPUs. See METHOD.md for context.

The checker validates the stored files against recorded digests. It does not authenticate the build host. The comparison tool flags contextual changes on stderr, and leaves a percentage blank if either run had failures. It is for repeat measurements at the same pins. For a new source revision create a separate versioned profile and review comparability before updating the parent index.
