"""Recompute release gates and separate diagnostic distributions from raw traces."""
import json
from pathlib import Path
import sys

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase26.verify import inspect, admission, require, verify, p95
from phase23.verify import table

reference=next(float(r['review_above_ms']) for r in table(here.parent/'phase10/report/measurements.csv')
               if (r['scenario'],r['mode'],r['metric'])==('status','loopback','p95_ms'))


def status(x):
    require(set(x)==set('connected entered ready done end worker_wait client_wait cpu sql mutex'.split()),
            'status fields')
    require(all(type(n) is int and n>=0 for n in x.values()),'invalid sample')
    require(x['entered']<=x['ready']<x['done']<=x['end'] and x['connected']<=x['ready'],'status order')
    handler=x['done']-x['ready']
    require(x['sql']+x['mutex']<=handler,'status accounting')
    return {k:v/1e6 for k,v in dict(**x,handler=handler,read=x['ready']-x['entered'],
                                    reply=x['end']-x['done']).items()}


def commit(x,values):
    a=admission(x)
    require(len(values)==6 and all(type(n) is int and n>=0 for n in values),'sync counters')
    wait,wal,cpu,delay,calls,other=values
    require(calls and wal and wal+other<=x['admission']['stages']['commit'][0],'missing or oversized WAL sync')
    require(delay<=wait,'nested scheduler wait')
    return dict(elapsed=a['elapsed'],commit=a['commit'],cpu=a['commit_cpu'],wait=wait/1e6,
                wal=wal/1e6,wal_cpu=cpu/1e6,wal_wait=delay/1e6,other=other/1e6,
                outside=a['commit']-(wal+other)/1e6)


def describe(group):
    def details(rows,key):
        return dict(count=len(rows),p95={k:p95([v[k] for v in rows]) for k in rows[0]},
                    worst=max(rows,key=lambda v:v[key]),
                    worst_position=1+max(range(len(rows)),key=lambda i:rows[i][key]))
    early,late,ready,commits=[],[],[],[]
    for i,row in enumerate(group,1):
        require(len(row['requests'])==len(row['samples'])==len(row['commits'])==100 and
                len(row['readiness'])>=2,'missing status or admission')
        ready.extend(status(x) for x in row['readiness'])
        for j,x in enumerate(row['requests'],1):
            (early if j<=11 else late).append(status(x))
        commits.extend(commit(x,y) for x,y in zip(row['samples'],row['commits'],strict=True))
    result={'readiness':details(ready,'end'),'commit':details(commits,'commit')}
    for label,items in [('early',early),('late',late),('all',early+late)]:
        slow=[x for x in items if x['end']>reference]
        result[label]=dict(**details(items,'end'),slow=len(slow),
            wait_half=sum(max(x['worker_wait'],x['client_wait'])>=x['end']/2 for x in slow),
            leaders={k:sum(max(('entered','read','handler','reply'),key=x.get)==k for x in slow)
                     for k in ('entered','read','handler','reply')})
    tails=[x for x in commits if x['commit']>=5]
    result['commit'].update(slow=len(tails),wal_half=sum(x['wal']>=x['commit']/2 for x in tails),
                            wait_half=sum(x['wait']>=x['commit']/2 for x in tails))
    return result


def report(e):
    data={}
    for host in ('local','hosted'):
        def read(suffix):
            return list(map(json.loads,(e/(host+suffix+'.jsonl')).read_text().splitlines()))
        rows=read('')
        idle=read('-idle')
        if host=='local':
            require(rows[0]['binaries'][0]==json.loads((e/'replay/manifest.json').read_text())
                    ['binaries']['bP/appliance-core'],'release identity')
        require(len(idle)==6 and all(r['probe']==rows[0]['binaries'][1] for r in idle),'idle identity')
        groups=inspect(rows)
        for name,r in groups.items():
            trials=[x for x in rows if x['variant']==name]
            r['timing']=describe(trials)
            # Retain paired release intervals for the exact messages behind a gate miss.
            r['release_tails']=[]
            for number,row in enumerate(trials,1):
                for i in range(1,100,4):
                    times={k:v[i] for k,v in row['delivery'].items()}
                    if any(value>r['release'][key]['limit'] for key,value in times.items()):
                        r['release_tails'].append(dict(batch=number,trial=i//4+1,**times))
            for key,window in [('early',slice(0,11)),('later',slice(11,None))]:
                values=[value for row in trials for value in row['status'][window]]
                r[key+'_release_status']=dict(count=len(values),p95=p95(values),
                                               slow=sum(v>reference for v in values))
        groups['idle']={'release':{},'timing':describe(idle)}
        data[host]=groups
    return data


if __name__=='__main__':
    e=here/'evidence'
    if '--write' in sys.argv:
        (e/'summary.json').write_text(json.dumps(report(e),indent=2,sort_keys=True,allow_nan=False)+'\n')
    reviews=verify(e,report)
    if '--strict' in sys.argv and reviews:
        sys.exit(1)
