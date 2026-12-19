"""Recompute release gates and diagnostic partitions without conflating the runs."""
from pathlib import Path
from math import ceil
import json
import statistics
import sys

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase38.verify import (hosts,lines,limit,misses,order,partition,replay_report,require,
                            spikes,summarize,verify)

buckets=('dispatch','head','fields','usage','tail')
fields=('wall','cpu','prepares','steps','prepare_wall','step_wall','sql_cpu')


def header(t, cold=False):
    require(len(t)==48 and all(type(x) is int and x>=0 for x in t),'trace shape')
    spans=partition(t[:9])
    accept_cost,poll,poll_wait,handler_wait=t[9:13]
    ready=t[4]-accept_cost
    require(0<=ready<=t[4] and poll>0,'worker ordering')
    result=dict(client_total=t[3],client_wait=t[8],connect=t[0],send=t[1]-t[0],
                client_to_poll_return=ready,poll_to_accept=accept_cost,
                poll_wait=poll_wait,handler_wait=handler_wait,
                poll_after_connect=max(0,ready-t[0]),poll_after_send=max(0,ready-t[1]),
                poll_start_after_request=max(0,ready-poll),**spans)
    total={f:0 for f in fields}
    for i,name in enumerate(buckets):
        b=dict(zip(fields,t[13+7*i:20+7*i]))
        require(b['wall']>0 and b['prepare_wall']+b['step_wall']<=b['wall'],'bucket')
        for key,value in b.items():
            total[key]+=value
            result[name+'_'+key]=value
    require(total['wall']==spans['handler_response'],'handler partition')
    require(total['steps']==10 and total['sql_cpu']>0,'query telemetry')
    require(total['prepares']==(5 if cold else 0),'unexpected prepare count')
    require((total['prepare_wall']>0)==cold,'prepare time')
    result.update(total)
    result['sql_wall']=total['prepare_wall']+total['step_wall']
    result['non_sql_wall']=total['wall']-result['sql_wall']
    return result


names=('states','receipts','unacked','parts','settings_row','settings_done','auto','duty','net','schedule')
ids=[1,2,3,4,5,5,6,7,8,9]


def trace(t,cold=False):
    require(len(t)==110 and all(type(x) is int and x>=0 for x in t),'trace shape')
    r=header(t[:48],cold)
    require(t[50::6]==ids,'statement order')
    r['forced'],r['voluntary']=t[48:50]
    spans=partition(t[:9])
    r['largest']=max(spans,key=spans.get)
    steps={}
    for i,name in enumerate(names):
        _,wall,cpu,wait,forced,voluntary=t[50+6*i:56+6*i]
        require(wall>0,'empty step')
        steps[name]=dict(wall=wall,cpu=cpu,wait=wait,forced=forced,voluntary=voluntary)
    for bucket,first,end in [('head',0,3),('usage',3,7),('tail',7,10)]:
        require(sum(steps[n]['wall'] for n in names[first:end])==r[bucket+'_step_wall']
                and r[bucket+'_steps']==end-first,'step partition')
    for key,expected in [('wait','handler_wait'),('forced','forced'),('voluntary','voluntary'),('cpu','sql_cpu')]:
        require(sum(x[key] for x in steps.values())<=r[expected],'nested '+key)
    r['longest']=max(steps,key=lambda n:steps[n]['wall'])
    r['queries']=steps
    return r


def stats(values):
    a=sorted(values)
    return dict(count=len(a),median=statistics.median(a),p95=a[ceil(.95*len(a))-1],peak=a[-1])


def cohort(rows):
    slow=[r for r in rows if r['client_total']>limit*1e6]
    return dict(slow=slow,metrics={k:stats(r[k] for r in rows) for k in
                ('client_total','handler_response','cpu','prepare_wall','step_wall','handler_wait','client_wait')},
                forced=sum(bool(r['forced']) for r in rows),
                queries={n:dict(wall=stats(r['queries'][n]['wall'] for r in rows),
                                cpu=stats(r['queries'][n]['cpu'] for r in rows),
                                wait=stats(r['queries'][n]['wait'] for r in rows),
                                forced=sum(bool(r['queries'][n]['forced']) for r in rows)) for n in names})


def diagnostic(p):
    require(p['cpus']==[2,3] and len(p['growth'])==2 and min(p['growth'])>0,'placement')
    require(len(p['calls'])==100,'trace count')
    startup=p['startup']
    require([x['side'] for x in startup if x['ready']]==[0,1],'ready pair')
    side=end=0
    seen=set()
    for x in startup:
        require(x['side']==side and side<2 and type(x['ready']) is bool and end<x['start'],'startup order')
        end=x['start']+x['trace'][3]
        yield ('cold' if side not in seen else 'retry'),side,trace(x['trace'],side not in seen)
        seen.add(side)
        side+=int(x['ready'])
    require(end<p['first_start'],'startup overlap')
    for i,t in enumerate(p['calls'],1):
        yield ('first' if i==1 else 'later'),i,trace(t)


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
        detail[mode]=dict(release=spikes(group),first_ms=stats(b['status'][0] for b in group),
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
                slow=len(slow),handler_largest=len(handler),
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
