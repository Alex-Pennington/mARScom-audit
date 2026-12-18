"""Join a committed admission to the following delivery and apply unchanged gates."""
import json
from pathlib import Path
import sys
from collections import defaultdict
from statistics import median

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase25.verify import inspect as polls, STAGES, require, verify, p95
from phase23.verify import table


def admission(x):
    event=x['admission']
    s=event['stages']
    expected=(set(STAGES)-{'schema','purge','receipts'})|{'begin','commit','other_exec'}
    require(set(s)==expected,'enqueue stages')
    for b in s.values():
        require(len(b)==4 and all(type(v) is int and v>=0 for v in b),'counter')
        require((b[3]>0 and b[0]>0) or not any(b),'inactive stage')
    require(s['begin'][3]==s['commit'][3]==1 and not s['other_exec'][3],'transaction count')
    require(all(s[k][3] for k in ('dispatch','mutex','prepare','step','cleanup')),'missing measurement')
    require(all(not s[k][3] for k in ('view','arrival','message','extras','finish','open_db','index_check')),
            'unexpected enqueue stage')
    require(all(type(v) is int and v>=0 for k,v in event.items() if k!='stages'),'bad clock')
    require(0==event['start']<=event['entered']<=event['ready']<=event['done']<=event['end']<=x['enqueue']
            and event['connected']<=event['ready'],'admission clock order')
    total=sum(b[0] for b in s.values())
    require(abs(total-1000*(event['done']-event['ready']))<=1000,'handler accounting')
    spans={k:s[k][0]/1e6 for k in ('begin','commit','mutex','dispatch')}
    spans.update(sql=sum(s[k][0] for k in ('prepare','step','cleanup'))/1e6,
                 request=event['ready']/1000,response=(event['end']-event['done'])/1000)
    return dict(**spans,elapsed=event['end']/1000,commit_cpu=s['commit'][1]/1e6,
                worker_wait=event['worker_wait']/1000,client_wait=event['client_wait']/1000)


def inspect(rows):
    clean=[]
    records=defaultdict(list)
    for r in rows:
        samples=[]
        for x in r['samples']:
            parts=admission(x)
            records[r['variant']].append((x,parts))
            samples.append({k:v for k,v in x.items() if k!='admission'})
        clean.append(dict(r,samples=samples))
    data=polls(clean,startup=True)
    for name,items in records.items():
        require(len(items)==600,'admission count')
        x,parts=max(items,key=lambda row:row[1]['elapsed'])
        data[name]['admission']=dict(p95_ms={k:p95([v[k] for _,v in items]) for k in parts},
            worst_ms=parts,mode=x['mode'],batch=x['batch'],trial=x['trial'],sample=x['admission'])
    return data


def report(e):
    data={}
    for host in ('local','hosted'):
        rows=[json.loads(line) for line in (e/(host+'.jsonl')).read_text().splitlines()]
        if host=='local':
            digest=json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
            require(rows[0]['binaries'][0]==digest,'release mismatch')
        data[host]=inspect(rows)
    return data


if __name__=='__main__':
    reviews=verify(here/'evidence',report)
    samples=table(here/'evidence/serials.csv')
    require([r['build'] for r in samples]==['prior','candidate','candidate','prior']*2,'counter order')
    for name in ('prior','candidate'):
        times=[int(r['cpu_ns_per_triplet']) for r in samples if r['build']==name]
        require(min(times)>0,'CPU clock')
        print(name,'median CPU ns per triplet',median(times))
    if '--strict' in sys.argv and reviews:
        sys.exit(1)
