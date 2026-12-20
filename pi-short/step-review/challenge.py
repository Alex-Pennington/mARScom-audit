"""Exercise the cluster checker on synthetic negative controls. No RF or measured results."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys

def cases(row, record):
    # 30 dB serial row. Two successful steps followed by the required failure.
    r=deepcopy(record)
    p=r['precheck']
    p.update(snr_row_db=30,snr_used_db=0,offset_db=30,
             steps=[dict(offset_db=i,snr_db=30-i,bit_errors=0,result='pass') for i in (10,20)])
    p['steps'].append(dict(offset_db=30,snr_db=0,bit_errors=r['bit_errors'],result='fail'))
    r['channel']['snr_db']=0
    yield 'three steps',r,True
    for label,change in [
        ('missing history',lambda p:p.pop('steps')),
        ('skipped step',lambda p:p['steps'].pop(1)),
        ('duplicate step',lambda p:p['steps'].__setitem__(1,p['steps'][0])),
        ('continued after failure',lambda p:p['steps'][0].update(result='fail')),
        ('wrong final offset',lambda p:p.update(offset_db=20)),
        ('wrong final SNR',lambda p:p.update(snr_used_db=3)),
        ('different error count',lambda p:p['steps'][-1].update(bit_errors=1)),
        ('invalid prior pass',lambda p:p['steps'][0].update(bit_errors=72000)),
        ('wrong intermediate SNR',lambda p:p['steps'][1].update(snr_db=9)),
        ('empty history',lambda p:p.update(steps=[])),
        ('missing offset',lambda p:p.pop('offset_db')),
        ('step with boolean errors',lambda p:p['steps'][0].update(bit_errors=False)),
    ]:
        bad=deepcopy(r)
        change(bad['precheck'])
        yield label,bad,False
    for n in (1,2):
        v=deepcopy(r)
        z=v['precheck']
        z['steps']=z['steps'][:n]
        z['steps'][-1].update(result='fail',bit_errors=r['bit_errors'])
        z.update(offset_db=10*n,snr_used_db=30-10*n)
        v['channel']['snr_db']=30-10*n
        yield f'{n} step(s)',v,True
        if n==1:
            forged=deepcopy(v)
            pc=forged['precheck']
            pc.update(snr_row_db=31,snr_used_db=21)
            pc['steps'][0]['snr_db']=21
            forged['channel']['snr_db']=21
            yield 'forged table SNR',forged,False

def main(job):
    sys.path.insert(0,str(job))
    from test_verify_task import good,Attempt
    row='110A-2400L-2f-2ms-5hz'
    base=good('knownbad',row)
    errors=[]
    with TemporaryDirectory() as d:
        for name,r,want in cases(row,base):
            attempt=Attempt(d,'knownbad',r)
            p=subprocess.run([sys.executable,'-IB',str(job/'verify_task.py'),'--group','knownbad',
                '--row',row,'--data-seed','1','--chan-seed','1','--attempt-dir',str(attempt.dir)],
                capture_output=True,text=True)
            if p.returncode!=int(not want) or 'Traceback' in p.stderr:
                errors.append(name)
                print(name,p.returncode,(p.stderr+p.stdout)[:160])
    print('Disagreements',errors)
    return bool(errors)

if __name__=='__main__':
    sys.exit(main(Path(sys.argv[1]).resolve()))
