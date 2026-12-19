"""Time the original socket call with counters outside its measured interval."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import resource
import sys
import time
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pairs
from phase24.collect import release
from phase32.collect import run

sequence = [False, True, True, False]*8


def trial(root, paths):
    times = []
    counters = []
    launch_mask = os.sched_getaffinity(0)
    split = launch_mask == {3}
    if not split and launch_mask != {2,3}:
        raise RuntimeError('unexpected mask')
    stations = pairs.stations
    clock = pairs.clock
    sched = Path('/proc/thread-self/schedstat')
    def snapshot():
        wait = int(sched.read_text().split()[1])
        return wait, resource.getrusage(resource.RUSAGE_THREAD).ru_nivcsw, time.thread_time_ns()

    @contextmanager
    def place(*args):
        # The server inherits the launch mask before client placement.
        with stations(*args) as port:
            if split:
                os.sched_setaffinity(0, {2})
            yield port

    def stamp():
        # The first 200 clock readings bracket the 100 status calls.
        if len(counters) >= 200:
            return clock()
        if len(counters)%2:
            end = clock()
            counters.append(snapshot())
            return end
        counters.append(snapshot())
        return clock()

    def mark():
        times.append(time.monotonic_ns())
        return [len(p.read_text().splitlines())-1 for p in paths]

    with patch.object(pairs,'stations',place), patch.object(pairs,'clock',stamp):
        row = release(root,mark)
    samples = [[b-a for a,b in zip(start,end)]
               for start,end in zip(counters[::2], counters[1::2])]
    row.update(times=times, cpus=sorted(os.sched_getaffinity(0)),
               server=sorted(launch_mask), client_counters=samples)
    print(json.dumps(row))


if __name__=='__main__':
    if sys.argv[1]=='trial':
        trial(Path(sys.argv[2]),list(map(Path,sys.argv[3:])))
    else:
        root,apps,launcher,tool = (Path(x).resolve() for x in sys.argv[1:])
        for split in sequence:
            run(root,apps,launcher,sequence=['idle'],slice_tool=tool,batch_idle=True,
                lowest=True,foreground_cpu=3 if split else '2,3',trial_script=__file__)
