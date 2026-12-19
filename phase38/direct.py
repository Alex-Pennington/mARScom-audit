from pathlib import Path
import sys
from unittest.mock import patch
import client

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pairs
from phase32.collect import trial

original = pairs.call


def call(port, **message):
    if message == {'cmd':'status'}:
        return client.status(port)
    return original(port, **message)


if __name__ == '__main__':
    with patch.object(pairs, 'call', call):
        trial(Path(sys.argv[2]), list(map(Path, sys.argv[3:])))
