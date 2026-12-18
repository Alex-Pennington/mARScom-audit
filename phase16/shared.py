"""Exercise the unchanged Phase 15 pair alongside CPU and storage contention."""
import hashlib
import json
import multiprocessing as mp
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from phase15 import timing


def compete(progress, cpu):
    os.sched_setaffinity(0, {cpu})
    block = bytes(65536)
    with tempfile.TemporaryFile() as f:
        while True:
            # One busy sibling, one durable 64 KiB overwrite every ~20 ms.
            until = time.monotonic() + .020
            while time.monotonic() < until:
                hashlib.sha256(block).digest()
            os.pwrite(f.fileno(), block, 0)
            os.fdatasync(f.fileno())
            progress.value += 1


def main(prior, candidate, worker_cpu='1'):
    cpu = int(worker_cpu)
    if cpu not in os.sched_getaffinity(0):
        raise ValueError('worker CPU is unavailable')
    roots = dict(prior=prior, candidate=candidate)
    progress = mp.Value('Q', 0)
    worker = mp.Process(target=compete, args=(progress, cpu), daemon=True)
    worker.start()
    try:
        time.sleep(.3)
        for v in timing.ORDER:
            start = progress.value
            data = subprocess.check_output(['taskset', '-c', '0,1', sys.executable, '-B',
                                            timing.__file__, 'collect', roots[v], v], text=True)
            count = progress.value - start
            if not worker.is_alive() or count < 1:
                raise RuntimeError('no competing workload')
            for line in data.splitlines():
                print(json.dumps(dict(json.loads(line), group_syncs=count, worker_cpu=cpu),
                                 separators=(',', ':')), flush=True)
    finally:
        worker.terminate()
        worker.join()


def evaluate(rows):
    if len({r.get('worker_cpu', 1) for r in rows}) > 1:
        raise ValueError('worker moved between CPUs')
    for i in range(0, len(rows), 3):
        counts = [r.get('group_syncs') for r in rows[i:i+3]]
        if type(counts[0]) is not int or counts[0] <= 0 or counts != [counts[0]]*3:
            raise ValueError('missing or inconsistent load record')
    return timing.evaluate(rows)


if __name__ == '__main__':
    if len(sys.argv) == 2:
        evaluate([json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()])
    else:
        main(*sys.argv[1:])
