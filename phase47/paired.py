"""Summarize paired diagnostics by policy, without treating calls as independent runs."""
import json
import sys
from pathlib import Path

from extended import compare, lines, require
from score import limits


def summarize(rows):
    result = compare(rows)
    details = {}
    for name, arm in result.items():
        group = [b for b in rows if b.get('writer_io','default') == name]
        passed = []
        slow = []
        for b in group:
            for ms, (wait, cpu) in zip(b['status'], b['client_ns']):
                bucket = slow if ms > limits['status_p95_ms'] else passed
                bucket.append((wait, cpu, ms, b['probe']['mode']))
        def counters(calls):
            return dict(total=len(calls), control=sum(client=='control' for w,c,t,client in calls),
                        wait_ge_1ms=sum(w>=1000000 for w,c,t,m in calls),
                        cpu_ge_1ms=sum(c>=1000000 for w,c,t,m in calls),
                        counters_exceed_elapsed=sum(w+c>t*1e6 for w,c,t,m in calls))
        require(len(group)==32 and len(slow)+len(passed)==3200, 'client sample count')
        details[name] = dict(batch_misses=arm['batch_misses'],
                             delivery_misses=len(arm['delivery_misses']),
                             passing=counters(passed), spikes=counters(slow),
                             spikes_without_logged_overlap=sum(s['max_overlapping_writer_ms'] is None
                                 for s in arm['status_spikes']),
                             writer_cycles_s=round(arm['cycles']/arm['seconds'], 3),
                             writer_hashes_s=round(arm['hashes']/arm['seconds'], 3))
    pairs = dict(default_fewer=0, idle_fewer=0, equal=0)
    for a,b in zip(rows[::2],rows[1::2]):
        values = {r.get('writer_io','default'):sum(ms>limits['status_p95_ms'] for ms in r['status'])
                  for r in (a,b)}
        delta = values['default']-values['idle']
        pairs['default_fewer' if delta<0 else 'idle_fewer' if delta>0 else 'equal'] += 1
    return dict(arms=details, status_pairs=pairs)


if __name__ == '__main__':
    raw, summary = map(Path,sys.argv[1:])
    rows = lines(raw)
    require(compare(rows) == json.loads(summary.read_text()), 'extended results mismatch')
    print(json.dumps(summarize(rows), indent=2))
