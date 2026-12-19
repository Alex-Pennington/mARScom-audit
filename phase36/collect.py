"""Compare Linux scheduling slices with the original unpaced writers."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from phase32.collect import run
from phase35.collect import arms, order


def collect(root, apps, launcher, tool):
    for layout, short in order:
        run(root, apps, launcher, sequence=[layout], slice_tool=tool if short else None,
            batch_idle=short and layout == 'idle')


if __name__ == '__main__':
    collect(*(Path(x).resolve() for x in sys.argv[1:]))
