"""Replay the flagged receiver or CTest selection from the immutable Phase 10 report."""
import csv
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import waves


def flagged():
    with (ROOT/'phase10/report/measurements.csv').open() as stream:
        return [r for r in csv.DictReader(stream) if r['decision']=='review']


def collect(kind, root):
    modes = [r['mode'] for r in flagged() if r['scenario']==kind]
    with tempfile.TemporaryDirectory() as folder:
        if kind == 'decode':
            for catalog in (waves.standard, waves.appc, waves.appd):
                catalog[:] = [m for m in catalog if m in modes]

            def record(name, mode, trial, seconds, ok, **extra):
                if not ok:
                    raise ValueError(mode)
                print(json.dumps([mode, trial, round(seconds*1000, 6)]), flush=True)
            waves.receivers(root, Path(folder), record)
        elif kind == 'ctest':
            for prefix, build in [('native','bP'), ('bG','bG'), ('dsp','dsp'), ('bM','bM')]:
                names = [m.split('/')[1] for m in modes if m.startswith(prefix+'/')]
                pattern = '^('+'|'.join(map(re.escape, names))+')$'
                xml = Path(folder)/f'{prefix}.xml'
                subprocess.run(['ctest','--test-dir',root/build,'-j','1','--no-tests=error',
                                '-R',pattern,'--output-junit',xml,'--output-on-failure'],
                               stdout=sys.stderr, check=True)
                cases = ET.parse(xml).findall('testcase')
                if {t.get('name') for t in cases} != set(names):
                    raise ValueError('missing CTest entry')
                for test in cases:
                    if test.get('status')!='run' or test.find('skipped') is not None:
                        raise ValueError('skipped test')
                    print(json.dumps([prefix+'/'+test.get('name'), 1, round(float(test.get('time'))*1000,6)]), flush=True)
        else:
            raise ValueError(kind)


if __name__ == '__main__':
    collect(sys.argv[1], Path(sys.argv[2]).resolve())
