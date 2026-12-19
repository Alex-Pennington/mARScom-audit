"""Rebuild Phase 46 timing partitions without mixing probes with release scores."""
from pathlib import Path
from collections import Counter
import json
import sys

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase45.verify import (hosts,lines,limit,misses,replay_report,require,verify,
                            stats,release,analyze,trace)

stages=('enqueue','attempt','rx','ack')


def transaction(row):
    require(len(row)==13 and all(type(x) is int and x>=0 for x in row),'transaction shape')
    start,end,cpu,wait,begin,prepare,step,other,commit,sync,sync_cpu,sync_wait,count=row
    require(0<sync<=commit and count>=1 and begin>0,'WAL sync')
    rest=end-start-begin-prepare-step-other-commit
    require(rest>=0,'transaction partition')
    return dict(total=end-start,cpu=cpu,wait=wait,begin=begin,prepare=prepare,step=step,
                other_exec=other,commit_without_wal=commit-sync,wal=sync,wal_cpu=sync_cpu,
                wal_wait=sync_wait,wal_calls=count,remaining=rest)


def routing(r):
    start,end=r['server'][-14:-12]
    points=r['route']
    require(len(points)==4 and all(len(p)==3 and all(type(v) is int for v in p)
            for p in points) and points[0]==[start[0],0,0],'route start')
    points=points+[[end[0],end[1]-start[1],end[2]-start[2]]]
    result={}
    for a,b,name in zip(points,points[1:],('setup','normalize','book','service')):
        for field,x,y in zip(('wall','cpu','wait'),a,b):
            require(x<=y,'route order')
            result[name+'_'+field]=y-x
    return result


def polling(r):
    d=r['delivery']
    last=r['client'][-1][0]
    goal=0
    result={}
    for name,committed in [('inbox','received'),('frame_ack','acked')]:
        start=d[committed]
        end=d[name]
        parts=dict(prior=max(0,last-start),entry=0,view=0,reply=0,read=0,sleep=0)
        polls=0
        sleep_wait=worker_wait=worker_cpu=client_wait=excess=0
        while True:
            require(goal<len(r['polls']),'missing observation')
            p=r['polls'][goal]
            goal+=1
            require(len(p) in (9,12) and all(type(x) is int and x>=0 for x in p),'poll shape')
            a,b,cpu,wait,c,e,f,wcpu,wwait=p[:9]
            require(last<=a<=c<=e<=f<=b<=end,'get order')
            polls+=1
            client_wait+=wait
            worker_wait+=wwait
            worker_cpu+=wcpu
            for k,u,v in [('entry',a,c),('view',c,e),('reply',e,f),('read',f,b)]:
                parts[k]+=max(0,v-max(start,u))
            last=b
            if len(p)==9:
                break
            u,v,w=p[9:]
            require(b<=u<=v<=end,'sleep order')
            parts['sleep']+=max(0,v-max(start,u))
            sleep_wait+=w
            excess+=max(0,v-u-2_000_000)
            last=v
        last=end
        parts['other']=end-start-sum(parts.values())
        require(parts['other']>=0,'poll partition')
        result[name]=dict(parts,lag=end-start,polls=polls,sleep_excess=excess,
                          sleep_wait=sleep_wait,worker_wait=worker_wait,worker_cpu=worker_cpu,
                          client_wait=client_wait)
    require(goal==len(r['polls']),'extra observation')
    return result


def measure(r):
    d=r['delivery']
    require(set(r['sql'])==set(stages),'transaction phases')
    out={k:transaction(r['sql'][k]) for k in stages}
    for key,a,b in [('enqueue',r['server'][-9][0],r['server'][-4][0]),
                    ('attempt',d['attempt'],d['handoff']),('rx',d['rx'],d['received']),
                    ('ack',d['ack'],d['acked'])]:
        x,y=r['sql'][key][:2]
        require(a<=x<=y<=b,'transaction bounds')
    out['route']=routing(r)
    out.update(polling(r))
    return out


def summary(rows):
    entries=[]
    for batch,b in enumerate(rows,1):
        for i,r in enumerate(b['probe']['calls'][100:]):
            entries.append((dict(batch=batch,position=i+1,priority='ZOPR'[i%4]),measure(r)))
    require(len(entries)==3200,'sample count')
    result={}
    for name in entries[0][1]:
        samples=[(key,x[name]) for key,x in entries]
        metrics={k:stats(x[k] for _,x in samples) for k in samples[0][1]}
        if name=='route':
            field=lambda x:sum(x[k] for k in x if k.endswith('_cpu'))
        elif name in stages:
            field=lambda x:x['total']
        else:
            field=lambda x:x['lag']
        key,worst=max(samples,key=lambda p:field(p[1]))
        result[name]=dict(metrics=metrics,peak=dict(key,**worst),overall=stats(field(x) for _,x in samples))
        if name in stages:
            result[name]['syncs']=sum(x['wal_calls'] for _,x in samples)
            result[name]['wal_majority']=sum(x['wal']>x['total']/2 for _,x in samples)
        if name in ('inbox','frame_ack'):
            parts=['prior','entry','view','reply','read','sleep','other']
            result[name]['gets']=sum(x['polls'] for _,x in samples)
            result[name]['long']=Counter(max(parts,key=x.get) for _,x in samples if x['lag']>5_000_000)
    return result


def history():
    e=here.parent/'phase45/evidence'
    ledger=[]
    for host in hosts:
        _,entries=release(host,lines(e/(host+'.jsonl')))
        ledger.extend(entries)
    require(len(ledger)==2 and ledger==json.loads((e/'delivery.json').read_text()),'prior gates')
    return ledger

def main():
    e=here/'evidence'
    digest=json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    reports=replay_report(e/'replay',digest,[0,1])
    prior=history()
    data,detail,ledger,profiles={},{},[],{}
    for h in hosts:
        rows=lines(e/(h+'.jsonl'))
        data[h],entries,detail[h]=analyze(h,rows)
        profiles[h]=summary(rows)
        ledger.extend(entries)
        require(h!='local' or rows[0]['binary']==digest,'local release')
    for name,obj in [("profile",profiles),("prior",prior),('delivery',ledger),('replays',reports),('summary',data),('calls',detail)]:
        path=e/(name+'.json')
        payload=json.dumps(obj,indent=2,sort_keys=True,allow_nan=False)+'\n'
        if '--write' in sys.argv:
            path.write_text(payload)
        require(path.read_text()==payload,'stale '+name)
    reviews=verify(e,lambda _:data)
    require(reviews==len(reports)+sum(sum(misses(v).values()) for v in data.values()),'review count')
    print("Phase 45 delivery misses",len(prior))
    print('New delivery misses',len(ledger))
    failures={}
    for k in ('control','direct'):
        batch=sum(misses(d)[k] for d in data.values())
        single=sum(d[k]['slow_calls'] for d in data.values())
        print(k,'batch misses',batch,'status calls above',limit,single)
        failures[k]=batch+single
    print('Replay reviews',reports)
    failed=bool(reports or failures['direct'])
    print('Individual qualification','FAIL' if failed else 'PASS')
    if '--strict' in sys.argv and (failed or failures['control']):
        sys.exit(1)
    if '--check-candidate' in sys.argv and failed:
        sys.exit(1)


if __name__=='__main__':
    main()
