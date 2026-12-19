"""Verify the release measurements separately from intrusive per-poll probes."""
from itertools import permutations
import json
import math
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
audit = here.parent
sys.path.insert(0,str(audit))
from phase23.verify import compare, require, table, check, p95

order = [name for group in permutations(('shared','split','batch')) for name in group]


def timeline(x):
    # Partition only time after commit. Scheduler counters overlap these spans.
    out = dict(receiver=0, gap=0, admission=0, read=0, handler=0, response=0)
    polls = x['polls']
    require(polls and polls[0]['side']=='receiver' and polls[-1]['side']=='sender','missing side')
    # pairs.phoenix starts its elapsed timer before entering our wrapper.
    # Use only the same monotonic origin as the worker and commit events.
    previous = 0
    sender = False
    for p in polls:
        require(p['side'] in ('sender','receiver'),'bad side')
        require(set(p)=={'side','start','connected','entered','ready','done','end','worker_wait','client_wait'},
                'missing poll field')
        require(all(type(t) is int and t>=0 for k,t in p.items() if k!='side'),'poll clock')
        require(previous<=p['start']<=p['entered']<=p['ready']<=p['done']<=p['end'] and
                p['start']<=p['connected']<=p['ready'],'poll order')
        if p['side']=='sender':
            sender = True
        else:
            require(not sender,'late receiver')
        for k,t in [('gap',p['start']),('admission',p['entered']),('read',p['ready']),('handler',p['done']),('response',p['end'])]:
            out[k if sender else 'receiver'] += max(0,t-max(previous,x['commit']))
            previous = t
    require(previous<=x['frame_ack'] and x['commit']<=previous,'observation order')
    require(sum(out.values())==previous-x['commit'],'incomplete partition')
    return out


def analyze(rows, prior=False):
    rows = [dict(r,samples=[x.copy() for x in r['samples']]) for r in rows]
    traces = {}
    for r in rows:
        for x in r['samples']:
            spans = timeline(x)
            traces.setdefault(r['variant'],[]).append((sum(spans.values()),spans,x.copy()))
            x.pop('polls')
    result = compare(rows,None if prior else order)
    for name,group in traces.items():
        worst = max(group,key=lambda v:v[0])
        result[name]['observation_us'] = dict(p95=p95([v[0] for v in group]),
            worst=worst[0],partition=worst[1],trace=worst[2],
            p95_by_span={k:p95([v[1][k] for v in group]) for k in worst[1]})
    return result


def report(e):
    data = {}
    for name in ('before','local','hosted'):
        rows = [json.loads(line) for line in (e/(name+'.jsonl')).read_text().splitlines()]
        if name!='hosted':
            base = audit/'phase23/evidence' if name=='before' else e
            require(rows[0]['binaries'][0]==json.loads((base/'replay/manifest.json').read_text())
                    ['binaries']['bP/appliance-core'],'release mismatch')
        data[name] = analyze(rows,name=='before')
    return data


def verify(e, build_report=report):
    data = build_report(e)
    require(data==json.loads((e/'summary.json').read_text()),'stale summary')
    native = table(e/'native.csv')
    require(len(native)==73 and sorted(x['test'] for x in native)==
            sorted(x['test'] for x in table(audit/'phase23/evidence/native.csv')),'native test names')
    require(all(r['result']=='pass' and 0<float(r['seconds'])<math.inf for r in native),'native test failure')
    check(e/'runs')
    outcomes = {(r['scenario'],r['mode']):r for r in table(e/'replay/comparison.csv')}
    require(len(outcomes)==17 and sum(int(r['passed']) for r in outcomes.values())==418
            and all(int(r['failed'])==0 for r in outcomes.values()), 'incomplete replay')
    misses = 0
    for gate in table(audit/'phase10/report/measurements.csv'):
        pair = gate['scenario'],gate['mode']
        val = outcomes.get(pair,{}).get(gate['metric'])
        if not val:
            continue
        if gate['fail_above_ms']:
            require(float(val)<=float(gate['fail_above_ms']), 'hard failure')
        if float(val)>float(gate['review_above_ms']):
            misses += 1
            print('Replay review',pair,gate['metric'])
    for host,groups in data.items():
        for name,r in groups.items():
            for metric,g in r['release'].items():
                print(host,name,metric,g['passed'],'/'+str(len(g['values'])),g['median'],g['worst'])
                if host!='before' and name!='shared':
                    misses += len(g['values'])-g['passed']
    print('Replay and non-control timing reviews',misses)
    return misses


if __name__=='__main__':
    reviews = verify(here/'evidence')
    if '--strict' in sys.argv and reviews:
        sys.exit(1)
