"""Keep readiness separate from timed status requests. No payload or port is retained."""
from pathlib import Path
import sys
import json


def status_row(event):
    start=event['start']
    row={k:event[k]-start for k in ('connected','entered','ready','done','end')}
    for key in ('worker_wait','client_wait'):
        row[key]=event[key]
    stages=event['stages']
    row['cpu']=sum(b[1] for b in stages.values())
    row['mutex']=stages['mutex'][0]
    row['sql']=sum(stages[k][0] for k in ('prepare','step','cleanup','open_db','begin','commit','other_exec','index_check'))
    return row


if __name__=='__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from phase24.collect import batch
    from hashlib import sha256
    root=Path(sys.argv[1]).resolve()
    for i in range(6):
        extra={'probe':sha256((root/'bP/appliance-core').read_bytes()).hexdigest()}
        samples=batch(root,i+1,extra)
        extra['samples']=[{'admission':x['admission'],'enqueue':x['enqueue']} for x in samples]
        print(json.dumps(extra),flush=True)
