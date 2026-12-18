"""Analyze the original Phase 17 controls and separate diagnostic batches."""
import json
from pathlib import Path
import sys

AUDIT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(AUDIT / 'phase17'), str(AUDIT)]
from report import analyze
from storage import timing, require


def overlap(start, end, wal):
    """Union of wall-clock intervals on both stations. Wait is inside sync."""
    covered = 0
    cursor = start
    for _, t, duration, _ in sorted(wal, key=lambda row: row[1]):
        until = min(t + duration, end)
        covered += max(0, until - max(t, cursor))
        cursor = max(cursor, until)
    return covered


def compare(data):
    summary = analyze(data, controls=True)
    for name, stats in summary.items():
        probes = [r for r in data['rows'] if r['condition'] == name and 'wal' in r]
        stats['station_syncs'] = {
            side: sum(w[0] == side for r in probes for w in r['wal']) for side in 'AB'}
        stats['diagnostic_spikes'] = {}
        for i, (stage, limit) in enumerate(timing.limits().items(), 1):
            # Individual requests across Z/O/P/R are diagnostic, never p95 gates.
            durations = [(trial[i], overlap(trial[0], trial[0]+trial[i], r['wal']))
                         for r in probes for trial in r['trials'] if trial[i] > limit*1e6]
            stats['diagnostic_spikes'][stage] = dict(
                count=len(durations),
                majority_in_wal=sum(2*w >= d for d, w in durations),
                longest_ms=round(max((d for d, w in durations), default=0)/1e6, 3),
                max_outside_wal_ms=round(max((d-w for d, w in durations), default=0)/1e6, 3))
    return summary


def pressure(rows, binary):
    """Correlations only. Tick accounting is coarse and quota is group-wide."""
    require([r['condition'] for r in rows] == ['cpu','same','same','cpu']*2, 'missing host run')
    samples = []
    for row in rows:
        t = row['ticks']
        trials = row['trials']
        require(row['binary'] == binary and row['hz'] > 0, 'wrong host probe')
        require(len(trials) == 100 and trials[0][0] == 0 and t[0][0] < 0 and
                t[-1][0] >= trials[-1][0]+trials[-1][3], 'incomplete host probe')
        require({w[0] for w in row['wal']} == {'A','B'}, 'missing station')
        ticks = list(zip(t, t[1:]))
        require(all(a[0]<b[0] and a[1]<=b[1] and a[2]<=b[2] for a,b in ticks), 'bad counters')
        edges = [b[0] for a,b in ticks if a[1:] != b[1:]]
        for start, e, i, a, quota in trials:
            require(0<e<=i<=a and quota>=0, 'invalid milestone')
            # Throttle delta covers the entire request through ACK. Compare ACK only.
            samples.append((bool(quota), any(start<=x<start+a for x in edges), a/1e6))
    limit = timing.limits()['frame_ack']
    result = {}
    for label, q, s in [('quota', True, None), ('steal_only', False, True), ('neither', False, False)]:
        values = sorted(a for throttle, steal, a in samples if throttle == q and (s is None or steal == s))
        result[label] = dict(n=len(values), over_ack=sum(a>limit for a in values),
                             worst_ms=round(max(values,default=0),3))
    return result


if __name__ == '__main__':
    summary = compare(json.loads(Path(sys.argv[1]).read_text()))
    print(json.dumps(summary, indent=2))
    if '--strict' in sys.argv:
        require(all(sum(v['passed'].values()) == 18 for v in summary.values()), 'timing review')
