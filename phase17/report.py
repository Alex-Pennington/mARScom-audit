"""Recompute all O gates and WAL statistics from recorded measurements."""
import json
import math
from pathlib import Path
import statistics
import sys

from storage import require, distinct, timing


def p95(values):
    return sorted(values)[math.ceil(.95*len(values))-1]


def describe(values):
    return [round(v, 3) for v in (statistics.median(values),p95(values),max(values))]


def analyze(record, controls=False):
    disks = record['volumes']
    require(len(disks) == (1 if controls else 2), 'incorrect number of volumes')
    names = ['cpu','same']
    if not controls:
        distinct(*disks)
        names.append('separate')
    require(len(bytes.fromhex(record['binary'])) == 32, 'binary identity')
    order = names + names[::-1]
    rows = record['rows']
    require([r['condition'] for r in rows] == order*2, 'missing or reordered group')
    require(all(type(r['cycles']) is int and r['cycles']>0 for r in rows), 'competitor stalled')
    gates = timing.limits()
    result = {}
    for name in names:
        ms = {s: [] for s in timing.STAGES}
        traces = {'A': [], 'B': []}
        waits, overlap, throttled = [], [], 0
        concurrent, apart, writer = [], [], []
        for index,row in enumerate(rows):
            if row['condition'] != name:
                continue
            if index < len(order):
                require(len(row['batches'])==3, 'missing timing batch')
                for batch in row['batches']:
                    require(set(batch)==set(ms) and all(len(t)==100 for t in batch.values()), 'incomplete timing')
                    for e,i,a in zip(*(batch[s] for s in ms)):
                        require(0 < e <= i <= a and math.isfinite(a), 'invalid timing')
                    for s in ms:
                        ms[s].append(p95(batch[s][1::4]))
                continue
            trials, wal = row['trials'], row['wal']
            require(len(trials)==100 and trials[0][0]==0, 'incomplete probe')
            end = sum((trials[-1][0],trials[-1][3]))
            writes = row['writer']
            require(bool(writes) == (name!='cpu'), 'missing or unexpected competing writes')
            require(all(0<=t<end and d>0 for t,d in writes), 'invalid writer trace')
            writer.extend(d/1e6 for _,d in writes)
            require(set(w[0] for w in wal)==set(traces), 'missing station WAL')
            for side,t,d,w in wal:
                require(0 <= t < end and d>0 and w>=0, 'invalid sync')
                traces[side].append(d/1e6)
                group = concurrent if any(u<t+d and u+v>t for u,v in writes) else apart
                group.append(d/1e6)
                waits.append(w/1e6)
            last = 0
            for start,e,i,a,quota in trials:
                require(start>=last and 0<e<=i<=a and quota>=0, 'invalid probe milestones')
                last = start+a
                throttled += int(quota>0)
                # Longest overlap, never add concurrent sender/receiver waits.
                overlap.append(max((min(last,t+d)-max(start,t) for _,t,d,_ in wal
                                    if start<=t<last or t<start<t+d), default=0)/1e6)
        result[name] = dict(
            median_p95={s:round(statistics.median(v),3) for s,v in ms.items()},
            worst_p95={s:round(max(v),3) for s,v in ms.items()},
            passed={s:sum(t<=gates[s] for t in v) for s,v in ms.items()},
            wal_ms={k:describe(v) for k,v in traces.items()},
            writer_ms=describe(writer) if writer else None,
            concurrent_wal_count=len(concurrent),
            concurrent_wal_ms=describe(concurrent) if concurrent else None,
            other_wal_ms=describe(apart) if apart else None,
            sync_count=sum(map(len,traces.values())), wait_ms=describe(waits),
            longest_overlap_ms=describe(overlap), throttled_messages=throttled)
    return result


if __name__ == '__main__':
    results = analyze(json.loads(Path(sys.argv[1]).read_text()), '--controls-only' in sys.argv)
    print(json.dumps(results, indent=2))
    if '--strict' in sys.argv and any(sum(row['passed'].values())<18 for row in results.values()):
        sys.exit('timing review required')
