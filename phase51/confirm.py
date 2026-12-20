"""Recompute the two release passes and reference replay for one binary."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'phase46confirm'))
from verify import lines, score, require
from phase37.verify import replay_report


def summarize(folder, idle_io=False):
    manifest = json.loads((folder/'replay/manifest.json').read_text())
    digest = manifest['binaries']['bP/appliance-core']
    rows = lines(folder/'release.jsonl')
    require(all(not {'wal51','reserved','origin_ns'}.intersection(row) for row in rows),
            'instrumented run')
    result = score('local',rows,digest,idle_io=idle_io)
    result['writer_io'] = 'idle' if idle_io else 'default'
    result['replay_reviews'] = replay_report(folder/'replay', digest, [0,1])
    for trial in result['trials']:
        counts = {}
        for client in trial.pop('scores').values():
            for key,gate in client['release'].items():
                failures = sum(value>gate['limit'] for value in gate['values'])
                counts[key] = counts.get(key,0)+failures
        require(sum(counts.values())==trial['batch_misses'], 'inconsistent gates')
        trial['misses_by_metric'] = counts
    return result


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('--idle-io',action='store_true')
    data = summarize(**vars(parser.parse_args()))
    print(json.dumps(data, indent=2,allow_nan=False))
    sys.exit(0 if data['passed'] else 1)
