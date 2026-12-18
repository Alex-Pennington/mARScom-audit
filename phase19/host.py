"""Separate Linux diagnostic. Sample per-vCPU steal ticks on a spare CPU."""
import hashlib
import json
import multiprocessing as mp
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from compare import AUDIT, require
from storage import compete, parse, probe


def sample():
    with open('/proc/stat') as src:
        next(src)
        cpus = [next(src).split() for _ in range(2)]
    require([c[0] for c in cpus] == ['cpu0', 'cpu1'], 'unexpected CPU topology')
    return time.monotonic_ns(), int(cpus[0][8]), int(cpus[1][8])


def monitor(cmd, output):
    with tempfile.TemporaryFile(mode='w+') as log:
        with subprocess.Popen(cmd, stderr=log) as child:
            ticks = [sample()]
            while child.poll() is None:
                time.sleep(.002)
                ticks.append(sample())
            require(child.returncode == 0, 'station diagnostic failed')
        log.seek(0)
        lines = log.read()
    origin = next(int(s.split()[3]) for s in lines.splitlines() if s.startswith('START16 '))
    row = parse(lines, output.stat().st_dev)
    end = row['trials'][-1][0] + row['trials'][-1][3]
    row['ticks'] = [[t-origin, a-ticks[0][1], b-ticks[0][2]] for t, a, b in ticks
                    if -100_000_000 <= t-origin <= end+100_000_000]
    return row


def collect(root):
    require({0,1,2,3} <= os.sched_getaffinity(0), 'need CPUs 0 to 3')
    os.sched_setaffinity(0, {3})
    exe = root/'bP/appliance-core'
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        so = path/'wal.so'
        subprocess.run(['cc','-shared','-O2','-fPIC',AUDIT/'phase17/wal.c','-o',so], check=True)
        cmd = ['taskset','-c','0,1',sys.executable,'-B',probe.__file__,root,so]
        for condition in ['cpu','same','same','cpu'] * 2:
            count = mp.Value('Q', 0)
            worker = mp.Process(target=compete, args=(path if condition=='same' else None,count,None))
            worker.start()
            try:
                time.sleep(.3)
                before = count.value
                row = monitor(cmd, path)
                require(worker.is_alive() and count.value > before, 'competitor stopped')
                row.update(condition=condition, hz=os.sysconf('SC_CLK_TCK'),
                           binary=hashlib.sha256(exe.read_bytes()).hexdigest())
                print(json.dumps(row, separators=(',', ':')), flush=True)
            finally:
                worker.terminate()
                worker.join()


if __name__ == '__main__':
    collect(Path(sys.argv[1]).resolve())
