"""Reconstruct historical release misses and independently join new WAL samples."""
from pathlib import Path
from bisect import bisect_right
from collections import Counter
import json
import sys

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase28.verify import measure, attribute, STAGES
from phase41.verify import (hosts,lines,limit,misses,order,replay_report,require,
                            spikes,summarize,verify,stats)
from phase42.verify import delivery_windows

priority='priority_P_enqueue'
keys=(*STAGES,priority)


def milestone(key):
    return ('enqueue',2) if key==priority else (key,1)


def rank(values):
    require(len(values)==25,'precedence count')
    return sorted((v,i) for i,v in enumerate(values,1))[23]


def release(host,rows):
    require([b['probe']['mode'] for b in rows]==order,'client rotation')
    require(len({b['binary'] for b in rows})==1,'mixed build')
    results,ledger={},[]
    for mode in ('control','direct'):
        group=[b for b in rows if b['probe']['mode']==mode]
        results[mode]=r=summarize(group,confirm=True,low=True,foreground_cpu=(2,3))['idle-short']
        for b,w in zip(group,delivery_windows(group,r)):
            for key in keys:
                stage,index=milestone(key)
                gate=r['release'][key]
                value,trial=rank(b['delivery'][stage][index::4])
                require(value==w['p95_ms'][key],'release rank')
                if value>gate['limit']:
                    ledger.append(dict(host=host,client=mode,batch=w['batch'],gate=key,
                        trial=trial,precedence='ZOPR'[index],p95_ms=value,limit_ms=gate['limit'],
                        peak_writer_ms=w['peak_sync_ns']/1e6,throttles=w['throttles']))
    return results,ledger


def historical():
    directory=here.parent/'phase42/evidence'
    archived=json.loads((directory/'summary.json').read_text())
    all_rows=[]
    for h in hosts:
        scores,ledger=release(h,lines(directory/(h+'.jsonl')))
        require(scores==archived[h],'historical summary')
        all_rows.extend(ledger)
    require(Counter(x['gate'] for x in all_rows)==
            dict(inbox=20,frame_ack=15,enqueue=6,priority_P_enqueue=2),'historical gates')
    return all_rows


def overlaps(writers,left,right):
    # Each writer has non-overlapping, chronologically ordered intervals.
    for windows in writers:
        i=bisect_right(windows,[left,float('inf')])
        if any(a<right and b>left for a,b in windows[max(0,i-1):i+1]):
            return True
    return False


def diagnostic(p,number):
    rows=p['samples']
    require(len(rows)==100 and len(p['writers'])==2,'diagnostic shape')
    end=rows[-1]['offset']+rows[-1]['frame_ack']
    for windows in p['writers']:
        prev=None
        for a,b in windows:
            require(type(a) is int and type(b) is int and a<b and b>=0 and
                    (prev is None or prev<=a),'writer order')
            prev=b
        require(len(windows)>=2 and windows[-2][1]<=end<windows[-1][1],'writer coverage')
    samples=[]
    previous=0
    for i,row in enumerate(rows):
        require((row['batch'],row['trial'],row['mode'])==
                (number,i//4+1,'ACP127-'+'ZOPR'[i%4]),'message order')
        offset=row['offset']
        require(type(offset) is int and offset>=previous and (i or offset==0),'client timeline')
        previous=offset+row['frame_ack']
        m=measure({k:v for k,v in row.items() if k not in ('offset','flushes')})
        for key in STAGES:
            tx=row['tx'][key]
            intervals=row['flushes'][key]
            require(len(intervals)==tx['calls'],'flush count')
            prev=offset+tx['begin']
            for a,b in intervals:
                require(type(a) is int and type(b) is int and prev<=a<b<=offset+tx['end'],'WAL order')
                prev=b
            require(sum(b-a for a,b in intervals)==tx['wal'],'WAL duration')
            m[key]['overlap']=any(overlaps(p['writers'],a,b) for a,b in intervals)
        samples.append(m)
    return samples


def analyze(h,rows,prior):
    results,ledger=release(h,rows)
    details={}
    for mode in results:
        group=[(i,b) for i,b in enumerate(rows,1) if b['probe']['mode']==mode]
        raw=[diagnostic(b['probe'],i) for i,b in group]
        metrics={}
        for key in STAGES:
            items=[x[key] for batch in raw for x in batch]
            metrics[key]={}
            for flag,label in [(True,'overlap'),(False,'separate')]:
                subset=[x for x in items if x['overlap']==flag]
                metrics[key][label]={field:stats(x[field] for x in subset)
                    for field in ('wal','commit','worker_wait','wal_wait')} if subset else {}
        diagnostic_gates=[]
        for n,batch in enumerate(raw,1):
            for key in keys:
                stage,index=milestone(key)
                value,trial=rank([x[stage]['total'] for x in batch[index::4]])
                row=batch[(trial-1)*4+index]
                info=attribute(row,stage)
                diagnostic_gates.append(dict(batch=n,gate=key,trial=trial,
                    over=value>results[mode]['release'][key]['limit'],
                    overlap=[s for s in STAGES[:STAGES.index(stage)+1] if row[s]['overlap']],**info))
        for x in prior:
            if x['host']==h and x['client']==mode:
                key=x['gate']
                g=results[mode]['release'][key]
                x['repeat_p95_ms']=g['values'][x['batch']-1]
                x['repeat_over']=x['repeat_p95_ms']>g['limit']
        details[mode]=dict(spikes=spikes([b for _,b in group]),stats_ms=metrics,diagnostic=diagnostic_gates)
    return results,ledger,details


def main():
    e=here/'evidence'
    digest=json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    reports=replay_report(e/'replay',digest,[0,1])
    prior=historical()
    data,detail,ledger={},{},[]
    for h in hosts:
        rows=lines(e/(h+'.jsonl'))
        data[h],entries,detail[h]=analyze(h,rows,prior)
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
    print('Historical misses',len(prior),'corresponding repeat misses',sum(x['repeat_over'] for x in prior))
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
