"""Join per-message flushes by monotonic interval. Never infer commit identity from rank."""
from pathlib import Path
import json
import sys
from bisect import bisect_left

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'phase47'))
from score import analyze, lines, plan, require, limits

tags = {'AWI':'enqueue','AWS':'dispatch','AWT':'sent','BWI':'receive','AWK':'ack'}


def messages(b, *, gaps=None):
    events = b['sync48']
    starts = [r[1] for r in events]
    require(starts == sorted(starts) and len(b['delivery_client_ns']) == 100,'clock order')
    prev = b['times'][1]
    for i, end in enumerate(b['endpoints']['frame_ack']):
        begin = b['endpoints']['enqueue'][i] - round(b['delivery']['enqueue'][i]*1e6)
        require(prev <= begin < end <= b['times'][2], 'message overlap')
        prev = end
        operations = []
        for side,a,z,cpu,wait,tag,pre,tx_wait in events[bisect_left(starts,begin):bisect_left(starts,end)]:
            require(side in ('AW','BW','AD','BD') and a<=z and min(cpu,wait,pre,tx_wait)>=0,'sync')
            spans = [d for w in b['writers'] for t,_,d in w['cycles'] if t>a and t-d<z]
            operations.append(dict(stage=tags.get(side+tag,side),offset_ns=a-begin,
                                   wall_ns=z-a,cpu_ns=cpu,wait_ns=wait,
                                   transaction_before_sync_ns=pre,transaction_wait_ns=tx_wait,
                                   overlapping_writer_ns=max(spans,default=0)))
        stages = [o['stage'] for o in operations]
        expected = ('enqueue','dispatch','receive','ack')
        missing = [s for s in expected if s not in stages]
        if missing:
            require(gaps is not None, 'missing commit')
            gaps.append(dict(batch=b['probe']['position'],sample=i+1,missing=missing))
        positions = [stages.index(s) for s in expected if s in stages]
        require(positions == sorted(positions), 'commit order')
        wait,cpu = b['delivery_client_ns'][i]
        require(min(wait,cpu)>=0,'client counters')
        yield dict(position=i+1, precedence='ZOPR'[i%4], client_wait_ns=wait,
                   client_cpu_ns=cpu, operations=operations)


def report(rows, schedule=plan*4, *, storage=False):
    result = analyze(rows,schedule=schedule,storage=storage)
    for arm in result.values():
        arm['messages'] = 0
        arm['slowest_wal_ns'] = 0
        arm['slowest_db_ns'] = 0
        arm['slowest_tx_wait_ns'] = 0
    for b in rows:
        arm = result[b['storage'] if storage else b.get('writer_io','default')]
        samples = list(messages(b))
        arm['messages'] += len(samples)
        for m in samples:
            for op in m['operations']:
                field = 'slowest_db_ns' if op['stage'] in ('AD','BD') else 'slowest_wal_ns'
                arm[field] = max(arm[field],op['wall_ns'])
                arm['slowest_tx_wait_ns'] = max(arm['slowest_tx_wait_ns'],op['transaction_wait_ns'])
        for failure in arm['delivery_misses']:
            if failure['batch'] != b['probe']['position']:
                continue
            m = samples[failure['sample']-1]
            # A later ACK flush cannot explain an enqueue miss.
            failure['client_wait_to_ack_ns'] = m['client_wait_ns']
            failure['operations_started_before_observation'] = [
                op for op in m['operations'] if op['offset_ns'] < round(failure['ms']*1e6)]
    return result


if __name__ == '__main__':
    print(json.dumps(report(lines(Path(sys.argv[1]))),indent=2))
