"""Offline join of mono-clock trace-cmd report -t output to WAL intervals.
Never emit sector numbers, command lines, process names or host identifiers.
"""
import re
import sys
import json
from pathlib import Path
from collections import Counter
from bisect import bisect_right
from review import lines, require, review


def activity(stream, device):
    # Count concurrent requests for identical extents. No FIFO assumption.
    pending = Counter()
    spans = []
    start = previous = None
    for line in stream:
        require(not re.search('lost events|events lost|missed events|overrun',line,re.I), 'lost events')
        if 'block_rq_' not in line:
            continue
        match = re.search(r'(\d+)\.(\d{6,9}):\s+block_rq_(issue|complete|requeue):\s+(\d+,\d+)\s+(.+)',line)
        require(match is not None,'unsupported trace format')
        sec, frac, action, dev, record = match.groups()
        if dev != device:
            continue
        t = int(sec)*10**9 + int(frac.ljust(9,'0'))
        require(previous is None or previous <= t, 'unordered events')
        previous = t
        require(action != 'requeue', 'requeue requires a separate review')
        parts = re.search(r'(\d+)\s+\+\s+(\d+)\s+\[([^]]*)\]\s*$',record)
        require(parts is not None, 'missing request extent')
        key = parts.group(1,2)
        if action == 'issue':
            if not pending:
                start = t
            pending[key] += 1
        else:
            require(parts[3]=='0' and pending[key]>0, 'error, partial or unmatched completion')
            pending[key] -= 1
            if not pending[key]:
                del pending[key]
            if not pending:
                spans.append((start,t))
    require(spans and not pending, 'empty or incomplete trace')
    return spans


def overlap(spans, ends, a, b):
    i = bisect_right(ends,a)
    total = 0
    while i<len(spans) and spans[i][0]<b:
        left,right = spans[i]
        total += min(b,right)-max(a,left)
        i += 1
    return total


def join(rows, spans):
    review(rows)
    ends = [end for _,end in spans]
    out = []
    for row in rows:
        origin = row['origin_ns']
        for side,a,b,_,_,tag,_,_ in row['sync48']:
            if side not in ('AW','BW') or not row['times'][1]<=a<=row['times'][2]:
                continue
            require(spans[0][0]<=origin+a and origin+b<=ends[-1], 'trace does not enclose workload')
            if b-a>=20_000_000:
                busy = overlap(spans,ends,origin+a,origin+b)
                out.append(dict(batch=row['probe']['position'],side=side,tag=tag,
                                sync_ns=b-a,device_active_ns=busy,no_observed_request_ns=b-a-busy))
    return out


if __name__=='__main__':
    with open(sys.argv[2]) as stream:
        print(json.dumps(join(lines(Path(sys.argv[1])),activity(stream,sys.argv[3])),indent=2))
