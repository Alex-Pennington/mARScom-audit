"""Supplementary 5066 timing with an identical far-indication endpoint."""
import csv
import hashlib
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import time
from pairs import setup
from run import ROOT, HERE, sha, command, now


def check(condition, why):
    if not condition:
        raise RuntimeError(why)


def sample(sim, trial, arq):
    sis = sim.sis
    link = sim.Link('paired', seed=1)
    tx = sis.ARQ if arq else sis.NON_ARQ
    rows = []
    try:
        a, b = link.client('a',3), link.client('b',3)
        for stage in (['first-arq','repeat-arq'] if arq else ['non-arq']):
            payload = random.Random(17).randbytes(128)
            req = sis.unidata_request(3,sim.ADDR_B,payload,tx=tx,confirm=int(arq))
            start = time.perf_counter()
            a.send(req)
            ind = b.recv(timeout=15)
            far = time.perf_counter()-start
            check(ind and ind['type']==sis.UNIDATA_INDICATION and ind['tx']==tx
                  and ind['updu']==payload and ind['src']==sim.ADDR_A, 'bad far indication')
            reply = a.recv(timeout=10 if arq else .3)
            end = time.perf_counter()-start
            if arq:
                check(reply and reply['type']==sis.UNIDATA_CONFIRM and reply['data']==payload,'bad confirmation')
            else:
                check(reply is None,'unexpected non-ARQ response')
            rows.append([trial,stage,len(payload),round(far*1000,3),round(end*1000,3) if arq else ''])
        a.close()
        b.close()
    finally:
        link.close()
    for direction in ['a_to_b','b_to_a']:
        check(link.stats[direction]['lost']==0,'unexpected loss')
    return rows


def run(out):
    if not __debug__:
        sys.exit('normal assertions required')
    rev = command('git','-C',ROOT/'G','rev-parse','HEAD')
    check(rev==json.loads((HERE/'pins.json').read_text())['G'],'wrong source')
    check(not command('git','-C',ROOT/'G','status','--porcelain'),'modified source')
    out.mkdir(parents=True,exist_ok=False)
    meta = {'start':now(),'G':rev,'runner':sha(Path(__file__).read_bytes()),
            'binaries':{p:sha((ROOT/p).read_bytes()) for p in ['bG/s5066-node','bG/s5066-channel']},
            'payload_sha256':hashlib.sha256(random.Random(17).randbytes(128)).hexdigest(),
            'cpu_affinity':sorted(os.sched_getaffinity(0))}
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['TMPDIR'] = tmp
        sim = setup(ROOT)
        meta.update(rate_bps=sim.RATE,delay_ms=sim.DELAY_MS,turnaround_ms=sim.TURN_MS,channel_seed=1)
        with (out/'transfers.csv').open('x') as stream:
            writer = csv.writer(stream,lineterminator='\n')
            writer.writerow(['trial','path','bytes','indication_ms','node_confirm_ms'])
            for trial in range(1,6):
                for arq in [False,True] if trial%2 else [True,False]:
                    writer.writerows(sample(sim, trial, arq))
                    stream.flush()
    meta.update(end=now(),csv_sha256=sha((out/'transfers.csv').read_bytes()))
    (out/'manifest.json').write_text(json.dumps(meta,indent=2)+'\n')


if __name__=='__main__':
    run(Path(sys.argv[1]))
