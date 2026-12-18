"""Reconcile each Phase 10 review and gap against its original identity."""
from collections import Counter, defaultdict
import csv
import json
import math
import os
from pathlib import Path
import statistics
import sys

from confirm import MODES, NATIVE
from recheck import ROOT, flagged
from phase8.check import check as browser
from report import read, require

HERE = Path(__file__).resolve().parent
BASE = ROOT/'phase10/report'


def rows(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def save(path, data):
    with path.open('w') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(data[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(data)


def positive(v):
    require(type(v) in (int,float) and math.isfinite(v) and v>0, 'bad elapsed time')
    return v


def samples(path, modes, n):
    values = defaultdict(list)
    for line in path.read_text().splitlines():
        mode, trial, elapsed = json.loads(line)
        require(trial == len(values[mode])+1, 'trial numbering')
        values[mode].append(positive(elapsed))
    require(values.keys()==set(modes) and all(len(v)==n for v in values.values()), f'incomplete {path}')
    return {key:statistics.median(v) for key,v in values.items()}


def reviews(src):
    cases = rows(src/'native.csv')
    require(len(cases)==73 and {c['test'] for c in cases}==
            {c['name'] for c in rows(ROOT/'phase9/native.csv')} and
            all(c['result']=='pass' and positive(float(c['seconds'])) for c in cases),
            'missing native result')
    proof = read(src/'integration.json')
    require(proof['fake_station_tests']==171 and proof['contracts']=='pass' and proof['queue_tests']==4
            and all(proof[run]['steps']==20 and proof[run]['schema_checked_calls']>0
                    for run in ('host1','host2','host3')), 'incomplete integration evidence')
    flags = flagged()
    require(len(flags)==92, 'review selection drift')
    results = {}
    for scenario,n in [('ctest',1), ('decode',3)]:
        keys = [r['mode'] for r in flags if r['scenario']==scenario]
        results[scenario] = samples(src/(scenario+'.jsonl'),keys,n)
    checks = samples(src/'confirm.jsonl',list(MODES)+['native/'+v for v in NATIVE],5)
    for folder in ['runs','final']:
        browser(src/folder)
    def walk(folder):
        return {s['name']:s['ms'] for s in read(src/folder/'pair/summary.json')['steps']}
    results['walk'] = walk('runs')
    checks.update(walk('final'))
    old = next(r for r in rows(src/'loopback.csv') if r['scenario']=='frame_ack' and r['mode']=='ACP127-O')
    trials = json.loads(old['trials_ms'])
    require(len(trials)==25 and all(positive(x) for x in trials), 'control ACK')
    results['frame_ack'] = {'ACP127-O': sorted(trials)[23]}
    replay = {(r['scenario'],r['mode']):r for r in rows(src/'replay/comparison.csv')}
    checks['ACP127-O'] = float(replay['frame_ack','ACP127-O']['p95_ms'])
    for gate in rows(BASE/'measurements.csv'):
        if gate['fail_above_ms']:
            value = float(replay[gate['scenario'],gate['mode']][gate['metric']])
            require(positive(value)<=float(gate['fail_above_ms']), 'loopback ceiling exceeded')
    report = []
    for r in flags:
        name, mode = r['scenario'], r['mode']
        first = positive(results[name][mode])
        extra = checks.get(mode)
        limit = float(r['review_above_ms'])
        status = 'reproduced' if first>limit else 'cleared'
        if extra is not None:
            if (positive(extra)>limit) != (first>limit):
                status = 'variable'
        report.append(dict(group=r['group'], scenario=name, mode=mode, metric=r['metric'],
                           original_ms=r['baseline_ms'], phase10_ms=r['current_ms'],
                           limit_ms=limit, repeat_ms=first, follow_up_ms=extra, result=status))
    return report


def gaps(stack, src):
    inventory = [r for r in rows(BASE/'coverage.csv') if r['evidence']=='gap']
    require(Counter(r['table'] for r in inventory)=={'groups':6,'modules':16,'modes':38}, 'gap list')
    evidence = {}

    def add(table, entry, kind, scope, elapsed, operations=1):
        key = table, entry
        require(key not in evidence and operations>0, f'duplicate or empty {key}')
        if elapsed is not None:
            positive(elapsed)
        evidence[key] = dict(scope=kind, probe=scope, operations=operations, ms=elapsed)

    for r in rows(src/'scopes.csv'):
        add('modules',r['module'],'offline',r['probe'],float(r['ms']),int(r['operations']))
    descriptions = dict(CP='V3 XML message construction',FORMAT='Baudot round trip',
                        QUEUE='enqueue and dequeue',MAP='roster hit and miss',
                        ADAPTER='modem object lifecycle')
    with (src/'legacy.csv').open() as f:
        for group, elapsed in csv.reader(f):
            add('modules',f'P / {group} / legacy','Qt component',descriptions[group],float(elapsed),1000)
    channel = []
    for file, count, label in [('directional',24,'ARQ submission to confirm, simulated bursts'),
                               ('ale',6,'audio link or follow-on negotiation'),
                               ('voice',6,'SIS indication, framed voice')]:
        lines = (src/f'{file}.jsonl').read_text().splitlines()
        require(len(lines)==count, f'incomplete {file}')
        for line in lines:
            mode,way,elapsed,*codec = json.loads(line)
            detail = label
            if file=='voice':
                require(len(codec)==1 and type(codec[0]) is bool, 'codec status')
                detail += ' (codec verified)' if codec[0] else ' (synthetic frames only)'
                channel.append(elapsed)
            add('modes',mode+' / '+way,'simulated',detail,elapsed)
    add('modules','G / SIM / station','channel path','median SIS far indication across voice clips',
        statistics.median(channel),len(channel))
    wide = [json.loads(line) for line in (stack/'G/docs/mode-table.jsonl').read_text().splitlines()
            if json.loads(line)['mode']=='110D >3 kHz']
    for row in wide:
        require(row['result']=='NOT APPLICABLE', 'wideband status changed')
        add('modes',row['mode']+' / '+row['direction'],'not applicable','outside 3 kHz profile',None)
    for group in ('SIM','PROP','CP','MAP','OPS','AUDIT'):
        scoped = [k for t,k in evidence if t=='modules' and k.split(' / ')[1]==group]
        add('groups',group,'see modules',' | '.join(sorted(scoped)),None,len(scoped))
    require(evidence.keys()=={(r['table'],r['entry']) for r in inventory},'coverage drift')
    return [dict(table=r['table'],entry=r['entry'],group=r['group'],layer=r['layer'],
                 **evidence[r['table'],r['entry']]) for r in inventory]


def compare_gaps(current, reference):
    def index(table):
        indexed = {(r['table'],r['entry']):r for r in table}
        require(len(indexed)==len(table)==60, 'gap count')
        return indexed
    old, new = index(reference), index(current)
    require(old.keys()==new.keys(), 'mismatched gap identifiers')
    decisions = []
    for key, row in new.items():
        base = old[key]
        require(row['operations']==base['operations'], 'changed workload')
        if row['ms'] is None:
            decision = row['scope']
        elif row['probe'] != base['probe']:
            decision = 'changed context'
        else:
            decision = 'review' if row['ms'] > base['ms']*1.25+1 else 'pass'
        decisions.append(dict(row, baseline_ms=base['ms'], decision=decision))
    return decisions


def inventory(source, data):
    extension = {(r['table'],r['entry']):r for r in data}
    catalog = []
    for r in rows(source/'coverage.csv'):
        ext = extension.get((r['table'],r['entry']))
        require(bool(ext)==(r['evidence']=='gap'), 'baseline scope changed')
        catalog.append(dict(table=r['table'],entry=r['entry'],group=r['group'],layer=r['layer'],
                            scope=ext['scope'] if ext else r['evidence'],
                            probes=ext['probe'] if ext else r['scenarios'],
                            source='extension' if ext else 'base', question=r['question']))
    require(len(catalog)==410,'inventory incomplete')
    return catalog


def resolution_rows(src, live):
    from resolution import selection
    old = selection()
    values = rows(src/'resolution.csv')
    times = {r['mode']:positive(float(r['ms'])) for r in values}
    require(len(old)==9 and len(values)==len(times)==8 and
            set(times)=={r['mode'] for r in old if r['scenario']=='ctest'},'resolution selection')
    base = {r['mode']:positive(float(r['ms'])) for r in rows(HERE/'evidence/resolution.csv')}
    result = []
    for r in old:
        mode = r['mode']
        ms = times.get(mode)
        if ms is None:
            require(mode=="leg 2: each station in the other's book",'unexpected browser step')
            decision = 'setup skipped by design'
        elif live:
            decision = 'review' if ms>base[mode]*1.25+1 else 'pass'
        else:
            decision = 'first reference'
        result.append(dict(mode=mode, historical_ms=r['baseline_ms'],
                           reference_ms=base.get(mode),ms=ms,decision=decision))
    return result


def audio_control(src):
    data = rows(src/'audio.csv')
    require([(int(r['round']),r['build']) for r in data]==
            [(i,b) for i in range(1,11) for b in
             (('before','after') if i%2 else ('after','before'))], 'paired run order')
    return {b:round(statistics.median(positive(float(r['ms'])) for r in data if r['build']==b),6)
            for b in ('before','after')}


def main():
    stack, source, out = (Path(x).resolve() for x in sys.argv[1:4])
    live = sys.argv[4:]==['--live']
    require(live or len(sys.argv)==4, 'unexpected option')
    clocks = resolution_rows(source,live)
    data = gaps(stack, source)
    if live:
        data = compare_gaps(data, gaps(stack,HERE/'evidence'))
    else:
        report = reviews(source)
    out.mkdir(exist_ok=False)
    save(out/'resolution.csv',clocks)
    save(out/'coverage.csv',data)
    save(out/'inventory.csv', inventory(out.parent if live else BASE, data))
    if live:
        summary = dict(Counter(r['decision'] for r in data+clocks))
        (out/'summary.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
        print('Live gap comparisons', summary)
        if any(r['decision']=='review' for r in data+clocks) and os.environ.get('PHASE11_STRICT')=='1':
            raise SystemExit(1)
    else:
        save(out/'reviews.csv',report)
        summary = dict(audio_medians_ms=audio_control(source), reviews=dict(Counter(r['result'] for r in report)),
                       coverage=dict(Counter(r['scope'] for r in data)))
        (out/'summary.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
        print('Phase 10 timing flags', summary['reviews'])
        print('Inventory entries',dict(Counter(r['scope'] for r in data)))


if __name__=='__main__':
    main()
