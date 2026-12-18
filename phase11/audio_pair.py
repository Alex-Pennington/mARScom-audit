"""Alternate old and current builds to check whether the host change explains audio timing."""
import csv
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

out = csv.writer(sys.stdout,lineterminator='\n')
out.writerow(['round','build','ms','binary_sha256'])
with tempfile.TemporaryDirectory() as tmp:
    xml = Path(tmp)/'audio.xml'
    builds = list(zip(('before','after'),map(Path,sys.argv[1:]),strict=True))
    for trial in range(1,11):
        for label, build in builds:
            subprocess.run(['ctest','--test-dir',build,'--no-tests=error','-R','^test_audio_levels$',
                            '--output-junit',xml],check=True,stdout=sys.stderr)
            case, = ET.parse(xml).findall('testcase')
            if case.get('status')!='run' or case.find('skipped') is not None:
                raise ValueError(label)
            out.writerow([trial,label,round(float(case.get('time'))*1000,6),
                          hashlib.sha256((build/'test_audio_levels').read_bytes()).hexdigest()])
        builds.reverse()
