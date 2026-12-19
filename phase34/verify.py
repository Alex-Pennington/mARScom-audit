"""Rebuild loaded release gates separately from scheduler and transaction diagnostics."""
from collections import Counter
import json
from pathlib import Path
import sys

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase28.verify import measure
from phase31.verify import status
from phase33.verify import limit,lines,matrix,p95,replay,require,verify
from phase33.confirm_results import compare,hosts,misses
from phase33.qualify import qualify
from phase34.policy import replacement


def history():
    data=compare()['assessment.json']
    expected=json.loads((here.parent/'phase33/confirmation/assessment.json').read_text())
    require(json.loads(json.dumps(data))==expected,'stale Phase 33 assessment')
    counts=Counter(x['metric'] for group in data['exceptions'].values() for x in group)
    require(counts==dict(status=18,inbox=10,frame_ack=6,enqueue=2,priority_P_enqueue=1),
            'prior 37 changed')
    return data


def original_spike():
    source=here.parent/'phase33/confirmation/hosted.jsonl'
    b=[x for x in lines(source) if x['variant']=='idle'][6]
    values=b['delivery']['enqueue']
    trials=[(i,v) for i,v in enumerate(values[2::4],1) if v>limit]
    require(trials==[(4,31.507636),(16,20.347274)],'original P spike changed')
    # End the first segment with the last P exceedance. This is descriptive only.
    cut=trials[-1][0]*4
    def maxima(series):
        return {p:max(series[i::4]) for i,p in enumerate('ZOPR')}
    _,start,end=b['times']
    writers=[max(sync for t,_,sync in w['cycles'] if start<t<=end)/1e6 for w in b['writers']]
    return dict(trials=trials,through_last_spike_ms=maxima(values[:cut]),
                subsequent_ms=maxima(values[cut:]),writer_peak_ms=writers)


def diagnostics(group):
    status_rows=[]
    entries=[]
    for batch,b in enumerate(group,1):
        t=b['probe']
        require(t['cpus']==b['cpus'] and len(t['delta'])==2 and
                all(type(x) is int and x>0 for x in t['delta']),'probe placement or progress')
        require(len(t['client'])==100 and len(t['priority'])==25,'probe count')
        for duration,wait in t['client']:
            require(type(duration) is int and type(wait) is int and duration>0 and 0<=wait<=duration,'client waits')
            status_rows.append((duration/1e6,wait/1e6))
        for n,msg in enumerate(t['priority'],1):
            require((msg['batch'],msg['trial'],msg['mode'])==(batch,n,'ACP127-P'),'probe order')
            row=measure(msg)['enqueue']
            entries.append(dict(row,batch=batch,trial=n))
    slow=[(d,w) for d,w in status_rows if d>status]
    return dict(status_p95=p95([d for d,w in status_rows]),status_slow=len(slow),
                client_wait_half=sum(w*2>=d for d,w in slow),
                p95={field:p95([r[field] for r in entries]) for field in
                     ('total','gap','mutex','work','commit','wal','commit_wait','observation','client_wait')},
                worst=max(entries,key=lambda x:x['total']),
                over_reference=[r for r in entries if r['total']>limit])


def analyze(rows):
    result=matrix(rows)
    probe=rows[0]['probe']['binary']
    require(len(bytes.fromhex(probe))==32 and probe!=rows[0]['binary'] and
            all(b['probe']['binary']==probe for b in rows),'probe identity')
    detail={}
    for policy,r in result.items():
        group=[b for b in rows if b['variant']==policy]
        failures=[]
        for key,gate in r['release'].items():
            for i,v in enumerate(gate['values']):
                if v>gate['limit']:
                    issue=dict(batch=i+1,metric=key,value=v,limit=gate['limit'])
                    if key=='priority_P_enqueue':
                        issue['trials']=[(n,t) for n,t in enumerate(group[i]['delivery']['enqueue'][2::4],1)
                                         if t>limit]
                    failures.append(issue)
        single=[dict(batch=n,trial=i,ms=t) for n,b in enumerate(group,1)
                for i,t in enumerate(b['delivery']['enqueue'][2::4],1) if t>limit]
        detail[policy]=dict(failures=failures,diagnostic=diagnostics(group),individual_P_over_reference=single)
    return result,detail


def report(e):
    prior=history()
    digest=json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    data={}
    detail={}
    for host in hosts:
        rows=lines(e/(host+'.jsonl'))
        require(host!='local' or rows[0]['binary']==digest,'wrong replay binary')
        data[host],detail[host]=analyze(rows)
    approved={name:rates for name,rates in qualify(list(data.values())).items()
              if name in prior['qualified']}
    reviews={host:misses(run) for host,run in data.items()}
    return {'summary.json':data,'analysis.json':dict(
        prior=prior['current'],original_spike=original_spike(),reviews=reviews,measurements=detail,replay=replay(e),
        approved=approved,replacements={k:v for k,v in replacement.items() if v in approved})}


if __name__=='__main__':
    e=here/'evidence'
    results=report(e)
    for name,value in results.items():
        payload=json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+'\n'
        path=e/name
        if '--write' in sys.argv:
            path.write_text(payload)
        require(path.read_text()==payload,'stale '+name)
    reviews=verify(e,lambda _:results['summary.json'])
    print('Eligible layouts',sorted(results['analysis.json']['approved']))
    if '--check-targets' in sys.argv:
        require(results['analysis.json']['replacements']==replacement,'unqualified isolation destination')
    if '--strict' in sys.argv and reviews:
        sys.exit(1)
