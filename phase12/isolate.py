"""One warmed, serial timing run. Requires a verified Phase 11 release."""
import csv
import hashlib
import json
import os
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import waves

AUDIO = 'native/test_audio_levels'
MODES = ['C6400VL', 'C8000VS']
N = 15


def limits():
    with (ROOT/'phase11/report/reviews.csv').open() as f:
        return {r['mode']:float(r['limit_ms']) for r in csv.DictReader(f) if r['result']=='reproduced'}


def summarize(data):
    gates = limits()
    if set(gates)!=set(MODES+[AUDIO]) or set(data)!=set(gates)|{'audio_tmpfs'}:
        raise ValueError('wrong cases')
    result = {}
    for case, samples in data.items():
        if len(samples)!=N or any(len(t)!=2 or any(not 0<x<900000 for x in t) for t in samples):
            raise ValueError(case)
        wall,cpu = zip(*samples)
        median = statistics.median(wall)
        decision = 'control' if case not in gates else 'review' if median>gates[case] else 'pass'
        result[case] = dict(median_ms=median, max_ms=max(wall), cpu_ms=statistics.median(cpu),
                            limit_ms=gates.get(case), decision=decision)
    return result


def cpu():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime+r.ru_stime


def run(stack):
    cores = sorted(os.sched_getaffinity(0))
    os.sched_setaffinity(0,{cores[-1]})
    env = dict(cpu=next(l.split(':',1)[1].strip() for l in Path('/proc/cpuinfo').read_text().splitlines()
                        if l.startswith('model name')), core=cores[-1], available=cores,
               runner=os.getenv('RUNNER_ENVIRONMENT','local'), run=os.getenv('GITHUB_RUN_ID'),
               job=os.getenv('GITHUB_JOB'), replica=os.getenv('REPLICA'),
               compiler=subprocess.check_output(['c++','-dumpfullversion'],text=True).strip())
    hashes = {p:hashlib.sha256((stack/p).read_bytes()).hexdigest()
              for p in ('bG/appc_tx','bG/appc_rx','bP/test_audio_levels')}
    samples = {m:[] for m in MODES+[AUDIO,'audio_tmpfs']}
    waves.standard.clear()
    waves.appd.clear()
    with tempfile.TemporaryDirectory() as tmp:
        xml = Path(tmp)/'test.xml'
        for i in range(N+1):
            for mode in list(samples)[::1 if i%2 else -1]:
                if mode in MODES:
                    waves.appc[:] = [mode]
                    def record(_, name, trial, seconds, ok, **kwargs):
                        if not ok or mode!=name:
                            raise ValueError(mode)
                        if i:
                            samples[name].append([round(seconds*1000,6),round((cpu()-start)*1000,6)])
                    # Start child CPU accounting after fixture generation.
                    execute = waves.execute
                    def timed(*args):
                        nonlocal start
                        if Path(args[0]).name=='appc_rx':
                            start = cpu()
                        return execute(*args)
                    start = None
                    waves.execute = timed
                    try:
                        waves.receivers(stack,Path(tmp),record,1)
                    finally:
                        waves.execute = execute
                else:
                    config = dict(os.environ)
                    if mode=='audio_tmpfs':
                        config['TMPDIR']='/dev/shm'
                    start = cpu()
                    subprocess.run(['ctest','--test-dir',stack/'bP','--no-tests=error',
                                    '--output-junit',xml,'-R','^test_audio_levels$'],
                                   check=True,stdout=sys.stderr,env=config,timeout=60)
                    end = cpu()
                    case, = ET.parse(xml).findall('testcase')
                    if case.get('status')!='run' or case.find('skipped') is not None:
                        raise ValueError(mode)
                    if i:
                        samples[mode].append([round(float(case.get('time'))*1000,6),
                                              round((end-start)*1000,6)])
    return dict(environment=env, binaries=hashes, samples=samples, results=summarize(samples))


if __name__=='__main__':
    print(json.dumps(run(Path(sys.argv[1]).resolve()),indent=2,allow_nan=False))
