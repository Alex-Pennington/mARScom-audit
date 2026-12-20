"""Compare event intervals with completed writer operations, retaining all samples."""
import json
import statistics
import sys
from pathlib import Path

from pilot import plan
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'phase46confirm'))
from gangleri import limits, require, lines


def analyze(rows, *, schedule=plan, storage=False):
    require(len(rows) == len(schedule) and len({b['binary'] for b in rows}) == 1, 'incomplete or mixed')
    result = {}
    for i, (b, (mode, idle)) in enumerate(zip(rows, schedule), 1):
        require(b['probe'] == dict(mode=mode, position=i, diagnostic=True), 'wrong order')
        if storage:
            require('writer_io' not in b and b['storage'] == ('split' if idle else 'same'),
                    'wrong storage arm or IO policy')
        else:
            require('storage' not in b and b.get('writer_io') == ('idle' if idle else None), 'wrong IO policy')
        require(b['cpus'] == [2,3] and b['slice_ns'] == 100000 and
                sorted((w['cpu'], w['policy'], w['nice']) for w in b['writers']) ==
                [(0,3,19),(1,3,19)], 'placement')
        left, middle, right = b['times']
        group = result.setdefault(b['storage'] if storage else ('idle' if idle else 'default'), dict(
            batch_misses=0, status_spikes=[], delivery_misses=[], cycles=0,
            seconds=0, throttles=0, hashes=0))
        group['seconds'] += (right-left)/1e9
        group['throttles'] += b['throttles']
        spans = []
        for w in b['writers']:
            active = [(end,n,d) for end,n,d in w['cycles'] if left < end <= right]
            require(active and any(t <= middle for t,n,d in active)
                    and any(t > middle for t,n,d in active), 'missing writer progress')
            group['cycles'] += len(active)
            group['hashes'] += sum(n for _,n,_ in active)
            spans.extend((t-d,t,d) for t,n,d in active)
        for key, limit in limits.items():
            stage = ('status' if key.startswith('status') else
                     'enqueue' if key == 'priority_P_enqueue' else key)
            status = stage == 'status'
            data = b['status'] if status else b['delivery'][stage]
            ends = b['endpoints'][stage]
            require(len(ends) == len(data) == 100 and ends == sorted(ends), 'samples')
            indices = range(100) if status else range(2 if key=='priority_P_enqueue' else 1,100,4)
            ranked = sorted((data[j],j) for j in indices)
            if key == 'status_median_ms':
                group['batch_misses'] += int(statistics.median(data) > limit)
                continue
            value, index = ranked[94 if status else 23]
            group['batch_misses'] += int(value > limit)
            for ms, j in (ranked if status else [(value,index)]):
                end = ends[j]
                start = end-round(ms*1e6)
                lo, hi = (left,middle) if status else (middle,right)
                require(lo <= start <= end <= hi, 'client clock')
                if ms <= limit:
                    continue
                overlaps = [d/1e6 for a,z,d in spans if a < end and z > start]
                group['status_spikes' if status else 'delivery_misses'].append(
                    dict(batch=i, client=mode, metric=key, sample=j+1, ms=ms,
                         max_overlapping_writer_ms=max(overlaps,default=None)))
    return result


if __name__ == '__main__':
    print(json.dumps(analyze(lines(Path(sys.argv[1]))), indent=2))
