"""Retain every placement miss and score P separately from the original five gates."""
from collections import Counter
from pathlib import Path
import json
import math
import sys

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase23.verify import gate,p95,require,table
from phase24.verify import verify
from phase28.verify import measure,summarize
from phase31.verify import exceptions,lines
from phase32.verify import score
from phase33.collect import order,names

prior=here.parent/'phase32/evidence'
limit=next(float(r['review_above_ms']) for r in table(here.parent/'phase10/report/measurements.csv')
           if (r['scenario'],r['mode'],r['metric'])==('enqueue','ACP127-P','p95_ms'))


def priority(rows):
    runs=[]
    for b in rows:
        v=b['delivery']['enqueue']
        require(len(v)==100 and all(0<t<math.inf for t in v),'enqueue timings')
        runs.append(p95(v[2::4]))
    return gate(runs,limit)


def replay(e):
    return replay_folder(e/'replay')


def replay_folder(folder):
    rows=[r for r in lines(folder/'samples.jsonl') if r['mode']=='ACP127-P' and r['scenario']=='enqueue']
    require([r['trial'] for r in rows]==list(range(1,26)),'priority P order')
    value=p95([r['duration_ms'] for r in rows])
    record=next(r for r in table(folder/'comparison.csv') if (r['scenario'],r['mode'])==('enqueue','ACP127-P'))
    require(float(record['p95_ms'])==value,'priority P replay')
    return dict(p95=value,limit=limit,over=[(r['trial'],r['duration_ms']) for r in rows if r['duration_ms']>limit])


def history():
    archived=json.loads((prior/'exceptions.json').read_text())
    cases={}
    for host in ('hosted','repeat','local','wide-hosted','wide-repeat','wide-local'):
        rows=lines(prior/(host+'.jsonl'))
        cases[host]=exceptions(rows)
        require(cases[host]==archived[host],'historical misses changed')
    require(Counter(x['metric'] for group in cases.values() for x in group)==
            dict(status=37,enqueue=2,inbox=2,frame_ack=6),'original 47')
    before=replay(prior)
    require(before['over']==[(6,32.724117),(7,18.437473)],'original P spikes')
    return dict(reviews=cases,priority=before)


def matrix(rows):
    data=score(rows,order)
    for name in names:
        group=[b for b in rows if b['variant']==name]
        data[name]['release']['priority_P_enqueue']=priority(group)
    return data


def traces(rows,digest):
    require(len(rows)==8 and rows[0]['binaries'][0]==digest and
            rows[0]['binaries'][1]!=digest and all(b['binaries']==rows[0]['binaries']
            and len(b['samples'])==100 for b in rows),'trace batches')
    for b in rows:
        d=b['delivery']
        require(set(d)=={'enqueue','inbox','frame_ack'} and all(len(v)==100 and
                all(0<x<math.inf for x in v) for v in [b['status'],*d.values()]),'trace release coverage')
        require(all(a<=i<=f for a,i,f in zip(d['enqueue'],d['inbox'],d['frame_ack'])),'trace order')
    samples=[x for b in rows for x in b['samples']]
    summarize(samples)
    data={}
    for prec in 'ZOPR':
        messages=[x for x in samples if x['mode']=='ACP127-'+prec]
        values=[measure(x)['enqueue'] for x in messages]
        slow=max(values,key=lambda x:x['total'])
        msg=messages[values.index(slow)]
        data[prec]=dict(batch=msg['batch'],trial=msg['trial'],worst=slow,p95={key:p95([r[key] for r in values]) for key in slow})
    spikes=[dict(batch=n,trial=i,ms=t) for n,b in enumerate(rows,1)
            for i,t in enumerate(b['delivery']['enqueue'][2::4],1) if t>limit]
    return dict(probe=data,release=priority(rows),individual_P_over_reference=spikes)


def build(e):
    digest=json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    details=dict(phase32=history(),priority=replay(e),trace=traces(lines(e/'trace.jsonl'),digest))
    summary={}
    for host in ('local','hosted','repeat'):
        rows=lines(e/(host+'.jsonl'))
        summary[host]=matrix(rows)
        require(host!='local' or rows[0]['binary']==digest,'wrong release')
        details[host]=exceptions(rows)
    return {'summary.json':summary,'details.json':details}


if __name__=='__main__':
    e=here/'evidence'
    results=build(e)
    for path,obj in results.items():
        text=json.dumps(obj,indent=2,sort_keys=True,allow_nan=False)+'\n'
        if '--write' in sys.argv:
            (e/path).write_text(text)
        require((e/path).read_text()==text,'stale '+path)
    reviews=verify(e,lambda _:results['summary.json'])
    extra=results['details.json']['trace']['release']
    reviews+=len(extra['values'])-extra['passed']
    print('Reviews including separate no-writer P batches',reviews)
    if '--strict' in sys.argv and reviews:
        sys.exit(1)
