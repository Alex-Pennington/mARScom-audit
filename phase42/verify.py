"""Verify Phase 42 cursor and lock accounting on the Phase 41 timeline."""
from pathlib import Path
import json
import sys

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase41.verify import (hosts,lines,limit,misses,order,replay_report,require,
                            spikes,summarize,verify,stats,trace as timeline,
                            cohort as step_cohort,names)

sites=('status','counts','parts','registry','settings','auto')
groups=('head','usage','tail')
ops=('reset','clear','column')
counts=(3,0,2,3,3,5,3,3,0)


def trace(t,cold=False):
    require(len(t)==161 and all(type(x) is int and x>=0 for x in t),'trace shape')
    r=timeline(t[:110],cold)
    locks={}
    for i,site in enumerate(sites):
        elapsed,cpu,wait,held=t[110+4*i:114+4*i]
        require(held>0,'lock sample')
        locks[site]=dict(acquire=elapsed,cpu=cpu,wait=wait,held=held)
    def total(site):
        return locks[site]['acquire']+locks[site]['held']
    require(total('counts')<=locks['status']['held'] and total('status')<=r['head_wall'],'head locks')
    require(sum(total(k) for k in sites[2:])<=r['usage_wall'],'usage locks')
    require(sum(x['wait'] for x in locks.values())<=r['handler_wait'],'lock wait')
    r['locks']=locks
    r['acquire']=sum(x['acquire'] for x in locks.values())
    r['cursor']={}
    require(t[134::3]==list(counts),'cursor counts')
    for j,group in enumerate(groups):
        wall=0
        for i,op in enumerate(ops):
            pos=134+j*9+i*3
            count,elapsed,cpu=t[pos:pos+3]
            require(count or not (elapsed or cpu),'unused cursor')
            r['cursor'][group+'_'+op]=dict(wall=elapsed,cpu=cpu)
            wall+=elapsed
        require(wall+r[group+'_step_wall']+r[group+'_prepare_wall']<=r[group+'_wall'],'cursor partition')
    for op in ops:
        r[op]=sum(r['cursor'][g+'_'+op]['wall'] for g in groups)
    return r


def cohort(rows):
    result=step_cohort(rows)
    result['metrics'].update({k:stats(r[k] for r in rows) for k in ('acquire',*ops)})
    for group in ('locks','cursor'):
        result[group]={k:{m:stats(r[group][k][m] for r in rows) for m in v}
                       for k,v in rows[0][group].items()}
    return result


def construction(p):
    require(len(p['init'])==2,'engine count')
    prev=0
    for x in p['init']:
        require(len(x)==4 and all(type(v) is int and v>=0 for v in x),'engine counters')
        start,end,cpu,wait=x
        require(prev<start<end and cpu>0,'engine order')
        prev=end
    return [dict(side=i,wall=b-a,cpu=c,wait=w) for i,(a,b,c,w) in enumerate(p['init'])]


def diagnostic(p):
    require(p['cpus']==[2,3] and len(p['growth'])==2 and min(p['growth'])>0,'placement')
    require(len(p['calls'])==100,'trace count')
    startup=p['startup']
    require([x['side'] for x in startup if x['ready']]==[0,1],'ready pair')
    construction(p)
    side=end=0
    seen=set()
    for x in startup:
        require(x['side']==side and side<2 and type(x['ready']) is bool and end<x['start'],'startup order')
        require(p['init'][side][1]<=x['start']+x['trace'][4],'engine after accept')
        end=x['start']+x['trace'][3]
        yield ('cold' if side not in seen else 'retry'),side,trace(x['trace'],side not in seen)
        seen.add(side)
        side+=int(x['ready'])
    require(end<p['first_start'],'startup overlap')
    for i,t in enumerate(p['calls'],1):
        yield ('first' if i==1 else 'later'),i,trace(t)


def overlap(p):
    # A's registry acquisition is inside A's first handler. Its exact start
    # isn't exported, so bound the intersection with B's constructor.
    a=p['startup'][0]
    t=a['trace']
    left,right=a['start']+t[5],a['start']+t[6]
    begin,end,_,_=p['init'][1]
    common=max(0,min(right,end)-max(left,begin))
    acquire=t[122]
    return dict(handler_overlap_ns=common,registry_ns=acquire,
                registry_overlap_min_ns=max(0,acquire-(right-left-common)))


