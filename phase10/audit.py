"""Validate offline evidence and emit per-profile decisions and inventory coverage."""
import argparse
from collections import Counter, defaultdict
import csv
import json
import math
from pathlib import Path
import statistics
import sys

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent
sys.path.insert(0, str(AUDIT))
from apps import MODES
import report
from report import read, require, stats
from phase3.verify import run as verify_matrix
from phase8.check import check as check_browser


def rows(path):
    with path.open(newline='') as src:
        return list(csv.DictReader(src))


def write(path, data):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(data[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(data)


def decoder(mode):
    return {'C': 'APPC', 'D': '110D'}.get(mode[0], '110A')


def classify(before, after, hard=None):
    require(all(math.isfinite(x) and x > 0 for x in (before, after)), 'invalid duration')
    if hard is not None and after > hard:
        return 'fail'
    return 'review' if after > before * 1.25 + 1 else 'pass'


def app_samples(path):
    trials = rows(path)
    result = {}
    for mode in MODES:
        selected = [r for r in trials if r['mode']==mode]
        require([int(r['trial']) for r in selected] == list(range(1, 26)), f'incomplete {mode}')
        values = sorted(float(r['duration_ms']) for r in selected)
        require(all(math.isfinite(v) and v > 0 for v in values), f'invalid {mode}')
        result[mode] = values[12], values[23]
    require(len(trials) == 25*len(MODES), 'extra app trials')
    return result


def measurements(stack, evidence, inventory):
    report.CONTRACTS = stack/'contracts'
    verify_matrix(evidence)
    old, new = (report.verify(p) for p in (AUDIT/'baseline', evidence/'repeat'))
    require(read(AUDIT/'baseline/manifest.json')['run_id'] !=
            read(evidence/'repeat/manifest.json')['run_id'], 'baseline reused')
    summary = rows(evidence/'repeat/summary.csv')
    require(len(summary)==len(new) and {(r['scenario'],r['mode']) for r in summary}==new.keys(),
            'summary coverage drift')
    for r in summary:
        values = stats(new[r['scenario'], r['mode']])
        if r['scenario']=='arq':
            trials = new[r['scenario'], r['mode']]
            for field, key in [('lost_frames','lost'),('retransmits','retransmits')]:
                require(int(r[field]) == sum(t[key] for t in trials), 'stale ARQ counts')
        require([r[k] for k in ('pass','fail','median_ms','p95_ms','min_ms','max_ms')] ==
                list(map(str, values)), 'stale timing summary')
    result = []
    layers = {r['Group']: r['Layer'] for r in rows(inventory/'groups.csv')}

    def add(group, scenario, mode, metric, n, reference, before, after, hard=None, layer=None):
        if scenario in ("ctest", "walk") and min(before, after) == 0:
            require(all(math.isfinite(x) and x >= 0 for x in (before, after)), "bad clock")
            decision = "resolution"
        else:
            decision = classify(before, after, hard)
        result.append(dict(layer=layer or layers[group], group=group, scenario=scenario,
                           mode=mode, metric=metric, trials=n, reference=reference,
                           baseline_ms=before, current_ms=after,
                           delta_pct=round(100*(after/before-1), 2) if before else "",
                           review_above_ms=round(before*1.25+1, 6),
                           fail_above_ms=hard if hard is not None else '', decision=decision))

    prior = [{(r['scenario'], r['mode']): r for r in rows(AUDIT/f'phase9/{name}/comparison.csv')}
             for name in ('replay', 'repeat')]
    phase8 = {(r['scenario'], r['mode']): r for r in rows(AUDIT/'phase8/repeat/comparison.csv')}
    owner = dict(arq='ARQ', channel='DSP', status='API', enqueue='QUEUE', inbox='MSG',
                 frame_ack='QUEUE', sis_ack='SIS', sis_inbox='ADAPTER')
    scenarios = read(report.CONTRACTS/'scenarios.json')
    for key in sorted(old):
        name, mode = key
        group = decoder(mode) if name == 'decode' else owner[name]
        a, b = stats(old[key]), stats(new[key])
        require(a[1] == b[1] == 0, f'failed trials {key}')
        for i, metric in enumerate(('median_ms', 'p95_ms'), 2):
            if a[i] == '':
                continue
            hard = None
            if name in ('inbox', 'frame_ack'):
                hard = min(a[i], float(phase8[key][metric]))
                # Review losses against the improved host even below the older hard ceiling.
                add(group, name, mode, metric, len(new[key]), 'phase9 slower run',
                    max(float(t[key][metric]) for t in prior), b[i], hard, scenarios[name][0])
            add(group, name, mode, metric, len(new[key]), 'phase1', a[i], b[i], hard, scenarios[name][0])

    series = [rows(p/'transfers.csv') for p in (AUDIT/'link-series', evidence/'link-result')]
    for kind in ('non-arq', 'first-arq', 'repeat-arq'):
        for field in ('indication_ms', 'node_confirm_ms'):
            if kind == 'non-arq' and field == 'node_confirm_ms':
                continue
            samples = [[float(r[field]) for r in table if r['path'] == kind] for table in series]
            require(all(math.isfinite(x) and x > 0 for values in samples for x in values), 'bad link time')
            add('ARQ', 'transfer', kind, field, 5, 'phase1', *map(statistics.median, samples))

    station = read(evidence/'station.json')['samples']
    reference = read(stack/'mARScom-station/verification/replay.json')['samples']
    for sample, base in zip(station, reference, strict=True):
        require(all(sample[k] == base[k] for k in ('seed', 'words', 'iq_sha256')), 'station fixture drift')
        add('SCAN', 'scanner', str(sample['seed']), 'elapsed_ms', 1, 'same-run reference',
            sample['reference_ms'], sample['station_ms'])

    mapping = {r['Registration']: r['Group'] for r in rows(inventory/'ctest.csv') if r['Build']=='P'}
    mapping['layer_dependencies'] = 'HARNESS'
    expected = {('native', r['name']): (mapping[r['name']], 'phase9', r['seconds'])
                for r in rows(AUDIT/'phase9/native.csv')}
    expected.update({(r['build'], r['name']): (r['group'], r['reference'], r['seconds'])
                     for r in rows(HERE/'suites.csv')})
    native = rows(evidence/'native.csv')
    require(len(native) == len(expected) == 109 and
            {(r['build'], r['name']) for r in native} == expected.keys(), 'native coverage drift')
    for r in native:
        require(r['result'] == 'pass', r['name'])
        group, source, seconds = expected[r['build'], r['name']]
        add(group, 'ctest', r['build'] + '/' + r['name'], 'suite_ms', 1, source,
            float(seconds)*1000, float(r['seconds'])*1000)

    paths = (AUDIT/'phase9/runs', evidence/'runs')
    for path in paths:
        check_browser(path)
    for index, (before, after) in enumerate(zip(*(read(p/'browser.json') for p in paths), strict=True)):
        require(before['title'] == after['title'], 'browser case changed')
        add(['CONTROL','UI','KEY','NET','PARTS'][index], 'browser', after['title'],
            'elapsed_ms', 1, 'phase9', before['ms'], after['ms'])
    for a, b in zip(*(read(p/'pair/summary.json')['steps'] for p in paths), strict=True):
        require(a['name'] == b['name'], 'browser step changed')
        add('UI', 'walk', b['name'], 'elapsed_ms', 1, 'phase9', a['ms'], b['ms'])
    add('RLSU', 'suite', 'rlsu', 'suite_ms', 1, 'phase3', 1416,
        1000*float((evidence/'rlsu.txt').read_text()))
    for mode in ('codec2-700c', 'codec2-1200'):
        for field in ('encode_ms', 'decode_ms'):
            times = []
            for source in (HERE/'voice-reference.csv', evidence/'voice.csv'):
                recordings = rows(source)
                selected = [r for r in recordings if r['mode']==mode]
                require(len(recordings)==10 and [int(r['trial']) for r in selected]==list(range(1,6)),
                        'missing voice trials')
                values = [float(r[field]) for r in selected]
                require(all(math.isfinite(v) and v>0 for v in values), 'invalid voice duration')
                times.append(statistics.median(values))
            add('VOICE', 'codec', mode, field, 5, 'phase10', *times)
    add('HEAD', 'suite', 'radio_head', 'suite_ms', 1, 'phase4', 85546,
        1000*float((evidence/'head.txt').read_text()))
    reference = app_samples(HERE/'app-reference.csv')
    candidate = app_samples(evidence/'apps.csv')
    for mode, group in MODES.items():
        for i, metric in enumerate(('median_ms', 'p95_ms')):
            add(group, 'app', mode, metric, 25, 'phase10', reference[mode][i], candidate[mode][i])
    return result


def coverage(inventory, data):
    by_group = defaultdict(list)
    for item in data:
        by_group[item['group']].append(item)
    scopes = []
    for table, count, fields in [
        ('groups', 48, ['Group']), ('modules', 70, ['Repo','Group','Scope']),
        ('modes', 256, ['Mode','Direction']), ('profiles', 36, ['Mode or policy'])
    ]:
        entries = rows(inventory/f'{table}.csv')
        require(len(entries) == count, f'{table} inventory changed, review mapping')
        for row in entries:
            group = row['Group']
            candidates = by_group[group]
            basis = 'group context'
            if table == 'modes':
                # A local receiver benchmark cannot establish over-air directionality.
                mode = row['Mode'].removesuffix(' BW3kHz')
                candidates = [r for r in candidates if r['scenario']=='decode' and r['mode']==mode]
                basis = 'offline decoder only'
                if group == 'VOICE':
                    candidates = [r for r in by_group[group] if r['mode']==mode]
                    basis = 'local codec only'
                elif group == 'RLSU' and mode == 'rlsu':
                    candidates = by_group[group]
                    basis = 'offline suite only'
            if table == 'modules':
                def relevant(r):
                    if row['Scope'] == 'legacy':
                        return False
                    if r['scenario'] == 'ctest':
                        return (row['Repo']=='P') == r['mode'].startswith('native/')
                    return row['Repo'] == ('P' if r['scenario'] in
                        ('inbox','status','frame_ack','enqueue','sis_inbox','sis_ack','app') else 'G')
                candidates = list(filter(relevant, candidates))
            state = Counter(r['decision'] for r in candidates)
            scopes.append(dict(table=table, entry=' / '.join(row[k] for k in fields),
                               group=group, layer=row['Layer'], evidence=basis if candidates else 'gap',
                               checks=len(candidates), fail=state['fail'], review=state['review'],
                               resolution=state['resolution'], scenarios=' '.join(sorted(
                                   {r['scenario'] for r in candidates})), question=row['Audit question']))
    require(len({(r['table'], r['entry']) for r in scopes}) == len(scopes), 'ambiguous inventory')
    return scopes


def summarize(data, field, labels):
    result = []
    for label in sorted(set(labels) | {r[field] for r in data}):
        counts = Counter(r['decision'] for r in data if r[field]==label)
        result.append({field: label, 'checks': sum(counts.values()), 'pass': counts['pass'],
                       'review': counts['review'], 'fail': counts['fail'],
                       'resolution': counts['resolution'], 'gap': int(not counts)})
    return result


def main():
    parser = argparse.ArgumentParser()
    for name in ('stack','inventory','evidence','output'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--strict', action='store_true', help='fail on timing reviews too')
    args = parser.parse_args()
    data = measurements(args.stack, args.evidence, args.inventory)
    scopes = coverage(args.inventory, data)
    out = args.output
    out.mkdir(parents=True, exist_ok=False)
    write(out/'measurements.csv', data)
    write(out/'coverage.csv', scopes)
    quality = []
    for sweep in read(args.evidence/'repeat/ale.json'):
        quality.append(dict(layer='L1B',group='ALEPHY',mode=f"{sweep['snr_db']} dB",
                            trials=sweep['sent'], observed=sweep['found'], metric='found words',
                            errors=sweep['false_words'], error_metric='false words'))
    for r in rows(args.evidence/'repeat/summary.csv'):
        if r['scenario']=='arq':
            quality.append(dict(layer='L1B/L2C',group='SIM',mode=r['mode'],trials=r['pass'],
                                observed=r['retransmits'],metric='retransmits',
                                errors=r['lost_frames'],error_metric='lost frames'))
    write(out/'quality.csv', quality)
    for field in ('layer', 'group'):
        write(out/f'{field}s.csv', summarize(data, field, [r[field] for r in scopes]))
    decisions = Counter(r['decision'] for r in data)
    gaps = Counter(r['table'] for r in scopes if r['evidence']=='gap')
    result = dict(run_id=read(args.evidence/'repeat/manifest.json')['run_id'],
                  decisions={k: decisions[k] for k in ('pass','fail','review','resolution')},
                  inventory_gaps={k:gaps[k] for k in ('groups','modules','modes','profiles')}, strict=args.strict)
    text = json.dumps(result, sort_keys=True, indent=2)
    (out/'summary.json').write_text(text+'\n')
    print(text)
    if decisions['fail'] or (args.strict and decisions['review']):
        sys.exit(1)


if __name__ == '__main__':
    main()
