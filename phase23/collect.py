"""Join the two ends by synthetic ID in memory. Publish only relative times."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pairs
from phase16.shared import compete


def batch(root, number):
    rows = {}
    popen, call = subprocess.Popen, pairs.call
    with tempfile.TemporaryFile(mode='w+') as log:
        def capture(*args, **kw):
            return popen(*args, **kw, stderr=log)

        def request(port, **kw):
            start = time.monotonic_ns()
            result = call(port, **kw)
            if kw['cmd']=='send_acp127':
                if result['id'] in rows:
                    raise ValueError('duplicate synthetic ID')
                rows[result['id']] = dict(start=start, batch=number)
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
        del row['start']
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


def run(plan,root,probe):
    # Same clients, same pair, same writer code, two independent writers.
    # Only the competing processes move between comparisons.
    import hashlib
    from phase16.window import read_stats
    from phase15.timing import ORDER
    hashes = [hashlib.sha256((r/'bP/appliance-core').read_bytes()).hexdigest() for r in (root,probe)]
    counts = dict(shared=0,split=0)
    if not {0,1,2,3} <= os.sched_getaffinity(0):
        raise ValueError('requires logical CPUs 0..3')
    for variant in ORDER*3:
        role = 'foreground' if variant=='prior' else 'background'
        name = 'shared' if variant=='prior' else 'split'
        counts[name]+=1
        command = [sys.executable,plan,'--foreground','0,1','--background','2,3']
        jobs = []
        with tempfile.TemporaryDirectory() as tmp:
            try:
                for i in range(2):
                    jobs.append(subprocess.Popen([*command,role,'--',sys.executable,'-B',__file__,
                                                  'writer',str(i),str(Path(tmp)/str(i))]))
                for _ in range(100):
                    if all((Path(tmp)/str(i)).is_file() for i in range(2)):
                        break
                    time.sleep(.05)
                time.sleep(.3)
                before = read_stats()
                def progress():
                    return [(Path(tmp)/str(i)).stat().st_size for i in range(2)]
                start = progress()
                output = subprocess.check_output([*command,'foreground','--',sys.executable,'-B',__file__,
                                                  'trial',root,probe,str(counts[name]),tmp],text=True)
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
        cpu = sorted(os.sched_getaffinity(0))[int(sys.argv[2])]
        class Counter:
            count = 0
            @property
            def value(self):
                return self.count
            @value.setter
            def value(self, value):
                self.count = value
                with open(sys.argv[3],'ab') as f:
                    f.write(b'.')
        compete(Counter(),cpu)
    elif sys.argv[1]=='trial':
        if os.sched_getaffinity(0)!={0,1}:
            raise ValueError('pair moved')
        root,probe = map(Path,sys.argv[2:4])
        def progress():
            return [(Path(sys.argv[5])/str(i)).stat().st_size for i in range(2)]
        result = release(root,progress)
        result['samples'] = batch(probe,int(sys.argv[4]))
        result['progress'].append(progress())
        print(json.dumps(result))
    else:
        run(*(Path(x).resolve() for x in sys.argv[1:]))
