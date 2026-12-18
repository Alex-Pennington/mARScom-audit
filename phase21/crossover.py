"""Matched, instrumented local pairs. Same client, timing and writer on each side."""
import hashlib
import json
import multiprocessing as mp
import os
from pathlib import Path
import sys
import time

audit = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(audit/'phase20'),str(audit)]
from collect import trace, require
from phase16.shared import compete
from phase15.timing import ORDER


def collect(prior, candidate):
    require(os.sched_getaffinity(0)=={0,1}, 'pin to CPUs 0 and 1')
    roots = dict(prior=prior,candidate=candidate)
    for loaded in (False,True):
        count = mp.Value('Q',0)
        if loaded:
            worker = mp.Process(target=compete,args=(count,1),daemon=True)
            worker.start()
            time.sleep(.3)
        try:
            for name in ORDER:
                before = count.value
                root = roots[name]
                result = trace(root,polls=True)
                cycles = count.value-before
                require(not loaded or (worker.is_alive() and cycles>0), 'writer stalled')
                digest = hashlib.sha256((root/'bP/appliance-core').read_bytes()).hexdigest()
                print(json.dumps(dict(result,variant=name,binary=digest,cycles=cycles),
                                 separators=(',',':')),flush=True)
        finally:
            if loaded:
                worker.terminate()
                worker.join()


if __name__ == '__main__':
    collect(*(Path(arg).resolve() for arg in sys.argv[1:]))
