"""Recommend disjoint CPU layouts only when every supplied complete run passes."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from phase33.verify import here,matrix,lines

required={'compact':2,'compact-idle':2,'split3':3,'dual3':3,'dual3-idle':3,'split':4}


def qualify(runs,cpus=4,min_sync=0,min_cpu=0,idle=False):
    if not runs or any(not math.isfinite(n) or n<0 for n in (min_sync,min_cpu)):
        raise ValueError('supply complete runs and finite nonnegative floors')
    candidates={}
    for layout,n in required.items():
        if n>cpus or (layout.endswith('-idle') and not idle):
            continue
        groups=[run[layout] for run in runs]
        if any(g['throttles'] or any(x['passed']!=8 for x in g['release'].values()) for g in groups):
            continue
        sync=min(g['active']['cycles_s'] for g in groups)
        cpu=min(g['active']['cpu_MiB_s'] for g in groups)
        if sync>=min_sync and cpu>=min_cpu:
            candidates[layout]=(sync,cpu)
    return candidates


def load_run(path,binary=None):
    rows=lines(path)
    results=matrix(rows)
    if binary and rows[0]['binary']!=hashlib.sha256(binary.read_bytes()).hexdigest():
        raise ValueError('run does not match appliance-core')
    return results


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('logs',type=Path,nargs='+')
    p.add_argument('--cpus',type=int,choices=(2,3,4),default=4)
    p.add_argument('--min-syncs',type=float,default=0)
    p.add_argument('--min-cpu-mib',type=float,default=0)
    p.add_argument('--allow-idle',action='store_true',help='only for starvation-tolerant jobs')
    p.add_argument('--binary',type=Path,help='check every log against this exact appliance-core')
    p.add_argument('--require',choices=required,help='fail if this placement is ineligible')
    p.add_argument('--confirm-replay',type=Path,help='require two independent logs and an unloaded replay for --binary')
    args=p.parse_args()
    try:
        if args.confirm_replay:
            from phase33.confirmation import verify_inputs,sha
            if not args.binary:
                p.error('--confirm-replay requires --binary')
            runs,_=verify_inputs(args.logs,args.confirm_replay,sha(args.binary))
        else:
            runs=[load_run(path,args.binary) for path in args.logs]
        layouts=qualify(runs,args.cpus,args.min_syncs,
                        args.min_cpu_mib,args.allow_idle)
        if args.confirm_replay:
            verified=json.loads((here/'confirmation/assessment.json').read_text())['qualified']
            layouts={k:v for k,v in layouts.items() if k in verified}
    except (ValueError,OSError,KeyError,TypeError,StopIteration) as error:
        p.error(str(error))
    if not layouts:
        sys.exit('No disjoint layout met every gate and floor')
    if args.require:
        if args.require not in layouts:
            sys.exit(args.require+' failed qualification')
        layouts={args.require:layouts[args.require]}
    for name,(sync,cpu) in layouts.items():
        print(f'{name}: minimum run rates {sync:.2f} syncs/s, {cpu:.2f} CPU MiB/s')
