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

order = ['control','direct','direct','control']*8


def join(samples, events):
    result = []
    for key, start, connected, sent, received, end, delay in samples:
        matches = [e for e in events if e[:2] == key and start <= e[2] <= end]
        if len(matches) != 1:
            raise ValueError('missing or ambiguous status trace')
        event = matches[0]
        events.remove(event)
        accepted, handler, ready, done = event[2:6]
        if not accepted <= handler <= ready <= received or done < ready:
            raise ValueError('impossible server interval')
        result.append([x-start for x in (connected,sent,received,end,accepted,handler,ready,done)]+[delay]+event[6:])
    if events:
        raise ValueError('extra status traces')
    return result


def probe(root, mode):
    now = time.monotonic_ns
    sched = Path('/proc/thread-self/schedstat')
    def wait():
        return int(sched.read_text().split()[1])

    validate = Draft202012Validator(json.loads((root/'contracts/usage.schema.json').read_text()))
    samples = []
    spawn = subprocess.Popen
    with tempfile.TemporaryFile(mode='w+') as log:
        with patch.object(subprocess, 'Popen', lambda *a,**kw: spawn(*a,stderr=log,**kw)):
            with pairs.stations(root,None,False) as port:
                direct = mode == 'direct'
                for _ in range(100):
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
        log.seek(0)
        events = [list(map(int,line.split()[1:])) for line in log if line.startswith('TRACE38 ')]
    # Exclude only pre-series readiness checks.
    calls = join(samples,[e for e in events if e[2]>=samples[0][1]])
    return dict(mode=mode,cpus=sorted(os.sched_getaffinity(0)),calls=calls)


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
            trial_script=here/'direct.py' if mode=='direct' else None)


if __name__=='__main__':
    if sys.argv[1]=='probe':
        print(json.dumps(probe(Path(sys.argv[2]).resolve(),sys.argv[3])))
    else:
        wide = sys.argv[-1]=='--wide'
        if wide: sys.argv.pop()
        collect(*(Path(x).resolve() for x in sys.argv[1:]), widen=wide)
