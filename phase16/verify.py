"""Check Phase 16 release evidence, or gate the candidate from a live run."""
import csv
import json
import math
from pathlib import Path
import sys

from shared import timing, evaluate

ROOT = Path(__file__).resolve().parent
E = ROOT / 'evidence'
sys.path.insert(0, str(ROOT.parent))
from phase8.check import check, require


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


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
    evaluate(rows(E/'hosted.jsonl'))
    prior, current = [int((E/(v+'.count')).read_text()) for v in ('prior', 'candidate')]
    require(0 < current < prior, 'expected fewer fdatasync calls')
    print('fdatasync calls', prior, current)
    replay = json.loads((E/'replay/manifest.json').read_text())
    old = json.loads((ROOT.parent/'phase15/evidence/replay/manifest.json').read_text())
    require(replay['run_id'] != old['run_id'], 'reused replay')
    binaries = dict(prior=old['binaries']['bP/appliance-core'],
                    candidate=replay['binaries']['bP/appliance-core'])
    for variant in binaries:
        probe = table(E/(variant+'-pressure.csv'))
        require([(r['prec'], r['stage']) for r in probe] ==
                [(p, s) for p in 'ZOPR'*25 for s in timing.STAGES], 'incomplete probe')
        for row in probe:
            require(0 <= float(row['longest_sync_ms']) <= float(row['elapsed_ms']) < math.inf
                    and 0 <= float(row['runnable_in_sync_ms']) < math.inf
                    and int(row['syncs']) >= 0 and int(row['cgroup_throttles']) >= 0,
                    'invalid pressure sample')
        ack = [r for r in probe if r['stage'] == 'frame_ack']
        throttled = [r for r in ack if int(r['cgroup_throttles']) > 0]
        threshold = timing.limits()['frame_ack']
        print(variant, 'ACKs overlapping quota throttling', len(throttled),
              'of which above O limit',
              sum(float(r['elapsed_ms']) > threshold for r in throttled))
    for name, gate in [('shared', timing.evaluate), ('bounded', evaluate), ('placed', evaluate)]:
        local = rows(E/(name+'.jsonl'))
        require(all(r['binary'] == binaries[r['variant']] for r in local), 'wrong local binaries')
        if name != 'shared':
            cpu = 2 if name == 'placed' else 1
            require(all(r.get('worker_cpu', 1) == cpu for r in local), 'wrong competitor CPU')
            window = json.loads((E/(name+'-window.json')).read_text())
            require(window['exit_code'] == 0 and window['cpu_capacity'] >= 2
                    and window['throttles'] >= 0, 'incomplete capacity record')
        print('Local diagnostic', name)
        try:
            gate(local)
        except ValueError as e:
            if str(e) != 'candidate timing review required':
                raise
            print(name, 'timing review required')
    native = table(E/'native.csv')
    reference = table(ROOT.parent/'phase15/evidence/native.csv')
    require(len(native) == 73 and sorted(r['test'] for r in native) ==
            sorted(r['test'] for r in reference), 'native test set drift')
    require(all(r['result'] == 'pass' and 0 < float(r['seconds']) < math.inf
                for r in native), 'native test failure')
    check(E/'runs')


if __name__ == '__main__':
    verify()
