"""Join both modem legs and the send-attempt COMMIT to the Phase 28 message ID."""
from pathlib import Path
import json
import os
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from phase28.collect import join,collect,release,run,fields,roles

marks='signal tick pick send post pop callback last'.split()
counters='scheduler dispatch queue port receive locks chunks'.split()


def correlate(rows,log):
    def remaining():
        for line in log:
            if line.startswith('HOP29 '):
                _,key,role,*numbers=line.split()
                legs=rows[key].setdefault('legs',{})
                if role not in ('R','A') or roles[role] in legs:
                    raise ValueError('unexpected leg')
                leg=dict(zip(marks+counters,map(int,numbers),strict=True))
                for k in marks:
                    leg[k]-=rows[key]['origin']
                legs[roles[role]]=leg
            elif line.startswith('TX28 ') and line.split()[2]=='D':
                _,key,_,*numbers=line.split()
                if 'attempt' in rows[key]:
                    raise ValueError('duplicate attempt')
                tx=dict(zip(fields,map(int,numbers),strict=True))
                for k in fields[:5]:
                    tx[k]-=rows[key]['origin']
                rows[key]['attempt']=tx
            else:
                yield line
    result=join(rows,remaining())
    for row in result:
        if 'attempt' not in row or len(row.get('legs',{}))!=2:
            raise ValueError('incomplete handoff')
        for name,leg in row['legs'].items():
            if leg['last']!=row['tx'][name]['lock']:
                raise ValueError('callback mismatch')
    return result


if __name__=='__main__':
    if sys.argv[1]=='trial':
        if os.sched_getaffinity(0)!={0,1}:
            raise ValueError('foreground affinity')
        def progress():
            return [(Path(sys.argv[5])/str(i)).stat().st_size for i in range(2)]
        result=release(Path(sys.argv[2]),progress)
        result['samples']=collect(Path(sys.argv[3]),int(sys.argv[4]),correlate)
        result['progress'].append(progress())
        print(json.dumps(result))
    else:
        run(*(Path(x).resolve() for x in sys.argv[1:]),trial_script=__file__)
