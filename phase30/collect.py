"""Aggregate measured lock overlap by ACK callback and retain unmatched waits."""
from pathlib import Path
import sys
import os
import json
import hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from phase29.collect import collect,correlate,run,release


def order():
    from itertools import permutations
    result=[]
    for i,group in enumerate(permutations(('shared','split','batch'))):
        names=list(group)
        names.insert(names.index('shared')+(i%2),'idle')
        result.extend(names)
    return result


def owned(rows,log):
    def events():
        for line in log:
            if not line.startswith('OWNER30 '):
                yield line
                continue
            _,key,*counts=line.split()
            index,*sample=map(int,counts)
            chunks=rows[key].setdefault('owners',[])
            if (chunks and index!=chunks[-1][0]+1) or len(sample)!=5 or sum(sample[1:])>sample[0]:
                raise ValueError('invalid lock partition')
            chunks.append([index,*sample])
    return correlate(rows,events())


if __name__=='__main__':
    if sys.argv[1]=='trial':
        if os.sched_getaffinity(0)!={0,1}:
            raise ValueError('foreground affinity')
        def progress():
            return [(Path(sys.argv[5])/str(i)).stat().st_size for i in range(2)]
        result=release(Path(sys.argv[2]),progress)
        number=int(sys.argv[4])
        probe=Path(sys.argv[3])
        prior=probe.parent/'prior'
        result['prior_hash']=hashlib.sha256((prior/'bP/appliance-core').read_bytes()).hexdigest()
        # Interleave matched diagnostic batches. Never substitute a probe for the release.
        for target in ([prior,probe] if number%2 else [probe,prior]):
            records=collect(target,number,owned)
            if target==prior:
                result['prior']=[dict(owners=r['owners'],mode=r['mode'],trial=r['trial'],
                                     callback=r['legs']['frame_ack']['last']-r['legs']['frame_ack']['callback'],
                                     locks=r['legs']['frame_ack']['locks']) for r in records]
            else:
                result['samples']=records
        result['progress'].append(progress())
        print(json.dumps(result))
    else:
        run(*(Path(x).resolve() for x in sys.argv[1:]),trial_script=__file__,layouts=order())
