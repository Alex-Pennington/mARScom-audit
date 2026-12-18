"""Require complete offline station or link results before retaining its time."""
import re
import subprocess
import sys
from pathlib import Path

name = sys.argv[2]
count = {'ale_rlsu': 44, 'radio_head': 51}[name]
test = Path(sys.argv[1])/f'tests/test_{name}.py'
result = subprocess.run([sys.executable, '-IB', test], check=True, text=True, capture_output=True)
match = re.search(rf'Ran {count} tests in ([0-9.]+)s\s+OK\s*$', result.stderr)
if not match:
    raise ValueError('incomplete offline suite')
print(match.group(1))
