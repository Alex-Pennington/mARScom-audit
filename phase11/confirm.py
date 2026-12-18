"""Five additional trials for the eight persistent Phase 10 timing flags."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

import recheck

NATIVE = ('test_received','layer_dependencies','test_templates','test_audio_levels')
MODES = ('C6400M','C6400VL','C8000VS','C9600M')


def confirm(stack):
    def record(_, mode, trial, seconds, ok, **extra):
        if not ok:
            raise ValueError(mode)
        print(json.dumps([mode,trial,round(seconds*1000,6)]),flush=True)

    with tempfile.TemporaryDirectory() as tmp:
        for i in range(1,6):
            xml = Path(tmp)/'check.xml'
            subprocess.run(['ctest','--test-dir',stack/'bP','-j','1','--output-junit',xml,
                            '-R','^('+'|'.join(NATIVE)+')$'],check=True,stdout=sys.stderr)
            for test in ET.parse(xml).findall('testcase'):
                record(None,'native/'+test.get('name'),i,float(test.get('time')),
                       test.get('status')=='run' and test.find('skipped') is None)
        recheck.waves.standard.clear()
        recheck.waves.appd.clear()
        recheck.waves.appc[:] = list(MODES)
        recheck.waves.receivers(stack,Path(tmp),record,5)


if __name__=='__main__':
    confirm(Path(sys.argv[1]).resolve())
