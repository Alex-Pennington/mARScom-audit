"""Balanced release comparisons with a separate instrumented replica each time."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from jsonschema import Draft202012Validator

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
import pairs
from phase32.collect import run
from phase38 import client
from phase38.collect import order, join


def probe(root, mode):
    now = time.monotonic_ns
    sched = Path('/proc/thread-self/schedstat')
    validate = Draft202012Validator(json.loads((root/'contracts/usage.schema.json').read_text()))
    samples, readiness = [], []

    def wait():
        return int(sched.read_text().split()[1])

    def request(port, direct):
        before = wait()
        start = now()
        with (client.connect(port) if direct else
              socket.create_connection(('127.0.0.1',port),timeout=4)) as sock:
            connected = now()
            sock.sendall(client.STATUS if direct else json.dumps(dict(cmd='status')).encode()+b'\n')
            sent = now()
            if direct:
                line = client.read(sock)
            else:
                with sock.makefile('rb') as stream:
                    line = stream.readline()
            received = now()
            reply = json.loads(line)
            key = [port,sock.getsockname()[1]]
        end = now()
        samples.append((key,start,connected,sent,received,end,wait()-before))
        validate.validate(reply['usage'])
        if not reply['ok']:
            raise ValueError('status')
        return reply

    def ready(port, **message):
        if message != dict(cmd='status'):
            raise ValueError('unexpected readiness call')
        reply = request(port, False)
        readiness.append((port, reply['modem_ready']))
        return reply

    spawn = subprocess.Popen
    with tempfile.TemporaryFile(mode='w+') as log:
        with patch.object(subprocess,'Popen',lambda *a,**kw: spawn(*a,stderr=log,**kw)), \
             patch.object(pairs,'call',ready):
            origin = now()
            with pairs.stations(root,None,False) as port:
                for _ in range(100):
                    request(port,mode=='direct')
        log.seek(0)
        events = [list(map(int,line.split()[1:])) for line in log if line.startswith('TRACE42 ')]
        log.seek(0)
        init = []
        for line in log:
            if line.startswith('INIT42 '):
                start,end,cpu,wait = map(int,line.split()[1:])
                init.append([start-origin,end-origin,cpu,wait])
    calls = join(samples,events)
    cold = [dict(side=p-port,ready=r,start=samples[i][1]-origin,trace=calls[i])
            for i,(p,r) in enumerate(readiness)]
    return dict(mode=mode,cpus=sorted(os.sched_getaffinity(0)),startup=cold,init=init,
                first_start=samples[len(cold)][1]-origin,calls=calls[len(cold):])


def collect(root, apps, launcher, tool, replica, widen=False):
    def diagnose(prefix, paths, name):
        before = [p.stat().st_size for p in paths]
        result = json.loads(subprocess.check_output([*prefix,__file__,'probe',replica,mode]))
        result['growth'] = [p.stat().st_size-n for p,n in zip(paths,before)]
        if min(result['growth']) <= 0:
            raise RuntimeError('stalled writer')
        return result

    for arm in order:
        mode = 'direct' if widen else arm
        cpus = '2,3,4' if widen and arm=='direct' else '2,3'
        run(root,apps,launcher,sequence=['idle'],slice_tool=tool,batch_idle=True,
            lowest=True,foreground_cpu=cpus,diagnose=diagnose,
            trial_script=here.parent/'phase38/direct.py' if mode=='direct' else None)


if __name__=='__main__':
    if sys.argv[1]=='probe':
        print(json.dumps(probe(Path(sys.argv[2]).resolve(),sys.argv[3])))
    else:
        wide = sys.argv[-1]=='--wide'
        if wide: sys.argv.pop()
        collect(*(Path(x).resolve() for x in sys.argv[1:]), widen=wide)
