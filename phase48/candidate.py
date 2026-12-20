"""Apply the six unchanged release gates and individual gate to untraced idle-I/O runs."""
import hashlib
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'phase46confirm'))
from verify import score, lines


def decide(path, executable):
    digest = hashlib.sha256(executable.read_bytes()).hexdigest()
    result = score('local', lines(path), digest, idle_io=True)
    for i,t in enumerate(result['trials'],1):
        print('local',i,'batch misses',t['batch_misses'],'individual misses',t['individual_misses'],
              'peak ms',t['peak_status_ms'],'steal %',t['foreground_steal_pct'])
    print('Consecutive release qualification','PASS' if result['passed'] else 'FAIL')
    return result['passed']


if __name__ == '__main__':
    sys.exit(0 if decide(*map(Path,sys.argv[1:])) else 1)
