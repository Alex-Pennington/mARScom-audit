"""Score both historical policies and the candidate, with separate probe diagnostics."""
from collections import Counter
from pathlib import Path
import json
import sys

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase24.verify import table,verify
from phase28.verify import require,compare,measure,summarize,p95,gates,attribute
from phase31.collect import order,followup

status=next(float(r['review_above_ms']) for r in table(here.parent/'phase10/report/measurements.csv')
            if (r['scenario'],r['mode'],r['metric'])==('status','loopback','p95_ms'))


def lines(path):
    return list(map(json.loads,path.read_text().splitlines()))


def exceptions(rows):
    result=[]
    counts=Counter()
    for b in rows:
        name=b['variant']
        counts[name]+=1
        for key,limit in dict(status=status,**gates).items():
            values=b['status'] if key=='status' else b['delivery'][key][1::4]
            if p95(values)<=limit:
                continue
            cases=[]
            for i,t in enumerate(values):
                if t>limit:
                    case=dict(trial=i+1,ms=t)
                    if key!='status':
                        e,r,a=[b['delivery'][k][i*4+1] for k in ('enqueue','inbox','frame_ack')]
                        case.update(enqueue=e,to_inbox=round(r-e,6),to_ack=round(a-r,6))
                    cases.append(case)
            result.append(dict(policy=name,batch=counts[name],metric=key,p95=p95(values),limit=limit,cases=cases))
    return result


def original():
    e=here.parent/'phase30/evidence'
    rows=[r for file,name in [('hosted','idle'),('compact-hosted','compact')]
          for r in lines(e/(file+'.jsonl')) if r['variant']==name]
    cases=exceptions(rows)
    require(Counter((x['policy'],x['metric']) for x in cases)==
            {('idle','status'):6,('compact','inbox'):2,('compact','frame_ack'):1},'Phase 30 drift')
    return cases


def validate(b):
    require(b['cpus']==([0] if b['variant'] in ('compact','compact-idle') else [0,1]),'placement')
    require(len(b['client'])==100 and all(type(t) is int and type(w) is int and t>0 and 0<=w<=t
                                        for t,w in b['client']),'client schedstat')


def diagnostics(batches):
    client=[(t/1e6,w/1e6) for b in batches for t,w in b['client']]
    slow=[(t,w) for t,w in client if t>status]
    result=dict(status_p95=p95([t for t,w in client]),wait_p95=p95([w for t,w in client]),
                slow_status=len(slow),client_half=sum(2*w>=t for t,w in slow),
                writer_syncs=[sum(b['syncs'][i] for b in batches) for i in range(2)])
    observations=[measure(r) for b in batches for r in b['samples'] if r['mode']=='ACP127-O']
    for key,limit in gates.items():
        paths=[attribute(x,key) for x in observations]
        tails=[x for x in paths if x['total']>limit]
        result[key]=dict(above=len(tails),largest=Counter(x['largest'] for x in tails),
                         wal_half=sum(2*x['wal']>=x['total'] for x in tails),
                         wait_half=sum(2*max(x['worker_wait'],x['client_wait'])>=x['total'] for x in tails),
                         worst=max(paths,key=lambda x:x['total']))
    return result


def report(e):
    summary={}
    findings={'phase30':original()}
    for host in ('local','hosted','repeat','follow-local','follow-hosted','follow-repeat'):
        rows=lines(e/(host+'.jsonl'))
        for b in rows:
            validate(b)
        groups=compare(rows,followup if host.startswith('follow-') else order,summarize)
        if host.endswith('local'):
            require(rows[0]['binaries'][0]==json.loads((e/'replay/manifest.json').read_text())
                    ['binaries']['bP/appliance-core'],'release mismatch')
        summary[host]=groups
        findings[host]=exceptions(rows)
        for name,group in groups.items():
            group['probe']=diagnostics([r for r in rows if r['variant']==name])
    return {'summary.json':summary,'exceptions.json':findings}


if __name__=='__main__':
    e=here/'evidence'
    outputs=report(e)
    for name,data in outputs.items():
        text=json.dumps(data,indent=2,sort_keys=True,allow_nan=False)+'\n'
        if '--write' in sys.argv:
            (e/name).write_text(text)
        require((e/name).read_text()==text,'stale '+name)
    reviews=verify(e,lambda _:outputs['summary.json'])
    for variant in ('reserve','compact-idle'):
        scores=[g for groups in outputs['summary.json'].values() if variant in groups
                for g in groups[variant]['release'].values()]
        print(variant,'reviews',sum(6-g['passed'] for g in scores),'of',6*len(scores))
    if '--strict' in sys.argv and reviews:
        sys.exit(1)
