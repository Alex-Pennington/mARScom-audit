"""Repeat the complete direct-loopback fixture for two soft p95 flags."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pairs


def collect(root):
    rig = pairs.setup(root)
    for run in range(1,4):
        series = {'inbox/ACP127-O':[], 'frame_ack/ACP127-Z':[]}
        def record(event, mode, trial, elapsed, ok, **extra):
            key = event+'/'+mode
            if not ok:
                raise ValueError(key)
            if key in series:
                if trial!=len(series[key])+1:
                    raise ValueError('unexpected trial')
                series[key].append(round(elapsed*1000,6))
        pairs.phoenix(root,rig,False,record,25)
        if any(len(samples)!=25 for samples in series.values()):
            raise ValueError('short series')
        print(json.dumps(series),flush=True)


if __name__=='__main__':
    collect(Path(sys.argv[1]).resolve())
