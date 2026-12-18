"""Coordinate cooperating jobs on a Linux host. Never discard or retry samples."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def read_stats():
    return {k: int(v) for k, v in (line.split() for line in
            Path('/sys/fs/cgroup/cpu.stat').read_text().splitlines())}


def admit(timeout, sample=read_stats, clock=time.monotonic, pause=time.sleep):
    quota, period = Path('/sys/fs/cgroup/cpu.max').read_text().split()
    capacity = len(os.sched_getaffinity(0))
    if quota != 'max':
        capacity = min(capacity, int(quota)/int(period))
    if capacity < 2:
        raise RuntimeError('need two CPUs for this comparison')
    start = clock()
    while clock() - start < timeout:
        before = sample()
        t = clock()
        pause(1)
        after = sample()
        usage = (after['usage_usec'] - before['usage_usec']) / (1e6 * (clock() - t))
        if after.get('nr_throttled', 0) == before.get('nr_throttled', 0) and usage <= capacity-2:
            return dict(cpu_capacity=capacity, busy_cores=round(usage, 3),
                        waited_s=round(clock()-start, 3))
    raise TimeoutError('no two-CPU window available, no measurements started')


def run(directory, mode, command):
    if mode not in ('time', 'busy') or not command:
        raise ValueError('usage: window.py shared-directory time|busy PROGRAM [ARGS...]')
    # Lock a common directory inode. Busy jobs can overlap each other.
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX if mode == 'time' else fcntl.LOCK_SH)
        if mode == 'busy':
            return subprocess.call(command)
        metadata = admit(60)
        before = read_stats()
        result = subprocess.call(command)
        after = read_stats()
        metadata.update(exit_code=result,
                        throttles=after.get('nr_throttled', 0)-before.get('nr_throttled', 0))
        print(json.dumps(metadata), file=sys.stderr)
        return result
    finally:
        os.close(fd)


if __name__ == '__main__':
    sys.exit(run(sys.argv[1], sys.argv[2], sys.argv[3:]))
