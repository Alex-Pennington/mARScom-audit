"""Follow-up on status only. Compare one vs two CPU affinity under fixed writer load."""
import hashlib
import json
import multiprocessing as mp
import os
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from phase16.shared import compete
from phase20.collect import status


def run(root):
    if not {0,1,2,3} <= os.sched_getaffinity(0):
        raise ValueError('requires CPUs 0..3')
    counts = [mp.Value('Q',0) for _ in (2,3)]
    writers = []
    original = os.sched_getaffinity(0)
    binary = hashlib.sha256((root/'bP/appliance-core').read_bytes()).hexdigest()
    try:
        for cpu,count in zip((2,3),counts):
            worker = mp.Process(target=compete,args=(count,cpu),daemon=True)
            worker.start()
            writers.append(worker)
        time.sleep(.5)
        for i,width in enumerate([2,1,1,2]*3):
            os.sched_setaffinity(0,set(range(width)))
            for reuse in ([False,True] if i%2==0 else [True,False]):
                start = [c.value for c in counts]
                result = status(root,reuse)
                progress = [c.value-n for c,n in zip(counts,start)]
                if min(progress)<=0 or not all(w.is_alive() for w in writers):
                    raise RuntimeError('inactive writer')
                print(json.dumps(dict(result,width=width,syncs=progress,binary=binary)),flush=True)
    finally:
        os.sched_setaffinity(0,original)
        for w in writers:
            w.terminate()
            w.join()


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())
