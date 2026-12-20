"""Instrument only the synthetic pair. Record timestamps, never messages or paths."""
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from phase47 import observe

original = observe.observe
spawn = subprocess.Popen


def traced(root, mark):
    with os.fdopen(os.memfd_create('sync48'), 'w+b') as log:
        def station(argv, **kw):
            if argv[0] != root/'bP/appliance-core' or '--loopback-pair' not in argv:
                raise RuntimeError('expected synthetic pair')
            kw['env'] = dict(kw['env'], LD_PRELOAD=os.environ['TRACE48_LIBRARY'])
            if "STAT51" in os.environ:
                kw["env"]["STAT51"] = os.environ["STAT51"]
                if os.getenv("RESERVE51") == "1":
                    kw["env"]["RESERVE51"] = "1"
            return spawn(argv, stderr=log, **kw)
        with patch.object(subprocess, 'Popen', station):
            result = original(root, mark)
        log.seek(0)
        events = []
        observations = {}
        for line in log:
            if b'WAL51 ' in line:
                tick, *values = map(int, line.split(b'WAL51 ')[1].split())
                if tick in observations or len(values) != 10:
                    raise ValueError('bad WAL sample')
                observations[tick] = values
                continue
            # stderr may have a partially written application log prefix.
            if b"SYNC48 " in line:
                line = line[line.index(b"SYNC48 "):]
            if line.startswith(b'SYNC48 '):
                _, side, kind, a, b, cpu, wait, rc, tag, pre, total = line.decode().split()
                if int(rc) or int(wait)<0:
                    raise RuntimeError('failed sync or missing scheduler data')
                events.append([side+kind, int(a), int(b), int(cpu), int(wait), tag, int(pre), int(total)])
        if not events:
            raise RuntimeError('no SQLite sync events')
        result['sync48'] = sorted(events,key=lambda e:e[1])
        if observations:
            result['wal51'] = [observations.pop(e[1]) for e in result['sync48']]
            if observations:
                raise ValueError('unmatched WAL sample')
        return result


def main(direct=False):
    with patch.object(observe,'observe',traced):
        observe.main(direct)


if __name__ == '__main__':
    main()
