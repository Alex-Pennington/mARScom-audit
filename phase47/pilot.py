"""Counterbalanced diagnostic batches only, never a release qualification."""
import argparse
import os
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
from phase32.collect import run

# Both orders for each client, repeated in reverse.
pairs = [('control', False), ('direct', True), ('direct', False), ('control', True)]
plan = [(mode, policy) for mode, first in pairs + pairs[::-1] for policy in (first, not first)]


def collect(root, apps, launcher, tool, extended=False):
    if extended:
        os.environ['MARS47_CLIENT_TIMING'] = '1'
    else:
        os.environ.pop('MARS47_CLIENT_TIMING', None)
    for i, (mode, idle) in enumerate(plan * (4 if extended else 1)):
        script = 'direct_probe.py' if mode == 'direct' else 'observe.py'
        run(root, apps, launcher, sequence=['idle'], slice_tool=tool, batch_idle=True,
            lowest=True, foreground_cpu='2,3', trial_script=here/script, idle_io=idle,
            diagnose=lambda *_: dict(mode=mode, position=i+1, diagnostic=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('root', 'apps', 'launcher', 'tool'):
        parser.add_argument(name, type=lambda v: Path(v).resolve(strict=True))
    parser.add_argument('--extended', action='store_true')
    collect(**vars(parser.parse_args()))
