"""Check loopback timing against the frozen Phase 1 medians and nearest-rank tails.

Run the network replay verifier first to validate the underlying samples.
"""
import csv
import json
import math
from pathlib import Path
import statistics
import sys


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def rows(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def timings(root):
    required = {(event, 'ACP127-' + prec) for prec in 'ZOPR' for event in ('inbox', 'frame_ack')}
    def load(path):
        data = [r for r in rows(path) if (r['scenario'], r['mode']) in required]
        result = {(r['scenario'], r['mode']): r for r in data}
        require(len(data) == len(required) and result.keys() == required, f'Incomplete coverage in {path}')
        return result
    audit = Path(__file__).resolve().parents[1]
    baseline = load(audit/'baseline/summary.csv')
    previous = load(audit/'phase8/repeat/comparison.csv')
    for control in ('control.csv', 'reference.csv'):
        for key, before in load(root/control).items():
            values = json.loads(before['trials_ms'])
            require(len(values) == int(before['passed']) == 25 and
                    all(math.isfinite(v) and v > 0 for v in values), f'{key}: control')
            require(round(statistics.median(values), 4) == float(before['median_ms']) and
                    sorted(values)[23] == float(before['p95_ms']), f'{key}: stale control')
    builds = []
    for name in ('replay', 'repeat'):
        run = root/name
        builds.append(json.loads((run/'manifest.json').read_text())['binaries'])
        data = load(run/'comparison.csv')
        for key, r in sorted(data.items()):
            require(int(r['passed']) == 25 and int(r['failed']) == 0, f'{key}: outcomes')
            for metric in ('median_ms', 'p95_ms'):
                value = float(r[metric])
                limits = [float(t[key][metric]) for t in (baseline, previous)]
                require(0 < value <= min(limits), f'{name} {key} {metric}: {value} exceeds {limits}')
        print(f'{name}: inbox and ACK medians and p95 within both references for Z/O/P/R')
    require(builds[0] == builds[1], 'replays used different binaries')
    require(json.loads((root/'replay/manifest.json').read_text())['run_id'] !=
            json.loads((root/'repeat/manifest.json').read_text())['run_id'], 'duplicate replay')
    for name in ('control', 'candidate'):
        data = rows(root/f'{name}-offsets.csv')
        require(len(data) == 25 and {(int(r['round']), int(r['delay_ms'])) for r in data} ==
                {(n, delay) for n in range(1, 6) for delay in range(0, 100, 20)}, 'missing offset trial')
        for r in data:
            require(0 < float(r['enqueue_ms']) <= float(r['inbox_ms']) <= float(r['ack_ms']) < 5000,
                    'invalid offset timing')


if __name__ == '__main__':
    if len(sys.argv) == 3:
        expected = rows(Path(sys.argv[2]))
        observed = rows(Path(__file__).with_name('native.csv'))
        require(len(expected) == len(observed) == 73 and
                sorted(r['test'] for r in expected) == sorted(r['name'] for r in observed) and
                all(r['result'] == 'pass' for r in expected + observed), 'native test drift')
        print('73 native results match Apps')
    timings(Path(sys.argv[1]))
