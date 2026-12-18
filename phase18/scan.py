"""Shift the start of the stream without changing inter-message polling."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import time

here = Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase16 import probe


def sample(root, so, delay):
    original = probe.pairs.call
    first = True
    def call(port, **kw):
        nonlocal first
        if first and kw['cmd']=='status':
            # First readiness poll, after launching the pair.
            first = False
            time.sleep(delay)
        return original(port, **kw)
    probe.pairs.call = call
    probe.sample(root, so)


def measure(root, so, delay, script=__file__):
    result = subprocess.run([sys.executable, '-B', script, root, so, str(delay)],
                            stderr=subprocess.PIPE, text=True, check=True)
    commits = []
    starts, inbox, claims, db = [], [], [], []
    for line in result.stderr.splitlines():
        fields = line.split()
        if line.startswith('START16 '):
            starts.append(int(fields[-1]))
        elif line.startswith('END16 inbox '):
            inbox.append(int(fields[2]))
        elif line.startswith('CLAIM18 '):
            claims.append([int(v) for v in fields[1:]])
        elif line.startswith('CLAIMSYNC18 '):
            commits.append([int(v) for v in fields[1:]])
        elif line.startswith('DB18 '):
            db.append([int(v) for v in fields[1:]])
    if len(starts)!=100 or len(inbox)!=100:
        raise ValueError('missing trial')
    def ms(t):
        return round((t-starts[0])/1e6,3)
    def spans(events):
        return [[ms(a),ms(b)] for a,b in events if starts[0]<=a<inbox[-1]]
    return dict(delay=delay, inbox=[[ms(a),ms(b)] for a,b in zip(starts,inbox)],
                claim_syncs=spans(commits), claims=spans(claims), db=spans(db))


if __name__ == '__main__':
    if len(sys.argv)==4:
        sample(Path(sys.argv[1]).resolve(),sys.argv[2],float(sys.argv[3]))
    else:
        with tempfile.TemporaryDirectory() as tmp:
            so = Path(tmp)/'scan.so'
            subprocess.run(['cc','-shared','-fPIC','-O2',here/'scan.c','-ldl','-o',so],check=True)
            for delay in (0,.4,.65,0):
                print(json.dumps(measure(sys.argv[1],so,delay)),flush=True)
