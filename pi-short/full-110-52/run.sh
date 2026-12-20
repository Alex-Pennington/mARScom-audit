set -eu
export TMPDIR=$PWD CONF_SCRATCH=$PWD
group=$1
row=$2
att="$PWD/$3/$group/$row/d1c1/a1"
checker=$4
mkdir -p "$(dirname "$att")"
mkdir "$att" "$att/records"
rc=0
if [[ $group == knownbad ]]; then kind=known-bad; else kind=zero; fi
taskset -c 1 python3 -IB src/conformance/run_line.py "$row" --build "$PWD/build" --out "$att/records" --work "$att/work" --max-rss-mb 512 --data-seed 1 --chan-seed 1 --seconds 30 --precheck "$kind" >"$att/task.log" 2>&1 || rc=$?
echo "$rc" >"$att/exit"
tail -2 "$att/task.log"
python3 -IB "$checker/verify_task.py" --group "$group" --row "$row" --data-seed 1 --chan-seed 1 --attempt-dir "$att"
