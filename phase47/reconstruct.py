"""Reconstruct Gangleri misses at the finest resolution the handoff supports."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'phase46confirm'))
from gangleri import check, limits, lines, require


def analyze(folder):
    report = check(folder)
    result = []
    for b in lines(folder/'measurements.jsonl'):
        start, boundary, end = b['times']
        def peak(left, right):
            return max(duration for writer in b['writers']
                       for t, _, duration in writer['cycles'] if left < t <= right)/1e6
        misses = {}
        for key in ('enqueue', 'inbox', 'frame_ack', 'priority_P_enqueue'):
            name, offset = ('enqueue', 2) if key == 'priority_P_enqueue' else (key, 1)
            samples = b['delivery'][name][offset::4]
            value, trial = sorted((x, i) for i, x in enumerate(samples, 1))[23]
            if value > limits[key]:
                misses[key] = dict(rank24_trial=trial, p95_ms=value)
        slow = {str(i):x for i, x in enumerate(b['status'], 1) if x > limits['status_p95_ms']}
        p = b['probe']
        result.append(dict(trial=p['trial'], position=p['position'], client=p['mode'],
                           status_spikes_ms=slow, delivery_misses=misses,
                           status_writer_peak_ms=peak(start, boundary),
                           delivery_writer_peak_ms=peak(boundary, end)))
    for i, trial in enumerate(report['trials'], 1):
        group = [r for r in result if r['trial'] == i]
        require(sum(len(r['delivery_misses']) for r in group) == sum(trial['batch_misses'].values())
                and sum(len(r['status_spikes_ms']) for r in group) == trial['individual_misses'],
                'inconsistent miss count')
    return result


if __name__ == '__main__':
    print(json.dumps(analyze(Path(sys.argv[1])), indent=2))
