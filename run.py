"""Collect one fresh series. Never reads station logs or keys a radio."""
import datetime
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import uuid

import pairs
import waves

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BINS = ('bG/bench_channel bG/ale-rx bG/make_ale_wav bG/appc_tx bG/appc_rx '
        'bM/bin/modem_tx_wav bM/bin/m110a_rx bM/bin/m110d_tx bM/bin/m110d_rx '
        'bG/s5066-channel bG/s5066-node bP/appliance-core').split()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def command(*args):
    return subprocess.check_output(args, text=True).strip()


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def collect(output):
    version = {}
    for name in ('G','P','contracts'):
        path = ROOT/name
        if command('git','-C',path,'status','--porcelain'):
            raise RuntimeError(f'{name} must be clean')
        version[name] = command('git','-C',path,'rev-parse','HEAD')
    if version != json.loads((HERE/'pins.json').read_text()):
        raise RuntimeError('unexpected source revision')
    config = json.loads((HERE/'profile.json').read_text())
    output.mkdir(parents=True, exist_ok=False)
    manifest = dict(run_id=uuid.uuid4().hex, started=now(), revisions=version,
                    environment='offline-linux', machine=platform.machine(),
                    processor=next(l.split(':',1)[1].strip() for l in Path('/proc/cpuinfo').read_text().splitlines()
                                   if l.startswith('model name')),
                    quota=Path('/sys/fs/cgroup/cpu.max').read_text().strip() if Path('/sys/fs/cgroup/cpu.max').exists() else 'unknown',
                    python=platform.python_version(), compiler=command('c++','--version').splitlines()[0],
                    cmake=command('cmake','--version').splitlines()[0],
                    packages={k:importlib.metadata.version(k) for k in ('numpy','scipy','jsonschema')},
                    binaries={b:sha((ROOT/b).read_bytes()) for b in BINS},
                    runner={p:sha((HERE/p).read_bytes()) for p in ('run.py','pairs.py','waves.py','profile.json','build.sh')},
                    service_fixture=sha((ROOT/'P/src/appliance-core/tests/fixtures/services/mars.json').read_bytes()),
                    payload=sha(waves.payload), request_template=sha(json.dumps(pairs.request, sort_keys=True).encode()),
                    exclusions=['physical station and antennas','OTA','operator QSL','external voice reference',
                                'controller timing','browser latency','private recordings'])
    with tempfile.TemporaryDirectory() as tmp, (output/'samples.jsonl').open('x') as stream:
        os.environ['TMPDIR'] = tmp
        def record(scenario, mode, trial, elapsed, ok, **extra):
            row = dict(version=1,run_id=manifest['run_id'],scenario=scenario,mode=mode,trial=trial,
                       duration_ms=round(elapsed*1000,6),result='pass' if ok else 'fail',**extra)
            print(json.dumps(row, allow_nan=False), file=stream, flush=True)
            if not ok:
                print('Failed check',scenario,mode,trial,flush=True)
        sim = pairs.setup(ROOT)
        cpus = sorted(os.sched_getaffinity(0))
        if len(cpus)<4:
            raise RuntimeError('profile needs four available logical CPUs')
        manifest['timed_cpus'] = cpus[:2]
        manifest['ale_cpus'] = cpus[2:4]
        print('DSP and ALE',flush=True)
        pool = ThreadPoolExecutor(max_workers=2)
        def sweep(cpu, levels):
            return [waves.ale(ROOT,Path(tmp),cpu,s) for s in levels]
        futures = [pool.submit(sweep,cpu,levels) for cpu,levels in zip(cpus[2:4],[[-4,-7],[-6,-8]])]
        os.sched_setaffinity(0,cpus[:2])
        waves.channel(ROOT,record)

        print('Receiver matrix',flush=True)
        waves.receivers(ROOT,Path(tmp),record,config['decode_repeats'])
        print('Phoenix loopback',flush=True)
        pairs.phoenix(ROOT,sim,False,record,config['per_precedence'])
        print('Phoenix over simulated SIS',flush=True)
        pairs.phoenix(ROOT,sim,True,record,config['linked_messages'])
        print('ARQ',flush=True)
        pairs.arq(sim,record,config['per_loss'])
        sweeps = sorted([s for f in futures for s in f.result()],key=lambda s:-s['snr_db'])
        pool.shutdown()
        (output/'ale.json').write_text(json.dumps(sweeps,indent=2)+'\n')
    manifest.update(ended=now(), results={f:sha((output/f).read_bytes()) for f in ['samples.jsonl','ale.json']})
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')


if __name__=='__main__':
    if sys.flags.optimize:
        sys.exit('use normal Python assertion settings')
    collect(Path(sys.argv[1]).resolve())
