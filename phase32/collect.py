"""Measure completed work and wall time under the unchanged release traffic."""
from contextlib import ExitStack
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from phase24.collect import release
from phase16.window import read_stats

names=['idle','reserve','compact','compact-idle']
# Williams square, twice. Every treatment follows every other twice within blocks.
order=[names[(i+j)%4] for i in (0,1,2,3,3,2,1,0) for j in (0,1,3,2)]
wider=[{"reserve":"split3","compact":"split"}.get(k,k) for k in order]
now=time.monotonic_ns


def writer(path,cpu,budget=None,*,folder=None):
    if cpu not in os.sched_getaffinity(0):
        raise ValueError('writer mask')
    os.sched_setaffinity(0,{cpu})
    block=bytes(65536)
    with tempfile.TemporaryFile(dir=folder) as f, path.open('w',buffering=1) as log:
        if folder is not None:
            dev = os.fstat(f.fileno()).st_dev
            if dev != folder.stat().st_dev:
                raise RuntimeError('writer file on wrong device')
            path.with_suffix('.device').write_text(str(dev))
        print(cpu,os.sched_getscheduler(0),os.nice(0),file=log)
        while True:
            n=0
            until=time.monotonic()+.020
            while time.monotonic()<until:
                hashlib.sha256(block).digest()
                n+=1
                if budget is not None:
                    budget.checkpoint()
            start=now()
            if os.pwrite(f.fileno(),block,0)!=len(block):
                raise IOError('short write')
            os.fdatasync(f.fileno())
            end=now()
            print(end,n,end-start,file=log)


def trial(root,folder):
    if "MARS49_PAIR_DEV" in os.environ:
        base = Path(tempfile.gettempdir())
        if base.stat().st_dev != int(os.environ["MARS49_PAIR_DEV"]):
            raise RuntimeError("unexpected station scratch device")
    times=[]
    def mark():
        times.append(now())
        return [sum(1 for _ in p.open())-1 for p in folder]
    result=release(root,mark)
    result['times']=times
    result['cpus']=sorted(os.sched_getaffinity(0))
    print(json.dumps(result))


def stop(p):
    p.terminate()
    p.wait()


def run(root,apps,launcher,sequence=order,diagnose=None,writer_script=None,slice_tool=None,batch_idle=False,lowest=False,foreground_cpu=None,writer_cpus=None,trial_script=None,*,idle_io=False,writer_dir=None):
    binary=hashlib.sha256((root/'bP/appliance-core').read_bytes()).hexdigest()
    for name in sequence:
        def cmd(role):
            front=role=='foreground'
            if name=='idle':
                if front:
                    return ['taskset','-c','0,1' if foreground_cpu is None else str(foreground_cpu),sys.executable,'-B',__file__]
                flags=['--background','0,1','--batch' if batch_idle else '--idle']
                command=[sys.executable,apps/'packaging/cpu-plan.py','--foreground','0,1',*flags,role]
            else:
                command=['bash',launcher,apps,name,role]
            return [*command,'--',sys.executable,'-B',__file__]
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            paths=[Path(tmp)/str(i) for i in range(2)]
            jobs=[]
            for i,path in enumerate(paths):
                background=cmd('background')
                if writer_script is not None:
                    background[-1:]=[writer_script,apps]
                if slice_tool and (name == 'reserve' or batch_idle):
                    background.insert(-3, slice_tool)
                    if lowest:
                        background[-4:-4]=["nice","-n","19"]
                cpu = writer_cpus[i] if writer_cpus is not None else {
                    "idle":i,"split3":i+1,"split":i+2,"dual3":2,"dual3-idle":2}.get(name,1)
                if idle_io:
                    background[:0]=['ionice','-c','3']
                extra = [] if writer_dir is None else [writer_dir]
                p=subprocess.Popen([*background,'writer',path,str(cpu),*extra])
                stack.callback(stop,p)
                jobs.append(p)
            for _ in range(200):
                if all(p.exists() and p.stat().st_size>80 for p in paths):
                    break
                time.sleep(.025)
            else:
                raise RuntimeError('writers did not start')
            if idle_io:
                for job in jobs:
                    policy=subprocess.check_output(['ionice','-p',str(job.pid)],text=True,
                                                   env=dict(os.environ,LC_ALL='C')).strip()
                    if policy != 'idle':
                        raise RuntimeError('writer IO class mismatch')
            time.sleep(.3)
            before=read_stats()
            start=now()
            time.sleep(1)
            end=now()
            foreground=cmd('foreground')
            if trial_script is not None:
                foreground[-1] = trial_script
            if slice_tool:
                foreground.insert(-3, slice_tool)
            result=json.loads(subprocess.check_output([*foreground,'trial',root,*paths]))
            if writer_dir is not None:
                result['writer_devices'] = [int(p.with_suffix('.device').read_text()) for p in paths]
                result['pair_device'] = Path(tmp).stat().st_dev
            if idle_io:
                result['writer_io']='idle'
            if os.getenv("MARS50_CLOCK") == "1":
                result["origin_ns"] = start
            for event in result.get('sync48', []):
                event[1] -= start
                event[2] -= start
            if 'endpoints' in result:
                result['endpoints']={k:[v-start for v in seq] for k,seq in result['endpoints'].items()}
            if slice_tool:
                result['slice_ns']=100000
            after=read_stats()
            if 'nr_throttled' not in before or 'nr_throttled' not in after:
                result['throttle_counter_available']=False
            if diagnose is not None:
                result['probe']=diagnose(foreground[:-1],paths,name)
            if any(p.poll() is not None for p in jobs):
                raise RuntimeError('writer died')
            events=[]
            for path in paths:
                lines=path.read_text().splitlines()
                cpu,policy,nice=map(int,lines[0].split())
                rows=[[int(t)-start,int(n),int(sync)] for t,n,sync in (line.split() for line in lines[1:])
                      if start<int(t)<=result['times'][-1]]
                events.append(dict(cpu=cpu,policy=policy,nice=nice,cycles=rows))
            result['times']=[t-start for t in result['times']]
            if writer_script is not None:
                result['min_pauses']=[int(p.with_suffix('.count').read_text()) for p in paths]
            print(json.dumps(dict(result,variant=name,binary=binary,writers=events,quiet=end-start,
                                  throttles=after.get('nr_throttled',0)-before.get('nr_throttled',0))),flush=True)


if __name__=='__main__':
    if sys.argv[1]=='writer':
        writer(Path(sys.argv[2]),int(sys.argv[3]),folder=Path(sys.argv[4]) if len(sys.argv)>4 else None)
    elif sys.argv[1]=='trial':
        trial(Path(sys.argv[2]),list(map(Path,sys.argv[3:])))
    else:
        sequence=wider if sys.argv[-1]=="--wider" else order
        if sequence is wider: sys.argv.pop()
        run(*[Path(x).resolve() for x in sys.argv[1:]],sequence=sequence)
