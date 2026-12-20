"""Independently check an entire Phase 47 handoff, including the separate pilot."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from score import analyze, lines, require
from gangleri import check


def verify(folder, source, binary):
    report = check(folder, expected_source=source, expected_digest=binary)
    require((folder/'binary.sha256').read_text().split() == [binary, 'bP/appliance-core'],
            'executable digest disagrees with handoff')
    require((folder/'qualification.exit').read_text().strip() == str(int(not report['passed'])),
            'qualification exit mismatch')
    diagnostic = lines(folder/'pilot.jsonl')
    require(all(b['binary'] == binary for b in diagnostic), 'pilot binary mismatch')
    results = analyze(diagnostic)
    require(results == json.loads((folder/'pilot.json').read_text()), 'pilot mismatch')
    return dict(release=report, diagnostic=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('measurements_sha256')
    parser.add_argument('binary_sha256')
    args = parser.parse_args()
    try:
        report = verify(args.folder, args.measurements_sha256, args.binary_sha256)
    except (ValueError, KeyError, IndexError, TypeError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))
    sys.exit(0 if report['release']['passed'] else 1)
