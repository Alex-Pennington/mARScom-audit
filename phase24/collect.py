"""Join the two ends by synthetic ID in memory. Publish only relative times."""
import json
import os
import socket
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pairs
from phase16.shared import compete


def batch(root, number, timing=None):
    status = []
    commits = []
    sync = None
    rows = {}
    popen = subprocess.Popen
    pending = []
    def wait():
        return int(Path('/proc/thread-self/schedstat').read_text().split()[1])
    with tempfile.TemporaryFile(mode='w+') as log:
        def capture(*args, **kw):
            return popen(*args, **kw, stderr=log)

        def request(port, **kw):
            start = time.monotonic_ns()
            initial = wait()
            with socket.create_connection(('127.0.0.1',port),timeout=4) as sock:
                local = sock.getsockname()[1]
                connected = time.monotonic_ns()
                sock.sendall(json.dumps(kw).encode()+b'\n')
                with sock.makefile('rb') as f:
                    result = json.loads(f.readline())
            end = time.monotonic_ns()
            event = dict(start=start,connected=connected,end=end,client_wait=wait()-initial)
            pending.append((local,event))
            if timing is not None and kw['cmd']=='status':
                status.append(event)
            if kw['cmd']=='get':
                row = rows[kw['id']]
                event['side']='sender' if port==row['port'] else 'receiver'
                row['polls'].append(event)
            if kw['cmd']=='send_acp127':
                if result['id'] in rows:
                    raise ValueError('duplicate synthetic ID')
                rows[result['id']] = dict(start=start, batch=number, port=port, polls=[], admission=event)
            return result

        def record(stage, mode, trial, elapsed, ok, **kw):
            if not ok:
                raise ValueError(stage)
            if stage != 'status':
                row = rows[next(reversed(rows))]
                row.update(mode=mode, trial=trial)
                row[stage] = round(elapsed*1e6)

        with patch.object(subprocess,'Popen',capture), patch.object(pairs,'call',request):
            pairs.phoenix(root,None,False,record,25)
        log.seek(0)
        for line in log:
            if line.startswith('SYNC27 '):
                if sync is not None or timing is None:
                    raise ValueError('unexpected sync trace')
                sync = list(map(int,line.split()[1:]))
                continue
            if line.startswith(('API24 ','API25 ','API26 ')):
                port,entered,ready,done,delay,*spans = map(int,line.split()[1:])
                local,event = pending.pop(0)
                if timing is not None:
                    if not sync or sync[0]!=port or len(sync)!=7:
                        raise ValueError('unmatched sync trace')
                    if any(sync[1:]):
                        if len(commits)>=len(rows) or list(rows.values())[len(commits)]['admission'] is not event:
                            raise ValueError('sync outside admission')
                        commits.append(sync[1:])
                    sync=None
                if local!=port:
                    raise ValueError('client and worker mismatch')
                if line.startswith(('API25 ','API26 ')):
                    from phase25.stages import STAGES
                    if len(spans)!=4*len(STAGES) or sum(spans[::4])!=done-ready:
                        raise ValueError('handler accounting')
                    event['stages']={key:spans[i*4:i*4+4] for i,key in enumerate(STAGES)}
                    if line.startswith('API26 ') and event.get('side') is None:
                        stages=event['stages']
                        for source,key in [('schema','begin'),('purge','commit'),('receipts','other_exec')]:
                            stages[key]=stages.pop(source)
                elif spans:
                    raise ValueError('unexpected counters')
                event.update(entered=entered,ready=ready,done=done,worker_wait=delay)
                continue
            if not line.startswith(('MODEM23 ','COMMIT23 ')):
                continue
            tag,key,*values = line.split()
            row = rows[key]
            fields = (['post','wake','enter','seen','locks','chunks','wake_wait','rx_wait']
                      if tag=='MODEM23' else ['commit'])
            for field,value in zip(fields,values,strict=True):
                if field in row:
                    raise ValueError('duplicate event '+field)
                if field=='chunks':
                    row[field] = int(value)
                else:
                    base = row['start'] if field in ('post','wake','enter','seen','commit') else 0
                    row[field] = round((int(value)-base)/1000)
    for row in rows.values():
        if 'begin' not in row['admission'].get('stages',{}):
            del row['admission']
        for poll in row['polls']+([row['admission']] if 'admission' in row else []):
            for k in poll.keys()-{'side','stages'}:
                poll[k]=round((poll[k]-(0 if k.endswith('_wait') else row['start']))/1000)
        del row['start'],row['port']
    if timing is not None:
        if sync is not None or len(commits)!=len(rows) or len(status)<102:
            raise ValueError('incomplete startup or commit trace')
        from phase27.startup import status_row
        timing.update(readiness=[status_row(x) for x in status[:-100]],
                      requests=[status_row(x) for x in status[-100:]],commits=commits)
    if pending:
        raise ValueError('missing response')
    return list(rows.values())


