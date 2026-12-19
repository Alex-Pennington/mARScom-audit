"""Unmodified release workload followed by a fixed-response scheduling control."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase32.collect import run
from phase38 import client
from phase43.collect import order
import pairs


def ticks():
    with open('/proc/stat') as f:
        return [int(line.split()[8]) for line in f if line.startswith(('cpu2 ','cpu3 '))]


def control(mode,exe,response):
    body=response.read_bytes()
    expected=json.loads(body)
    samples=[]
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0))
        listener.listen(1)
        port=listener.getsockname()[1]
        fd=listener.fileno()
        with response.open('rb') as data, subprocess.Popen([exe,str(fd)],stdin=data,pass_fds=(fd,)) as p:
            try:
                begin=ticks()
                for _ in range(100):
                    t=time.perf_counter_ns()
                    obj=client.status(port) if mode=='direct' else pairs.call(port,cmd='status')
                    elapsed=time.perf_counter_ns()-t
                    if obj!=expected:
                        raise ValueError('changed response')
                    samples.append(elapsed)
                end=ticks()
                if p.wait(timeout=5):
                    raise ValueError('control exit')
            finally:
                if p.poll() is None:
                    p.terminate()
    return dict(mode=mode,ns=samples,bytes=len(body),cpus=sorted(os.sched_getaffinity(0)),
                steal=[b-a for a,b in zip(begin,end)],hz=os.sysconf('SC_CLK_TCK'))


def collect(root,apps,launcher,tool):
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/'reply'
        subprocess.run(['cc','-O2','-Wall','-Wextra','-Werror',here/'reply.c','-o',exe],check=True)
        response=Path(tmp)/'response'
        with pairs.stations(root,None,False) as port:
            with client.connect(port) as s:
                s.sendall(client.STATUS)
                response.write_bytes(client.read(s))
        if not json.loads(response.read_bytes())['ok']:
            raise ValueError('status rejected')
        def diagnostic(prefix,paths,name):
            return json.loads(subprocess.check_output([*prefix,__file__,'control',mode,exe,response]))
        for mode in order:
            run(root,apps,launcher,sequence=['idle'],slice_tool=tool,batch_idle=True,
                lowest=True,foreground_cpu='2,3',diagnose=diagnostic,
                trial_script=here.parent/'phase38/direct.py' if mode=='direct' else None)


if __name__=='__main__':
    if sys.argv[1]=='control':
        print(json.dumps(control(sys.argv[2],sys.argv[3],Path(sys.argv[4]))))
    else:
        collect(*(Path(x).resolve() for x in sys.argv[1:]))
