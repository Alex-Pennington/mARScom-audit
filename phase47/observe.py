"""Diagnostic only. Retain the monotonic clock readings used by the real clients."""
from pathlib import Path
import sys
import os
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pairs
import phase32.collect as driver
from phase38 import client

release = driver.release


def observe(root, mark):
    ends = {k: [] for k in ('status', 'enqueue', 'inbox', 'frame_ack')}
    clock = pairs.clock
    phoenix = pairs.phoenix
    last = None
    scheduling = os.environ.get('MARS47_CLIENT_TIMING') == '1'
    counters = []
    before = None
    delivery = [] if scheduling and 'TRACE48_LIBRARY' in os.environ else None
    start_counters = None

    def snapshot():
        wait = int(Path('/proc/thread-self/schedstat').read_text().split()[1])
        return wait, time.thread_time_ns()

    def timed():
        nonlocal last, before, start_counters
        # Only the initial 100 status calls use exactly two clock reads.
        if scheduling and len(counters) < 100:
            if before is None:
                before = snapshot()
                last = clock()
            else:
                last = clock()
                after = snapshot()
                counters.append([after[i]-before[i] for i in (0,1)])
                before = None
        else:
            if delivery is not None and start_counters is None:
                start_counters = snapshot()
            last = clock()
        return last

    def measured(root, sim, linked, record, repeats):
        def capture(stage, *args, **kwargs):
            nonlocal start_counters
            if delivery is not None and stage == 'frame_ack':
                final = snapshot()
                delivery.append([final[i]-start_counters[i] for i in (0,1)])
                start_counters = None
            if scheduling and stage == 'status':
                if len(counters) != len(ends[stage])+1 or before is not None:
                    raise RuntimeError('status clock pairing changed')
            ends[stage].append(round(last*1e9))
            record(stage, *args, **kwargs)
        return phoenix(root, sim, linked, capture, repeats)

    with patch.object(pairs, 'clock', timed), patch.object(pairs, 'phoenix', measured):
        result = release(root, mark)
    if scheduling:
        result['client_ns'] = counters
    if delivery is not None:
        result['delivery_client_ns'] = delivery
    result['endpoints'] = ends
    return result


def main(use_direct=False):
    call = pairs.call

    def direct(port, **message):
        if message == {'cmd':'status'}:
            return client.status(port)
        return call(port, **message)

    with patch.object(driver, 'release', observe), patch.object(
            pairs, 'call', direct if use_direct else call):
        driver.trial(Path(sys.argv[2]), list(map(Path, sys.argv[3:])))


if __name__ == '__main__':
    main()
