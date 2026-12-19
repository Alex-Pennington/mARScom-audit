"""Paired writer intervention. Keep the foreground, masks and writer policies fixed."""
from pathlib import Path
import time
import sys


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from phase32.collect import run, writer

arms = [('idle', False), ('reserve', True), ('idle', True), ('reserve', False)]
order = [arms[(i+j) % 4] for i in (0,1,2,3,3,2,1,0) for j in (0,1,3,2)]


def collect(root, apps, launcher):
    for layout, paced in order:
        run(root, apps, launcher, sequence=[layout],
            writer_script=__file__ if paced else None)


if __name__ == '__main__':
    if sys.argv[2] == 'writer':
        sys.path.insert(0, str(Path(sys.argv[1])/'packaging'))
        from cooperative import WorkBudget
        path = Path(sys.argv[3])
        count = 0

        def pause(seconds):
            global count
            time.sleep(seconds)
            count += 1
            if count == 100:
                path.with_suffix('.count').write_text(str(count))

        writer(path, int(sys.argv[4]), WorkBudget(sleep=pause))
    else:
        collect(*(Path(x).resolve() for x in sys.argv[1:]))
