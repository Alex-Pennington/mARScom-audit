"""Check Phase 18 inbox results and simulated release evidence."""
import csv
import json
import math
from pathlib import Path
import sys



ROOT = Path(__file__).resolve().parent
E = ROOT / 'evidence'
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT.parent/'phase17'))
from report import analyze
from phase16.shared import evaluate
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


def read_lines(name):
    return [json.loads(line) for line in (E/name).read_text().splitlines()]


def inspect(variant, scans, paced=False):
    counts = []
    for row in scans:
        inbox = row['inbox']
        require(len(inbox)==100 and inbox[0][0]==0 and
                all(0<=a<b<math.inf for a,b in inbox), 'bad request intervals')
        require(all(x[1]<=y[0] for x,y in zip(inbox,inbox[1:])), 'overlapping requests')
        for field in ('db','claims','claim_syncs'):
            require(all(0<=a<=b<math.inf for a,b in row[field]), 'bad trace')
        n = len(row['claim_syncs'])
        if paced:
            require(row['claims'], 'paced scan did not run')
            require(bool(n)==(variant=='prior'), 'unexpected claim sync count')
        counts.append(n)
    require(any(r['claims'] for r in scans), 'no BBS activity')
    require(bool(sum(counts))==(variant=='prior'), 'unexpected in-claim flushes')
    print('paced' if paced else 'hosted', variant, 'individual claim syncs', counts)


def positions(name, batches):
    # Compare the preselected Phase 17 window with all 25 O trials.
    peaks = []
    for values in batches:
        ranked = sorted((v,i+1) for i,v in enumerate(values['inbox'][1::4]))
        require(len(ranked)==25, 'missing O trials')
        peaks.extend(i for _,i in ranked[-2:])
    require(len(peaks)==12, 'need six batches')
    print(name, 'inbox ranks 24 and 25 in trials 16–22', sum(16<=i<=22 for i in peaks), '/12')


def verify():
    replay_gates()
    replay = json.loads((E/'replay/manifest.json').read_text())
    old = json.loads((ROOT.parent/'phase17/evidence/replay/manifest.json').read_text())
    require(replay['run_id'] != old['run_id'], 'reused network replay')
    data = json.loads((E/'controls.json').read_text())
    require(data['binary'] == replay['binaries']['bP/appliance-core'] != old['binaries']['bP/appliance-core'],
            'unexpected executable')
    result = analyze(data, controls=True)
    require(result == json.loads((E/'summary.json').read_text()), 'control results differ')
    for name,r in result.items():
        print(name, 'p95 gates passed', sum(r['passed'].values()), '/18', r['passed'])
        positions(name, [b for row in data['rows'] if row['condition']==name
                         for b in row.get('batches',[])])
    hosted = read_lines('hosted.jsonl')
    evaluate(hosted)
    for v in ('prior','candidate'):
        positions(v, [r['ms'] for r in hosted if r['variant']==v])
        scans = read_lines(v+'.scan')
        require([r['delay'] for r in scans] == [0,.4,.65,0], 'missing hosted offset')
        inspect(v, scans)
    paced = read_lines('paced.jsonl')
    require([(r['delay'], r['variant']) for r in paced] ==
            [(d,v) for d in (0,.4) for v in ('prior','candidate','candidate','prior')],
            'incomplete or reordered matched pairs')
    for v in ('prior','candidate'):
        inspect(v, [r for r in paced if r['variant']==v], True)
    native = table(E/'native.csv')
    reference = table(ROOT.parent/'phase17/evidence/native.csv')
    require(len(native) == 73 and sorted(r['test'] for r in native) ==
            sorted(r['test'] for r in reference), 'native test set drift')
    require(all(r['result'] == 'pass' and 0 < float(r['seconds']) < math.inf
                for r in native), 'native test failure')
    check(E/'runs')


if __name__ == '__main__':
    verify()
