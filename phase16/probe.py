"""Correlate original request times with disk sync and runnable wait (Linux only)."""
import csv
import pathlib
import subprocess
import sys
import tempfile
import time

here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
import pairs


def throttles():
    # Cgroup-wide, not a per-thread attribution.
    stats = pathlib.Path('/sys/fs/cgroup/cpu.stat')
    return int(dict(line.split() for line in stats.read_text().splitlines())['nr_throttled'])


def sample(root, so):
    original = subprocess.Popen
    def pair(*args, **kw):
        kw['env']['LD_PRELOAD'] = so
        return original(*args, **kw)
    subprocess.Popen = pair
    request = pairs.call
    def call(port, **kwargs):
        if kwargs['cmd'] == 'send_acp127':
            print('START16', kwargs['prec'], throttles(), time.monotonic_ns(), file=sys.stderr)
        return request(port, **kwargs)
    pairs.call = call
    def record(stage, mode, trial, elapsed, ok, **extra):
        if not ok:
            raise ValueError(stage)
        if stage != 'status':
            print('END16', stage, time.monotonic_ns(), throttles(), file=sys.stderr)
    pairs.phoenix(root, None, False, record, 25)


def measure(root):
    with tempfile.TemporaryDirectory() as tmp:
        so = pathlib.Path(tmp)/'probe.so'
        subprocess.run(['cc', '-O2', '-shared', '-fPIC', here/'sync.c', '-o', so], check=True)
        result = subprocess.run([sys.executable, '-B', __file__, root, so],
                                stderr=subprocess.PIPE, text=True, check=True)
    syncs, trials = [], []
    for line in result.stderr.splitlines():
        if line.startswith('SYNC16 '):
            _, a, b, w, rc = line.split()
            if int(w) < 0 or int(rc):
                raise ValueError('missing schedstat or failed sync')
            syncs.append((int(a), int(b), int(w)))
        elif line.startswith('START16 '):
            _, p, count, start = line.split()
            trials.append((p, int(start), int(count), {}))
        elif line.startswith('END16 '):
            _, event, end, count = line.split()
            trials[-1][3][event] = int(end), int(count)
    if not syncs or ''.join(t[0] for t in trials) != 'ZOPR'*25:
        raise ValueError('incomplete probe')
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow('prec stage elapsed_ms syncs longest_sync_ms runnable_in_sync_ms cgroup_throttles'.split())
    for p, start, initial, stages in trials:
        for event in ('enqueue', 'inbox', 'frame_ack'):
            end, count = stages[event]
            # Longest overlapping portion of a single sync. Parallel syncs overlap.
            length, wait = max(((min(b,end)-max(a,start),w) for a,b,w in syncs
                                if a < end and b > start), default=(0,0))
            out.writerow([p,event,(end-start)/1e6,sum(start <= a < end for a,_,_ in syncs),
                          length/1e6,wait/1e6,count-initial])


if __name__ == '__main__':
    if len(sys.argv) == 3:
        sample(pathlib.Path(sys.argv[1]).resolve(), sys.argv[2])
    else:
        measure(sys.argv[1])
