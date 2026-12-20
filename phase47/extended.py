"""Score a full counterbalanced pilot with scheduler counters outside the timed calls."""
import json
from pathlib import Path
import sys
from score import analyze, lines, plan, require


def compare(rows):
    result = analyze(rows, schedule=plan*4)
    for arm in result.values():
        arm['nonzero_wait_calls'] = 0
    for b in rows:
        arm = result[b.get('writer_io', 'default')]
        samples = b['client_ns']
        require(len(samples) == 100 and all(len(pair) == 2 and
                all(type(x) is int and x >= 0 for x in pair) for pair in samples), 'counters')
        arm['nonzero_wait_calls'] += sum(w > 0 for w,c in samples)
    for arm in result.values():
        for spike in arm['status_spikes']:
            wait, cpu = rows[spike['batch']-1]['client_ns'][spike['sample']-1]
            spike.update(client_wait_ns=wait, client_cpu_ns=cpu)
    return result


if __name__ == '__main__':
    print(json.dumps(compare(lines(Path(sys.argv[1]))), indent=2))
