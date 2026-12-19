"""Score one complete crossover against the original timing and optional writer budgets."""
import argparse
import math
from pathlib import Path
from verify import score,lines,order,wider


def positive(s):
    x=float(s)
    if not math.isfinite(x) or x<=0:
        raise argparse.ArgumentTypeError('expected a positive, finite rate')
    return x


def decisions(group,min_sync=None,min_cpu=None):
    bad=[k for k,v in group['release'].items() if v['passed']!=len(v['values'])]
    for key,minimum in [('cycles_s',min_sync),('cpu_MiB_s',min_cpu)]:
        if minimum and group['active'][key]<minimum:
            bad.append(key)
    return bad


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path',type=Path)
    parser.add_argument('--min-syncs',type=positive,help='aggregate completed durable overwrites per second')
    parser.add_argument('--min-cpu-mib',type=positive,help='aggregate processed buffer MiB per second')
    args=parser.parse_args()
    rows=lines(args.path)
    groups=score(rows,wider if any(r['variant']=='split3' for r in rows) else order)
    eligible=[]
    for layout,group in groups.items():
        bad=decisions(group,args.min_syncs,args.min_cpu_mib)
        a=group['active']
        print(f"{layout}  {a['cycles_s']:.2f} syncs/s  {a['cpu_MiB_s']:.2f} CPU MiB/s  ",
              'review '+', '.join(bad) if bad else 'passed')
        if not bad:
            eligible.append(layout)
    if not eligible:
        raise SystemExit('No placement met every requested limit')
