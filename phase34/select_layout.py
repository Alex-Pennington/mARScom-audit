"""Print the isolated placement only after local confirmation and published checks."""
from pathlib import Path
import argparse
import json
import os
import sys

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase33.confirmation import verify_inputs,sha
from phase33.qualify import qualify
from phase34.policy import replacement,resolve


def select(args):
    if os.sched_getscheduler(0)!=os.SCHED_OTHER:
        raise ValueError('expected normal scheduling before isolation')
    runs,_=verify_inputs(args.logs,args.replay,sha(args.binary))
    local=qualify(runs,min_sync=args.min_syncs,min_cpu=args.min_cpu_mib)
    published=json.loads((here/'evidence/analysis.json').read_text())['approved']
    return resolve(args.layout,local.keys() & published.keys())


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('binary',type=Path)
    p.add_argument('replay',type=Path)
    p.add_argument('layout',choices=replacement)
    p.add_argument('logs',type=Path,nargs='+')
    p.add_argument('--min-syncs',type=float,default=0)
    p.add_argument('--min-cpu-mib',type=float,default=0)
    try:
        print(select(p.parse_args()))
    except (ValueError,KeyError,TypeError,OSError) as exc:
        p.error(str(exc))
