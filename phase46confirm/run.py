"""Run two consecutive uninstrumented release passes. Never retry a batch."""
from pathlib import Path
import argparse
import json
import os
import sys
import time
import secrets

audit=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(audit))
from phase32.collect import run
from phase43.collect import order


def ticks():
    with open('/proc/stat') as f:
        return [int(line.split()[8]) for line in f if line.startswith(('cpu2 ','cpu3 '))]


def collect(root,apps,launcher,tool,*,idle_io=False,writer_dir=None):
    if not set(range(4)).issubset(os.sched_getaffinity(0)):
        raise ValueError('need CPUs 0 through 3')
    session=secrets.token_hex(16)
    for trial in (1,2):
        for position,mode in enumerate(order,1):
            # This callback runs only after the trial process has exited.
            def label(*_):
                end=ticks()
                return dict(mode=mode,session=session,trial=trial,position=position,
                            start_ns=start,end_ns=time.monotonic_ns(),
                            steal=[b-a for a,b in zip(begin,end)],hz=os.sysconf('SC_CLK_TCK'))
            begin=ticks()
            start=time.monotonic_ns()
            run(root,apps,launcher,sequence=['idle'],slice_tool=tool,batch_idle=True,
                lowest=True,foreground_cpu='2,3',diagnose=label,idle_io=idle_io,writer_dir=writer_dir,
                trial_script=audit/'phase38/direct.py' if mode=='direct' else None)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('root','apps','launcher','tool'):
        parser.add_argument(name,type=lambda v:Path(v).resolve(strict=True))
    collect(**vars(parser.parse_args()))
