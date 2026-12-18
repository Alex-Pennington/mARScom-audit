"""Network #6. Measure all precedences in the original direct loopback fixture."""
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import sys

AUDIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AUDIT))
import pairs

STAGES = ('enqueue', 'inbox', 'frame_ack')
ORDER = ['prior', 'candidate', 'candidate', 'prior']


def limits():
    with (AUDIT/'phase10/report/measurements.csv').open() as src:
        rows = list(csv.DictReader(src))
    return {s: min(float(r['review_above_ms']) for r in rows
                   if (r['scenario'], r['mode'], r['metric']) == (s, 'ACP127-O', 'p95_ms'))
            for s in STAGES}


def collect(root, variant):
    digest = hashlib.sha256((root/'bP/appliance-core').read_bytes()).hexdigest()
    for _ in range(3):
        values = {s: [] for s in STAGES}
        def record(event, mode, trial, elapsed, ok, **extra):
            if not ok:
                raise ValueError((event, mode, trial))
            if event == 'status':
                return
            j = len(values[event])
            if (trial, mode) != (1+j//4, 'ACP127-'+'ZOPR'[j%4]):
                raise ValueError('unexpected precedence or trial')
            values[event].append(round(elapsed*1000, 6))
        pairs.phoenix(root, None, False, record, 25)
        print(json.dumps(dict(variant=variant, binary=digest, ms=values),
                         separators=(',', ':')), flush=True)


def evaluate(rows):
    if [r['variant'] for r in rows] != [v for v in ORDER for _ in range(3)]:
        raise ValueError('missing or reordered batches')
    hashes = {}
    gate = limits()
    results = {}
    for row in rows:
        name, digest, values = row['variant'], row['binary'], row['ms']
        if len(bytes.fromhex(digest)) != 32 or hashes.setdefault(name, digest) != digest:
            raise ValueError('inconsistent binary')
        if set(values) != set(STAGES) or any(len(v) != 100 for v in values.values()):
            raise ValueError('incomplete batch')
        for e, i, a in zip(*(values[s] for s in STAGES)):
            if not (0 < e <= i <= a and math.isfinite(a)):
                raise ValueError('invalid end-to-end timing')
        for stage in STAGES:
            # O is second in ZOPR. Nearest rank 24 of 25, independently per batch.
            results.setdefault((name, stage), []).append(sorted(values[stage][1::4])[23])
    if len(set(hashes.values())) != 2:
        raise ValueError('same executable on both sides')
    for (name, stage), data in results.items():
        print(name, stage, data, 'median', statistics.median(data), 'limit', gate[stage])
    if any(max(results['candidate', s]) > gate[s] for s in STAGES):
        raise ValueError('candidate timing review required')
    return results


if __name__ == '__main__':
    if sys.argv[1] == 'collect':
        if len(os.sched_getaffinity(0)) != 2:
            raise SystemExit('pin to two CPUs')
        collect(Path(sys.argv[2]).resolve(), sys.argv[3])
    else:
        evaluate([json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()])
