"""Verify the isolated station handoff and export only derived measurements."""
from pathlib import Path
import hashlib
import json
import sys
from statistics import median

from review48 import review
from analyze import lines, require, limits, messages
from ledger import ledger

binary = 'ac6d083a3dc06df3f237ff7bdf6309564942cc1c9c878706958bea933ee904d1'

def compare(rows, observed):
    """Compare the same p95 ranks in passing and failing batches."""
    groups = {}
    failed = []
    for row in rows:
        samples = list(messages(row))
        for metric in ('enqueue','priority_P_enqueue','inbox','frame_ack'):
            stage, first = ('enqueue',2) if metric=='priority_P_enqueue' else (metric,1)
            values = row['delivery'][stage]
            ms, j = sorted((values[j],j) for j in range(first,100,4))[23]
            sample = samples[j]
            entry = dict(batch=row['probe']['position'],sample=j+1,metric=metric,ms=ms,
                         client_wait_to_ack_ns=sample['client_wait_ns'],
                         operations_started_before_observation=[
                             o for o in sample['operations'] if o['offset_ns'] < round(ms*1e6)])
            policy = row.get('writer_io','default')
            item, = ledger({policy:dict(delivery_misses=[entry])})
            miss = ms > limits[metric]
            if miss:
                failed.append(item)
            groups.setdefault(metric+('_miss' if miss else '_pass'),[]).append(item)
    require(all(x in observed for x in failed) and len(failed) == len(observed),'rank mismatch')
    return {k:dict(n=len(v), median_ms=median(i['ms'] for i in v),
                   median_wal_ms=median(i['wal_union_ms'] for i in v),
                   median_outside_ms=median(i['ms']-i['wal_union_ms'] for i in v),
                   max_outside_ms=max(i['ms']-i['wal_union_ms'] for i in v))
            for k,v in groups.items()}




def placement(path):
    blocks = path.read_text().split('== ')[1:]
    tags = [b.split()[0] for b in blocks]
    require(tags == ['before','isolated'] + ['during']*17 + ['restore','after'], 'samples')
    before = blocks[0].splitlines()[1:]
    require(before == blocks[-1].splitlines()[1:], 'restoration')
    require(len(before) == 14 and all(' active NRestarts=' in s and s.endswith(' aff=0-5')
                                      for s in before[4:]), 'services')
    expected = [s.replace('aff=0-5','aff=4,5') for s in before[4:]]
    for b in blocks[1:-2]:
        sample = b.splitlines()
        for i, name in enumerate(['system.slice','user.slice','init.scope'], 1):
            require(sample[i] == name+' allowed=[4-5] eff=4-5', 'effective masks')
        if sample[0].startswith('during '):
            require(sample[4] == 'c48.slice allowed=[] eff=0-5','test slice')
        require(sample[5:15] == expected, 'PID, affinity, activity or restart count changed')
    require('LAUNCHER_EXIT=1' in blocks[-3].splitlines(), 'exit status')
    return dict(log_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                services=10, periodic_samples=17, placement_restored=True,
                changed_restart_counts=0)


def verify(folder):
    sums = dict(line.split()[::-1] for line in
                Path(__file__).with_name('gangleri.sha256').read_text().splitlines())
    result = review(folder, binary, sums)
    require(not result['release']['passed'], 'unexpected pass')
    result['placement'] = placement(folder/'placement.log')
    result['observations'] = ledger(json.loads((folder/'trace.json').read_text()))
    result["rank_comparison"] = compare(lines(folder/"trace.jsonl"),result["observations"])
    windows = []
    for row in lines(folder/'measurements.jsonl'):
        _, start, end = row['times']
        peak = max(sync for w in row['writers'] for t,_,sync in w['cycles'] if start<t<=end)/1e6
        misses = []
        for k in ('enqueue','priority_P_enqueue','inbox','frame_ack'):
            stage,idx = ('enqueue',2) if k=='priority_P_enqueue' else (k,1)
            if sorted(row['delivery'][stage][idx::4])[23] > limits[k]:
                misses.append(k)
        p = row['probe']
        windows.append(dict(trial=p['trial'], position=p['position'], misses=misses,
                            writer_peak_ms=peak))
    require(sum(len(w['misses']) for w in windows) ==
            sum(sum(t['batch_misses'].values()) for t in result['release']['trials']), 'gate totals')
    result['windows'] = windows
    return result


if __name__ == '__main__':
    print(json.dumps(verify(Path(sys.argv[1])), indent=2))
