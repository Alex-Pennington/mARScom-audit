"""Balanced first-order crossover. Both three-CPU candidates reserve two foreground CPUs."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from phase32.collect import run

names=('idle','compact','reserve','compact-idle','split3','split','dual3','dual3-idle')
order=[names[(i+j)%8] for i in range(8) for j in (0,1,7,2,6,3,5,4)]
if __name__=='__main__':
    run(*(Path(x).resolve() for x in sys.argv[1:]),sequence=order)
