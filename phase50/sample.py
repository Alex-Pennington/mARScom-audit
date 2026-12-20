"""Host-wide monotonic storage and pressure sidecar. No log writes during collection."""
import gzip
import json
import multiprocessing as mp
import os
from pathlib import Path
import sys
import time
from contextlib import ExitStack

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'phase49'))
from storage49 import measure, require

clock = time.monotonic_ns
interval = 2_000_000


def pressure(data):
    return {line.split()[0]:int(line.split(b'total=')[1]) for line in data.splitlines()}


def disk(data):
    fields = list(map(int,data.split()))
    require(len(fields)>=11,'short stat')
    # In-flight requests, weighted ms, sectors written, writes completed.
    return fields[8],fields[10],fields[6],fields[4]


def read(paths):
    start = clock()
    first,second,io,cpu = [os.pread(fd,4096,0) for fd in paths]
    end = clock()
    p = pressure(io)
    return (start,end,*disk(first),*disk(second),p[b'some'],p[b'full'],pressure(cpu)[b'some'])


def monitor(devices, mode, ready, stop):
    os.sched_setaffinity(0,{4})
    paths = ['/sys/dev/block/'+devices[role]['disk']+'/stat' for role in ('pair','writer')]
    paths.extend(['/proc/pressure/io','/proc/pressure/cpu'])
    rows = []
    with ExitStack() as stack:
        fds = [stack.enter_context(open(p,'rb',buffering=0)).fileno() for p in paths]
        while True:
            row = read(fds)
            rows.append(row)
            if len(rows)==1:
                ready.set()
            if stop.is_set():
                break
            time.sleep(max(0,(row[0]+interval-clock())/1e9))
    with gzip.open(mode+'.host.gz','wt',compresslevel=3) as target:
        json.dump(dict(devices=devices,mode=mode,interval_ns=interval,rows=rows),target,
                  separators=(',',':'))


def collect(mode,writer,launcher):
    devices = json.loads(Path('devices.json').read_text())
    ready,stop = mp.Event(),mp.Event()
    worker = mp.Process(target=monitor,args=(devices,mode,ready,stop))
    worker.start()
    try:
        require(ready.wait(5),'host counters unavailable')
        os.environ['MARS50_CLOCK'] = '1'
        measure(mode,writer,launcher)
    finally:
        stop.set()
        worker.join()
    require(worker.exitcode==0,'sidecar failed')


if __name__=='__main__':
    collect(sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]))
