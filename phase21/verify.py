"""Validate archived runs. Strict mode also rejects release timing reviews."""
import csv
import json
import math
import sys
from results import ROOT, report, require
from phase8.check import check

E = ROOT/'evidence'


def table(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def verify():
    result = report(E)
    require(result==json.loads((E/'summary.json').read_text()), 'stale Phase 21 summary')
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
    for name,v in result['storage'].items():
        print('Storage',name,v['passed'],v['worst_p95'])
        misses += 18-sum(v['passed'].values())
    for key in ('shared','hosted','busy','status','hosted_status'):
        for variant, metrics in result[key].items():
            for stage, v in metrics.items():
                print(key,variant,stage,v['passed'],'/6',v['median'],v['worst'])
                if variant=='candidate':
                    misses += 6-v['passed']
    for key in ('stress','trace'):
        before,after = (result[key][v] for v in ('prior','candidate'))
        print(key,'poll sleeps',before['sleeps'],after['sleeps'],'guard entries',before['locks'],after['locks'])
        require(after['locks']<before['locks'] and after['sleeps']<before['sleeps'],
                'expected fewer polls and measured lock acquisitions')
    native = table(E/'native.csv')
    reference = table(ROOT.parent/'phase20/evidence/native.csv')
    require(len(native)==73 and sorted(r['test'] for r in native)==sorted(r['test'] for r in reference),
            'native test set changed')
    require(all(r['result']=='pass' and 0<float(r['seconds'])<math.inf for r in native),'native failure')
    check(E/'runs')
    print('Candidate timing reviews across replay, storage, crossovers and status',misses)
    if '--strict' in sys.argv:
        require(misses==0, 'timing review required')


if __name__ == '__main__':
    verify()
