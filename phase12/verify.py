"""Recompute the Phase 12 decision, retaining the original Phase 10 ceilings."""
import csv
import json
import math
from pathlib import Path
import sys

from isolate import ROOT, summarize
from phase8.check import check, require


def read(path):
    return json.loads(path.read_text())


def rows(path):
    with path.open() as src:
        return list(csv.DictReader(src))


def timing(folder):
    reports = []
    for index in (1,2):
        data = read(folder/f'vm{index}.json')
        env = data['environment']
        require(env['runner']=='github-hosted' and env['replica']==str(index)
                and env['run']=='50350964752' and env['core'] in env['available'], 'wrong VM')
        require(summarize(data['samples'])==data['results'], 'stale timing result')
        reports.append(data)
    require(reports[0]['binaries']==reports[1]['binaries'] and
            reports[0]['samples']!=reports[1]['samples'], 'incompatible or reused trials')
    control = read(folder/'local.json')
    require(control['results']==summarize(control['samples']), 'bad local control')
    base = read(ROOT/'baseline/manifest.json')['binaries']
    for name in ['bG/appc_rx','bG/appc_tx']:
        require(control['binaries'][name]==base[name], 'local decoder changed')
    for data in reports:
        for name, record in data['results'].items():
            print(data['environment']['replica'], name, record['median_ms'], record['decision'])
            require(record['decision']!='review','persistent median exceeded')


def main():
    folder = Path(__file__).resolve().parent/'evidence'
    timing(folder)
    check(folder/'runs')
    tests = rows(folder/'native.csv')
    require(len(tests)==73 and {t['test'] for t in tests}==
            {t['test'] for t in rows(ROOT/'phase11/evidence/native.csv')} and
            all(t['result']=='pass' and math.isfinite(float(t['seconds'])) and
                float(t['seconds'])>0 for t in tests), 'native evidence')
    replay = {(r['scenario'],r['mode']):r for r in rows(folder/'replay/comparison.csv')}
    flags = {}
    for gate in rows(ROOT/'phase10/report/measurements.csv'):
        if gate['fail_above_ms']:
            actual = float(replay[gate['scenario'],gate['mode']][gate['metric']])
            require(0<actual<=float(gate['fail_above_ms']), 'loopback ceiling')
            if actual>float(gate['review_above_ms']):
                require(gate['metric']=='p95_ms','new median flag')
                flags[gate['scenario']+'/'+gate['mode']] = float(gate['review_above_ms'])
    repeats = [json.loads(line) for line in (folder/'tails.jsonl').read_text().splitlines()]
    require(len(repeats)==3 and len(flags)==2,'missing repeats')
    for repeat in repeats:
        require(repeat.keys()==flags.keys(),'incorrect repeat cases')
        for name, values in repeat.items():
            require(len(values)==25 and all(0<x<math.inf for x in values),'bad tail series')
            p95 = sorted(values)[23]
            print(name,p95,'review' if p95>flags[name] else 'pass')
    manifest = read(folder/'replay/manifest.json')
    previous = read(ROOT/'phase11/evidence/replay/manifest.json')
    require(manifest['run_id']!=previous['run_id'] and manifest['binaries']==previous['binaries'],
            'expected a fresh run of the same release')
    sim = read(folder/'simulator.json')
    refused = read(folder/'preflight.json')
    require(sim['mode']=='simulate' and sim['status']=='passed' and sim['read_pairs']==10 and
            refused['mode']=='hardware' and refused['status']=='failed','bench evidence')
    print('Simulator passed. Physical bench pending.')


if __name__=='__main__':
    main()
