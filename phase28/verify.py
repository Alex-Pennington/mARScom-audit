"""Validate identity, chronology and nested waits, then score the release separately."""
import csv
import io
import json
from pathlib import Path
from statistics import median
import sys

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase15.timing import limits, STAGES
from phase24.verify import verify, compare, order, p95, require
from phase28.collect import fields

gates=limits()


def measure(row):
    require(set(row)=={'mode','batch','trial','tx','client_wait',*STAGES},'delivery fields')
    require(set(row['tx'])==set(row['client_wait'])==set(STAGES),'incomplete delivery')
    prev=observed=wait=0
    out=dict(batch=row['batch'],trial=row['trial'],mode=row['mode'])
    for key in STAGES:
        t=row['tx'][key]
        require(set(t)==set(fields) and all(type(v) is int and v>=0 for v in t.values()),'trace counters')
        end=row[key]
        client=row['client_wait'][key]
        require(type(end) is int and type(client) is int and observed<=end and wait<=client,'client order')
        require(prev<=t['lock']<=t['acquired']<=t['start']<=t['begin']<t['end']<=end,'transaction order')
        commit=t['end']-t['begin']
        require(t['calls'] and t['wal'] and t['wal']+t['other']<=commit,'sync coverage')
        require(t['wal_wait']<=t['commit_wait']<=t['wait'],'scheduler nesting')
        values=dict(total=end,client_wait=client,gap=t['lock']-prev,mutex=t['acquired']-t['lock'],
                    work=t['begin']-t['acquired'],commit=commit,worker_wait=t['wait'],
                    commit_wait=t['commit_wait'],wal=t['wal'],wal_wait=t['wal_wait'],
                    observation=end-t['end'])
        out[key]={k:v/1e6 for k,v in values.items()}
        prev,observed,wait=t['end'],end,client
    return out


def summarize(samples):
    for i,x in enumerate(samples):
        require((x['batch'],x['trial'],x['mode'])==(i//100+1,i%100//4+1,'ACP127-'+'ZOPR'[i%4]),
                'message order')
    rows=list(map(measure,samples))
    result={}
    for k in STAGES:
        items=[r[k] for r in rows]
        result[k]=dict(commit_p95=p95([x['commit'] for x in items]),
                       wal_p95=p95([x['wal'] for x in items]),
                       commit_max=max(x['commit'] for x in items),
                       commits_5ms=sum(x['commit']>=5 for x in items))
    result['gates']={}
    for key,limit in gates.items():
        batches=[[x[key]['total'] for x in rows[i+1:i+100:4]] for i in range(0,len(rows),100)]
        result['gates'][key]=[p95(group) for group in batches]
    return result


def attribute(x,key):
    # Stop at this milestone. Later transactions may overlap client observation.
    path=STAGES[:STAGES.index(key)+1]
    z=x[key]
    sums={field:sum(x[k][field] for k in path)
          for field in ('gap','mutex','work','commit','wal','worker_wait','commit_wait','wal_wait')}
    parts={k+'_'+field:x[k][field] for k in path for field in ('gap','mutex','work','commit')}
    parts['observation']=z['observation']
    require(abs(sum(parts.values())-z['total'])<1e-6,'path partition')
    return dict(total=z['total'],**sums,observation=z['observation'],client_wait=z['client_wait'],
                largest=max(parts,key=parts.get))


def group_stats(rows):
    result={}
    for key,limit in gates.items():
        records=[attribute(x,key) for x in rows]
        groups={}
        for name,flag in [('above',True),('within',False)]:
            group=[a for a in records if (a['total']>limit)==flag]
            stats=dict(count=len(group))
            if group:
                stats['median']={k:median(r[k] for r in group) for k in group[0] if k!='largest'}
                stats['wal_half']=sum(a['wal']>=a['total']/2 for a in group)
                stats['wait_half']=sum(max(a['client_wait'],a['worker_wait'])>=a['total']/2 for a in group)
            groups[name]=stats
        # Compare each exception to passing priority O peers from its own
        # station process, policy and run. Never borrow controls across starts.
        paired=[]
        for i in range(0,len(records),25):
            batch=records[i:i+25]
            controls=[a for a in batch if a['total']<=limit]
            if controls:
                base={k:median(a[k] for a in controls) for k in controls[0] if k!='largest'}
                paired.extend({k:a[k]-v for k,v in base.items()} for a in batch if a['total']>limit)
        groups['matched']=dict(count=len(paired),median_delta={
            k:median(a[k] for a in paired) for k in paired[0]} if paired else {})
        result[key]=groups
    return result


def overlap(row):
    # Only the part of the ACK commit before inbox observation can overlap.
    ack=row['tx']['frame_ack']
    return max(0,min(row['inbox'],ack['end'])-ack['begin'])/1e6


def analyze(e, transform=None, layouts=None):
    data={}
    lines=[]
    priority=[]
    release=[]
    for host in ('local','hosted'):
        raw=list(map(json.loads,(e/(host+'.jsonl')).read_text().splitlines()))
        if host=='local':
            require(raw[0]['binaries'][0]==json.loads((e/'replay/manifest.json').read_text())
                    ['binaries']['bP/appliance-core'],'release identity')
        if transform is not None:
            raw=transform(host,raw)
        data[host]=compare(raw,order if layouts is None else layouts,summarize)
        for batch in raw:
            for trial,r in enumerate(batch['samples'][1::4],1):
                times={s:batch['delivery'][s][4*(trial-1)+1] for s in STAGES}
                misses=[s for s in STAGES if times[s]>gates[s]]
                if misses:
                    release.append(dict(host=host,policy=batch['variant'],batch=r['batch'],trial=trial,
                                        exceeded='+'.join(misses),**times))
                x=measure(r)
                priority.append(x)
                bad=[k for k in STAGES if x[k]['total']>gates[k]]
                if bad:
                    line=dict(host=host,policy=batch['variant'],batch=x['batch'],trial=x['trial'],
                              exceeded='+'.join(bad))
                    for key in STAGES:
                        line.update({key+'_'+k:round(v,6) for k,v in x[key].items()})
                        for edge in ('begin','end'):
                            line[key+'_'+edge]=r['tx'][key][edge]/1e6
                        line[key+'_largest']=attribute(x,key)['largest']
                    line["ack_commit_before_inbox_observation"]=overlap(r)
                    lines.append(line)
    return data,group_stats(priority),csv_text(lines),csv_text(release)


def csv_text(lines):
    buf=io.StringIO()
    if lines:
        writer=csv.DictWriter(buf,fieldnames=lines[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(lines)
    return buf.getvalue()


if __name__=='__main__':
    e=here/'evidence'
    data,groups,cases,release=analyze(e)
    outputs={'summary.json':data,'comparison.json':groups,'exceptions.csv':cases,'release-exceptions.csv':release}
    for name,content in outputs.items():
        value=content if isinstance(content,str) else json.dumps(content,indent=2,sort_keys=True,allow_nan=False)+'\n'
        if '--write' in sys.argv:
            (e/name).write_text(value)
        require((e/name).read_text()==value,'stale '+name)
    reviews=verify(e,lambda _:data)
    if '--strict' in sys.argv and reviews:
        sys.exit(1)
