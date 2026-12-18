#!/bin/bash
# Run once per output directory. Unrelated jobs should use window.py busy
# on the same lock directory. Keep raw measurements even on a gate failure.
set -euo pipefail
audit=$(cd "$(dirname "$0")/.." && pwd)
lock=${1:?common lock directory}
prior=${2:?built Phase 18 workspace}
candidate=${3:?built Phase 19 workspace}
out=${4:?new results directory}
db=${5:?durable scratch directory}
mkdir "$out"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
run() {
    local mode=$1 file=$2
    shift 2
    python3 -B "$audit/phase16/window.py" "$lock" "$mode" "$@" >"$out/$file" 2>"$out/$file.log"
}
run time status.jsonl taskset -c 0,1 python3 -B "$audit/phase19/status.py" "$prior" "$candidate"
run time shared.jsonl python3 -B "$audit/phase16/shared.py" "$prior" "$candidate" 1
run storage controls.json python3 -B "$audit/phase17/storage.py" "$candidate" "$db" --controls-only
rc=0
python3 -B "$audit/phase19/compare.py" "$out/controls.json" --strict >"$out/summary.json" || rc=1
python3 -B "$audit/phase16/shared.py" "$out/shared.jsonl" || rc=1
python3 -B "$audit/phase19/status.py" --check "$out/status.jsonl" "$prior" "$candidate" || rc=1
exit "$rc"
