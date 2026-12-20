"""Cross-check the Gangleri handoff without copying host files into the repository."""
import hashlib
import json
import statistics
import sys
from pathlib import Path

from verify import lines, require, score

digest = 'ac6d083a3dc06df3f237ff7bdf6309564942cc1c9c878706958bea933ee904d1'
source = '3df7ac21fdf0eaec0224ef0c50a3c11123f226199f1510bf64735b8118610e35'
limits = dict(enqueue=9.309444, inbox=20.819561, frame_ack=27.851160,
              priority_P_enqueue=11.793427, status_median_ms=1.643500, status_p95_ms=1.946039)


def check(folder, *, expected_source=source, expected_digest=digest, idle_io=False):
    path = folder / 'measurements.jsonl'
    require(hashlib.sha256(path.read_bytes()).hexdigest() == expected_source, 'unexpected input')
    rows = lines(path)
    official = score('local', rows, expected_digest, idle_io=idle_io)
    decisions = []
    passes = []
    for i, trial in enumerate(official['trials'], 1):
        batches = rows[(i-1)*32:i*32]
        values = {k: [] for k in limits}
        calls = []
        for b in batches:
            s = b['status']
            require(b['slice_ns'] == 100000 and len(s) == 100, 'slice or sample count')
            calls.extend(s)
            values['status_median_ms'].append(statistics.median(s))
            values['status_p95_ms'].append(sorted(s)[94])
            for key in ('enqueue', 'inbox', 'frame_ack', 'priority_P_enqueue'):
                stage, offset = ('enqueue', 2) if key == 'priority_P_enqueue' else (key, 1)
                samples = b['delivery'][stage][offset::4]
                require(len(samples) == 25, 'priority sample count')
                values[key].append(sorted(samples)[23])
        for mode, result in trial['scores'].items():
            for key, limit in limits.items():
                gate = result['release'][key]
                series = [v for v, b in zip(values[key], batches) if b['probe']['mode'] == mode]
                require(gate['limit'] == limit and gate['values'] == series, key)
        misses = {k: sum(x > limits[k] for x in v) for k, v in values.items()}
        count = sum(misses.values())
        slow = sum(x > limits['status_p95_ms'] for x in calls)
        peak = max(calls)
        require((count, slow, peak) == (trial['batch_misses'], trial['individual_misses'],
                                       trial['peak_status_ms']), 'score mismatch')
        decisions.append(f"local {i} batch misses {count} individual misses {slow} peak ms {peak} "
                         f"steal % {trial['foreground_steal_pct']}")
        passes.append(dict(trial=i, batch_misses=misses, worst_ms={k:max(v) for k,v in values.items()},
                           individual_misses=slow, peak_status_ms=peak, passed=count == slow == 0))
    passed = all(p['passed'] for p in passes)
    decisions.append('Consecutive release qualification ' + ('PASS' if passed else 'FAIL'))
    require((folder / 'decisions.txt').read_text().splitlines() == decisions, 'decisions mismatch')
    return dict(measurements_sha256=expected_source, reported_binary_sha256=expected_digest, limits_ms=limits,
                trials=passes, passed=passed)


if __name__ == '__main__':
    report = check(Path(sys.argv[1]))
    print(json.dumps(report, indent=2))
    sys.exit(0 if report['passed'] else 1)
