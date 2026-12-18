"""Check Phase 17 control results and simulated release evidence."""
import csv
import json
import math
from pathlib import Path
import sys

from report import analyze, timing

ROOT = Path(__file__).resolve().parent
E = ROOT / 'evidence'
sys.path.insert(0, str(ROOT.parent))
from phase8.check import check, require


def table(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def replay_gates():
    # The separate 17-profile replay also exercises link, ARQ and SIS outcomes.
    values = {(r['scenario'], r['mode']): r for r in table(E/'replay/comparison.csv')}
    require(len(values) == 17, 'missing network profile')
    reviews = set()
    for gate in table(ROOT.parent/'phase10/report/measurements.csv'):
        pair = gate['scenario'], gate['mode']
        value = values.get(pair, {}).get(gate['metric'])
        if not value:
            continue
        if gate['fail_above_ms']:
            require(float(value) <= float(gate['fail_above_ms']), f'hard limit exceeded {pair}')
        if float(value) > float(gate['review_above_ms']):
            reviews.add('/'.join((*pair, gate['metric'])))
    print('Network replay timing reviews', sorted(reviews))


def verify():
    replay_gates()
    replay = json.loads((E/'replay/manifest.json').read_text())
    old = json.loads((ROOT.parent/'phase16/evidence/replay/manifest.json').read_text())
    require(replay['run_id'] != old['run_id'], 'reused network replay')
    data = json.loads((E/'controls.json').read_text())
    require(data['binary'] == replay['binaries']['bP/appliance-core'] == old['binaries']['bP/appliance-core'],
            'unexpected executable')
    result = analyze(data, controls=True)
    require(result == json.loads((E/'summary.json').read_text()), 'control results differ')
    for name,r in result.items():
        print(name, 'p95 gates passed', sum(r['passed'].values()), '/18', r['passed'])
    independent = E/'independent'
    published = json.loads((independent/'storage-summary.json').read_text())
    decisions = table(independent/'decisions.csv')
    limits = timing.limits()
    keys = {(c, str(b), s) for c in ('cpu','same','separate')
            for b in range(1,7) for s in limits}
    require(len(decisions)==54 and {(d['condition'],d['batch'],d['stage']) for d in decisions}
            == keys, 'incomplete comparison')
    misses = []
    for d in decisions:
        stage, name = d['stage'], d['condition']
        require(float(d['limit_ms']) == limits[stage], 'threshold drift')
        passed = float(d['p95_ms']) <= limits[stage]
        require(d['decision'] == ('pass' if passed else 'review'), 'incorrect decision')
        if not passed:
            misses.append((name,d['batch'],stage))
    for condition in ('cpu','same','separate'):
        for stage in limits:
            total = sum(d['condition']==condition and d['stage']==stage and d['decision']=='pass'
                        for d in decisions)
            require(total==published[condition]['passed'][stage], 'summary drift')
    require(misses==[('cpu','6','inbox')] and (independent/'strict-exit-status.txt').read_text().strip()=='1',
            'independent result drift')
    print('Independent qualification 53/54, strict status 1, CPU-only inbox batch 6')
    native = table(E/'native.csv')
    reference = table(ROOT.parent/'phase16/evidence/native.csv')
    require(len(native) == 73 and sorted(r['test'] for r in native) ==
            sorted(r['test'] for r in reference), 'native test set drift')
    require(all(r['result'] == 'pass' and 0 < float(r['seconds']) < math.inf
                for r in native), 'native test failure')
    check(E/'runs')


if __name__ == '__main__':
    verify()
