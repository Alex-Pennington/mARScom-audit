"""Keep only CTest names, durations and outcomes. Never copy raw logs to the report."""
import csv
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def capture(source, destination):
    with destination.open('x') as stream:
        out = csv.writer(stream, lineterminator='\n')
        out.writerow(['build', 'name', 'seconds', 'result'])
        for suite in ('native', 'dsp', 'bM', 'bG', 'build'):
            for test in ET.parse(source/f'{suite}.xml').findall('testcase'):
                if test.get('status') != 'run' or any(test.find(k) is not None
                                                      for k in ('failure', 'skipped', 'error')):
                    raise ValueError(f'{suite}: {test.get("name")} did not pass')
                out.writerow([suite, test.attrib['name'], test.attrib['time'], 'pass'])


if __name__ == '__main__':
    capture(*map(Path, sys.argv[1:]))
