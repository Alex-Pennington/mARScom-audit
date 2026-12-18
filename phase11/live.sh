#!/bin/bash
# Run from the assembled workspace, after the Phase 10 build and checks.
set -euo pipefail
runner=mARScom-audit/phase11
out=evidence/extension
mkdir "$out"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
cmake --build bM --target hfchansim -j "${JOBS:-2}"
python3 -IB "$runner/deploy.py" pair/G
python3 -B "$runner/modules.py" . > "$out/scopes.csv"
bash "$runner/legacy.sh" phoenix_nest_mars > "$out/legacy.csv"
python3 -IB "$runner/directions.py" pair/G/tests bG arq > "$out/directional.jsonl"
python3 -IB "$runner/directions.py" pair/G/tests bG ale > "$out/ale.jsonl"
python3 -B "$runner/voice_transport.py" . > "$out/voice.jsonl"
python3 -B "$runner/resolution.py" . > "$out/resolution.csv"
python3 -B "$runner/evaluate.py" . "$out" report/extension --live
