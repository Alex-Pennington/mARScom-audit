"""Recompute each outcome from the raw batches. Keep diagnostics separate."""
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parent
E = ROOT/'evidence'
sys.path[:0] = [str(ROOT.parent/'phase20'),str(ROOT.parent)]
from analyze import analyze, decode, limits, lines, p95, polls, require, timing


def hashes(rows, order):
    require([r['variant'] for r in rows]==order, 'wrong order or count')
    ids = {}
    for r in rows:
        digest = r['binary']
        require(len(bytes.fromhex(digest))==32 and ids.setdefault(r['variant'],digest)==digest,
                'inconsistent binary')
    require(len(set(ids.values()))==2,'expected distinct binaries')
    return ids


def stats(values, threshold):
    return dict(passed=sum(v<=threshold for v in values),median=statistics.median(values),
                worst=max(values),values=values)


def status(rows, expected):
    require(hashes(rows,timing.ORDER*3)==expected,'wrong status binaries')
    result = {}
    for name in ('prior','candidate'):
        batches = [r['ms'] for r in rows if r['variant']==name]
        require(all(len(b)==100 and all(0<x<math.inf for x in b) for b in batches),'invalid status')
        result[name] = {k:stats([func(v) for v in batches],limits()[k]) for k,func in
                        [('p95_ms',p95),('median_ms',statistics.median)]}
    return result


def delivery(rows):
    ids = hashes(rows,[v for v in timing.ORDER for _ in range(3)])
    for i in range(0,12,3):
        count = rows[i]['group_syncs']
        require(count>0 and all(r['worker_cpu']==1 and r['group_syncs']==count for r in rows[i:i+3]),
                'invalid competing load')
    gates = timing.limits()
    out = {}
    for name in ids:
        batches = [r['ms'] for r in rows if r['variant']==name]
        for b in batches:
            require(set(b)==set(gates) and all(len(v)==100 for v in b.values()),'incomplete timings')
            require(all(0<e<=i<=a<math.inf for e,i,a in zip(*(b[s] for s in timing.STAGES))),
                    'invalid stage order')
        out[name] = {stage:stats([p95(b[stage][1::4]) for b in batches],limit)
                     for stage,limit in gates.items()}
    return ids,out


def diagnostic(rows):
    ids = hashes(rows,timing.ORDER*2)
    require([r['cycles']>0 for r in rows]==[False]*4+[True]*4,'wrong writer load')
    out = {}
    for variant in ids:
        chosen = [r for r in rows if r['variant']==variant]
        calls = [c for r in chosen for c in r['calls']]
        reads = [c for c in calls if c[0] in ('inbox_poll','ack_poll')]
        require(len(reads)>=800,'missing reads')
        # Verify every interval and join to its actual delivery milestone.
        inbox = [v for r in chosen for label,_,v in decode(r) if label=='O-inbox']
        intervals = [s for r in chosen for s in r['polls']]
        require(len(intervals)==len(reads)-800,'unmatched polling sleeps')
        if intervals:
            polls(chosen)
        out[variant] = dict(reads=len(reads),sleeps=len(intervals),
            sleep_ms=sum(b-a for a,b,w in intervals)/1e6,
            locks=sum(c[15] for c in reads),lock_ms=sum(c[12] for c in reads)/1e6,
            read_lock_p95=p95([c[12] for c in reads])/1e6,
            status_start_p95=p95([c[6]-c[5] for c in calls if c[0]=='status'])/1e6,
            inbox_p95={k:p95([v[k] for v in inbox]) for k in ('elapsed','mutex','between','sql')})
    return ids,out


def report(e):
    release = json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    prior = json.loads((ROOT.parent/'phase20/evidence/replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    local, shared = delivery(lines(e/'shared.jsonl'))
    require(local==dict(prior=prior,candidate=release),'unexpected local binaries')
    remote, hosted = delivery(lines(e/'hosted.jsonl'))
    data = json.loads((e/'storage.json').read_text())
    require(data['binary']==release,'different storage release')
    probes, stress = diagnostic(lines(e/'stress.jsonl'))
    second, trace = diagnostic(lines(e/'trace.jsonl'))
    require(probes==second and not set(probes.values()).intersection(local.values()),'wrong trace binaries')
    return dict(storage=analyze(data,controls=True),shared=shared,hosted=hosted,
                busy=status(lines(e/'busy.jsonl'),local),status=status(lines(e/'status.jsonl'),local),
                hosted_status=status(lines(e/'hosted-status.jsonl'),remote),stress=stress,trace=trace)


if __name__ == '__main__':
    print(json.dumps(report(E),indent=2))
