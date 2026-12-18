"""Diagnostic only. Compare at matched start intervals, separate from release gates."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from scan import measure, probe, here


def sample(root, so, delay):
    fixture = probe.pairs.phoenix
    def paced(root, sim, linked, record, repeats):
        def capture(event, mode, trial, elapsed, ok, **extra):
            record(event, mode, trial, elapsed, ok, **extra)
            if event == 'status' and trial == 100:
                time.sleep(delay)
            if event == 'frame_ack' and elapsed < .012:
                # Wait outside the request window. Never skip a slow message.
                time.sleep(.012-elapsed)
        fixture(root, sim, linked, capture, repeats)
    probe.pairs.phoenix = paced
    probe.sample(root, so)


if __name__ == '__main__':
    if len(sys.argv)==4:
        sample(Path(sys.argv[1]).resolve(),sys.argv[2],float(sys.argv[3]))
    else:
        roots = dict(prior=sys.argv[1],candidate=sys.argv[2])
        with tempfile.TemporaryDirectory() as tmp:
            so = Path(tmp)/'scan.so'
            subprocess.run(['cc','-shared','-fPIC','-O2',here/'scan.c','-ldl','-o',so],check=True)
            for delay in (0,.4):
                for name in ('prior','candidate','candidate','prior'):
                    print(json.dumps(dict(variant=name,**measure(roots[name],so,delay,__file__))),
                          flush=True)
