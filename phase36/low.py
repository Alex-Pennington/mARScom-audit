"""Confirm spread with batch writers at nice 19. No pacing, controls or fallback."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from phase32.collect import run


if __name__ == '__main__':
    root, apps, launcher, tool = (Path(x).resolve() for x in sys.argv[1:])
    run(root, apps, launcher, sequence=['idle']*16, slice_tool=tool, batch_idle=True, lowest=True)
