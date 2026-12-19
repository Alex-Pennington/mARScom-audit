"""Release-only comparison on two CPUs with two independent sync writers."""
import json
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from phase24.collect import release,run

sequence=['shared','compact','compact','shared']*3

if __name__=='__main__':
    if sys.argv[1]=='trial':
        def progress():
            return [(Path(sys.argv[5])/str(i)).stat().st_size for i in range(2)]
        result=release(Path(sys.argv[2]),progress)
        result['cpus']=sorted(os.sched_getaffinity(0))
        print(json.dumps(result))
    else:
        plan,root=map(Path,sys.argv[1:])
        run(plan.resolve(),root.resolve(),root.resolve(),trial_script=__file__,layouts=sequence)
