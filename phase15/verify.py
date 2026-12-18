"""Check Phase 15 release evidence, or gate the candidate from a live run."""
import csv
import json
import math
from pathlib import Path
import sys

import timing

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
    timing.evaluate(rows(E/'hosted.jsonl'))
    prior, current = [int((E/(v+'.count')).read_text()) for v in ('prior', 'candidate')]
    require(0 < current < prior, 'expected fewer fdatasync calls')
    print('fdatasync calls', prior, current)
    replay = json.loads((E/'replay/manifest.json').read_text())
    old = json.loads((ROOT.parent/'phase14/evidence/idle/manifest.json').read_text())
    require(replay['run_id'] != old['run_id'], 'reused replay')
    binaries = dict(prior=old['binaries']['bP/appliance-core'],
                    candidate=replay['binaries']['bP/appliance-core'])
    local = rows(E/'shared.jsonl')
    require(all(r['binary'] == binaries[r['variant']] for r in local), 'wrong local binaries')
    print('Shared-host diagnostic, separate from the dedicated gate')
    try:
        timing.evaluate(local)
    except ValueError as e:
        if str(e) != 'candidate timing review required':
            raise
        print('Shared-host timing review required')
    native = table(E/'native.csv')
    reference = table(ROOT.parent/'phase14/evidence/native.csv')
    require(len(native) == 73 and sorted(r['test'] for r in native) ==
            sorted(r['test'] for r in reference), 'native test set drift')
    require(all(r['result'] == 'pass' and 0 < float(r['seconds']) < math.inf
                for r in native), 'native test failure')
    check(E/'runs')


if __name__ == '__main__':
    verify()
