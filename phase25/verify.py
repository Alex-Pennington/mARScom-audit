"""Recompute exclusive per-poll costs, then replay the unchanged Phase 24 gates."""
from collections import Counter, defaultdict
from statistics import median
import json
from pathlib import Path
import sys

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase24.verify import analyze, p95, require, verify
from phase25.stages import STAGES

groups = dict(sqlite=STAGES[7:], mutex=['mutex'], arrival=['arrival'],
              response=['message','extras','finish'], other=['dispatch','view'])
ddl = ['schema','purge','receipts','index_check']


def validate(p, final, startup=False):
    spans=p['stages']
    require(set(spans)==set(STAGES),'stage names')
    for name,values in spans.items():
        require(len(values)==4 and all(type(v) is int and v>=0 for v in values),'counter')
        wall,cpu,voluntary,calls=values
        require((wall>0 and calls>0) or not any(values),'inactive stage')
    calls={k:v[3] for k,v in spans.items()}
    require(all(calls[k]==1 for k in ('dispatch','view','message')),'handler entry')
    require(all(calls[k]>0 for k in ('mutex','prepare','step','cleanup')),'missing wrapper')
    require(calls['arrival']<=int(p['side']=='receiver'),'arrival side')
    full=calls['finish']
    require(full in (0,1) and (full or (not final and p['side']=='receiver')),'missing reply')
    require(all(calls[k]==full for k in ['extras','open_db']),'incomplete inbox')
    require(all(calls[k]==(0 if startup else full) for k in ddl),'inbox schema placement')
    duration=sum(b[0] for b in spans.values())
    require(abs(duration-1000*(p['done']-p['ready']))<=1000,'elapsed mismatch')


def summarize(records):
    # All aggregations start with individual requests. Never add stage p95s.
    times=defaultdict(list)
    leaders=Counter()
    slow=Counter()
    warm=[]
    first=[]
    initialized=set()
    for ident,p in records:
        s=p['stages']
        wall={k:sum(s[n][0] for n in names) for k,names in groups.items()}
        duration=sum(wall.values())
        times['handler'].append(duration)
        for k,v in wall.items():
            times[k].append(v)
        for k in groups['sqlite']:
            times[k].append(s[k][0])
        times['ddl'].append(sum(s[k][0] for k in ddl))
        for k,names in groups.items():
            times[k+'_cpu'].append(sum(s[n][1] for n in names))
            times[k+'_off_cpu'].append(max(0,wall[k]-times[k+'_cpu'][-1]))
        if s['finish'][3]:
            target=warm if ident['batch'] in initialized else first
            target.append(times['ddl'][-1])
            initialized.add(ident['batch'])
        if duration>=10_000_000:
            category=max(wall,key=wall.get)
            leaders[category]+=1
            if category=='sqlite':
                slow[max(groups['sqlite'],key=lambda k:s[k][0])]+=1
    index=times['handler'].index(max(times['handler']))
    ident,p=records[index]
    return dict(polls=len(records),complete=sum(r['stages']['finish'][3] for _,r in records),
                p95_ms={k:round(p95(v)/1e6,6) for k,v in times.items()},
                first_ddl_ms=[x/1e6 for x in first],
                later_ddl_p95_ms=p95(warm)/1e6 if warm else None,
                later_ddl_max_ms=max(warm)/1e6 if warm else None,
                slow_leaders=dict(leaders),slow_sqlite_leaders=dict(slow),
                worst=dict(**ident,poll=p,ms={k:v[index]/1e6 for k,v in times.items()}))


def inspect(rows, startup=False):
    records=defaultdict(list)
    clean=[]
    for r in rows:
        samples=[]
        for x in r['samples']:
            polls=x['polls']
            for side in ('receiver','sender'):
                calls=[p for p in polls if p['side']==side]
                require(calls,'missing poll side')
                for i,p in enumerate(calls,1):
                    validate(p,i==len(calls),startup)
                    ident=dict(batch=x['batch'],mode=x['mode'],trial=x['trial'],attempt=i,commit=x['commit'])
                    records[r['variant'],side].append((ident,p))
            samples.append(dict(x,polls=[{k:v for k,v in p.items() if k!='stages'} for p in polls]))
        clean.append(dict(r,samples=samples))
    result=analyze(clean)
    for (variant,side),items in records.items():
        result[variant][side]=summarize(items)
    return result


def report(e):
    data={}
    for host in ('local','hosted'):
        rows=[json.loads(line) for line in (e/(host+'.jsonl')).read_text().splitlines()]
        if host=='local':
            digest=json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
            require(rows[0]['binaries'][0]==digest,'replay binary')
        data[host]=inspect(rows)
    return data


if __name__=='__main__':
    reviews=verify(here/'evidence',report)
    results=json.loads((here/'evidence/summary.json').read_text())
    for host,layouts in results.items():
        for side in ('receiver','sender'):
            rows=[v[side] for v in layouts.values()]
            print(host,side,'polls',sum(r['polls'] for r in rows),
                  'largest stages at 10 ms or above',dict(sum((Counter(r['slow_leaders']) for r in rows),Counter())),
                  'median first schema checks (ms)',median(x for r in rows for x in r['first_ddl_ms']))
    if '--strict' in sys.argv and reviews:
        sys.exit(1)
