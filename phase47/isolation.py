"""Verify the restricted Gangleri handoff and publish only aggregate placement and timing."""
import hashlib
import json
from pathlib import Path
import sys

from qualification import verify, require
from gangleri import limits, lines

raw = '10567b357b373300142cfce51378ab9dbb86b966e82b65502eb0f0fa96061b08'
decisions = '9eec2a1bab110d50b2759a250f95adeed6163d6fa3dc039643b7a8ad985ed08c'
binary = 'ac6d083a3dc06df3f237ff7bdf6309564942cc1c9c878706958bea933ee904d1'


def placement(path):
    blocks = path.read_text().split('== ')[1:]
    tags = [b.split()[0] for b in blocks]
    require(tags == ['before','isolated'] + ['during']*11 + ['restore','after'], 'samples')
    before = blocks[0].splitlines()[1:]
    require(before == blocks[-1].splitlines()[1:], 'restoration')
    require(len(before) == 14 and all(' active NRestarts=' in s and s.endswith(' aff=0-5')
                                      for s in before[4:]), 'services')
    expected = [s.replace('aff=0-5','aff=4,5') for s in before[4:]]
    for b in blocks[1:-2]:
        sample = b.splitlines()
        for i, name in enumerate(['system.slice','user.slice','init.scope'], 1):
            require(sample[i] == name+' allowed=[4-5] eff=4-5', 'effective masks')
        require(sample[5:15] == expected, 'PID, affinity, activity or restart count changed')
    require('LAUNCHER_EXIT=1' in blocks[-3].splitlines(), 'exit status')
    return dict(log_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                services=10, periodic_samples=11, placement_restored=True,
                changed_restart_counts=0)


def analyze(folder):
    report = verify(folder, raw, decisions, binary, 1)
    report['placement'] = placement(folder/'placement.log')
    failed, passing = [], []
    for row in lines(folder/'measurements.jsonl'):
        _,start,end = row['times']
        peak = max(sync for w in row['writers'] for t,_,sync in w['cycles'] if start<t<=end)/1e6
        misses = []
        for k in ('enqueue','priority_P_enqueue','inbox','frame_ack'):
            stage,idx = ('enqueue',2) if k=='priority_P_enqueue' else (k,1)
            if sorted(row['delivery'][stage][idx::4])[23] > limits[k]:
                misses.append(k)
        if misses:
            p = row['probe']
            failed.append(dict(trial=p['trial'], position=p['position'], misses=misses,
                               writer_peak_ms=peak))
        else:
            passing.append(peak)
    require(sum(len(f['misses']) for f in failed) ==
            sum(sum(t['batch_misses'].values()) for t in report['trials']), 'gate totals')
    report.update(delivery_windows=failed, other_windows=len(passing),
                  other_peak_ms=max(passing))
    return report


if __name__ == '__main__':
    result = analyze(Path(sys.argv[1]))
    print(json.dumps(result, indent=2))
    sys.exit(result['launcher_exit'])
