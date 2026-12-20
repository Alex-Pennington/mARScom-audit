"""Verify bench files, retain paired observations and export no host paths."""
from pathlib import Path
from statistics import median
import hashlib
import json
import sys

from storage49 import review, lines, plan, require, validate
from analyze import limits, messages
from ledger import union

files = {'binary.sha256','devices.json','measurements.jsonl','decisions.txt',
         'qualification.exit','trace.jsonl','report.json'}


def ranks(row, gaps=None):
    samples = list(messages(row,gaps=gaps))
    incomplete = {g['sample'] for g in gaps or [] if g['batch']==row['probe']['position']}
    out = {}
    for metric in ('enqueue','priority_P_enqueue','inbox','frame_ack'):
        stage,first = ('enqueue',2) if metric=='priority_P_enqueue' else (metric,1)
        values = row['delivery'][stage]
        ms,j = sorted((values[k],k) for k in range(first,100,4))[23]
        require(j+1 not in incomplete,"incomplete ranked observation")
        stop = round(ms*1e6)
        wal = [(op['offset_ns'],min(stop,op['offset_ns']+op['wall_ns']))
               for op in samples[j]['operations']
               if op['stage'] not in ('AD','BD') and op['offset_ns']<stop]
        wall = union(wal)
        require(0<=wall<=stop,'invalid intervals')
        out[metric] = dict(ms=ms,wal_ms=wall/1e6,outside_ms=(stop-wall)/1e6)
    return out


def compare(rows, *, gaps=None):
    require(len(rows)==len(plan)*4,'pair count')
    observations = [ranks(b,gaps) for b in rows]
    result = {}
    for metric in observations[0]:
        pairs = []
        for i in range(0,len(rows),2):
            a,b = rows[i:i+2]
            require(a['probe']['mode']==b['probe']['mode'] and
                    {a['storage'],b['storage']}=={'same','split'},'broken pair')
            pairs.append({rows[j]['storage']:observations[j][metric] for j in (i,i+1)})
        result[metric] = {}
        for key in ('ms','wal_ms','outside_ms'):
            same = [p['same'][key] for p in pairs]
            split = [p['split'][key] for p in pairs]
            deltas = [b-a for a,b in zip(same,split)]
            result[metric][key] = dict(same_median=median(same),split_median=median(split),
                same_peak=max(same),split_peak=max(split),median_split_minus_same=round(median(deltas),6),
                split_lower=sum(d<0 for d in deltas),equal=deltas.count(0),
                same_over_limit=sum(x>limits[metric] for x in same),
                split_over_limit=sum(x>limits[metric] for x in split))
    return result


def verify(folder, published):
    entries = [line.split() for line in published.read_text().splitlines()]
    require(len(entries)==len(files) and {n for _,n in entries}==files,'checksum list')
    sums = {n:h for h,n in entries}
    for n,h in sums.items():
        require(hashlib.sha256((folder/n).read_bytes()).hexdigest()==h,n)
    digest = (folder/'binary.sha256').read_text().strip()
    result = review(folder,digest,sums['measurements.jsonl'])
    require(result==json.loads((folder/'report.json').read_text()),'report mismatch')
    rows = lines(folder/'trace.jsonl')
    devices = json.loads((folder/'devices.json').read_text())
    validate(rows,devices,True)
    comparison = compare(rows)
    for name,arm in result['arms'].items():
        require(sum(m['ms'][name+'_over_limit'] for m in comparison.values())==
                len(arm['delivery_misses']),'rank totals')
        arm['delivery_count'] = len(arm.pop('delivery_misses'))
        arm['status_count'] = len(arm.pop('status_spikes'))
    return dict(sha256=sums,comparison=comparison,**result)


if __name__=='__main__':
    print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2])),indent=2))
