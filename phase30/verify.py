"""Pair ACK lock waits with observed mutex holders. Preserve unexplained time."""
from pathlib import Path
import sys
import json
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase29.verify import report as handoffs,require,p95,verify
from phase30.collect import order


from phase23.verify import gate,table,audit,limits,statistics,math
from phase30.compact import sequence


def compact(rows,digest=None):
    require([b['variant'] for b in rows]==sequence,'compact order')
    binary=rows[0]['binaries'][0]
    require(len(bytes.fromhex(binary))==32 and (digest is None or digest==binary),'release identity')
    gates=limits()
    for b in rows:
        require(b['binaries']==[binary,binary] and b['throttles']>=0,'compact binary')
        require(b['cpus']==([0] if b['variant']=='compact' else [0,1]),'foreground CPUs')
        require(len(b['progress'])==3 and len(b['syncs'])==2 and
                all(len(v)==2 for v in b['progress']),'progress counters')
        for i,(start,mid,end) in enumerate(zip(*b['progress'])):
            require(0<=start<mid<end and end-start<=b['syncs'][i],'writer stalled')
        d=b['delivery']
        require(set(d)==set(gates),'missing stages')
        for v in [b['status'],*d.values()]:
            require(len(v)==100 and all(0<x<math.inf for x in v),'sample')
        require(all(a<=i<=f for a,i,f in zip(d['enqueue'],d['inbox'],d['frame_ack'])),'order')
    thresholds={r['metric']:float(r['review_above_ms']) for r in table(audit/'phase10/report/measurements.csv')
                if (r['scenario'],r['mode'])==('status','loopback')}
    result={}
    for layout in ('shared','compact'):
        batches=[b for b in rows if b['variant']==layout]
        scores={k:gate([p95(b['delivery'][k][1::4]) for b in batches],v) for k,v in gates.items()}
        for label,func in [('median_ms',statistics.median),('p95_ms',p95)]:
            scores['status_'+label]=gate([func(b['status']) for b in batches],thresholds[label])
        result[layout]=dict(release=scores,throttles=sum(b['throttles'] for b in batches),
                            syncs=sum(sum(b['syncs']) for b in batches))
    return result


def partition(rows,locks,callback,prior):
    require([x[0] for x in rows]==(list(range(1,7)) if prior else [6]),'ACK lock sequence')
    require(all(len(x)==6 and all(type(t) is int and t>=0 for t in x)
                and sum(x[2:])<=x[1] for x in rows),'owner accounting')
    require(locks==sum(x[1] for x in rows),'wait sum')
    require(callback>=locks-rows[-1][1],'prior callback duration')
    spans=dict(zip(('wait','tx_done','tick','message_view','other'),
                   [sum(x) for x in zip(*rows)][1:],strict=True))
    spans['unattributed']=2*locks-sum(spans.values())
    spans['through_lock']=callback+rows[-1][1]
    return spans


def describe(values):
    return dict(n=len(values),total_ms={k:sum(v[k] for v in values)/1e6 for k in values[0]},
                p95_ms={k:p95([v[k] for v in values])/1e6 for k in values[0]})


def report(e):
    owners={}
    def preprocess(host,rows):
        digest=rows[0]['prior_hash']
        require(len(bytes.fromhex(digest))==32 and digest not in rows[0]['binaries'],'prior binary')
        groups={}
        for b in rows:
            require(b['prior_hash']==digest,'prior changed')
            group=groups.setdefault(b['variant'],dict(prior=[],candidate=[]))
            for old,new in zip(b['prior'],b['samples'],strict=True):
                require((old['mode'],old['trial'])==(new['mode'],new['trial']),'pair identity')
                h=new['legs']['frame_ack']
                require(h['chunks']==6,'ACK fragments')
                group['prior'].append(partition(old['owners'],old['locks'],old['callback'],True))
                current=new.pop('owners')
                tx=new['tx']['frame_ack']
                require(current[-1][1]==tx['acquired']-tx['lock'],'final wait')
                group['candidate'].append(partition(current,h['locks'],h['last']-h['callback'],False))
        owners[host]={policy:{k:describe(v) for k,v in pair.items()} for policy,pair in groups.items()}
        return rows
    result=handoffs(e,preprocess,order())
    for host in ('local','hosted'):
        rows=list(map(json.loads,(e/('compact-'+host+'.jsonl')).read_text().splitlines()))
        digest=json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
        result['summary.json']['two-'+host]=compact(rows,digest if host=='local' else None)
    result['owners.json']=owners
    return result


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
