"""Repeated no-writer release batches followed by separate instrumented pairs."""
import hashlib
import json
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from phase28.collect import collect,release

if __name__=='__main__':
    root,probe=(Path(arg).resolve() for arg in sys.argv[1:])
    binaries=[hashlib.sha256((d/'bP/appliance-core').read_bytes()).hexdigest() for d in (root,probe)]
    if os.sched_getaffinity(0)!={0,1} or binaries[0]==binaries[1]:
        raise ValueError('need CPUs 0,1 and a separate Phase 28 probe')
    for n in range(1,9):
        row=release(root,lambda:None)
        del row['progress']
        print(json.dumps(dict(row,binaries=binaries,samples=collect(probe,n))),flush=True)
