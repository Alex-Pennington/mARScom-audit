"""Disposable pair. Keep only relative timings, counts and synthetic labels."""
import contextlib
import hashlib
import json
import multiprocessing as mp
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from phase16.shared import compete
import pairs

now = time.monotonic_ns


def require(ok, why):
    if not ok:
        raise ValueError(why)


def wait_ns():
    return int(Path('/proc/thread-self/schedstat').read_text().split()[1])


def trace(root, polls=False):
    calls, deliveries, sleeps = [], [], []

    class Clock:
        @staticmethod
        def sleep(delay):
            if delay != .002:
                return time.sleep(delay)
            wait = wait_ns()
            start = now()
            time.sleep(delay)
            sleeps.append((start,now(),wait_ns()-wait))

    popen = subprocess.Popen
    with tempfile.TemporaryFile(mode='w+') as log:
        def station(*args, **kw):
            return popen(*args, **kw, stderr=log)

        def call(port, **request):
            wait = wait_ns()
            start = now()
            with socket.create_connection(('127.0.0.1', port), timeout=4) as sock:
                connected = now()
                local = sock.getsockname()[1]
                sock.sendall(json.dumps(request).encode()+b'\n')
                sent = now()
                with sock.makefile('rb') as f:
                    reply = json.loads(f.readline())
            end = now()
            cmd = request['cmd']
            if cmd == 'send_acp127':
                deliveries.append([request['prec'],start])
            if cmd == 'get':
                cmd = 'ack_poll' if len(deliveries[-1]) == 4 else 'inbox_poll'
            calls.append([cmd,local,start,connected,sent,end,wait_ns()-wait])
            return reply

        def record(event, mode, trial, elapsed, ok, **kw):
            require(ok, event)
            if event != 'status':
                deliveries[-1].append(calls[-1][5])

        with patch.object(subprocess, 'Popen', station), patch.object(pairs, 'call', call), \
                patch.object(pairs, 'time', Clock if polls else time):
            pairs.phoenix(root, None, False, record, 25)
        # Drop readiness probes. Every measured connection must match exactly.
        first = next(i for i,r in enumerate(calls) if r[0]=='send_acp127')-100
        require(first>=0, 'missing status calls')
        calls = calls[first:]
        origin = calls[0][2]
        log.seek(0)
        by_port, syncs = {}, []
        for line in log:
            if line.startswith('REQ20 '):
                key, *row = map(int,line.split()[1:])
                by_port.setdefault(key,[]).append(row)
            if line.startswith('SYNC20 '):
                a,b,rc = map(int,line.split()[1:])
                require(rc == 0, 'failed sync')
                if origin <= a < calls[-1][5]:
                    syncs.append([a-origin,b-origin])
        result = []
        for cmd,key,a,b,c,d,w in calls:
            matches = [r for r in by_port.get(key,[]) if a<=r[0] and r[4]<=d]
            require(len(matches)==1, 'missing or ambiguous server request')
            r = matches[0]
            result.append([cmd,*[v-origin for v in (a,b,c,d,*r[:5])],w,*r[5:]])
        return dict(calls=result, syncs=syncs,
                    **({'polls':[[a-origin,b-origin,w] for a,b,w in sleeps]} if polls else {}),
                    deliveries=[[p,*[x-origin for x in times]] for p,*times in deliveries])


def status(root, reuse):
    samples = []
    with pairs.stations(root, None, False) as port, contextlib.ExitStack() as ctx:
        if reuse:
            sock = ctx.enter_context(socket.create_connection(('127.0.0.1',port), timeout=4))
            stream = ctx.enter_context(sock.makefile('rb'))
        validator = pairs.Draft202012Validator(json.loads((root/'contracts/usage.schema.json').read_text()))
        for _ in range(100):
            start = now()
            if reuse:
                sock.sendall(json.dumps(dict(cmd='status')).encode()+b'\n')
                reply = json.loads(stream.readline())
            else:
                reply = pairs.call(port, cmd='status')
            samples.append(now()-start)
            require(reply['ok'] and reply['modem_ready'], 'status failed')
            validator.validate(reply['usage'])
    return dict(reuse=reuse, samples=samples)


def run(root, mode):
    require(mode in ('status','trace','polls'), 'unknown mode')
    require(os.sched_getaffinity(0)=={0,1}, 'pin to CPUs 0 and 1')
    binary = hashlib.sha256((root/'bP/appliance-core').read_bytes()).hexdigest()
    for loaded in (False,True,True,False):
        count = mp.Value('Q',0)
        if loaded:
            worker = mp.Process(target=compete,args=(count,1),daemon=True)
            worker.start()
            time.sleep(.3)
        try:
            for reuse in ([False,True,True,False] if mode=='status' else [False]):
                before = count.value
                row = status(root,reuse) if mode=='status' else trace(root,mode=='polls')
                cycles = count.value-before
                require(not loaded or (worker.is_alive() and cycles>0), 'stalled worker')
                print(json.dumps(dict(row,binary=binary,cycles=cycles),separators=(',',':')),flush=True)
        finally:
            if loaded:
                worker.terminate()
                worker.join()


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve(),sys.argv[2])
