"""Preserve historical zero readings and establish first measurable references."""
import csv
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

from recheck import ROOT


def selection():
    with (ROOT/'phase10/report/measurements.csv').open() as src:
        return [r for r in csv.DictReader(src) if r['decision']=='resolution']


def measure(stack):
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(['mode','ms'])
    with tempfile.TemporaryDirectory() as tmp:
        xml = Path(tmp)/'case.xml'
        for row in selection():
            if row['scenario']!='ctest':
                continue
            target, name = row['mode'].split('/')
            build = {'native':'bP','build':'station-build'}.get(target,target)
            subprocess.run(['ctest','--test-dir',stack/build,'--no-tests=error',
                            '--output-junit',xml,'-R','^'+name+'$'],check=True,stdout=sys.stderr)
            case, = ET.parse(xml).findall('testcase')
            if case.get('name')!=name or case.get('status')!='run' or case.find('skipped') is not None:
                raise ValueError(name)
            writer.writerow([row['mode'],round(float(case.get('time'))*1000,6)])


if __name__=='__main__':
    measure(Path(sys.argv[1]).resolve())
