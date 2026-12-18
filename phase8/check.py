"""Reject incomplete or mixed controller evidence, including a skipped browser case."""
import csv
import json
import math
from pathlib import Path
import sys


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def positive(t):
    return type(t) in (float, int) and math.isfinite(t) and t > 0


def native(reference):
    with reference.open() as src:
        before = list(csv.DictReader(src))
    with Path(__file__).with_name('native.csv').open() as src:
        after = list(csv.DictReader(src))
    require(len(after) == len(before) == 73, 'missing native tests')
    require(sorted((r['test'], r['result']) for r in before) ==
            sorted((r['name'], r['result']) for r in after) and
            all(r['result'] == 'pass' for r in after), 'native result drift')


def collect(root, refusal):
    # Exclude browser traces, workstation paths, messages and private fixture state.
    cases = []
    for file in (refusal, *(root/name/'report.json' for name in ('pair', 'relay', 'traffic'))):
        report = json.loads(file.read_text())
        require(not report['errors'], 'browser infrastructure errors')
        for suite in report['suites']:
            for spec in suite['specs']:
                for test in spec['tests']:
                    require(len(test['results']) == 1, 'unexpected retry')
                    run = test['results'][0]
                    cases.append(dict(title=spec['title'], status=run['status'], ms=run['duration'],
                                      steps=run.get('steps', [])))
    (root/'browser.json').write_text(json.dumps(cases, indent=2)+'\n')


def check(root):
    cases = json.loads((root/'browser.json').read_text())
    titles = ['no controller blocks', 'T1: the round trip both ways', 'T1: a kiosk standing grant',
              'T1: standing routing', 'protected traffic on simulated radios']
    require(len(cases) == len(titles), 'missing browser cases')
    for case, title in zip(cases, titles):
        require(case['title'].startswith(title) and case['status'] == 'passed' and
                positive(case['ms']), f'{title}: did not pass')
    steps = cases[-1]['steps']
    require([step['title'] for step in steps] == [
        'Release held tape part', 'Request the part and resend by request ID',
        'Send again from inbox', 'Submit CARD_SEND'
    ] and all(positive(step['duration']) for step in steps), 'missing traffic steps')

    for case, count in [('pair', 2), ('relay', 1), ('traffic', 1)]:
        data = json.loads((root/case/'summary.json').read_text())
        require(data['case'] == case and data['passed'] == count, f'{case}: incomplete')
        require(positive(data['elapsed_ms']), f'{case}: invalid timing')
        keys = data['keys']
        require(all(k['service'] == 'afmars' and k['channel'] == 'QAF2' and
                    positive(k['seconds']) for k in keys), f'{case}: key metadata')
        if case == 'relay':
            require({k['standing'] for k in keys} == {'machine', 'routing', 'auto_qsl', 'ale'},
                    'wrong automatic grants')
        else:
            require(len(keys) >= (2 if case == 'pair' else 3) and
                    all(k['standing'] is None for k in keys), f'{case}: missing operator keys')
        if case == 'pair':
            steps = data['steps']
            require(len(steps) == 20 and all(s['ok'] is True and
                    (positive(s['ms']) or s['ms'] == 0) for s in steps), 'bad walk')
            for leg in (1, 2):
                labels = [s['name'].split(': ', 1)[1] for s in steps
                          if s['name'].startswith(f'leg {leg}: ')]
                require(len(set(labels)) == 10 and labels[2] == 'A sends to B' and
                        labels[7] == 'B sends the receipt' and
                        labels[-1] == "A's outbox shows the receipt", 'incomplete leg')
        print(f"{case}: {count} passed, {len(keys)} station A key events")


if __name__ == '__main__':
    root = Path(sys.argv[1])
    native(Path(sys.argv[2]))
    if len(sys.argv) == 4:
        collect(root, Path(sys.argv[3]))
    check(root)
