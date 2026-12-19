"""Measure unchanged fresh sockets, then time separate instrumented requests."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pairs
from phase32.collect import run

order = [None, 2, 2, None] * 8
follow = [2, 1, 1, 2] * 8


def probe(root):
    now = time.monotonic_ns
    def wait():
        return int(Path('/proc/thread-self/schedstat').read_text().split()[1])

    calls = []
    with pairs.stations(root, None, False) as port:
        for _ in range(100):
            start_wait = wait()
            start = now()
            with socket.create_connection(('127.0.0.1', port), timeout=4) as sock:
                connected = now()
                sock.sendall(json.dumps(dict(cmd='status')).encode() + b'\n')
                sent = now()
                with sock.makefile('rb') as stream:
                    line = stream.readline()
                    received = now()
                    reply = json.loads(line)
            end = now()
            delay = wait()-start_wait
            if not reply['ok']:
                raise RuntimeError('status')
            calls.append([connected-start, sent-connected, received-sent, end-received, delay])
    return dict(cpus=sorted(os.sched_getaffinity(0)), calls=calls)


def collect(root, apps, launcher, tool, sequence=order):
    def diagnose(prefix, paths, name):
        before = [p.stat().st_size for p in paths]
        result = json.loads(subprocess.check_output([*prefix, __file__, 'probe', root]))
        result['growth'] = [p.stat().st_size-n for p,n in zip(paths,before)]
        if min(result['growth']) <= 0:
            raise RuntimeError('stalled writer')
        return result

    for cpu in sequence:
        run(root, apps, launcher, sequence=['idle'], slice_tool=tool, batch_idle=True,
            lowest=True, foreground_cpu=cpu, diagnose=diagnose,
            writer_cpus=(0,0) if cpu==1 else None)


if __name__ == '__main__':
    if sys.argv[1] == 'probe':
        print(json.dumps(probe(Path(sys.argv[2]))))
    else:
        sequence = follow if sys.argv[-1]=='--follow' else order
        if sequence is follow:
            sys.argv.pop()
        collect(*(Path(x).resolve() for x in sys.argv[1:]), sequence=sequence)
