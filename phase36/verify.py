"""Score all batches, retaining the shared CPU controls separately."""
import json
import statistics
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
from phase31.verify import gates, lines
from phase32.verify import gate, p95, rates, require, thresholds, validate
from phase33.verify import priority, verify
from phase35.verify import summarize as previous
from phase33.confirm_results import hosts, misses
from phase36.collect import arms, order


def history():
    prior = here.parent/'phase35/evidence'
    found = []
    for host in hosts:
        for layout, result in previous(lines(prior/(host+'.jsonl'))).items():
            for metric, decision in result['release'].items():
                for n, value in enumerate(decision['values'], 1):
                    if value > decision['limit']:
                        found.append((host, layout, metric, n, value))
    require(sorted(x[:3] for x in found) == sorted(
        [('local','reserve-control','status_p95_ms')]*3 +
        [('hosted','idle-control','status_p95_ms')]*6),
        'prior misses changed')
    return found


def summarize(rows, *, first=False, confirm=False, low=False, foreground_cpu=None, writer_cpus=None):
    expected = [('idle', True)] * 16 if confirm else order
    require([(b['variant'], 'slice_ns' in b) for b in rows] == expected, 'rotation')
    require(len(bytes.fromhex(rows[0]['binary'])) == 32, 'digest')
    for b in rows:
        require(b['binary'] == rows[0]['binary'], 'release changed')
        validate(b, writer_cpus=writer_cpus, foreground_cpu=foreground_cpu, batch_idle=not first and b['variant']=='idle' and 'slice_ns' in b)
        if confirm:
            require(all(w['nice'] == (19 if low else 10) for w in b['writers']), 'wrong priority')
        require('min_pauses' not in b, 'paced writer')
        if 'slice_ns' in b:
            require(b['slice_ns'] == 100000, 'wrong slice')
        require(all(n > 0 for w in b['writers'] for _,n,_ in w['cycles']), 'empty cycle')
    result = {}
    for layout, short in dict.fromkeys(expected):
        group = [b for b in rows if (b['variant'], 'slice_ns' in b) == (layout, short)]
        scores = {k:gate([p95(b['delivery'][k][1::4]) for b in group], v)
                  for k,v in gates.items()}
        scores['priority_P_enqueue'] = priority(group)
        for label, func in [('median_ms',statistics.median),('p95_ms',p95)]:
            scores['status_'+label] = gate([func(b['status']) for b in group], thresholds[label])
        result[layout+('-short' if short else '-control')] = dict(
            release=scores, active=rates(group, False), quiet=rates(group, True),
            throttles=sum(b['throttles'] for b in group),
            peak_status_ms=max(max(b['status']) for b in group),
            slow_calls=sum(t > thresholds['p95_ms'] for b in group for t in b['status']))
    return result


def main():
    e = here/'evidence'
    data = {}
    confirmation = {}
    low = {}
    digest = json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    for host in hosts:
        rows = lines(e/(host+'.jsonl'))
        require(host != 'local' or rows[0]['binary'] == digest, 'replay binary')
        data[host] = summarize(rows)
        extra = lines(e/'confirm'/(host+'.jsonl'))
        confirmation[host] = summarize(extra, confirm=True)
        require(host != 'local' or extra[0]['binary'] == digest, 'confirmation binary')
    for host in (*hosts, 'pilot'):
        rows = lines(e/'low'/(host+'.jsonl'))
        low[host] = summarize(rows, confirm=True, low=True)
        require(host not in ('local','pilot') or rows[0]['binary'] == digest, 'low binary')
    pilot = {h:summarize(lines(e/'first'/(h+'.jsonl')), first=True) for h in ('hosted','repeat')}
    for name, obj in [('summary', data), ('prior', history()), ('first/summary',pilot), ('confirm/summary', confirmation), ('low/summary',low)]:
        path = e/(name+'.json')
        payload = json.dumps(obj, indent=2, sort_keys=True, allow_nan=False)+'\n'
        if '--write' in sys.argv:
            path.write_text(payload)
        require(path.read_text() == payload, 'stale '+name)
    reviews = verify(e, lambda _: data)
    comparison = sum(sum(misses(groups).values()) for groups in data.values())
    extra = sum(sum(misses(groups).values()) for groups in confirmation.values())
    initial = sum(sum(misses(groups).values()) for groups in pilot.values())
    selected = sum(sum(misses(groups).values()) for groups in low.values())
    print('Initial misses', initial, 'Comparison misses', comparison, 'Confirmation misses', extra)
    print('Nice 19 misses', selected, 'Replay misses', reviews-comparison)
    if '--strict' in sys.argv and reviews+initial+extra+selected:
        sys.exit(1)
    if '--check-candidate' in sys.argv and reviews-comparison+selected:
        sys.exit(1)


if __name__ == '__main__':
    main()
