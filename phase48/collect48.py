"""Run a release candidate or a separate WAL diagnostic, never a mixture."""
from pathlib import Path
import argparse
import os
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase46confirm.run import collect
from phase47.pilot import plan
from phase32.collect import run


def trace(root, apps, launcher, tool, library, schedule):
    os.environ['TRACE48_LIBRARY'] = str(library)
    os.environ['MARS47_CLIENT_TIMING'] = '1'
    for i, (mode, idle) in enumerate(schedule,1):
        script = here/('direct48.py' if mode == 'direct' else 'observe48.py')
        run(root, apps, launcher, sequence=['idle'], slice_tool=tool, batch_idle=True,
            lowest=True, foreground_cpu='2,3', trial_script=script, idle_io=idle,
            diagnose=lambda *_:dict(mode=mode, position=i, diagnostic=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('root','apps','launcher','tool'):
        parser.add_argument(arg,type=lambda v:Path(v).resolve(strict=True))
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--trace',type=lambda v:Path(v).resolve(strict=True))
    group.add_argument('--candidate',action='store_true')
    args = parser.parse_args()
    if args.trace:
        trace(args.root,args.apps,args.launcher,args.tool,args.trace,plan*4)
    else:
        collect(args.root,args.apps,args.launcher,args.tool,idle_io=True)
