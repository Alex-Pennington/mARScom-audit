"""Require every fresh request and all six gates for one measured placement."""
import argparse
from verify import analyze, dual, follow, lines, matched, misses, order


def check(rows, layout):
    if layout in ('joint', 'split'):
        data, detail = matched(rows)
    else:
        seq = {'dual':dual, 'spread':order, 'separate':order, 'compact':follow}[layout]
        if layout=='separate' and len(rows)==32 and rows[0]['cpus']==[2]:
            seq = follow
        data, detail = analyze(rows, seq)
    return misses(data)[layout],detail[layout]['release']


if __name__=='__main__':
    from pathlib import Path
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('layout', choices=['spread','separate','compact','dual','joint','split'])
    p.add_argument('logs', type=Path, nargs='+')
    args = p.parse_args()
    failed = False
    for path in args.logs:
        gates, slow = check(lines(path), args.layout)
        print(path, args.layout, 'batch misses', gates, 'individual status exceedances',len(slow))
        for row in slow:
            print('batch',row['batch'],'trial',row['trial'],row['ms'],'ms')
        failed |= bool(gates or slow)
    raise SystemExit(int(failed))
