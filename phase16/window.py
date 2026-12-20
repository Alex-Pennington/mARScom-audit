"""Coordinate cooperating jobs on a Linux host. Never discard or retry samples."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def capacity_limit(root=Path('/sys/fs/cgroup'), membership=Path('/proc/self/cgroup')):
    """Only a verified cgroup v2 hierarchy root can omit cpu.max."""
    try:
        quota, period = (root/'cpu.max').read_text().split()
    except FileNotFoundError:
        if (root/'cgroup.type').exists() or 'cpu' not in (root/'cgroup.controllers').read_text().split():
            raise
        # A physical v2 root has no cpu.max. Keep measuring host usage
        # there, and honour tighter quotas on our own path below it.
        name = next(line[3:] for line in membership.read_text().splitlines()
                    if line.startswith('0::/'))
        parts = Path(name).parts[1:]
        if '..' in parts:
            raise ValueError('unresolved cgroup ancestry')
        limits = []
        for part in parts:
            root = root/part
            if not root.is_dir():
                raise ValueError('missing cgroup ancestor')
            if (root/'cpu.max').exists():
                quota, period = (root/'cpu.max').read_text().split()
                if quota != 'max':
                    limits.append(int(quota)/int(period))
        return min(limits, default=float('inf'))
    return float('inf') if quota == 'max' else int(quota)/int(period)


def read_stats():
    return {k: int(v) for k, v in (line.split() for line in
            Path('/sys/fs/cgroup/cpu.stat').read_text().splitlines())}


def admit(timeout, sample=read_stats, clock=time.monotonic, pause=time.sleep, *, reserve=2):
    capacity = min(len(os.sched_getaffinity(0)), capacity_limit())
    if reserve < 2 or capacity < reserve:
        raise RuntimeError(f'need {reserve} CPUs for this comparison')
    start = clock()
    while clock() - start < timeout:
        before = sample()
        t = clock()
        pause(1)
        after = sample()
        usage = (after['usage_usec'] - before['usage_usec']) / (1e6 * (clock() - t))
        if after.get('nr_throttled', 0) == before.get('nr_throttled', 0) and usage <= capacity-reserve:
            return dict(cpu_capacity=capacity, busy_cores=round(usage, 3),
                        waited_s=round(clock()-start, 3))
    raise TimeoutError(f'no {reserve}-CPU window available, no measurements started')


def run(directory, mode, command):
    if mode not in ('time', 'storage', 'busy') or not command:
        raise ValueError('usage: window.py shared-directory time|storage|busy PROGRAM [ARGS...]')
    # Lock a common directory inode. Busy jobs can overlap each other.
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_SH if mode == 'busy' else fcntl.LOCK_EX)
        if mode == 'busy':
            return subprocess.call(command)
        # The storage crossover pins the pair to 0/1 and its competitor to 2.
        reserve = 3 if mode == 'storage' else 2
        metadata = admit(60, reserve=reserve)
        metadata['required_capacity'] = reserve
        before = read_stats()
        result = subprocess.call(command)
        after = read_stats()
        metadata.update(exit_code=result, throttle_counter_available='nr_throttled' in before and 'nr_throttled' in after,
                        throttles=after.get('nr_throttled', 0)-before.get('nr_throttled', 0))
        print(json.dumps(metadata), file=sys.stderr)
        return result
    finally:
        os.close(fd)


if __name__ == '__main__':
    sys.exit(run(sys.argv[1], sys.argv[2], sys.argv[3:]))
