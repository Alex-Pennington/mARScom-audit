"""Diagnostic only. Retain the monotonic clock readings used by the real clients."""
from pathlib import Path
import sys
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

    def timed():
        nonlocal last
        last = clock()
        return last

    def measured(root, sim, linked, record, repeats):
        def capture(stage, *args, **kwargs):
            ends[stage].append(round(last*1e9))
            record(stage, *args, **kwargs)
        return phoenix(root, sim, linked, capture, repeats)

    with patch.object(pairs, 'clock', timed), patch.object(pairs, 'phoenix', measured):
        result = release(root, mark)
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
