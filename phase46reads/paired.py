"""Interleave builds within each client position. No instrumented replica."""
from pathlib import Path
import sys
audit=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(audit))
from phase32.collect import run
from phase43.collect import order


if __name__=='__main__':
    prior,candidate,apps,launcher,tool=map(lambda x:Path(x).resolve(),sys.argv[1:])
    for i,mode in enumerate(order):
        builds=[prior,candidate] if (i+i//4)%2==0 else [candidate,prior]
        for root in builds:
            run(root,apps,launcher,sequence=['idle'],slice_tool=tool,batch_idle=True,
                lowest=True,foreground_cpu='2,3',
                diagnose=lambda *_:dict(mode=mode,build='prior' if root==prior else 'candidate'),
                trial_script=audit/'phase38/direct.py' if mode=='direct' else None)
