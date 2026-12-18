"""Network #6. Linux only. Disposable pair, unchanged polling and WAL policy."""
import argparse
import hashlib
import json
import multiprocessing as mp
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from phase15 import timing
from phase16 import probe


def require(ok, why):
    if not ok:
        raise ValueError(why)


def volume(folder):
    dev = folder.stat().st_dev
    block = Path('/sys/dev/block') / f'{os.major(dev)}:{os.minor(dev)}'
    disk = None
    if block.exists():
        base = block.resolve()
        if (base/'partition').exists():
            base = base.parent
        if 'virtual' not in base.parts and not list((base/'slaves').iterdir()):
            disk = (base/'dev').read_text().strip()
    kind = subprocess.check_output(['findmnt','-n','-T',str(folder),'-o','FSTYPE'], text=True).strip()
    require(kind in ('overlay','ext4','xfs'), 'unsupported or memory-backed filesystem')
    return dict(dev=dev, disk=disk, fs=kind)


def distinct(a, b):
    require(a['dev'] != b['dev'] and a['disk'] and b['disk'] and a['disk'] != b['disk']
            and all(v['fs'] in ('ext4','xfs') for v in (a,b)),
            'need two independent block disks with ext4 or XFS')


def compete(folder, progress, events):
    os.sched_setaffinity(0, {2})
    data = bytes(65536)
    with tempfile.TemporaryFile(dir=folder) as out:
        if folder:
            require(os.fstat(out.fileno()).st_dev == folder.stat().st_dev, 'misplaced writer')
        while True:
            until = time.monotonic() + .020
            while time.monotonic() < until:
                hashlib.sha256(data).digest()
            if folder:
                require(os.pwrite(out.fileno(), data, 0) == len(data), 'short write')
                start = time.monotonic_ns()
                os.fdatasync(out.fileno())
                if events is not None:
                    idx = progress.value*2
                    events[idx] = start
                    events[idx+1] = time.monotonic_ns()
            progress.value += 1


def parse(lines, dev, writes=()):
    trials, syncs = [], []
    for line in lines.splitlines():
        if line.startswith('WAL17 '):
            _, side, device, a, b, wait = line.split()
            require(int(device) == dev and int(wait) >= 0 and int(a) <= int(b), 'invalid WAL record')
            syncs.append((side,int(a),int(b),int(wait)))
        elif line.startswith('START16 '):
            _, prec, count, start = line.split()
            trials.append((prec,int(start),int(count),{}))
        elif line.startswith('END16 '):
            _, stage, end, count = line.split()
            trials[-1][3][stage] = (int(end), int(count))
    require(''.join(t[0] for t in trials) == 'ZOPR'*25, 'incomplete trials')
    origin = trials[0][1]
    last = trials[-1][3]['frame_ack'][0]
    return dict(writer=[[a-origin,b-a] for a,b in zip(writes[::2],writes[1::2])
                        if origin <= a < last],
                trials=[[start-origin, *[stages[s][0]-start for s in timing.STAGES],
                         stages['frame_ack'][1]-count] for _, start, count, stages in trials],
                wal=[[side,a-origin,b-a,w] for side,a,b,w in syncs if origin <= a < last])


def collect(root, db, writer, controls):
    disks = [volume(db)]
    folders = {'cpu': None, 'same': db}
    if not controls:
        disks.append(volume(writer))
        distinct(*disks)
        folders['separate'] = writer
    # tempfile normally falls back to another path on a permissions error.
    # Require the fixture to use the requested device before any batches.
    env = dict(os.environ, TMPDIR=str(db), OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
    check = subprocess.check_output([sys.executable, '-c',
        'import tempfile,os; print(os.stat(tempfile.gettempdir()).st_dev)'], text=True, env=env)
    require(int(check)==disks[0]['dev'], 'TMPDIR fell back to another device')
    require({0,1,2} <= os.sched_getaffinity(0), 'need CPUs 0, 1 and 2')
    digest = hashlib.sha256((root/'bP/appliance-core').read_bytes()).hexdigest()
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        so = Path(tmp)/'wal.so'
        subprocess.run(['cc','-Wall','-Werror','-shared','-O2','-fPIC',HERE/'wal.c','-o',so], check=True)
        for instrument in (False, True):
            order = list(folders)
            for name in order + order[::-1]:
                progress = mp.Value('Q', 0)
                events = mp.RawArray('Q', 65536) if instrument and folders[name] else None
                worker = mp.Process(target=compete, args=(folders[name],progress,events), daemon=True)
                worker.start()
                try:
                    time.sleep(.3)
                    before = progress.value
                    cmd = ['taskset','-c','0,1',sys.executable,'-B']
                    if instrument:
                        result = subprocess.run(cmd+[probe.__file__,root,so], env=env,
                                                text=True, stderr=subprocess.PIPE, check=True)
                        writes = events[:progress.value*2] if events is not None else ()
                        data = parse(result.stderr, disks[0]['dev'], writes)
                    else:
                        out = subprocess.check_output(cmd+[timing.__file__,'collect',root,name],
                                                      env=env, text=True)
                        batches = [json.loads(line) for line in out.splitlines()]
                        require(all(b['binary']==digest and b['variant']==name for b in batches),
                                'binary or condition changed')
                        data = dict(batches=[b['ms'] for b in batches])
                    cycles = progress.value-before
                    require(worker.is_alive() and cycles>0, 'competitor failed')
                    rows.append(dict(condition=name, cycles=cycles, **data))
                finally:
                    worker.terminate()
                    worker.join()
    return dict(binary=digest, volumes=disks, rows=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('database_dir', type=Path)
    placement = parser.add_mutually_exclusive_group(required=True)
    placement.add_argument('--writer-dir', type=Path)
    placement.add_argument('--controls-only', action='store_true')
    parser.add_argument('--preflight', action='store_true')
    args = parser.parse_args()
    if args.preflight:
        require(args.writer_dir is not None, 'preflight requires two volumes')
        paths = [d.resolve(strict=True) for d in (args.database_dir, args.writer_dir)]
        require(all(d.is_dir() and os.access(d, os.W_OK | os.X_OK) for d in paths),
                'need writable directories')
        devices = [volume(d) for d in paths]
        distinct(*devices)
        require({0,1,2} <= os.sched_getaffinity(0), 'need CPUs 0, 1 and 2')
        require(Path('/proc/thread-self/schedstat').is_file(), 'need Linux schedstat')
        probe.throttles()
        print(json.dumps(devices))
        sys.exit(0)
    print(json.dumps(collect(args.root.resolve(), args.database_dir.resolve(strict=True),
                             args.writer_dir.resolve(strict=True) if args.writer_dir else None,
                             args.controls_only), separators=(',',':')))
