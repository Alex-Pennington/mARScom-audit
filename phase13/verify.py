"""Evaluate the original inbox p95 gate without pooling runs or removing outliers."""
import csv
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from phase8.check import check, require

EVIDENCE = ROOT/'phase13/evidence'
KEY = 'inbox/ACP127-O'


def rows(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


GATES = rows(ROOT/'phase10/report/measurements.csv')
LIMIT = min(float(r['review_above_ms']) for r in GATES
            if (r['scenario'],r['mode'],r['metric'])==('inbox','ACP127-O','p95_ms'))


def p95(values):
    require(len(values)==25 and all(type(v) in (float,int) and math.isfinite(v) and v>0
                                    for v in values),'bad 25-message series')
    return sorted(values)[23]


def series(path,n):
    data = [json.loads(line) for line in path.read_text().splitlines()]
    require(len(data)==n,'missing batch')
    result = []
    for trial in data:
        require(set(trial)=={KEY,'frame_ack/ACP127-Z'}, 'unexpected profile')
        p95(trial['frame_ack/ACP127-Z'])
        result.append(p95(trial[KEY]))
    return result


def gate(values):
    require(max(values)<=LIMIT, 'ACP127-O inbox p95 review required')


def main():
    if sys.argv[1:]:
        live = series(Path(sys.argv[1]),3)
        print('Fresh inbox p95',live,'limit',LIMIT)
        gate(live)
        return
    check(EVIDENCE/'runs')
    native = rows(EVIDENCE/'native.csv')
    require(len(native)==73 and {t['test'] for t in native}==
            {t['test'] for t in rows(ROOT/'phase12/evidence/native.csv')} and
            all(t['result']=='pass' and 0<float(t['seconds'])<math.inf for t in native),
            'native result drift')
    original = json.loads((ROOT/'phase12/evidence/replay/manifest.json').read_text())
    run_ids = {original['run_id']}
    binaries = None
    for run in ['replay','repeat']:
        current = {(r['scenario'],r['mode']):r for r in rows(EVIDENCE/run/'comparison.csv')}
        for g in GATES:
            if g['fail_above_ms']:
                actual = float(current[g['scenario'],g['mode']][g['metric']])
                require(0<actual<=float(g['fail_above_ms']), 'hard loopback regression')
                if actual>float(g['review_above_ms']):
                    print(run,'review',g['scenario'],g['mode'],g['metric'],actual)
        gate([float(current['inbox','ACP127-O']['p95_ms'])])
        new = json.loads((EVIDENCE/run/'manifest.json').read_text())
        require(new['run_id'] not in run_ids and original['binaries']['bP/appliance-core']!=
                new['binaries']['bP/appliance-core'], 'stale release')
        require(binaries is None or binaries==new['binaries'], 'different replay binaries')
        run_ids.add(new['run_id'])
        binaries = new['binaries']
    counts = {}
    for build in ['old','new']:
        case = EVIDENCE/build
        samples = rows(case/'stages.csv')
        require(''.join(r['prec'] for r in samples)=='ZOPR'*25,'invalid precedence sequence')
        for stage in 'admission scheduler mark_sending transport receipt visibility'.split():
            p95([float(r[stage]) for r in samples if r['prec']=='O'])
        for key,n in [('local',3),('hosted',6),('0',3),('2',3)]:
            values = series(case/(key+'.jsonl'),n)
            print(build,key,'p95',values,'median',statistics.median(values))
            if key in ('0','2'):
                counts[build,key] = int((case/(key+'.count')).read_text())
            elif build=='new':
                gate(values)
    for key in ['0','2']:
        require(0<counts['new',key]<counts['old',key],'no reduction in sync calls')


if __name__=='__main__':
    main()
