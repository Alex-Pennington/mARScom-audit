"""Reconstruct every observation and compare growth and reuse on a shared disk."""
from pathlib import Path
import json
import statistics
import sys
from math import ceil

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'phase48'))
from analyze import analyze, lines, messages, plan, require
from ledger import union


def stats(values):
    if not values:
        return dict(count=0)
    seq = sorted(values)
    return dict(count=len(seq), median=statistics.median(seq),
                p95=seq[ceil(.95*len(seq))-1], maximum=max(seq))


def counters(values):
    size, cost, *io = values
    require(len(io)==8 and min(values)>=0, 'invalid counters')
    delta = [b-a for a,b in zip(io[:4],io[4:])]
    require(min(delta)>=0, 'counter regression')
    return size,cost,delta


def review(rows):
    require(rows, 'empty diagnostic')
    idle = rows[0].get('writer_io') == 'idle'
    policy = 'idle' if idle else 'default'
    check = analyze(rows, schedule=[(mode,idle) for mode,_ in plan])[policy]
    result = dict(writer_io=policy,binary=rows[0]['binary'], batches=len(rows), marker_gaps=[])
    for reserve in (False,True):
        spans = {'growth':[], 'reuse':[]}
        slow = []
        reservations = []
        batch = []
        status = []
        for pos,(b,(_,treatment)) in enumerate(zip(rows,plan),1):
            require(b['reserved'] is treatment, 'order')
            if reserve != treatment:
                continue
            events = b['sync48']
            require(len(events)==len(b['wal51']), 'missing snapshot')
            growth_ms = []
            last = {}
            allocated = []
            for ev, obs in zip(events,b['wal51']):
                side,start,end,cpu,wait,stage,_,_ = ev
                size,cost,delta = counters(obs)
                if cost:
                    allocated.append(side)
                    reservations.append(cost/1e6)
                growth = size > last.get(side,0)
                last[side] = size
                if side not in ('AW','BW') or not b['times'][1] <= start <= b['times'][2]:
                    continue
                duration = (end-start)/1e6
                if growth:
                    growth_ms.append(duration)
                spans['growth' if growth else 'reuse'].append(duration)
                if duration>=20:
                    slow.append(dict(batch=pos,side=side,tag=stage,ms=duration,
                                     wait_ms=wait/1e6,cpu_ms=cpu/1e6,growth=growth,
                                     writes=delta[0],write_ms=delta[1],flushes=delta[2],flush_ms=delta[3]))
            require(sorted(allocated)==(['AW','BW'] if reserve else []), 'reservation count')
            samples = list(messages(b,gaps=result['marker_gaps']))
            require(len(samples)==100, 'missing samples')
            failures = []
            for m in check['delivery_misses']:
                if m['batch'] != pos:
                    continue
                ops = samples[m['sample']-1]['operations']
                wall = round(m['ms']*1e6)
                sync = union((op['offset_ns'], min(wall, op['offset_ns']+op['wall_ns']))
                             for op in ops if op['stage'] not in ('AD','BD') and op['offset_ns'] < wall)
                failures.append(dict(metric=m['metric'], sample=m['sample'],ms=m['ms'],wal_ms=sync/1e6))
            require(len(b['client_ns'])==100, 'missing client timings')
            for spike in check['status_spikes']:
                if spike['batch']==pos:
                    wait,cpu = b['client_ns'][spike['sample']-1]
                    status.append(dict(spike, client_wait_ms=wait/1e6,client_cpu_ms=cpu/1e6))
            batch.append(dict(position=pos, growth_p95_ms=stats(growth_ms)['p95'], mode=b['probe']['mode'], misses=failures,
                              spikes=sum(m['batch']==pos for m in check['status_spikes']),
                              throttles=b['throttles']))
        result['reserve' if reserve else 'control'] = dict(
            batches=batch, status=status, reservation_ms=stats(reservations), long_syncs=slow,
            wal_ms={key:stats(v) for key,v in spans.items()},
            delivery_misses=sum(len(b['misses']) for b in batch),
            individual_misses=sum(b['spikes'] for b in batch))
    pairs = []
    for a,b in zip(result['control']['batches'],result['reserve']['batches']):
        require(abs(a['position']-b['position'])==1 and a['mode']==b['mode'], 'pairing')
        pairs.append(b['growth_p95_ms']-a['growth_p95_ms'])
    result['reserve_minus_control_growth_p95_ms'] = pairs
    result['pairs_improved'] = sum(delta<0 for delta in pairs)
    result['median_change_ms'] = statistics.median(pairs)
    return result


if __name__=='__main__':
    print(json.dumps(review(lines(Path(sys.argv[1]))),indent=2,allow_nan=False))
