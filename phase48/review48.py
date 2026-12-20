"""Rescore Phase 48 evidence. Inputs are the published checksums and restricted files."""
from pathlib import Path
from collections import defaultdict
import argparse
import hashlib
import json
import math
import sys

from analyze import report, messages, lines, require
from gangleri import check


def stats(values):
    values = sorted(values)
    return dict(n=len(values), p95_ms=values[math.ceil(len(values)*.95)-1]/1e6,
                max_ms=values[-1]/1e6, over_5ms=sum(x>5000000 for x in values))


def summarize(rows):
    result = {}
    for policy in ('default','idle'):
        group = [b for b in rows if b.get('writer_io','default')==policy]
        stages = defaultdict(list)
        client, transactions, waits, cpus = [], [], [], []
        for b in group:
            for m in messages(b):
                client.append(m['client_wait_ns'])
                for op in m['operations']:
                    stages[op['stage']].append(op['wall_ns'])
                    if op['stage'] not in ('AD','BD'):
                        waits.append(op['wait_ns'])
                        cpus.append(op['cpu_ns'])
                    if op['stage'] in ('enqueue','dispatch','receive','sent','ack'):
                        transactions.append(op['transaction_wait_ns'])
        result[policy] = dict(sync_by_stage={k:stats(v) for k,v in sorted(stages.items())},
                              delivery_client_wait=stats(client), wal_cpu=stats(cpus),
                              wal_scheduler=stats(waits), tx_wait_to_sync=stats(transactions))
    return result


def review(folder, binary, sums):
    files = ['measurements.jsonl','decisions.txt','qualification.exit','trace.jsonl','trace.json']
    for name in files:
        require(hashlib.sha256((folder/name).read_bytes()).hexdigest()==sums[name],name)
    release = check(folder, expected_source=sums['measurements.jsonl'],
                    expected_digest=binary,idle_io=True)
    require((folder/'qualification.exit').read_text().strip()==str(int(not release['passed'])),
            'qualification exit mismatch')
    rows = lines(folder/'trace.jsonl')
    require(all(r['binary']==binary for r in rows),'trace binary')
    pilot = report(rows)
    require(pilot == json.loads((folder/'trace.json').read_text()),'trace summary mismatch')
    return dict(sha256={k:sums[k] for k in files},release=release,diagnostic=summarize(rows),
                arms={k:dict(batch_misses=v['batch_misses'],status_spikes=len(v['status_spikes']),
                             delivery_misses=len(v['delivery_misses']),messages=v['messages'],
                             cycles_s=round(v['cycles']/v['seconds'],3),
                             hashes_s=round(v['hashes']/v['seconds'],3))
                      for k,v in pilot.items()})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('binary')
    p.add_argument('checksums',type=Path)
    a=p.parse_args()
    try:
        sums={name:sha for sha,name in (line.split() for line in a.checksums.read_text().splitlines())}
        result=review(a.folder,a.binary,sums)
    except (ValueError,KeyError,IndexError,TypeError,OSError) as e:
        p.error(str(e))
    print(json.dumps(result,indent=2))
    sys.exit(0 if result['release']['passed'] else 1)
