"""Retain each slow call independently of the original six batch gates."""
import json
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
from phase36.verify import hosts, lines, misses, require, summarize, thresholds, verify
from phase23.verify import table
from phase37.collect import order, follow
from phase37.split import sequence as split_order

limit = thresholds['p95_ms']
dual = [(2,3)] * 16
masks = {None:[0,1], 1:[1], 2:[2], (2,3):[2,3]}


def spikes(rows):
    result = []
    for batch,b in enumerate(rows, 1):
        start, mid, _ = b['times']
        sync = max((s for w in b['writers'] for t,n,s in w['cycles'] if start < t <= mid), default=0)
        for trial,ms in enumerate(b['status'],1):
            if ms > limit:
                result.append(dict(batch=batch, trial=trial, ms=ms, throttles=b['throttles'],
                                   window_max_sync_ms=sync/1e6))
    return result


def history():
    result = {}
    for host, count in zip(hosts, (16,3,7)):
        rows = lines(here.parent/'phase36/evidence/low'/(host+'.jsonl'))
        summarize(rows, confirm=True, low=True)
        result[host] = spikes(rows)
        require(len(result[host]) == count, 'historical calls')
    return result


def diagnostic(rows):
    slow = []
    for n,b in enumerate(rows,1):
        p = b['probe']
        require(p['cpus'] == b['cpus'] and len(p['growth']) == 2 and min(p['growth']) > 0,
                'probe placement or progress')
        require(len(p['calls']) == 100, 'probe count')
        for trial,t in enumerate(p['calls'],1):
            require(len(t)==5 and all(type(x) is int and x>=0 for x in t) and min(t[:4])>0,
                    'probe timing')
            total = sum(t[:4])
            if total > limit*1e6:
                slow.append(dict(batch=n, trial=trial, total_ns=total,
                                 longest=['connect','send','read','decode_close'][t.index(max(t[:4]))],
                                 client_wait_ns=t[4]))
    return slow


def analyze(rows, sequence=order):
    require([b['cpus'] for b in rows]==[masks[c] for c in sequence], 'order')
    require(len({b['binary'] for b in rows})==1, 'binary changed')
    result, detail = {}, {}
    for cpu in dict.fromkeys(sequence):
        name = {None:'spread', 1:'compact', 2:'separate', (2,3):'dual'}[cpu]
        group = [b for b,c in zip(rows, sequence) if c==cpu]
        result[name] = summarize(group, confirm=True, low=True, foreground_cpu=cpu,
                                 writer_cpus=(0,0) if cpu==1 else None)['idle-short']
        detail[name] = dict(release=spikes(group), probe=diagnostic(group))
    return result,detail


def matched(rows):
    require(len(rows)==len(split_order) and len({b['binary'] for b in rows})==1, 'matched series')
    result, detail = {}, {}
    for split in (False, True):
        name = 'split' if split else 'joint'
        group = [b for b,flag in zip(rows, split_order) if flag==split]
        for b in group:
            require(b['server']==([3] if split else [2,3]), 'server mask')
            require(len(b['client_counters'])==100, 'missing counters')
            for t in b['client_counters']:
                require(len(t)==3 and all(type(v) is int and v>=0 for v in t) and t[2]>0,
                        'bad counters')
        result[name] = summarize(group,confirm=True,low=True,
                                 foreground_cpu=2 if split else (2,3))['idle-short']
        detail[name] = dict(release=spikes(group))
        for x in detail[name]['release']:
            wait,switches,cpu = group[x['batch']-1]['client_counters'][x['trial']-1]
            x.update(client_wait_ns=wait, involuntary_switches=switches, client_cpu_ns=cpu)
    return result, detail


def replay_report(path, digest, cpus):
    meta = json.loads((path/'manifest.json').read_text())
    require(meta['cpus']==cpus and meta['binaries']['bP/appliance-core']==digest,'replay placement')
    values = {(x['scenario'],x['mode']):x for x in table(path/'comparison.csv')}
    require(len(values)==17 and sum(int(r['passed']) for r in values.values())==418 and
            all(int(r['failed'])==0 for r in values.values()),'replay outcomes')
    report = []
    for g in table(here.parent/'phase10/report/measurements.csv'):
        key = g['scenario'],g['mode']
        v = values.get(key,{}).get(g['metric'])
        if not v:
            continue
        require(not g['fail_above_ms'] or float(v)<=float(g['fail_above_ms']), 'hard failure')
        if float(v)>float(g['review_above_ms']):
            report.append(dict(scenario=key[0],mode=key[1],metric=g['metric'],value=float(v),
                               limit=float(g['review_above_ms'])))
    return report


def main():
    e = here/'evidence'
    digest = json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    data,detail = {},{}
    for h in hosts:
        rows = lines(e/(h+'.jsonl'))
        data[h],detail[h] = analyze(rows)
        more = lines(e/'follow'/(h+'.jsonl'))
        extra,notes = analyze(more, follow)
        data[h+'-follow'],detail[h+'-follow'] = extra,notes
        last = lines(e/'dual'/(h+'.jsonl'))
        data[h+'-dual'],detail[h+'-dual'] = analyze(last, dual)
        tracked = lines(e/'split'/(h+'.jsonl'))
        data[h+'-split'],detail[h+'-split'] = matched(tracked)
        require(h!='local' or tracked[0]['binary']==digest,'split binary')
        require(h!='local' or last[0]['binary']==digest,'dual binary')
        require(h!='local' or more[0]['binary']==digest,'follow binary')
        require(h!='local' or rows[0]['binary']==digest,'local binary')
    reports = dict(original=replay_report(e/'replay',digest,[0,1]),
                   dual=replay_report(e/'dual/replay',digest,[2,3]))
    for name,obj in [('replays',reports),('prior',history()),('summary',data),('calls',detail)]:
        path = e/(name+'.json')
        payload = json.dumps(obj, indent=2, sort_keys=True, allow_nan=False)+'\n'
        if '--write' in sys.argv:
            path.write_text(payload)
        require(path.read_text()==payload,'stale '+name)
    reviews = verify(e,lambda _:data)
    replay = reviews-sum(sum(misses(v).values()) for v in data.values())
    require(replay==len(reports['original']),'replay review mismatch')
    replay += len(reports['dual'])
    failures = {}
    for k in ('spread','separate','compact','dual','joint','split'):
        groups = [d for d in data.values() if k in d]
        batch = sum(misses(d)[k] for d in groups)
        single = sum(d[k]['slow_calls'] for d in groups)
        print(k, 'batch misses',batch,'status calls above',limit,single)
        failures[k] = batch+single
    print('Replay reviews',reports)
    print('Individual qualification', 'FAIL' if replay or failures['dual'] or failures['joint'] else 'PASS')
    if '--strict' in sys.argv and (replay or any(failures.values())):
        sys.exit(1)
    if '--check-candidate' in sys.argv and (replay or failures['dual'] or failures['joint']):
        sys.exit(1)
    if '--check-replay' in sys.argv and replay:
        sys.exit(1)


if __name__=='__main__':
    main()
