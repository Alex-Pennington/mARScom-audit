"""Recompute release gates and diagnostic partitions without conflating the runs."""
from pathlib import Path
import json
import statistics
import sys

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase38.verify import (hosts,lines,limit,misses,order,partition,replay_report,require,
                            spikes,summarize,verify)

buckets=('dispatch','head','fields','usage','tail')
fields=('wall','cpu','prepares','steps','prepare_wall','step_wall','sql_cpu')


def trace(t, previous=False):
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
    require(total['prepares']==(6 if previous else 0),'unexpected prepare count')
    require((total['prepare_wall']>0)==previous,'prepare time')
    result.update(total)
    result['sql_wall']=total['prepare_wall']+total['step_wall']
    result['non_sql_wall']=total['wall']-result['sql_wall']
    return result


def analyze(rows, crossover=False, wide=False):
    if wide:
        require([b['probe']['mode'] for b in rows]==['direct']*len(order),'client')
        require(len({b['binary'] for b in rows})==1,'binary')
    elif crossover:
        require([b['probe']['mode'] for b in rows]==['direct']*len(order),'client')
        require(len({b['binary'] for b in rows})==2,'versions')
    else:
        require([b['probe']['mode'] for b in rows]==order,'rotation')
        require(len({b['binary'] for b in rows})==1,'binary')
    results,detail={},{}
    labels = ('previous','reuse') if crossover else ('control','direct')
    if wide:
        labels=('dual','wide')
    for mode,arm in zip(labels,('control','direct')):
        group=[b for b,k in zip(rows,order) if k==arm]
        cpus=(2,3,4) if mode=='wide' else (2,3)
        results[mode]=summarize(group,confirm=True,low=True,foreground_cpu=cpus)['idle-short']
        samples,slow=[],[]
        for n,b in enumerate(group,1):
            p=b['probe']
            require(p['cpus']==list(cpus) and len(p['growth'])==2 and min(p['growth'])>0,'placement')
            require(len(p['calls'])==100,'trace count')
            for i,t in enumerate(p['calls'],1):
                r=trace(t,previous=mode=="previous")
                samples.append(r)
                if r['client_total']>limit*1e6:
                    spans=partition(t[:9])
                    slow.append(dict(batch=n,trial=i,largest=max(spans,key=spans.get),
                                     handler_bucket=max(buckets,key=lambda k:r[k+'_wall']),**r))
        stats={}
        for key in samples[0]:
            values=sorted(r[key] for r in samples)
            stats[key]=dict(median=statistics.median(values),p95=values[1519],maximum=values[-1])
        detail[mode]=dict(release=spikes(group),traced=slow,stats=stats)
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
    prior=lines(here.parent/'phase39/evidence/local.jsonl')
    history=spikes([b for b in prior if b['probe']['mode']=='direct'])
    require([(s['batch'],s['trial']) for s in history]==[(2,1),(2,2),(15,56)],'prior calls')
    cross=lines(e/'compare.jsonl')
    expected=[prior[0]['binary'] if a=='control' else digest for a in order]
    require([b['binary'] for b in cross]==expected,'crossover order')
    scores,calls=analyze(cross,True)
    comparison=dict(history=history,scores=scores,calls=calls)
    placement=lines(e/'wide.jsonl')
    require(placement[0]['binary']==digest,'wide release')
    layouts,details=analyze(placement,wide=True)
    for name,obj in [('placement',dict(scores=layouts,calls=details)),('comparison',comparison),('replays',reports),('summary',data),('calls',detail)]:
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
        traced=sum(len(d[k]['traced']) for d in detail.values())
        print(k,'batch misses',batch,'release calls above',limit,single,'diagnostic spikes',traced)
        failures[k]=batch+single
    extra=misses(dict(control=scores['previous'],direct=scores['reuse']))
    for k,label in [('direct','reuse'),('control','previous')]:
        count=scores[label]['slow_calls']
        print('Crossover',label,'batch misses',extra[k],'slow release calls',count)
        if k=='direct':
            failures[k]+=count+extra[k]
    for label,n in misses(layouts).items():
        count=layouts[label]['slow_calls']
        print('Placement',label,'batch misses',n,'slow release calls',count)
        failures['direct']+=count+n
    print('Replay reviews',reports)
    failed=bool(reports or failures['direct'])
    print('Individual qualification','FAIL' if failed else 'PASS')
    if '--strict' in sys.argv and (failed or failures['control']):
        sys.exit(1)
    if '--check-candidate' in sys.argv and failed:
        sys.exit(1)


if __name__=='__main__':
    main()
