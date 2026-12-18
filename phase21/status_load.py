"""Measure fresh-connection status with the Phase 16 writer sharing CPU 1."""
import multiprocessing as mp
from pathlib import Path
import sys
import time

audit = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(audit/'phase19'),str(audit)]
from status import collect
from phase16.shared import compete

if __name__ == '__main__':
    progress = mp.Value('Q',0)
    worker = mp.Process(target=compete,args=(progress,1),daemon=True)
    worker.start()
    try:
        time.sleep(.3)
        start = progress.value
        collect(*sys.argv[1:])
        if not worker.is_alive() or progress.value<=start:
            raise RuntimeError('writer stalled')
        print('writer syncs',progress.value-start,file=sys.stderr)
    finally:
        worker.terminate()
        worker.join()