def delivery_windows(group, result):
    windows=[]
    for i,b in enumerate(group):
        _,start,end=b['times']
        completed=[sync for w in b['writers'] for t,_,sync in w['cycles'] if start<t<=end]
        require(completed,'no completed writer sync')
        gates={k:g for k,g in result['release'].items() if not k.startswith('status_')}
        windows.append(dict(batch=i+1,throttles=b['throttles'],peak_sync_ns=max(completed),
                            reviews=[k for k,g in gates.items() if g['values'][i]>g['limit']],
                            p95_ms={k:g['values'][i] for k,g in gates.items()}))
    return windows


def analyze(rows):
    require([b['probe']['mode'] for b in rows]==order,'rotation')
    require(len({b['binary'] for b in rows})==1,'binary')
    results,detail={},{}
    for mode in ('control','direct'):
        group=[b for b in rows if b['probe']['mode']==mode]
        results[mode]=summarize(group,confirm=True,low=True,foreground_cpu=(2,3))['idle-short']
        series={}
        for batch,b in enumerate(group,1):
            for stage,i,r in diagnostic(b['probe']):
                series.setdefault(stage,[]).append(dict(batch=batch,position=i,**r))
        init=[item for b in group for item in construction(b['probe'])]
        engines={k:stats(x[k] for x in init) for k in ('wall','cpu','wait')}
        engines['before_request']=sum(b['probe']['init'][x['side']][1]<=x['start']
                                      for b in group for x in b['probe']['startup'])
        detail[mode]=dict(overlaps=[overlap(b['probe']) for b in group],
                          windows=delivery_windows(group,results[mode]),engines=engines,release=spikes(group),first_ms=stats(b['status'][0] for b in group),
                          later_ms=stats(ms for b in group for ms in b['status'][1:]),
                          diagnostics={k:cohort(v) for k,v in series.items()})
    return results,detail


def main():
    e=here/'evidence'
    digest=json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    reports=replay_report(e/'replay',digest,[0,1])
    data,detail={},{}
    for h in hosts:
        rows=lines(e/(h+'.jsonl'))
        data[h],detail[h]=analyze(rows)
        require(h!='local' or rows[0]['binary']==digest,'local release')
    # Summarize both clients together by host without pooling the three startup stages.
    breakdown={}
    for h in hosts:
        breakdown[h]={}
        for stage in ('cold','first','later'):
            groups=[detail[h][m]['diagnostics'][stage] for m in ('control','direct')]
            slow=[r for g in groups for r in g['slow']]
            handler=[r for r in slow if r['largest']=='handler_response']
            breakdown[h][stage]=dict(
                count=sum(g['metrics']['client_total']['count'] for g in groups),
                slow=len(slow),
                lock_majority=sum(2*r['acquire']>r['wall'] for r in slow),
                reset_majority=sum(2*r['reset']>r['wall'] for r in slow),
                column_majority=sum(2*r['column']>r['wall'] for r in slow),
                handler_largest=len(handler),
                majority_steps_in_handler=sum(2*r['step_wall']>r['wall'] for r in handler),
                handler_preempted=sum(r['forced']>0 for r in slow),
                handler_wait_over_ms=sum(r['handler_wait']>1000000 for r in slow),
                client_wait_over_ms=sum(r['client_wait']>1000000 for r in slow),
                longest_step={n:sum(r['longest']==n for r in slow) for n in names})
    for name,obj in [('breakdown',breakdown),('replays',reports),('summary',data),('calls',detail)]:
        path=e/(name+'.json')
        payload=json.dumps(obj,indent=2,sort_keys=True,allow_nan=False)+'\n'
        if '--write' in sys.argv:
            path.write_text(payload)
        require(path.read_text()==payload,'stale '+name)
    reviews=verify(e,lambda _:data)
    require(reviews==len(reports)+sum(sum(misses(v).values()) for v in data.values()),'review count')
    failures={}
    for k in ('control','direct'):
        batch=sum(misses(d)[k] for d in data.values())
        single=sum(d[k]['slow_calls'] for d in data.values())
        traced=sum(sum(len(c["slow"]) for c in d[k]["diagnostics"].values()) for d in detail.values())
        print(k,'batch misses',batch,'release calls above',limit,single,'diagnostic spikes',traced)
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
