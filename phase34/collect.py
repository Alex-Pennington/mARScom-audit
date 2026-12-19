"""Append an instrumented pair while both writers remain active. Keep release scoring separate."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from phase31.collect import diagnostic
from phase33.collect import order,run


def trace(root,paths,number):
    def progress():
        return [p.stat().st_size for p in paths]
    before=progress()
    samples,client=diagnostic(root,number)
    after=progress()
    if not all(a>b for a,b in zip(after,before)):
        raise ValueError('writer stalled during probe')
    return dict(delta=[a-b for a,b in zip(after,before)],cpus=sorted(os.sched_getaffinity(0)),
                client=client,priority=[r for r in samples if r['mode']=='ACP127-P'])


def callback(probe):
    digest=hashlib.sha256((probe/'bP/appliance-core').read_bytes()).hexdigest()
    counts={}
    def invoke(prefix,paths,name):
        n=counts[name]=counts.get(name,0)+1
        row=json.loads(subprocess.check_output([*prefix,__file__,'trace',probe,str(n),*paths]))
        return dict(row,binary=digest)
    return invoke


if __name__=='__main__':
    if sys.argv[1]=='trace':
        print(json.dumps(trace(Path(sys.argv[2]),list(map(Path,sys.argv[4:])),int(sys.argv[3]))))
    else:
        root,apps,launcher,probe=(Path(x).resolve() for x in sys.argv[1:])
        run(root,apps,launcher,sequence=order,diagnose=callback(probe))
