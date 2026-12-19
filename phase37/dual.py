"""Give the client and servers two CPUs separate from the two unpaced writers."""
import os
from pathlib import Path
import sys
from collect import collect

if __name__ == '__main__':
    if not {0,1,2,3} <= os.sched_getaffinity(0):
        sys.exit('dual requires logical CPUs 0 through 3')
    collect(*(Path(x).resolve() for x in sys.argv[1:]), sequence=['2,3']*16)
