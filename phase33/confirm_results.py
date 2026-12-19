"""Reproduce the follow-up, retaining all Phase 33 controls and the 47 original misses."""
from pathlib import Path
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from phase33.verify import limit,p95,here,history,lines,matrix,require,replay,exceptions,verify
from phase33.confirmation import verify_inputs
from phase33.qualify import qualify

original=here/'evidence'
follow=here/'confirmation'
hosts=('local','hosted','repeat')


def misses(results):
    return {k:sum(len(g['values'])-g['passed'] for g in r['release'].values())
            for k,r in results.items()}


def compare():
    history()
    prior=json.loads((original/'summary.json').read_text())
    before={h:matrix(lines(original/(h+'.jsonl'))) for h in hosts}
    require(before==prior,'original phase 33 results changed')
    previous={h:misses(before[h]) for h in hosts}
    require(sum(sum(v.values()) for v in previous.values())==22,'prior 22 reviews')
    digest=json.loads((follow/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    local=[folder/'local.jsonl' for folder in (original,follow)]
    _,check=verify_inputs(local,follow/'replay',digest)
    data={}
    details={}
    for h in hosts:
        rows=lines(follow/(h+'.jsonl'))
        data[h]=matrix(rows)
        details[h]=exceptions(rows)
        for layout in data[h]:
            series=[r for r in rows if r['variant']==layout]
            for i,r in enumerate(series,1):
                values=r['delivery']['enqueue'][2::4]
                if p95(values)>limit:
                    cases=[dict(trial=n,ms=t) for n,t in enumerate(values,1) if t>limit]
                    details[h].append(dict(policy=layout,batch=i,metric='priority_P_enqueue',
                                           p95=p95(values),limit=limit,cases=cases))
        require(len(details[h])==sum(misses(data[h]).values()),'missing exception details')
    all_runs=[*before.values(),*data.values()]
    return {'summary.json':data,'assessment.json':dict(
        previous=previous,current={h:misses(data[h]) for h in hosts},
        exceptions=details,previous_P=replay(original),current_P=check,
        qualified=qualify(all_runs,idle=True))}


if __name__=='__main__':
    out=compare()
    for name,obj in out.items():
        path=follow/name
        content=json.dumps(obj,indent=2,sort_keys=True,allow_nan=False)+'\n'
        if '--write' in sys.argv:
            path.write_text(content)
        require(path.read_text()==content,'stale '+name)
    reviews=verify(follow,lambda _:out['summary.json'])
    print('Passing disjoint layouts across both series',sorted(out['assessment.json']['qualified']))
    if '--strict' in sys.argv and reviews:
        sys.exit(1)
