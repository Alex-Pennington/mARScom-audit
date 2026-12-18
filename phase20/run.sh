#!/bin/bash
# Run after compiling the pinned release in an isolated disposable workspace.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=${1:?release workspace with bP/appliance-core}
lock=${2:?existing lock directory shared by participating jobs}
out=${3:?new results directory}
scratch=${4:?writable disk scratch directory}
mkdir "$out"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
window() {
    local kind=$1 log=$2
    shift 2
    python3 -B "$here/../phase16/window.py" "$lock" "$kind" "$@" >"$out/$log" 2>"$out/$log.log"
}
window busy build python3 -B "$here/build.py" "$root" "$out/probe"
for mode in trace polls status; do
    target="$out/probe"
    if [[ $mode == status ]]; then target=$root; fi
    window time "$mode.jsonl" taskset -c 0,1 python3 -B "$here/collect.py" "$target" "$mode"
done
window storage controls.json python3 -B "$here/../phase17/storage.py" "$root" "$scratch" --controls-only
python3 -B "$here/fresh.py" "$out" "$root"
