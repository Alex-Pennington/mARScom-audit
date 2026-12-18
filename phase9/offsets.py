"""Measure sensitivity to the interval between an ACK and the next submission."""
import csv
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pairs


def observe(port, reply, state, start):
    while time.monotonic() - start < 5:
        rows = pairs.call(port, cmd='get', id=reply['id']).get('messages', [])
        if rows and rows[0]['state'] == state:
            row = rows[0]
            if (row['id'], row['body'], row['prec'], row['service']) != (
                    reply['id'], reply['message'], 'R', 'mars'):
                raise RuntimeError('message mismatch')
            return time.monotonic()
        time.sleep(.002)
    raise TimeoutError(state)


def sample(root):
    with pairs.stations(root.resolve(), None, False) as port:
        writer = csv.writer(sys.stdout, lineterminator='\n')
        writer.writerow(['round', 'delay_ms', 'enqueue_ms', 'inbox_ms', 'ack_ms'])
        for index in range(26):
            offset = index - 1
            delay = (offset * 40) % 100
            if index:
                time.sleep(delay / 1000)
            start = time.monotonic()
            reply = pairs.call(port, **pairs.request, prec='R')
            submitted = time.monotonic()
            if not reply['ok']:
                raise RuntimeError(reply['error'])
            inbox = observe(port + 1, reply, 'received', start)
            ack = observe(port, reply, 'acked', start)
            if index:
                writer.writerow([1 + offset // 5, delay,
                                 *(round((t-start)*1000, 3) for t in (submitted, inbox, ack))])


if __name__ == '__main__':
    os.sched_setaffinity(0, sorted(os.sched_getaffinity(0))[:2])
    sample(Path(sys.argv[1]))
