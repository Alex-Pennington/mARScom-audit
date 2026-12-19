"""Rotate Phase 30 controls and reserve on the same two logical CPUs."""
from itertools import permutations
from pathlib import Path
from unittest.mock import patch
import json
import os
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from phase28.collect import pairs,release,run,collect,wait

order=[v for group in permutations(('idle','compact','reserve')) for v in group]
followup=[v for group in permutations(('idle','compact','compact-idle')) for v in group]


def diagnostic(root,number):
    events=[]
    original=pairs.call
    def request(port,**kw):
        if kw['cmd']!='status':
            return original(port,**kw)
        start=time.monotonic_ns()
        initial=wait()
        response=original(port,**kw)
        delay=wait()-initial
        events.append([time.monotonic_ns()-start,delay])
        return response
    with patch.object(pairs,'call',request):
        rows=collect(root,number)
    # Readiness calls precede the 100 measured status requests.
    if len(events)<102:
        raise ValueError('missing status')
    return rows,events[-100:]


if __name__=='__main__':
    if sys.argv[1]=='trial':
        def progress():
            return [(Path(sys.argv[5])/str(i)).stat().st_size for i in range(2)]
        result=release(Path(sys.argv[2]),progress)
        result['cpus']=sorted(os.sched_getaffinity(0))
        result['samples'],result['client']=diagnostic(Path(sys.argv[3]),int(sys.argv[4]))
        result['progress'].append(progress())
        print(json.dumps(result))
    else:
        second=sys.argv[-1]=="--followup"
        if second: sys.argv.pop()
        plan,root,probe,launcher=map(lambda x:Path(x).resolve(),sys.argv[1:])
        run(plan,root,probe,trial_script=__file__,layouts=followup if second else order,launcher=launcher)
