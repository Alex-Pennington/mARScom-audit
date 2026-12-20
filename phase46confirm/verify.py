"""Score every original threshold twice, and reject incomplete or spliced runs."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import sys

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase43.verify import hosts, lines, misses, release, require, spikes
from phase43.collect import order


def score(host, rows, digest=None, *, idle_io=False):
    require(len(rows)==2*len(order)==64,'two complete trials required')
    binary=rows[0]['binary']
    require(bool(re.fullmatch('[a-f0-9]{64}',binary)) and
            (digest is None or digest==binary),'binary mismatch')
    session=rows[0]['probe']['session']
    require(bool(re.fullmatch('[a-f0-9]{32}',session)),'session ID')
    last=0
    hz=rows[0]['probe']['hz']
    require(type(hz) is int and hz>0,'clock rate')
    for i,row in enumerate(rows):
        require(not {'endpoints','sync48','client_ns'}.intersection(row)
                and not row['probe'].get('diagnostic'), 'diagnostic batch')
        if idle_io:
            require(row.get('writer_io') == 'idle', 'expected idle writer IO')
        else:
            require('writer_io' not in row, 'diagnostic batch')
        p=row['probe']
        require(row['binary']==binary and p['session']==session,'mixed session or build')
        require((p['trial'],p['position'],p['mode'])==(i//32+1,i%32+1,order[i%32]),'batch order')
        require(type(p['start_ns']) is int and type(p['end_ns']) is int and
                last<=p['start_ns']<p['end_ns'] and p['end_ns']-p['start_ns']>=row['times'][-1],
                'overlapping or truncated window')
        last=p['end_ns']
        require(p['hz']==hz and len(p['steal'])==2 and
                all(type(x) is int and x>=0 for x in p['steal']),'steal counters')
    trials=[]
    for part in (rows[:32],rows[32:]):
        result,ledger=release(host,part)
        slow={mode:spikes([b for b in part if b['probe']['mode']==mode]) for mode in result}
        require(all(len(slow[k])==v['slow_calls'] for k,v in result.items()),'individual count')
        failed=sum(misses(result).values())
        calls=sum(map(len,slow.values()))
        peak=max(r['peak_status_ms'] for r in result.values())
        steal=sum(sum(b['probe']['steal']) for b in part)
        wall=sum(b['probe']['end_ns']-b['probe']['start_ns'] for b in part)
        trials.append(dict(batch_misses=failed,individual_misses=calls,peak_status_ms=peak,
                           delivery=ledger,slow=slow,scores=result,throttles=sum(b['throttles'] for b in part),
                           foreground_steal_pct=round(100*steal*1e9/(hz*2*wall),3),
                           passed=failed==calls==0))
    return dict(binary=binary,session=session,trials=trials,passed=all(t['passed'] for t in trials))


def archive():
    evidence=here/'evidence'
    manifest=json.loads((here.parent/'phase46writes/evidence/replay/manifest.json').read_text())
    digest=manifest['binaries']['bP/appliance-core']
    data={host:score(host,lines(evidence/(host+'.jsonl')),digest if host=='local' else None)
          for host in hosts}
    fresh=lines(evidence/'fresh.jsonl')
    data['fresh']=score('local',fresh,'a23fa77b34bcf1e5266ecc6c055fbdab569c51de1cf3a0f5291f88de201ec021')
    require(len({d['session'] for d in data.values()})==4,'repeated session')
    return data


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path)
    parser.add_argument('--binary',type=Path)
    parser.add_argument('--write',action='store_true')
    parser.add_argument('--strict',action='store_true')
    args=parser.parse_args()
    if args.run or args.binary:
        if not (args.run and args.binary) or args.write:
            parser.error('use --run and --binary together without --write')
        digest=hashlib.sha256(args.binary.read_bytes()).hexdigest()
        data={'local':score('local',lines(args.run),digest)}
    else:
        data=archive()
        path=here/'evidence/results.json'
        payload=json.dumps(data,indent=2,sort_keys=True,allow_nan=False)+'\n'
        if args.write:
            path.write_text(payload)
        require(path.read_text()==payload,'stale report')
    for host,result in data.items():
        for i,t in enumerate(result['trials'],1):
            print(host,i,'batch misses',t['batch_misses'],'individual misses',t['individual_misses'],
                  'peak ms',t['peak_status_ms'],'steal %',t['foreground_steal_pct'])
    ok=all(r['passed'] for r in data.values())
    print('Consecutive release qualification','PASS' if ok else 'FAIL')
    if (args.run or args.strict) and not ok:
        sys.exit(1)


if __name__=='__main__':
    main()
