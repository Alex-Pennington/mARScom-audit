"""Counterbalance WAL allocation across both clients with the existing writer load."""
import argparse
import json
import os
from pathlib import Path
import sys
from contextlib import redirect_stdout
from io import StringIO

audit = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(audit))
from phase32.collect import run
from phase47.pilot import plan


def collect(root, apps, launcher, tool, library, stat, idle_io):
    os.environ.update(TRACE48_LIBRARY=str(library), MARS47_CLIENT_TIMING='1',
                      STAT51=str(stat), MARS50_CLOCK='1')
    for i, (mode, reserve) in enumerate(plan, 1):
        os.environ.pop('RESERVE51', None)
        if reserve:
            os.environ['RESERVE51'] = '1'
        out = StringIO()
        with redirect_stdout(out):
            run(root, apps, launcher, sequence=['idle'], slice_tool=tool,
                batch_idle=True, lowest=True, foreground_cpu='2,3', idle_io=idle_io,
                trial_script=audit/'phase48'/('direct48.py' if mode=='direct' else 'observe48.py'),
                diagnose=lambda *_: dict(mode=mode, position=i, diagnostic=True))
        row = json.loads(out.getvalue())
        if sum(s[1] > 0 for s in row['wal51']) != 2*reserve:
            raise RuntimeError('missing reservation or wrong arm')
        row['reserved'] = reserve
        print(json.dumps(row, separators=(',',':')), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('root','apps','launcher','tool','library','stat'):
        parser.add_argument(arg,type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument("--idle-io", action="store_true")
    collect(**vars(parser.parse_args()))
