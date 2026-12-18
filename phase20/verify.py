"""Validate archived runs. Strict mode also rejects release timing reviews."""
import csv
import json
import math
import sys
from analyze import ROOT, report, require
from phase8.check import check

E = ROOT/'evidence'


def table(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def verify():
    result = report(E)
    require(result==json.loads((E/'summary.json').read_text()), 'stale trace summary')
    outcomes = {(r['scenario'],r['mode']):r for r in table(E/'replay/comparison.csv')}
    require(len(outcomes)==17 and sum(int(r['passed']) for r in outcomes.values())==418
            and all(int(r['failed'])==0 for r in outcomes.values()), 'incomplete replay')
    reviews = []
    for gate in table(ROOT.parent/'phase10/report/measurements.csv'):
        pair = gate['scenario'],gate['mode']
        value = outcomes.get(pair,{}).get(gate['metric'])
        if not value:
            continue
        if gate['fail_above_ms']:
            require(float(value)<=float(gate['fail_above_ms']), 'hard limit exceeded')
        if float(value)>float(gate['review_above_ms']):
            reviews.append((*pair,gate['metric']))
    print('Replay reviews',reviews)
    misses = len(reviews)
    for key in ('controls','quiet'):
        for condition,v in result[key].items():
            print(key,condition,v['passed'],v['worst_p95'])
            misses += 18-sum(v['passed'].values())
    for key in ('status-busy','status'):
        for kind,v in result[key].items():
            print(key,kind,v)
            if kind.endswith('-fresh'):
                misses += v['reviews']
    native = table(E/'native.csv')
    reference = table(ROOT.parent/'phase19/evidence/native.csv')
    require(len(native)==73 and sorted(r['test'] for r in native)==sorted(r['test'] for r in reference),
            'native test set changed')
    require(all(r['result']=='pass' and 0<float(r['seconds'])<math.inf for r in native),'native failure')
    check(E/'runs')
    print('Replay reviews, missed storage gates and fresh status batches for review',misses)
    if '--strict' in sys.argv:
        require(misses==0, 'timing review required')


if __name__ == '__main__':
    verify()
