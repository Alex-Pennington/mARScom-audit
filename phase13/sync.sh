#!/bin/bash
# Linux diagnostic only. Run on each disposable, built stack.
set -euo pipefail
stack=$(realpath "$1")
out=${2:?new evidence directory}
mkdir "$out"
tmp=$(mktemp -d)
trap 'rm -f "$tmp"/{0,2}.trace; rmdir "$tmp"' EXIT
for delay in 0 2; do
    args=()
    if [[ $delay == 2 ]]; then args=(-e inject=fdatasync:delay_exit=2ms); fi
    taskset -c "${CPUS:-0,1}" strace --seccomp-bpf -f -qq -T -e trace=fdatasync \
        "${args[@]}" -o "$tmp/$delay.trace" python3 -B "$stack/mARScom-audit/phase12/tails.py" \
        "$stack" > "$out/$delay.jsonl"
    grep -c 'fdatasync(' "$tmp/$delay.trace" > "$out/$delay.count"
done
