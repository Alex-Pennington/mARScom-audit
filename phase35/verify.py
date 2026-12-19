"""Score all batches, retaining the shared CPU controls separately."""
import json
import statistics
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
from phase31.verify import gates, lines
from phase32.verify import gate, p95, rates, require, thresholds, validate
from phase33.verify import matrix, priority, verify
from phase33.confirm_results import hosts, misses
from phase35.collect import arms, order


def history():
    prior = here.parent/'phase34/evidence'
    found = []
    for host in hosts:
        for layout, result in matrix(lines(prior/(host+'.jsonl'))).items():
            for metric, decision in result['release'].items():
                for n, value in enumerate(decision['values'], 1):
                    if value > decision['limit']:
                        found.append((host, layout, metric, n, value))
    require(sorted(x[:3] for x in found) == sorted(
        [('local','reserve','status_p95_ms')] +
        [(h,'idle','status_p95_ms') for h in ('hosted','repeat') for _ in range(8)]),
        'prior misses changed')
    return found


def summarize(rows):
    require([(b['variant'], 'min_pauses' in b) for b in rows] == order, 'rotation')
    require(len(bytes.fromhex(rows[0]['binary'])) == 32, 'digest')
    for b in rows:
        require(b['binary'] == rows[0]['binary'], 'release changed')
        validate(b)
        if 'min_pauses' in b:
            require(b['min_pauses'] == [100,100], 'missing checkpoints')
        require(all(n > 0 for w in b['writers'] for _,n,_ in w['cycles']), 'empty cycle')
    result = {}
    for layout, paced in arms:
        group = [b for b in rows if (b['variant'], 'min_pauses' in b) == (layout, paced)]
        scores = {k:gate([p95(b['delivery'][k][1::4]) for b in group], v)
                  for k,v in gates.items()}
        scores['priority_P_enqueue'] = priority(group)
        for label, func in [('median_ms',statistics.median),('p95_ms',p95)]:
            scores['status_'+label] = gate([func(b['status']) for b in group], thresholds[label])
        result[layout+('-paced' if paced else '-control')] = dict(
            release=scores, active=rates(group, False), quiet=rates(group, True),
            throttles=sum(b['throttles'] for b in group),
            slow_calls=sum(t > thresholds['p95_ms'] for b in group for t in b['status']))
    return result


def main():
    e = here/'evidence'
    data = {}
    digest = json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    for host in hosts:
        rows = lines(e/(host+'.jsonl'))
        require(host != 'local' or rows[0]['binary'] == digest, 'replay binary')
        data[host] = summarize(rows)
    for name, obj in [('summary', data), ('prior', history())]:
        path = e/(name+'.json')
        payload = json.dumps(obj, indent=2, sort_keys=True, allow_nan=False)+'\n'
        if '--write' in sys.argv:
            path.write_text(payload)
        require(path.read_text() == payload, 'stale '+name)
    reviews = verify(e, lambda _: data)
    controls = sum(n for groups in data.values() for key,n in misses(groups).items()
                   if key.endswith('-control'))
    print('Control misses', controls, 'Paced and replay misses', reviews-controls)
    if '--strict' in sys.argv and reviews:
        sys.exit(1)
    if '--check-paced' in sys.argv and reviews != controls:
        sys.exit(1)


if __name__ == '__main__':
    main()
