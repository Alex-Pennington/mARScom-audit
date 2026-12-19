"""Score uninstrumented releases independently from the paired socket traces."""
from pathlib import Path
import json
import statistics
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase37.verify import (analyze, dual, hosts, limit, lines, misses, replay_report,
                            require, spikes, summarize, verify)
from phase38.collect import order

stages = ('before_accept','accept_to_handler','handler_response','ready_to_receive','decode_close')


def history():
    result = {}
    for h in hosts:
        rows = lines(here.parent/'phase37/evidence/dual'/(h+'.jsonl'))
        analyze(rows,dual)
        result[h] = spikes(rows)
    require([(h,x['batch'],x['trial']) for h in hosts for x in result[h]] ==
            [('local',3,3),('local',5,90),('local',11,4),('local',11,78)], 'prior changed')
    return result


def partition(t):
    require(len(t)==9 and all(type(x) is int and x>=0 for x in t),'clock')
    connected,sent,received,end,accept,begin,ready,done,wait = t
    require(0<connected<=sent<=received<=end and 0<accept<=begin<=ready<=received
            and ready<=done,'timeline')
    # connect and send can finish on the client after the server starts work.
    return dict(zip(stages,[accept,begin-accept,ready-begin,received-ready,end-received]))


def diagnostic(group, cpus=(2,3), worker=False):
    slow, totals, handlers = [], [], []
    for batch,b in enumerate(group,1):
        p = b['probe']
        require(p['cpus']==list(cpus) and len(p['growth'])==2 and min(p['growth'])>0,'progress')
        require(len(p['calls'])==100,'trace count')
        for trial,t in enumerate(p['calls'],1):
            require(len(t)==(11 if worker else 9),'trace width')
            spans = partition(t[:9])
            extra = {}
            if worker:
                require(all(type(x) is int and x>=0 for x in t[9:]) and t[9]>0,'worker counters')
                extra = dict(handler_cpu_ns=t[9],handler_wait_ns=t[10])
            totals.append(t[3])
            handlers.append(spans['handler_response'])
            if t[3]>limit*1e6:
                slow.append(dict(batch=batch,trial=trial,total_ns=t[3],spans_ns=spans,
                                 longest=max(spans,key=spans.get),client_wait_ns=t[8],**extra,
                                 connect_ns=t[0],send_ns=t[1]-t[0],server_send_ns=t[7]-t[6]))
    return dict(count=len(totals),median_ns=statistics.median(totals),
                handler_median_ns=statistics.median(handlers),slow=slow)


def score(rows):
    require([b['probe']['mode'] for b in rows]==order,'rotation')
    require(len({b['binary'] for b in rows})==1,'binary mismatch')
    result,detail = {},{}
    for mode in dict.fromkeys(order):
        group = [b for b in rows if b['probe']['mode']==mode]
        result[mode] = summarize(group,confirm=True,low=True,foreground_cpu=(2,3))['idle-short']
        detail[mode] = dict(release=spikes(group),diagnostic=diagnostic(group))
    return result,detail


def followup(rows):
    masks = {'control':(2,3), 'direct':(2,3,4)}
    require([tuple(b['cpus']) for b in rows]==[masks[k] for k in order], 'follow-up rotation')
    require(all(b['probe']['mode']=='direct' for b in rows),'follow-up client')
    result,detail = {},{}
    for arm,cpus in masks.items():
        name = 'dual' if arm=='control' else 'wide'
        group = [b for b in rows if tuple(b['cpus'])==cpus]
        result[name] = summarize(group,confirm=True,low=True,foreground_cpu=cpus)['idle-short']
        detail[name] = dict(release=spikes(group),diagnostic=diagnostic(group,cpus,True))
    return result,detail


def main():
    e = here/'evidence'
    digest = json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    reports = replay_report(e/'replay',digest,[0,1])
    data,detail = {},{}
    for h in hosts:
        rows = lines(e/(h+'.jsonl'))
        data[h],detail[h] = score(rows)
        require(h!='local' or rows[0]['binary']==digest,'local binary')
    extra = lines(e/'wide.jsonl')
    require(all(b['binary']==digest for b in extra),'follow-up release')
    data['follow'],detail['follow'] = followup(extra)
    for name,obj in [('replays',reports),('prior',history()),('summary',data),('calls',detail)]:
        path = e/(name+'.json')
        payload = json.dumps(obj,indent=2,sort_keys=True,allow_nan=False)+'\n'
        if '--write' in sys.argv:
            path.write_text(payload)
        require(path.read_text()==payload,'stale '+name)
    reviews = verify(e,lambda _:data)
    require(reviews==len(reports)+sum(sum(misses(v).values()) for v in data.values()),'review count')
    failures = {}
    for k in ("control","direct","dual","wide"):
        batch = sum(misses(d).get(k,0) for d in data.values())
        single = sum(d[k]['slow_calls'] for d in data.values() if k in d)
        traced = sum(len(d[k]['diagnostic']['slow']) for d in detail.values() if k in d)
        print(k,'batch misses',batch,'release calls above',limit,single,'diagnostic spikes',traced)
        failures[k] = batch+single
    print('Replay reviews',reports)
    failed = bool(reports or any(failures[k] for k in ('direct','dual','wide')))
    print('Individual qualification','FAIL' if failed else 'PASS')
    if '--strict' in sys.argv and (failed or failures['control']):
        sys.exit(1)
    if '--check-candidate' in sys.argv and failed:
        sys.exit(1)


if __name__=='__main__':
    main()
