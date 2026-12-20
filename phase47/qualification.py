"""Cross-check a two-pass qualification with the approved Gangleri executable."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'phase46confirm'))
from gangleri import check, digest, require


def verify(folder, raw_sha, decisions_sha, binary_sha, exit_code):
    require(binary_sha == digest, 'changed Gangleri build')
    require(hashlib.sha256((folder/'decisions.txt').read_bytes()).hexdigest() == decisions_sha,
            'decisions digest mismatch')
    report = check(folder, expected_source=raw_sha, expected_digest=binary_sha)
    require(int(not report['passed']) == exit_code, 'exit code disagrees with samples')
    return dict(decisions_sha256=decisions_sha, launcher_exit=exit_code, **report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('raw_sha')
    parser.add_argument('decisions_sha')
    parser.add_argument('binary_sha')
    parser.add_argument('exit_code', type=int, choices=(0,1))
    try:
        result = verify(**vars(parser.parse_args()))
    except (ValueError, OSError, TypeError, KeyError, IndexError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    sys.exit(result['launcher_exit'])