def release(root, progress):
    deliveries = {k:[] for k in ("enqueue","inbox","frame_ack")}
    samples = []
    snapshots = [progress()]
    def record(stage,mode,trial,elapsed,ok,**kw):
        if not ok:
            raise ValueError(stage)
        if stage=='status':
            samples.append(round(elapsed*1000,6))
            if trial==100:
                snapshots.append(progress())
        else:
            v = deliveries[stage]
            if trial!=1+len(v)//4 or mode!='ACP127-'+'ZOPR'[len(v)%4]:
                raise ValueError('wrong delivery order')
            v.append(round(elapsed*1000,6))
    pairs.phoenix(root,None,False,record,25)
    return dict(status=samples,delivery=deliveries,progress=snapshots+[progress()])


def run(plan,root,probe,timing=False,trial_script=__file__,layouts=None,launcher=None):
    # Same clients, same pair, same writer code, two independent writers.
    # Only the competing processes move between comparisons.
    import hashlib
    from phase16.window import read_stats
    from itertools import permutations
    hashes = [hashlib.sha256((r/'bP/appliance-core').read_bytes()).hexdigest() for r in (root,probe)]
    counts = dict(shared=0,split=0,batch=0)
    if not ({0,1} if layouts and 'split' not in layouts else {0,1,2,3}) <= os.sched_getaffinity(0):
        raise ValueError('requires logical CPUs 0..3')
    sequence=layouts or [v for group in permutations(counts) for v in group]
    for name in sequence:
        counts.setdefault(name,0)
        role = 'foreground' if name=='shared' else 'background'
        counts[name]+=1
        command = [sys.executable,plan,'--foreground','0,1','--background','2,3']
        if name=='compact':
            command = [sys.executable,plan,'--foreground','0','--background','1']
        writer = [*command[:-1],'0,1','--'+name] if name in ('batch','idle') else command
        if name in ('reserve','compact-idle'):
            command=writer=['bash',launcher,plan.parent.parent,name]
        jobs = []
        with tempfile.TemporaryDirectory() as tmp:
            try:
                for i in range(2):
                    jobs.append(subprocess.Popen([*writer,role,'--',sys.executable,'-B',__file__,
                                                  'writer',name,str(i),str(Path(tmp)/str(i))]))
                for _ in range(100):
                    if all((Path(tmp)/str(i)).is_file() for i in range(2)):
                        break
                    time.sleep(.05)
                time.sleep(.3)
                before = read_stats()
                def progress():
                    return [(Path(tmp)/str(i)).stat().st_size for i in range(2)]
                start = progress()
                output = subprocess.check_output([*command,'foreground','--',sys.executable,'-B',trial_script,
                                                  'trial',root,probe,str(counts[name]),tmp,*(['--timing'] if timing else [])],text=True)
                after = read_stats()
                syncs = [b-a for a,b in zip(start,progress())]
                if min(syncs)<=0 or any(j.poll() is not None for j in jobs):
                    raise RuntimeError('writer stopped')
                print(json.dumps(dict(json.loads(output),variant=name,binaries=hashes,syncs=syncs,
                      throttles=after['nr_throttled']-before['nr_throttled'])),flush=True)
            finally:
                for j in jobs:
                    j.terminate()
                    j.wait()


if __name__=='__main__':
    if sys.argv[1]=='writer':
        name = sys.argv[2]
        if os.sched_getaffinity(0) != ({2,3} if name=='split' else {1} if name in ('compact','reserve','compact-idle') else {0,1}):
            raise ValueError('writer moved')
        if name in ('idle','compact-idle') and os.sched_getscheduler(0)!=os.SCHED_IDLE:
            raise ValueError('missing idle scheduling')
        if name in ('reserve','batch') and (os.sched_getscheduler(0)!=os.SCHED_BATCH or os.nice(0)<10):
            raise ValueError('missing batch scheduling')
        cpu = 1 if name in ('compact','reserve','compact-idle') else sorted(os.sched_getaffinity(0))[int(sys.argv[3])]
        class Counter:
            count = 0
            @property
            def value(self):
                return self.count
            @value.setter
            def value(self, value):
                self.count = value
                with open(sys.argv[4],'ab') as f:
                    f.write(b'.')
        compete(Counter(),cpu)
    elif sys.argv[1]=='trial':
        if os.sched_getaffinity(0)!={0,1}:
            raise ValueError('pair moved')
        root,probe = map(Path,sys.argv[2:4])
        def progress():
            return [(Path(sys.argv[5])/str(i)).stat().st_size for i in range(2)]
        result = release(root,progress)
        extra = {} if sys.argv[-1]=='--timing' else None
        result['samples'] = batch(probe,int(sys.argv[4]),extra)
        if extra is not None:
            result.update(extra)
        result['progress'].append(progress())
        print(json.dumps(result))
    else:
        timing = sys.argv[-1]=='--timing'
        if timing:
            sys.argv.pop()
        run(*(Path(x).resolve() for x in sys.argv[1:]),timing=timing)
