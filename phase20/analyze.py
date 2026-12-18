"""Rebuild request attribution from monotonic stamps. All input times in ns."""
import csv
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT.parent/'phase17'),str(ROOT.parent)]
from report import analyze, p95
from storage import timing, require
from phase19.compare import overlap


def lines(path):
    return [json.loads(s) for s in path.read_text().splitlines()]


def limits():
    with (ROOT.parent/'phase10/report/measurements.csv').open() as f:
        gates = {r['metric']:float(r['review_above_ms']) for r in csv.DictReader(f)
                 if (r['scenario'],r['mode']) == ('status','loopback')}
    return gates


def interval(calls, syncs):
    start, end = calls[0][1], calls[-1][4]
    stages = dict(elapsed=end-start, between=end-start, connect=0, dispatch=0,
                  startup=0, read=0, handler=0, response=0, client_wait=0,
                  handler_wait=0, mutex=0, sql=0, sync=0)
    cursor = start
    for cmd,a,b,c,d,accepted,worker,ready,begin,finish,cw,hw,lock,sql,sync,nl,nq,ns in calls:
        require(cursor<=a<=b<=c<=d and a<=accepted<=worker<=ready<=begin<=finish<=d,
                'invalid request timeline')
        require(min(cw,hw,lock,sql,sync,nl,nq,ns)>=0 and
                max(lock,sql,sync)<=finish-begin and nl>0, 'invalid handler measurements')
        cursor = d
        # Connect completion and the server handoff can race. Split at the
        # earlier timestamp so the disjoint wall stages still sum to elapsed.
        stages['connect'] += min(b,accepted)-a
        stages['dispatch'] += max(0,accepted-b)
        stages['startup'] += worker-accepted
        stages['read'] += begin-worker
        stages['handler'] += finish-begin
        stages['response'] += d-finish
        stages['between'] -= d-a
        for k,v in zip(('client_wait','handler_wait','mutex','sql','sync'),(cw,hw,lock,sql,sync)):
            stages[k] += v
    stages['sync_any'] = overlap(start,end,syncs)
    return {k:round(v/1e6,6) for k,v in stages.items()}


def decode(row):
    calls = row['calls']
    syncs = [(None,a,b-a,0) for a,b in row['syncs']]
    require(syncs and all(t>=0 and d>0 for _,t,d,_ in syncs), 'missing or invalid syncs')
    require(len(calls)>100 and calls[0][1]==0 and
            all(a[4]<=b[1] for a,b in zip(calls,calls[1:])), 'invalid call order')
    for i,c in enumerate(calls[:100]):
        require(c[0]=='status' and not c[-1], 'unexpected status call')
        yield 'status', i+1, interval([c],syncs)
    require(''.join(d[0] for d in row['deliveries'])=='ZOPR'*25, 'precedence drift')
    pos = 100
    for j,(prec,start,e,i,a) in enumerate(row['deliveries']):
        require(calls[pos][0]=='send_acp127' and calls[pos][1]==start and calls[pos][4]==e
                and calls[pos][-1]>0 and calls[pos][-2]>0, 'missing durable send')
        first = pos
        pos += 1
        yield prec+'-enqueue',j//4+1,interval(calls[first:pos],syncs)
        for kind,stage,stop in [('inbox_poll','inbox',i),('ack_poll','frame_ack',a)]:
            old = pos
            while pos<len(calls) and calls[pos][0]==kind:
                pos += 1
            require(pos>old and calls[pos-1][4]==stop, 'poll boundary drift')
            yield prec+'-'+stage,j//4+1,interval(calls[first:pos],syncs)
    require(pos==len(calls), 'unmatched requests')


def groups(rows, binary, status=False):
    sequence = [False,True,True,False]
    loads = [v for v in sequence for _ in range(4)] if status else sequence
    require([r['cycles']>0 for r in rows]==loads and all(r['binary']==binary for r in rows),
            'load order or binary mismatch')
    if status:
        require([r['reuse'] for r in rows]==sequence*4,'invalid reuse order')


def summarize(rows, binary):
    groups(rows,binary)
    out = {}
    for index,row in enumerate(rows,1):
        for label,trial,values in decode(row):
            out.setdefault(label,[]).append(dict(group=index,trial=trial,**values))
    return out


def status_report(rows, binary):
    groups(rows,binary,True)
    gates = limits()
    results = {}
    for r in rows:
        v = [x/1e6 for x in r['samples']]
        require(len(v)==100 and all(math.isfinite(x) and x>0 for x in v),'missing status')
        key = ('writer' if r['cycles'] else 'alone') + ('-reuse' if r['reuse'] else '-fresh')
        result = results.setdefault(key,dict(p95=[],reviews=0))
        result['p95'].append(p95(v))
        result['reviews'] += int(p95(v)>gates['p95_ms'] or statistics.median(v)>gates['median_ms'])
    return results


def polls(rows):
    durations = []
    waits = []
    for r in rows:
        ranges = [(a[4],b[1]) for a,b in zip(r['calls'],r['calls'][1:])
                  if a[0]==b[0] and a[0] in ('inbox_poll','ack_poll')]
        require(len(ranges)==len(r['polls']), 'wrong number of poll sleeps')
        for (left,right),(start,end,wait) in zip(ranges,r['polls']):
            require(left<=start<end<=right and wait>=0, 'invalid poll interval')
            durations.append((end-start)/1e6)
            waits.append(wait/1e6)
    require(len(durations)>0,'missing poll samples')
    return dict(n=len(durations),median=statistics.median(durations),p95=p95(durations),
                worst=max(durations),worst_wait=waits[durations.index(max(durations))])


def trace_report(rows, binary):
    result = summarize(rows,binary)
    out = {}
    for key in ('status','O-enqueue','O-inbox','O-frame_ack'):
        v = result[key]
        slow = max(v,key=lambda x:x['elapsed'])
        out[key] = dict(worst=slow,p95={k:p95([r[k] for r in v]) for k in list(slow)[2:]})
    return out


def report(e):
    release = json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    probe = lines(e/'concurrent.jsonl')[0]['binary']
    require(len(bytes.fromhex(probe))==32 and probe!=release, 'expected separate diagnostic binary')
    data = {}
    for key in ('concurrent','trace','polls'):
        rows = lines(e/(key+'.jsonl'))
        data[key] = trace_report(rows,probe)
        if key=='polls':
            data['sleep'] = polls(rows)
    for key in ('status-busy','status'):
        data[key] = status_report(lines(e/(key+'.jsonl')), release)
    for key in ('controls','quiet'):
        record = json.loads((e/(key+'.json')).read_text())
        require(record['binary']==release, 'different control binary')
        data[key] = analyze(record,controls=True)
    return data


if __name__ == '__main__':
    print(json.dumps(report(ROOT/'evidence'),indent=2))
