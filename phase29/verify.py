"""Reconstruct both handoffs in nanoseconds before conversion to milliseconds."""
from collections import Counter
from pathlib import Path
from statistics import median
import json
import sys

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase28.verify import require,analyze,measure,gates,p95,verify,csv_text
from phase29.collect import marks,counters,fields

paths={'inbox':'enqueue','frame_ack':'inbox'}
stages='notify wake select prepare attempt finish submit modem port callbacks'.split()


def leg(row,name):
    h=row['legs'][name]
    tx=row['tx'][name]
    initial=row['tx'][paths[name]]['end']
    require(set(h)==set(marks+counters) and all(type(v) is int and v>=0 for v in h.values()),'event fields')
    require(h['last']==tx['lock'] and h['chunks']>0,'callback identity')
    require(h['locks']>=tx['acquired']-tx['lock'],'callback lock coverage')
    begin=end=h['pick']
    wal=wal_wait=commit_wait=0
    if name=='inbox':
        a=row['attempt']
        require(set(a)==set(fields) and all(type(v) is int and v>=0 for v in a.values()),'attempt fields')
        begin,end=a['begin'],a['end']
        require(h['pick']<=a['lock']<=a['acquired']<=a['start']<=begin<end<=h['send'],'attempt order')
        require(a['calls'] and a['wal'] and a['wal']+a['other']<=end-begin,'attempt WAL')
        require(a['wal_wait']<=a['commit_wait']<=a['wait']<=h['dispatch'],'nested attempt wait')
        wal,wal_wait,commit_wait=a['wal'],a['wal_wait'],a['commit_wait']
    times=[initial,h['signal'],h['tick'],h['pick'],begin,end,h['send'],h['post'],h['pop'],h['callback'],h['last']]
    require(times==sorted(times),'handoff order')
    spans=dict(zip(stages,[b-a for a,b in zip(times,times[1:])],strict=True))
    total=tx['lock']-initial
    require(sum(spans.values())==total and total>0,'handoff partition')
    previous=h['locks']-(tx['acquired']-tx['lock'])
    require(previous<=spans['callbacks'],'callback lock time')
    waits={k+'_wait':h[k] for k in ('scheduler','dispatch','queue','port','receive')}
    metrics=dict(**spans,**waits,total=total,wait=sum(waits.values()),prior_locks=previous,
                 attempt_wal=wal,attempt_wal_wait=wal_wait,attempt_wait=commit_wait)
    return dict(chunks=h['chunks'],largest=max(spans,key=spans.get),
                **{k:v/1e6 for k,v in metrics.items()})


def summary(items):
    tails=[a for a in items if a['total']>=10]
    upper=sorted(items,key=lambda a:a['total'],reverse=True)[:max(1,len(items)//20)]
    return dict(count=len(items),upper_count=len(upper),
                upper_leaders=Counter(a['largest'] for a in upper),
                upper_wait_half=sum(a['wait']>=a['total']/2 for a in upper),
                upper_wal_half=sum(a['attempt_wal']>=a['total']/2 for a in upper),
                upper_lock_half=sum(a['prior_locks']>=a['total']/2 for a in upper),
                p95={k:p95([v[k] for v in items]) for k in items[0] if k!='largest'},
                worst=max(items,key=lambda a:a['total']),tails=len(tails),
                leaders=Counter(a['largest'] for a in tails),
                wait_half=sum(a['wait']>=a['total']/2 for a in tails),
                wal_half=sum(a['attempt_wal']>=a['total']/2 for a in tails))


def report(e,preprocess=None,layouts=None):
    events=[]
    details={}
    def transform(host,rows):
        if preprocess is not None:
            rows=preprocess(host,rows)
        clean=[]
        details[host]={}
        for b in rows:
            policy=b['variant']
            samples=[]
            for r in b['samples']:
                x={k:v for k,v in r.items() if k not in ('attempt','legs')}
                measured=measure(x)
                require(set(r['legs'])==set(paths),'leg coverage')
                samples.append(x)
                for name in paths:
                    v=leg(r,name)
                    details[host].setdefault(policy,{}).setdefault(name,[]).append(v)
                    events.append(dict(host=host,policy=policy,batch=r['batch'],trial=r['trial'],mode=r['mode'],
                                       leg=name,elapsed=measured[name]['total'],**v))
            clean.append(dict(b,samples=samples))
        return clean

    data,groups,cases,release=analyze(e,transform,layouts)
    for host,policies in details.items():
        for policy,d in policies.items():
            data[host][policy]['legs']={k:summary(v) for k,v in d.items()}
    matched={}
    for name in paths:
        target=[r for r in events if r['mode']=='ACP127-O' and r['leg']==name]
        require(len(target)==(len(layouts)*50 if layouts else 900),'priority coverage')
        pairs=[]
        for i in range(0,len(target),25):
            batch=target[i:i+25]
            passing=[r for r in batch if r['elapsed']<=gates[name]]
            if not passing:
                continue
            for r in batch:
                if r['elapsed']>gates[name]:
                    pairs.append({k:r[k]-median(c[k] for c in passing)
                                  for k in ('elapsed','total',*stages,'attempt_wal','wait','prior_locks')})
        matched[name]=dict(above=sum(r['elapsed']>gates[name] for r in target),matched=len(pairs),
                           median_delta={k:median(r[k] for r in pairs) for k in pairs[0]} if pairs else {})
    return {'summary.json':data,'comparison.json':groups,'exceptions.csv':cases,
            'release-exceptions.csv':release,'matched.json':matched,'handoffs.csv':csv_text(events)}


if __name__=='__main__':
    e=here/'evidence'
    outputs=report(e)
    for name,content in outputs.items():
        value=content if isinstance(content,str) else json.dumps(content,indent=2,sort_keys=True,allow_nan=False)+'\n'
        if '--write' in sys.argv:
            (e/name).write_text(value)
        require((e/name).read_text()==value,'stale '+name)
    reviews=verify(e,lambda _:outputs['summary.json'])
    if '--strict' in sys.argv and reviews:
        sys.exit(1)
