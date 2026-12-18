"""Confirm the single-CPU status result with full release traffic and two writers."""
import hashlib
import json
import multiprocessing as mp
import os
from pathlib import Path
import sys
import subprocess

from collect import release, compete
from phase16.window import read_stats

if __name__=='__main__':
    root = Path(sys.argv[1]).resolve()
    if len(sys.argv)==2:
        if os.sched_getaffinity(0)!={0}:
            raise ValueError('expected CPU 0')
        print(json.dumps(release(root,lambda:None)))
    else:
        counts = [mp.Value('Q',0) for _ in (2,3)]
        jobs = []
        try:
            for cpu,count in zip((2,3),counts):
                job = mp.Process(target=compete,args=(count,cpu),daemon=True)
                job.start()
                jobs.append(job)
            for n in range(6):
                start = [c.value for c in counts]
                before = read_stats()
                output = subprocess.check_output([sys.executable,sys.argv[2],'--foreground','0',
                    '--background','2,3','foreground','--',sys.executable,'-B',__file__,root],text=True)
                row = json.loads(output)
                del row['progress']
                row['batch'] = n+1
                row['binaries'] = [hashlib.sha256((root/'bP/appliance-core').read_bytes()).hexdigest()]
                row['syncs'] = [c.value-x for c,x in zip(counts,start)]
                row['throttles'] = read_stats()['nr_throttled']-before['nr_throttled']
                if min(row['syncs'])<=0 or not all(j.is_alive() for j in jobs):
                    raise RuntimeError('writer stopped')
                print(json.dumps(row),flush=True)
        finally:
            for job in jobs:
                job.terminate()
                job.join()
