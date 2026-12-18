"""Narrow measurements of the previously unmapped Phase 0 source scopes."""
import csv
import importlib.util
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time


def probe(stack, scratch):
    g, p = stack/'pair/G', stack/'phoenix_nest_mars'
    tests = g/'tests'
    root = stack/'mARScom-modem/third_party/m110-modem'
    os.environ.update(TMPDIR=str(scratch), MPLCONFIGDIR=str(scratch/'matplotlib'))
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['module','probe','operations','ms'])

    def record(module, name, n, start):
        out.writerow([module,name,n,round(1000*(time.monotonic()-start),6)])
        sys.stdout.flush()

    def execute(*argv):
        child = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, timeout=120)
        if child.returncode:
            print(child.stdout[-1000:], file=sys.stderr)
            raise RuntimeError(argv[0])
        return child.stdout

    for group, suite in [('AUDIT','daylog'),('OPS','deploy_station'),('TUNER','ldg_tuner'),
                         ('HARNESS','harness_waits'),('HEAD','chanlist-test')]:
        path = (p/'stations/draws-pi/tests/chanlist-test.py' if group=='HEAD'
                else tests/f'test_{suite}.py')
        start = time.monotonic()
        selection = {'deploy_station':['Parse'], 'ldg_tuner':['Frames']}.get(suite, [])
        result = execute(sys.executable, '-IB', path, *selection)
        count = re.search(r'Ran (\d+) tests?', result)
        if not count or 'OK' not in result or 'skipped=' in result:
            raise ValueError(result[-300:])
        record(('P' if group=='HEAD' else 'G')+' / '+group+' / station',suite,int(count[1]),start)

    start = time.monotonic()
    execute('bash',p/'scripts/build.sh','propagation')
    record('P / OPS / station','propagation dependency check',1,start)
    spec = importlib.util.spec_from_file_location('coords',p/'src/propagation/coords.py')
    coords = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(coords)
    start = time.monotonic()
    for i in range(10000):
        lat, lon = (i%161)-80, (i%359)-179
        a,b = coords.mercator_to_wgs84(*coords.wgs84_to_mercator(lat,lon))
        if not (math.isclose(lat,a,abs_tol=1e-8) and math.isclose(lon,b,abs_tol=1e-8)):
            raise ValueError('projection mismatch')
    record('P / PROP / legacy','coordinate round trips',10000,start)

    for scope, path in [('import',root), ('upstream',root/'extern/codec2')]:
        start = time.monotonic()
        execute('cmake','-S',path,'-B',scratch/scope,'-DCMAKE_BUILD_TYPE=Release')
        if not (scratch/scope/'CMakeCache.txt').is_file():
            raise ValueError('configuration missing')
        record('G / HARNESS / '+scope,'CMake configure',1,start)

    start = time.monotonic()
    result = execute('ctest','--test-dir',stack/'bM','-R','^hfchansim_freq_tones$',
                     '--no-tests=error','--output-on-failure')
    if '1/1' not in result or 'Passed' not in result:
        raise ValueError(result)
    record('G / SIM / import','six frequency offsets',6,start)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder:
        probe(Path(sys.argv[1]).resolve(),Path(folder))
