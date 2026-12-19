"""Local ABBA crossover. Change only the server and corresponding probe."""
import json
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
from phase32.collect import run
from phase38.collect import order


def compare(previous, current, apps, launcher, tool):
    client = here.parent/'phase38'
    for arm in order:
        root = previous if arm == 'control' else current

        def diagnose(prefix, paths, name):
            before = [p.stat().st_size for p in paths]
            cmd = [*prefix, client/'collect.py', 'probe', root/'probe', 'direct']
            result = json.loads(subprocess.check_output(cmd))
            result['growth'] = [p.stat().st_size-n for p,n in zip(paths,before)]
            return result

        run(root, apps, launcher, sequence=['idle'], slice_tool=tool, batch_idle=True,
            lowest=True, foreground_cpu='2,3', diagnose=diagnose, trial_script=client/'direct.py')


if __name__ == '__main__':
    compare(*(Path(x).resolve() for x in sys.argv[1:]))
