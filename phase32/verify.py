"""Score the original limits. Reconstruct throughput from timestamped completions."""
from collections import Counter
import json
import math
from pathlib import Path
from statistics import median
import sys

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase23.verify import gate,require,table,p95
from phase24.verify import verify
from phase31.verify import gates,exceptions,lines
from phase32.collect import names,order,wider

thresholds={r['metric']:float(r['review_above_ms'])
            for r in table(here.parent/'phase10/report/measurements.csv')
            if (r['scenario'],r['mode'])==('status','loopback')}


def original():
    old=here.parent/'phase31/evidence'
    expected=json.loads((old/'exceptions.json').read_text())
    cases={}
    for key in ('local','hosted','repeat','follow-local','follow-hosted','follow-repeat'):
        cases[key]=exceptions(lines(old/(key+'.jsonl')))
        require(cases[key]==expected[key],'prior exceptions')
    require(Counter((x['policy'],x['metric']) for group in cases.values() for x in group)==
            {('idle','status'):17,('compact','status'):1,('compact','enqueue'):1,
             ('compact','inbox'):1,('reserve','status'):1},'Phase 31 coverage')
    return cases


def validate(b, *, batch_idle=False, foreground_cpu=None, writer_cpus=None):
    mode=b['variant']
    cpus = [0] if mode.startswith('compact') or mode=='split3' else [0,1]
    if foreground_cpu is not None:
        cpus = list(foreground_cpu) if isinstance(foreground_cpu, tuple) else [foreground_cpu]
    require(b['cpus']==cpus,'foreground')
    require(type(b['throttles']) is int and b['throttles']>=0,'throttles')
    d=b['delivery']
    require(set(d)==set(gates),'delivery fields')
    for series in [b['status'],*d.values()]:
        require(len(series)==100 and all(0<x<math.inf for x in series),'missing timing')
    require(all(a<=i<=f for a,i,f in zip(d['enqueue'],d['inbox'],d['frame_ack'])),'delivery order')
    start,mid,end=b['times']
    require(10**9<=b['quiet']<start<mid<end,'window order')
    require(len(b['writers'])==2 and len(b['progress'])==3 and
            all(len(x)==2 for x in b['progress']),'writer coverage')
    for i,w in enumerate(b['writers']):
        expected_cpu = writer_cpus[i] if writer_cpus is not None else {'idle':i,'split3':i+1,'split':i+2,'dual3':2,'dual3-idle':2}.get(mode,1)
        require(w['cpu']==expected_cpu and
                w['policy']=={'split':0,'split3':0,'compact':0,'reserve':3,'idle':3 if batch_idle else 5,'compact-idle':5,'dual3':0,'dual3-idle':5}[mode],'policy')
        require(w['policy']!=3 or w['nice']>=10,'priority')
        a,m,z=[p[i] for p in b['progress']]
        require(0<a<m<z,'stalled writer')
        prev=0
        for t,n,sync in w['cycles']:
            require(all(type(x) is int for x in (t,n,sync)) and prev<t<=end and n>=0 and
                    0<sync and (prev==0 or sync<=t-prev),'cycle order')
            prev=t


def rate(batch,quiet=False):
    start,end=(0,batch['quiet']) if quiet else (batch['times'][0],batch['times'][-1])
    groups=[[x for x in w['cycles'] if start<x[0]<=end] for w in batch['writers']]
    require(all(groups),'no completed work')
    cycles=groups[0]+groups[1]
    seconds=(end-start)/1e9
    return dict(seconds=seconds,syncs=len(cycles),iterations=sum(x[1] for x in cycles),
                syncs_s=len(cycles)/seconds,iterations_s=sum(x[1] for x in cycles)/seconds,
                write_sync_p95_ms=p95([x[2] for x in cycles])/1e6,
                min_writer_s=min(map(len,groups))/seconds)


def rates(batches,quiet):
    r=[rate(b,quiet) for b in batches]
    t=sum(x['seconds'] for x in r)
    return dict(seconds=t,cycles_s=sum(x['syncs'] for x in r)/t,
                cpu_MiB_s=sum(x['iterations'] for x in r)/16/t,
                slowest_writer_s=min(x['min_writer_s'] for x in r),
                median_batch_sync_p95_ms=median(x['write_sync_p95_ms'] for x in r))


def score(rows,sequence=order):
    require([r['variant'] for r in rows]==sequence,'rotation')
    digest=rows[0]['binary']
    require(len(bytes.fromhex(digest))==32 and all(b['binary']==digest for b in rows),'release')
    for b in rows:
        validate(b)
    result={}
    for mode in dict.fromkeys(sequence):
        group=[b for b in rows if b['variant']==mode]
        scores={k:gate([p95(b['delivery'][k][1::4]) for b in group],v) for k,v in gates.items()}
        for label,func in [('median_ms',median),('p95_ms',p95)]:
            scores['status_'+label]=gate([func(b['status']) for b in group],thresholds[label])
        result[mode]=dict(release=scores,throttles=sum(b['throttles'] for b in group),
                          active=rates(group,False),quiet=rates(group,True))
    for mode,r in result.items():
        r['compact_idle_delta_pct']={k:100*(result['compact-idle']['active'][k]/r['active'][k]-1)
                                     for k in ('cycles_s','cpu_MiB_s')}
    return result


def report(e):
    summary={}
    details={'phase31':original()}
    for host in ('local','hosted','repeat','wide-local','wide-hosted','wide-repeat'):
        rows=lines(e/(host+'.jsonl'))
        summary[host]=score(rows,wider if host.startswith('wide-') else order)
        if host.endswith('local'):
            require(rows[0]['binary']==json.loads((e/'replay/manifest.json').read_text())
                    ['binaries']['bP/appliance-core'],'replay binary')
        details[host]=exceptions(rows)
    return {'summary.json':summary,'exceptions.json':details}


if __name__=='__main__':
    e=here/'evidence'
    outputs=report(e)
    for name,data in outputs.items():
        text=json.dumps(data,indent=2,sort_keys=True,allow_nan=False)+'\n'
        if '--write' in sys.argv:
            (e/name).write_text(text)
        require((e/name).read_text()==text,'stale '+name)
    reviews=verify(e,lambda _:outputs['summary.json'])
    if '--strict' in sys.argv and reviews:
        sys.exit(1)
