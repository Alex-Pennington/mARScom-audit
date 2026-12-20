"""Synthetic schema coverage only. No modem performance or conformance measurements."""
import json
from pathlib import Path
import sys
import tempfile
from collections import Counter
from copy import deepcopy

def main(job,source):
    sys.path.insert(0,str(job))
    from test_verify_task import Attempt, good
    import verify_task as v
    table={r['id']:r for file in sorted((source/'conformance/tables').glob('110?.json'))
           for r in json.loads(file.read_text())['rows']}
    rows=(job/'rows.txt').read_text().splitlines()
    assert len(set(rows))==len(rows)==91 and len(table)==116
    counts=Counter()
    bad=[]
    def check(group,r,label,expected=True):
        with tempfile.TemporaryDirectory() as d:
            a=Attempt(d,group,r)
            try:
                v.verify(group,r['row_id'],1,1,a.dir)
                accepted=True
                msg='accepted'
            except v.Reject as exc:
                accepted=False
                msg=str(exc)
            counts[label]+=1
            if accepted!=expected:
                bad.append((label,r['row_id'],msg))
    check('smoke',good('smoke'),'smoke')
    for row in rows:
        snr=table[row]['snr_db']
        sync=table[row]['kind']=='sync'
        for group in ('short','zero'):
            r=good(group,row)
            if group=='zero':
                r['precheck'].update(snr_row_db=snr,snr_used_db=snr)
            else:
                r['channel']['snr_db']=snr
            check(group,r,group)
        initial=-10 if sync or snr>=40 else snr-10
        for length in (1,2,3):
            r=good('knownbad',row)
            if sync:
                r['receiver']['acquired']=False
                r['receiver']['eom']=False
            steps=[]
            for i in range(length):
                used=initial-10*i
                final=i==length-1
                steps.append(dict(offset_db=snr-used,snr_db=used,
                                  result='fail' if final else 'pass',
                                  bit_errors=r['bit_errors'] if final else 0))
            r['channel']['snr_db']=used
            r['precheck'].update(snr_row_db=snr,snr_used_db=used,offset_db=snr-used,steps=steps)
            check('knownbad',r,'knownbad-'+str(length))
            if length==3:
                for name,edit in [
                    ('omitted-middle',lambda s:s.pop(1)),
                    ('prior-failure',lambda s:s[0].update(result='fail')),
                    ('wrong-offset',lambda s:s[-1].update(offset_db=0)),
                    ('different-errors',lambda s:s[-1].update(bit_errors=1)),
                    ('boolean',lambda s:s[0].update(bit_errors=True))]:
                    x=deepcopy(r)
                    edit(x['precheck']['steps'])
                    check('knownbad',x,name,False)
    print(json.dumps(dict(cases=counts,disagreements=len(bad),examples=bad[:5]),indent=2))
    return bool(bad)

if __name__=='__main__':
    sys.exit(main(*[Path(v).resolve() for v in sys.argv[1:]]))
