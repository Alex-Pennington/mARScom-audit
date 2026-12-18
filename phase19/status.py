"""Reproduce only the 100 pre-send status requests from each fresh pair."""
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import sys

from compare import AUDIT, require, timing
import pairs


def collect(prior, candidate):
    require(len(os.sched_getaffinity(0)) == 2, 'pin to two CPUs')
    for name in timing.ORDER * 3:
        root = Path(prior if name == 'prior' else candidate).resolve()
        values = []

        def record(stage, mode, trial, elapsed, ok, **extra):
            require(ok and stage == 'status' and trial == len(values)+1, 'unexpected request')
            values.append(round(elapsed*1000, 6))

        pairs.phoenix(root, None, False, record, 0)
        binary = hashlib.sha256((root/'bP/appliance-core').read_bytes()).hexdigest()
        print(json.dumps(dict(variant=name, binary=binary, ms=values)), flush=True)


def check_status(rows, hashes):
    require([r['variant'] for r in rows] == timing.ORDER*3, 'missing status comparison')
    with (AUDIT/'phase10/report/measurements.csv').open() as src:
        limits = {r['metric']: float(r['review_above_ms']) for r in csv.DictReader(src)
                  if (r['scenario'], r['mode']) == ('status', 'loopback')}
    reviews = 0
    for r in rows:
        v = sorted(r['ms'])
        require(r['binary'] == hashes[r['variant']] and len(v)==100 and
                all(math.isfinite(x) and x>0 for x in v), 'invalid status sample')
        stats = dict(median_ms=statistics.median(v), p95_ms=v[94])
        flags = [k for k in stats if stats[k] > limits[k]]
        print(r['variant'], stats, flags)
        if r['variant']=='candidate':
            reviews += len(flags)
    return reviews


if __name__ == '__main__':
    if sys.argv[1] == '--check':
        rows = [json.loads(line) for line in Path(sys.argv[2]).read_text().splitlines()]
        hashes = {name: hashlib.sha256((Path(root)/'bP/appliance-core').read_bytes()).hexdigest()
                  for name, root in zip(('prior', 'candidate'), sys.argv[3:])}
        require(hashes['prior'] != hashes['candidate'], 'same binary')
        sys.exit(int(bool(check_status(rows, hashes))))
    else:
        collect(*sys.argv[1:])
