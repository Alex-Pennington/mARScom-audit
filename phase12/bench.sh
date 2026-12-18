#!/bin/bash
# Run inside a verified assembly. Finish all builds before beginning any timing.
set -euo pipefail
cmake -S mARScom-modem -B bG -DCMAKE_BUILD_TYPE=Release
cmake --build bG --target appc_tx appc_rx -j 3
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bP --target test_audio_levels -j 3
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TMPDIR=/tmp
python3 -B mARScom-audit/phase12/isolate.py . > timing.json
cat timing.json
