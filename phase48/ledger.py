"""Clip simultaneous sync intervals to each failed observation and count time once."""
import json
from pathlib import Path
import sys
from analyze import require


def union(intervals):
    left = 0
    total = 0
    for start,end in sorted(intervals):
        total += max(0,end-max(start,left))
        left = max(left,end)
    return total


def ledger(summary):
    data = []
    for arm, result in summary.items():
        for item in result['delivery_misses']:
            ops = item['operations_started_before_observation']
            limit = round(item['ms']*1e6)
            def interval(op):
                start = op['offset_ns']
                return start,min(start+op['wall_ns'],limit)
            wal = [o for o in ops if o['stage'] not in ('AD','BD')]
            spans = list(map(interval,wal))
            longest = max(wal,key=lambda o:interval(o)[1]-interval(o)[0],default=None)
            wall = union(spans)
            require(0 <= wall <= limit,'invalid union')
            data.append(dict(policy=arm,batch=item['batch'],sample=item['sample'],metric=item['metric'],
                             ms=item['ms'],wal_union_ms=wall/1e6,
                             db_union_ms=union(interval(o) for o in ops if o not in wal)/1e6,
                             longest_stage=longest['stage'] if longest else None,
                             max_sync_wait_ms=max((o['wait_ns'] for o in wal),default=0)/1e6,
                             max_transaction_wait_ms=max((o['transaction_wait_ns'] for o in ops),default=0)/1e6,
                             max_writer_ms=max((o['overlapping_writer_ns'] for o in wal),default=0)/1e6,
                             client_wait_to_ack_ms=item['client_wait_to_ack_ns']/1e6))
    return data


if __name__ == '__main__':
    print(json.dumps(ledger(json.loads(Path(sys.argv[1]).read_text())),indent=2))
