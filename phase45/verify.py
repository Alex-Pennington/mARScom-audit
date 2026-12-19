"""Verify uninstrumented gates separately from correlated client and worker timelines."""
from pathlib import Path
from collections import Counter
import json
import sys

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase43.verify import (hosts,lines,limit,misses,replay_report,require,spikes,verify,
                            stats,release,overlaps)
from phase43.collect import order

fields=('wall','cpu','wait','forced')
common=('socket_read','invoke','api_entry','dispatch')
status=('head','initial_fields','usage','usage_fields','tail')
send=('request_fields','acp_build','validate','route','policy','address','message',
      'mutex','locked_setup','begin','render','insert_event','commit','wake','return_reply')
client=('prepare','connect','encode','writable','send','readable','read','decode','close')


def history():
    e=here.parent/'phase44/evidence'
    ledger=[]
    for host in hosts:
        _,entries=release(host,lines(e/(host+'.jsonl')))
        ledger.extend(entries)
    require(len(ledger)==34 and ledger==json.loads((e/'delivery.json').read_text()),'prior gates')
    return ledger


def delivery(r,commit):
    times=r['delivery']
    order=('attempt','handoff','rx','received','ack','acked')
    require(set(times)==set(order)|{'inbox','frame_ack'} and
            all(type(x) is int for x in times.values()),'delivery fields')
    stamps=[commit]+[times[k] for k in order]
    require(all(a<=b for a,b in zip(stamps,stamps[1:])),'delivery order')
    require(max(times['received'],r['client'][-1][0])<=times['inbox']<=times['frame_ack']
            and times['acked']<=times['frame_ack'],'observation order')
    keys=('dispatch_gap','attempt_tx','to_receiver','receiver_tx','to_ack','ack_tx')
    return dict(zip(keys,[b-a for a,b in zip(stamps,stamps[1:])]),
                inbox_lag=times['inbox']-times['received'],ack_lag=times['frame_ack']-times['acked'],
                inbox=times['inbox'],frame_ack=times['frame_ack'])


def checkpoints(seq,n):
    require(len(seq)==n and all(len(x)==4 and all(type(t) is int for t in x) for x in seq),'checkpoint shape')
    require(seq[0][1:]==[0,0,0] and all(all(x<=y for x,y in zip(a,b))
            for a,b in zip(seq,seq[1:])),'counter order')


def intervals(labels,points):
    require(len(labels)+1==len(points),'labels')
    return {k:dict(zip(fields,[y-x for x,y in zip(a,b)])) for k,a,b in zip(labels,points,points[1:])}


def trace(r):
    kind=r['kind']
    q=r['queued']
    require(type(q) is int and q in (0,1) and type(kind) is int and kind in (1,2),'request flags')
    c,s=r['client'],r['server']
    labels=common+(status if kind==1 else send)
    checkpoints(c,10)
    checkpoints(s,6-3*q+len(labels)+1)
    require(c[0][0]==0 and c[-1][0]>0,'client origin')
    active=5-3*q
    require(0<=s[active][0]<=s[-2][0]<=c[7][0]<=c[9][0],'response order')
    require(c[3][0]<=s[active+1][0],'request order')
    # The successful poll and the leader lock can start before connect.
    # For queued sockets only the dequeue and worker milestones are known.
    parts={}
    if q:
        parts['through_dequeue']=s[active][0]
    else:
        require(0<=s[3][0],'poll order')
        start=0
        for k,x in zip(('before_worker','leader','before_poll','poll','accept','activate'),s[:6]):
            parts[k]=max(0,x[0])-start
            start=max(0,x[0])
    worker=intervals(labels+('write',),s[active:])
    for k in labels:
        parts[k]=worker[k]['wall']
    parts['response_to_client']=c[7][0]-s[-2][0]
    parts['decode_close']=c[9][0]-c[7][0]
    require(sum(parts.values())==c[-1][0] and min(parts.values())>=0,'path partition')
    out=dict(total=c[-1][0],admission=s[active+1][0],client_wait=c[-1][2],
             client_cpu=c[-1][1],worker_wait=s[-2][2]-s[active][2],
             worker_cpu=s[-2][1]-s[active][1],queued=q,parts=parts,
             largest=max(parts,key=parts.get),client=intervals(client,c),worker=worker)
    out['write_to_ready']=max(0,c[6][0]-s[-1][0])
    out['ready_to_read']=c[7][0]-c[6][0]
    if not q:
        out['listener']=intervals(('leader','before_poll','poll','accept','activate'),s[:6])
        out['poll_after_send']=max(0,s[3][0]-c[5][0])
    if kind==2:
        out['delivery']=delivery(r,s[-4][0])
        end=s[-10]
        out['before_lock']=end[0]
        out['dispatch_to_lock']=end[0]-out['admission']
        out['dispatch_wait']=end[2]-s[active+1][2]
        out['dispatch_cpu']=end[1]-s[active+1][1]
        require(out['dispatch_to_lock']==sum(parts[k] for k in common[1:]+send[:7]),'dispatch sum')
    return out


def batch(p):
    require(p['cpus']==[2,3],'affinity')
    calls=p['calls']
    require([r['kind'] for r in calls]==[1]*100+[2]*100,'workload')
    last=0
    measured=[]
    for i,r in enumerate(calls):
        require(type(r['offset']) is int and r['offset']>=last and (i or r['offset']==0),'call order')
        x=trace(r)
        last=r['offset']+x.get('delivery',{}).get('frame_ack',x['total'])
        measured.append(x)
    last=calls[-1]['offset']+measured[-1]['total']  # Writer sample ends at final send reply.
    require(len(p['writers'])==2,'writer count')
    for w in p['writers']:
        require(len(w)>=2 and w[-2][1]<=last<w[-1][1],'writer coverage')
        prev=None
        for a,b in w:
            require(type(a) is int and type(b) is int and a<b and (prev is None or a>=prev),'writer order')
            prev=b
    for r,x in zip(calls,measured):
        start=r['offset']
        x['writer_overlap']=overlaps(p['writers'],start,start+x['total'])
    return measured


