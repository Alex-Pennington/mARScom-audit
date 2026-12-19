"""Recompute release gates independently of instrumented ACK timings."""
import csv
import json
import math
from pathlib import Path
import statistics
import sys

here = Path(__file__).resolve().parent
audit = here.parent
sys.path.insert(0,str(audit))
from phase8.check import check
from phase15.timing import limits, ORDER


def require(ok, why):
    if not ok:
        raise ValueError(why)


def table(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def p95(v):
    return sorted(v)[math.ceil(len(v)*.95)-1]


def gate(values,limit):
    return dict(values=values,median=statistics.median(values),worst=max(values),
                limit=limit,passed=sum(x<=limit for x in values))


def diagnostic(samples):
    intervals = dict(handoff=('post','wake'),port=('wake','enter'),receive=('enter','seen'),
                     commit=('seen','commit'),visibility=('commit','frame_ack'))
    metrics = {k:[] for k in [*intervals,'locks','wake_wait','rx_wait']}
    for i,x in enumerate(samples):
        require((x['batch'],x['trial'],x['mode'])==(i//100+1,i%100//4+1,'ACP127-'+'ZOPR'[i%4]),'sequence')
        require(all(type(v) is int and v>=0 for k,v in x.items() if k!='mode'),'invalid diagnostic')
        require(x['chunks']>0 and 0<x['enqueue']<=x['inbox']<=x['frame_ack'] and x['post']>0,'client order')
        for k,(a,b) in intervals.items():
            require(x[b]>=x[a],k)
            metrics[k].append((x[b]-x[a])/1000)
        require(x['locks']<=x['seen']-x['enter']+1,'lock accounting')
        for k in ('locks','wake_wait','rx_wait'):
            metrics[k].append(x[k]/1000)
    return dict(p95_ms={k:p95(v) for k,v in metrics.items()},
                worst_handoff_us=max(samples,key=lambda x:x['wake']-x['post']),
                worst_ack_us=max(samples,key=lambda x:x['frame_ack']))


def compare(rows, order=None, summarize=diagnostic):
    order = order or ['shared' if x=='prior' else 'split' for x in ORDER]*3
    require([r['variant'] for r in rows]==order,'crossover order')
    ids = rows[0]['binaries']
    require(len(ids)==len(set(ids))==2 and all(len(bytes.fromhex(i))==32 for i in ids),'binary identity')
    gates = limits()
    thresholds = {r['metric']:float(r['review_above_ms']) for r in table(audit/'phase10/report/measurements.csv')
                  if (r['scenario'],r['mode'])==('status','loopback')}
    for r in rows:
        require(r['binaries']==ids and type(r['throttles']) is int and r['throttles']>=0,'environment')
        progress = r['progress']
        require(len(progress)==4 and len(r['syncs'])==2 and all(len(v)==2 for v in progress),'missing writers')
        for i,counts in enumerate(zip(*progress)):
            require(all(type(x) is int and x>=0 for x in counts) and
                    all(b>a for a,b in zip(counts,counts[1:])) and counts[-1]-counts[0]<=r['syncs'][i],
                    'writer stalled')
        d = r['delivery']
        require(set(d)==set(gates) and len(r['samples'])==100,'incomplete batch')
        for v in [r['status'],*d.values()]:
            require(len(v)==100 and all(0<x<math.inf for x in v),'invalid sample')
        require(all(e<=i<=a for e,i,a in zip(d['enqueue'],d['inbox'],d['frame_ack'])),'delivery order')
    result = {}
    for variant in dict.fromkeys(order):
        group = [r for r in rows if r['variant']==variant]
        release = {s:gate([p95(r['delivery'][s][1::4]) for r in group],limit) for s,limit in gates.items()}
        for label,func in [('median_ms',statistics.median),('p95_ms',p95)]:
            release['status_'+label]=gate([func(r['status']) for r in group],thresholds[label])
        result[variant] = dict(release=release,throttles=sum(r['throttles'] for r in group),
                               diagnostic=summarize([x for r in group for x in r['samples']]))
    return result


def followup(e):
    rows = [json.loads(line) for line in (e/'status.jsonl').read_text().splitlines()]
    expected = [(w,reuse) for i,w in enumerate([2,1,1,2]*3)
                for reuse in ([False,True] if i%2==0 else [True,False])]
    require([(r['width'],r['reuse']) for r in rows]==expected,'status crossover')
    digest = json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    groups = {}
    for r in rows:
        require(r['binary']==digest and len(r['syncs'])==2 and min(r['syncs'])>0,'status workload')
        require(len(r['samples'])==100 and all(type(x) is int and x>0 for x in r['samples']),'status samples')
        key = str(r['width'])+('-reuse' if r['reuse'] else '-fresh')
        groups.setdefault(key,[]).append(p95(r['samples'])/1e6)
    limit = next(float(r['review_above_ms']) for r in table(audit/'phase10/report/measurements.csv')
                 if (r['scenario'],r['mode'],r['metric'])==('status','loopback','p95_ms'))
    return {key:gate(v,limit) for key,v in groups.items()}


def compact(e):
    rows = [json.loads(line) for line in (e/'compact.jsonl').read_text().splitlines()]
    digest = json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    require([r['batch'] for r in rows]==list(range(1,7)),'compact order')
    gates = limits()
    for r in rows:
        require(r['binaries']==[digest] and len(r['syncs'])==2 and min(r['syncs'])>0,'compact load')
        d = r['delivery']
        require(set(d)==set(gates),'invalid delivery')
        for v in [r['status'],*d.values()]:
            require(len(v)==100 and all(0<x<math.inf for x in v),'invalid compact sample')
        require(all(e<=i<=a for e,i,a in zip(d['enqueue'],d['inbox'],d['frame_ack'])),'delivery order')
    scores = {s:gate([p95(r['delivery'][s][1::4]) for r in rows],lim) for s,lim in gates.items()}
    for item in table(audit/'phase10/report/measurements.csv'):
        if (item['scenario'],item['mode'])==('status','loopback'):
            func = p95 if item['metric']=='p95_ms' else statistics.median
            scores[item['metric']]=gate([func(r['status']) for r in rows],float(item['review_above_ms']))
    return scores


def report(e):
    result = {}
    for name in ('local','hosted'):
        rows = [json.loads(line) for line in (e/(name+'.jsonl')).read_text().splitlines()]
        if name=='local':
            require(rows[0]['binaries'][0]==json.loads((e/'replay/manifest.json').read_text())
                    ['binaries']['bP/appliance-core'],'replay binary')
        result[name] = compare(rows)
    return result


def verify(e):
    data = report(e)
    print('Status follow-up',followup(e))
    print('Compact',compact(e))
    require(data==json.loads((e/'summary.json').read_text()),'stale summary')
    native = table(e/'native.csv')
    require(len(native)==73 and sorted(x['test'] for x in native)==
            sorted(x['test'] for x in table(audit/'phase22/evidence/native.csv')),'native test names')
    require(all(r['result']=='pass' and 0<float(r['seconds'])<math.inf for r in native),'native test failure')
    check(e/'runs')
    outcomes = {(r['scenario'],r['mode']):r for r in table(e/'replay/comparison.csv')}
    require(len(outcomes)==17 and sum(int(r['passed']) for r in outcomes.values())==418
            and all(int(r['failed'])==0 for r in outcomes.values()), 'incomplete replay')
    misses = 0
    for gate in table(audit/'phase10/report/measurements.csv'):
        pair = gate['scenario'],gate['mode']
        val = outcomes.get(pair,{}).get(gate['metric'])
        if not val:
            continue
        if gate['fail_above_ms']:
            require(float(val)<=float(gate['fail_above_ms']), 'hard failure')
        if float(val)>float(gate['review_above_ms']):
            misses += 1
            print('Replay review',pair,gate['metric'])
    for host,groups in data.items():
        for name,r in groups.items():
            for metric,g in r['release'].items():
                print(host,name,metric,g['passed'],'/6',g['median'],g['worst'])
                if name=='split':
                    misses += 6-g['passed']
    print('Replay and split timing reviews',misses)
    return misses


if __name__=='__main__':
    reviews = verify(here/'evidence')
    if '--strict' in sys.argv and reviews:
        sys.exit(1)
