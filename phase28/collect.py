"""Join three transactions to the exact request and its client observations."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from phase24.collect import pairs,release,run

roles={'E':'enqueue','R':'inbox','A':'frame_ack'}
fields='lock acquired start begin end cpu wait commit_wait wal wal_cpu wal_wait calls other'.split()


def wait():
    return int(Path('/proc/thread-self/schedstat').read_text().split()[1])


def join(rows,log):
    for line in log:
        if not line.startswith('TX28 '):
            continue
        _,key,role,*numbers=line.split()
        row=rows[key]
        name=roles[role]
        if name in row['tx']:
            raise ValueError('duplicate transaction')
        tx=dict(zip(fields,map(int,numbers),strict=True))
        for k in fields[:5]:
            tx[k]-=row['origin']
        row['tx'][name]=tx
    for row in rows.values():
        if set(row['tx'])!=set(roles.values()):
            raise ValueError('missing transaction')
        del row['origin']
    return list(rows.values())


def collect(root,number,joiner=join):
    rows={}
    popen,call=subprocess.Popen,pairs.call
    row=None
    initial=0
    stamp=0
    def clock():
        nonlocal stamp
        stamp=time.monotonic_ns()
        return stamp/1e9
    with tempfile.TemporaryFile(mode='w+') as log:
        def capture(*args,**kw):
            return popen(*args,**kw,stderr=log)

        def request(port,**kw):
            nonlocal row,initial
            if kw['cmd']=='send_acp127':
                initial=wait()
                row=dict(batch=number,origin=stamp,tx={},client_wait={})
                response=call(port,**kw)
                if response['id']!='A-'+str(len(rows)+1):
                    raise ValueError('unexpected synthetic sequence')
                if response['id'] in rows:
                    raise ValueError('duplicate ID')
                rows[response['id']]=row
                return response
            if kw['cmd']=='get' and rows[kw['id']] is not row:
                raise ValueError('wrong message')
            return call(port,**kw)

        def record(stage,mode,trial,elapsed,ok,**kw):
            if not ok:
                raise ValueError(stage)
            if stage=='status':
                return
            row.update(mode=mode,trial=trial)
            row[stage]=stamp-row['origin']
            row['client_wait'][stage]=wait()-initial
            if abs(row[stage]-elapsed*1e9)>10:
                raise ValueError('origin mismatch')

        with patch.object(subprocess,'Popen',capture),patch.object(pairs,'call',request),patch.object(pairs,'clock',clock):
            pairs.phoenix(root,None,False,record,25)
        log.seek(0)
        return joiner(rows,log)


if __name__=='__main__':
    if sys.argv[1]=='trial':
        if os.sched_getaffinity(0)!={0,1}:
            raise ValueError('foreground affinity')
        def progress():
            return [(Path(sys.argv[5])/str(i)).stat().st_size for i in range(2)]
        result=release(Path(sys.argv[2]),progress)
        result['samples']=collect(Path(sys.argv[3]),int(sys.argv[4]))
        result['progress'].append(progress())
        print(json.dumps(result))
    else:
        run(*(Path(x).resolve() for x in sys.argv[1:]),trial_script=__file__)