def describe(group,kind,thresholds):
    rows=[]
    for b,measurements in enumerate(group,1):
        sample=measurements[:100] if kind==1 else measurements[100:]
        for i,r in enumerate(sample):
            tag='status' if kind==1 else 'ZOPR'[i%4]
            rows.append(dict(batch=b,position=i+1,tag=tag,**r))
    fields=['total','client_cpu','client_wait','worker_cpu','worker_wait','admission','write_to_ready','ready_to_read']
    if kind==2:
        fields+=['before_lock','dispatch_to_lock','dispatch_wait','dispatch_cpu']
    metrics={k:stats(x[k] for x in rows) for k in fields}
    parts={k:stats(x['parts'][k] for x in rows if k in x['parts'])
           for k in sorted(set().union(*(x['parts'] for x in rows)))}
    slow=[x for x in rows if x['tag'] in thresholds and x['total']>thresholds[x['tag']]*1e6]
    top=sorted(rows,key=lambda x:x['before_lock' if kind==2 else 'total'],reverse=True)[:5]
    stages={key:{field:stats(x['worker'][key][field] for x in rows)
                 for field in ('cpu','wait','forced')} for key in rows[0]['worker']}
    if kind==1:
        split={k:stats(x['total'] for x in rows if (x['position']<=5)==early)
               for k,early in [('first_five',True),('later',False)]}
    else:
        split={tag:stats(x['before_lock'] for x in rows if x['tag']==tag) for tag in 'ZOPR'}
    extra={}
    for name in (['client','delivery'] if kind==2 else ['client']):
        extra[name]={}
        for key in rows[0][name]:
            def value(x):
                v=x[name][key]
                return v['wall'] if name=='client' else v
            peak=max(rows,key=value)
            extra[name][key]=dict(stats(value(x) for x in rows),batch=peak['batch'],
                                  position=peak['position'])
    extra['worker_peaks']={}
    for key in rows[0]['worker']:
        peak=max(rows,key=lambda x:x['worker'][key]['wall'])
        extra['worker_peaks'][key]=dict(peak['worker'][key],batch=peak['batch'],position=peak['position'])
    if kind==2:
        extra['downstream']={}
        for stage,stop,lag in [('inbox','receiver_tx','inbox_lag'),('frame_ack','ack_tx','ack_lag')]:
            events=[]
            for x in rows:
                if x['tag']!='O' or x['delivery'][stage]<=thresholds.get(stage,float('inf'))*1e6:
                    continue
                path={}
                for k,t in x['parts'].items():
                    path[k]=t
                    if k=='commit':
                        break
                for k,t in x['delivery'].items():
                    path[k]=t
                    if k==stop:
                        break
                path[lag]=x['delivery'][lag]
                require(sum(path.values())==x['delivery'][stage],'delivery partition')
                events.append(dict(batch=x['batch'],position=x['position'],total=sum(path.values()),
                                   largest=max(path,key=path.get),parts=path))
            extra['downstream'][stage]=events
    return dict(timing=extra,metrics=metrics,parts=parts,worker_counters=stages,split=split,queued=sum(x['queued'] for x in rows),
                slow=slow,largest=Counter(x['largest'] for x in slow),top=top)


def analyze(host,rows):
    results,ledger=release(host,rows)
    detail={}
    for mode in results:
        group=[b for b in rows if b['probe']['mode']==mode]
        measurements=[batch(b['probe']) for b in group]
        gates=results[mode]['release']
        detail[mode]=dict(release=spikes(group),status=describe(measurements,1,{'status':limit}),
            enqueue=describe(measurements,2,{'O':gates['enqueue']['limit'],'P':gates['priority_P_enqueue']['limit'],
            'inbox':gates['inbox']['limit'],'frame_ack':gates['frame_ack']['limit']}))
    return results,ledger,detail


def main():
    e=here/'evidence'
    digest=json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    reports=replay_report(e/'replay',digest,[0,1])
    prior=history()
    data,detail,ledger={},{},[]
    for h in hosts:
        rows=lines(e/(h+'.jsonl'))
        data[h],entries,detail[h]=analyze(h,rows)
        ledger.extend(entries)
        require(h!='local' or rows[0]['binary']==digest,'local release')
    for name,obj in [('prior',prior),('delivery',ledger),('replays',reports),('summary',data),('calls',detail)]:
        path=e/(name+'.json')
        payload=json.dumps(obj,indent=2,sort_keys=True,allow_nan=False)+'\n'
        if '--write' in sys.argv:
            path.write_text(payload)
        require(path.read_text()==payload,'stale '+name)
    reviews=verify(e,lambda _:data)
    require(reviews==len(reports)+sum(sum(misses(v).values()) for v in data.values()),'review count')
    print("Phase 44 delivery misses",len(prior))
    print('New delivery misses',len(ledger))
    failures={}
    for k in ('control','direct'):
        batch=sum(misses(d)[k] for d in data.values())
        single=sum(d[k]['slow_calls'] for d in data.values())
        print(k,'batch misses',batch,'status calls above',limit,single)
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
