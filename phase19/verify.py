"""Verify Phase 19 release evidence. Run the replay verifier first."""
import csv
import json
import math
import sys
from pathlib import Path

from compare import AUDIT, compare, pressure, require, timing
from status import check_status
from phase16.shared import evaluate
from phase8.check import check

E = Path(__file__).resolve().parent/'evidence'


def table(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def replay():
    values = {(r['scenario'], r['mode']): r for r in table(E/'replay/comparison.csv')}
    require(len(values) == 17, 'missing replay profile')
    reviews = []
    for gate in table(AUDIT/'phase10/report/measurements.csv'):
        pair = gate['scenario'], gate['mode']
        value = values.get(pair, {}).get(gate['metric'])
        if not value:
            continue
        if gate['fail_above_ms']:
            require(float(value) <= float(gate['fail_above_ms']), f'hard limit exceeded {pair}')
        if float(value) > float(gate['review_above_ms']):
            reviews.append((*pair, gate['metric']))
    print('Replay timing reviews', reviews)
    return len(reviews)


def verify():
    reviews = replay()
    hashes = {}
    results = {}
    for variant, phase in [('prior', 'phase18'), ('candidate', 'phase19')]:
        binary = json.loads((AUDIT/phase/'evidence/replay/manifest.json').read_text())['binaries']
        hashes[variant] = binary['bP/appliance-core']
        data = json.loads((E/f'{variant}.json').read_text())
        require(data['binary'] == hashes[variant], 'different control binary')
        results[variant] = compare(data)
        require(results[variant] == json.loads((E/f'{variant}-summary.json').read_text()), 'stale summary')
    for name, stats in results['candidate'].items():
        before = results['prior'][name]['station_syncs']['A']
        after = stats['station_syncs']['A']
        print(name, stats['passed'], 'sender syncs', before, after)
        require(sum(stats['passed'].values()) == 18, 'control timing review')
        require(after < before, 'no sender sync reduction')
    rows = [json.loads(line) for line in (E/'shared.jsonl').read_text().splitlines()]
    require(all(r['worker_cpu'] == 1 and r['binary'] == hashes[r['variant']] for r in rows),
            'inconsistent shared comparison')
    evaluate(rows)

    def lines(name):
        return [json.loads(line) for line in (E/(name+'.jsonl')).read_text().splitlines()]

    hosted = lines('hosted')
    require(all(r['worker_cpu'] == 1 for r in hosted), 'wrong hosted workload')
    evaluate(hosted)
    for name in ('busy','admitted'):
        print(name, pressure(lines(name), hashes['candidate']))
    check_status(lines('status-busy'), hashes)
    reviews += check_status(lines('status'), hashes)
    confirmation = json.loads((E/'confirmation.json').read_text())
    require(confirmation['binary'] == hashes['candidate'], 'wrong confirmation binary')
    summary = compare(confirmation)
    require(summary == json.loads((E/'confirmation-summary.json').read_text()), 'stale confirmation')
    for name, stats in summary.items():
        print('confirmation', name, stats['passed'])
        reviews += 18 - sum(stats['passed'].values())
    # Independent end-to-end invocation of the three-part runner after E2E.
    acceptance = E/'acceptance'
    reviews += check_status(lines('acceptance/status'), hashes)
    final = json.loads((acceptance/'controls.json').read_text())
    require(final['binary'] == hashes['candidate'], 'different acceptance binary')
    final_stats = compare(final)
    require(final_stats == json.loads((acceptance/'summary.json').read_text()), 'stale acceptance')
    for name, stats in final_stats.items():
        print('acceptance', name, stats['passed'])
        reviews += 18 - sum(stats['passed'].values())
    last = lines('acceptance/shared')
    require(all(r['worker_cpu'] == 1 and r['binary'] == hashes[r['variant']] for r in last),
            'inconsistent acceptance comparison')
    # Archive a failed strict run. Require the exact published failure to
    # reproduce. The live runner always propagates the timing failure.
    try:
        evaluate(last)
    except ValueError as error:
        if str(error) != 'candidate timing review required':
            raise
    else:
        raise ValueError('missing published timing failure')
    misses = [(index, stage, sorted(row['ms'][stage][1::4])[23])
              for index, row in enumerate(last) if row['variant'] == 'candidate'
              for stage, limit in timing.limits().items()
              if sorted(row['ms'][stage][1::4])[23] > limit]
    require(misses == [(7, 'inbox', 23.183153)], 'different acceptance failures')
    print('Final crossover timing review', misses)
    reviews += len(misses)
    native = table(E/'native.csv')
    reference = table(AUDIT/'phase18/evidence/native.csv')
    require(len(native) == 73 and sorted(r['test'] for r in native) ==
            sorted(r['test'] for r in reference), 'native test set drift')
    require(all(r['result'] == 'pass' and 0 < float(r['seconds']) < math.inf
                for r in native), 'native test failure')
    check(E/'runs')
    print('Timing reviews including replay and confirmation', reviews)
    if '--strict' in sys.argv:
        require(not reviews, 'timing review required')


if __name__ == '__main__':
    verify()
