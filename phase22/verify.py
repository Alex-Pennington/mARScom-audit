"""Check both release gates and separately instrumented ACK paths."""
import csv
import json
import math
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
audit = here.parent
sys.path[:0] = [str(audit/'phase21'),str(audit)]
from results import delivery, status, lines, p95, require
from analyze import status_report
from phase8.check import check


def trace(rows):
    require(len(rows)==6, 'six trace batches required')
    intervals = dict(receive_to_queue=('received','queued'), schedule=('queued','selected'),
                     submit=('selected','submitted'), to_sender=('selected','observed'),
                     commit=('observed','committed'), visibility=('committed','frame_ack'),
                     sender_lock=('tx_callback','tx_locked'))
    values = {key:[] for key in intervals}
    samples = []
    for n, row in enumerate(rows,1):
        require(type(row['syncs']) is int and row['syncs']>0 and len(row['samples'])==100,'writer or sample count')
        for i,x in enumerate(row['samples']):
            require((x['batch'],x['trial'],x['mode'])==(n,1+i//4,'ACP127-'+'ZOPR'[i%4]),'identity')
            require(all(type(v) is int and v>0 for k,v in x.items() if k!='mode'),'invalid clock')
            require(x['enqueue']<=x['inbox']<=x['frame_ack'] and x['received']<=x['inbox'],'bad delivery')
            for k,(a,b) in intervals.items():
                require(x[a]<=x[b], 'reversed '+k)
                values[k].append((x[b]-x[a])/1000)
            samples.append(x)
    return dict(p95_ms={k:p95(v) for k,v in values.items()},
                worst_us=max(samples,key=lambda x:x['frame_ack']),
                observed_before_submit_return=sum(x['observed']<x['submitted'] for x in samples),
                ack_before_callback=sum(x['committed']<x['tx_callback'] for x in samples))


def table(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def report(e):
    ids, shared = delivery(lines(e/'shared.jsonl'))
    binary = ids['candidate']
    require(json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']==binary,
            'wrong replay build')
    result = dict(shared=shared)
    hosted_ids, result["hosted"] = delivery(lines(e/"hosted.jsonl"))
    result["hosted_status"] = status(lines(e/"hosted_status.jsonl"),hosted_ids)
    metadata = json.loads((e/"windows.json").read_text())
    require(len(bytes.fromhex(metadata["probe"]))==32 and metadata["probe"]!=binary,"diagnostic build")
    for name in ("replay.txt","shared.jsonl","status.jsonl","trace.jsonl","reuse"):
        require(metadata[name]["exit_code"]==0,"incomplete run "+name)
    for name in ('busy','status'):
        result[name] = status(lines(e/(name+'.jsonl')),ids)
    for name in ('reuse','concurrent'):
        result[name] = status_report(lines(e/(name+'.jsonl')),binary)
    for name in ('trace','loaded'):
        result[name] = trace(lines(e/(name+'.jsonl')))
    return result


def verify(e):
    data = report(e)
    require(data==json.loads((e/'summary.json').read_text()),'stale summary')
    native = table(e/'native.csv')
    require(len(native)==73 and sorted(x['test'] for x in native)==
            sorted(x['test'] for x in table(audit/'phase21/evidence/native.csv')),'native test names')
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
    for group in ('busy','status','shared','hosted','hosted_status'):
        for metric, row in data[group]['candidate'].items():
            print(group,metric,row['passed'],'/6',row['median'],row['worst'])
            misses += 6-row['passed']
    print('Release timing reviews',misses)
    return misses


if __name__=='__main__':
    reviews = verify(here/'evidence')
    if '--strict' in sys.argv and reviews:
        sys.exit(1)
