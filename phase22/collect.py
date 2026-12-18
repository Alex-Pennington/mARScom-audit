"""Join the two ends by synthetic ID in memory. Publish only relative times."""
import json
import multiprocessing as mp
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pairs
from phase16.shared import compete


def batch(root, number):
    rows = {}
    popen, call = subprocess.Popen, pairs.call
    with tempfile.TemporaryFile(mode='w+') as log:
        def capture(*args, **kw):
            return popen(*args, **kw, stderr=log)

        def request(port, **kw):
            start = time.monotonic_ns()
            result = call(port, **kw)
            if kw['cmd']=='send_acp127':
                if result['id'] in rows:
                    raise ValueError('duplicate synthetic ID')
                rows[result['id']] = dict(start=start, batch=number)
            return result

        def record(stage, mode, trial, elapsed, ok, **kw):
            if not ok:
                raise ValueError(stage)
            if stage != 'status':
                row = rows[next(reversed(rows))]
                row.update(mode=mode, trial=trial)
                row[stage] = round(elapsed*1e6)

        with patch.object(subprocess,'Popen',capture), patch.object(pairs,'call',request):
            pairs.phoenix(root,None,False,record,25)
        log.seek(0)
        for line in log:
            if line.startswith('ACK22 '):
                _, key, stage, stamp = line.split()
                row = rows[key]
                if stage in row:
                    raise ValueError('duplicate event '+stage)
                row[stage] = round((int(stamp)-row['start'])/1000)
    for row in rows.values():
        del row['start']
    return list(rows.values())


if __name__=='__main__':
    if os.sched_getaffinity(0) != {0,1}:
        sys.exit('Run on CPUs 0,1')
    progress = mp.Value('Q',0)
    writer = mp.Process(target=compete,args=(progress,1),daemon=True)
    writer.start()
    try:
        time.sleep(.3)
        for n in range(1,7):
            before = progress.value
            samples = batch(Path(sys.argv[1]).resolve(),n)
            count = progress.value-before
            if count<=0 or not writer.is_alive():
                raise RuntimeError('inactive writer')
            print(json.dumps(dict(syncs=count, samples=samples)),flush=True)
    finally:
        writer.terminate()
        writer.join()
