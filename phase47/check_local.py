"""Verify archived local evidence. Strict mode also requires latency qualification."""
import argparse
from pathlib import Path
import hashlib
import json

from handoff import verify
from score import require
from phase37.verify import replay_report

here = Path(__file__).resolve().parent
folder = here/'evidence'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--strict', action='store_true')
    options = parser.parse_args()
    replay = folder/'replay'
    meta = json.loads((replay/'manifest.json').read_text())
    require(sha(replay/'samples.jsonl') == meta['samples'], 'replay samples')
    binary = meta['binaries']['bP/appliance-core']
    require(not replay_report(replay, binary, [0,1]), 'replay review')
    report = verify(folder, sha(folder/'measurements.jsonl'), binary)
    require(report == json.loads((folder/'report.json').read_text()), 'stale decisions')
    for case, count in [('pair',2), ('traffic',1), ('relay',1)]:
        data = json.loads((folder/'browser'/(case+'.json')).read_text())
        require(data['case'] == case and data['passed'] == count, case)
    require('no controller blocks' in (folder/'browser/refusal.txt').read_text(), 'refusal')
    print('Verified replay summary, browser summaries, 64 release and 16 diagnostic batches')
    for t in report['release']['trials']:
        print('Pass', t['trial'], 'batch misses', sum(t['batch_misses'].values()),
              'individual misses', t['individual_misses'])
    passed = report['release']['passed']
    print('Release qualification', 'PASS' if passed else 'FAIL')
    if options.strict and not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
