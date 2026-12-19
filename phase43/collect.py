"""Keep release gates unchanged. Join WAL intervals to concurrent writer activity in a replica."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase28.collect import collect as deliveries, join, roles
from phase32.collect import run
from phase38.collect import order


def correlate(rows,log):
    lines=list(log)
    base=next(iter(rows.values()))['origin']
    for row in rows.values():
        row.update(offset=row['origin']-base,flushes={k:[] for k in roles.values()})
    for line in lines:
        if line.startswith('WAL43 '):
            _,key,role,a,b=line.split()
            row=rows[key]
            row['flushes'][roles[role]].append([int(a)-base,int(b)-base])
    return dict(base=base,samples=join(rows,lines))


def intervals(path,base,end):
    # Wait for a completed cycle beyond the last ACK, including a write
    # that may still have been in flight when the client finished.
    deadline=time.monotonic()+10
    while time.monotonic()<deadline:
        lines=path.read_text().splitlines()[1:]
        out=[]
        for line in lines:
            stop,_,cost=map(int,line.split())
            stop-=base
            if stop>=0:
                out.append([stop-cost,stop])
            if stop>end:
                return out
        time.sleep(.01)
    raise RuntimeError('writer coverage incomplete')


def collect(root,apps,launcher,tool,replica):
    def diagnose(prefix,paths,name):
        result=json.loads(subprocess.check_output([*prefix,__file__,'probe',replica,str(number)]))
        base=result.pop('base')
        last=result['samples'][-1]
        end=last['offset']+last['frame_ack']
        result['writers']=[intervals(p,base,end) for p in paths]
        result['mode']=mode
        return result

    for number,mode in enumerate(order,1):
        run(root,apps,launcher,sequence=['idle'],slice_tool=tool,batch_idle=True,
            lowest=True,foreground_cpu='2,3',diagnose=diagnose,
            trial_script=here.parent/'phase38/direct.py' if mode=='direct' else None)


if __name__=='__main__':
    if sys.argv[1]=='probe':
        if os.sched_getaffinity(0)!={2,3}:
            raise ValueError('diagnostic affinity')
        print(json.dumps(deliveries(Path(sys.argv[2]).resolve(),int(sys.argv[3]),correlate)))
    else:
        collect(*(Path(x).resolve() for x in sys.argv[1:]))
