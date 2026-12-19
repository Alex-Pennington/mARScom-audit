"""Score the read optimization with the original Phase 46 gates and trace checks."""
from pathlib import Path
import json
import sys
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase46.verify import (hosts, lines, release, require, replay_report, analyze,
                            summary, verify, misses, limit)


def history():
    previous=here.parent/'phase46/evidence'
    failures=[]
    for host in hosts:
        _,ledger=release(host,lines(previous/(host+'.jsonl')))
        failures.extend(ledger)
    require(len(failures)==1 and failures==json.loads((previous/'delivery.json').read_text()),'prior delivery')
    return failures


def main():
    e=here/'evidence'
    digest=json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    reports=replay_report(e/'replay',digest,[0,1])
    prior=history()
    data,detail,ledger,profiles={},{},[],{}
    for h in hosts:
        rows=lines(e/(h+'.jsonl'))
        data[h],entries,detail[h]=analyze(h,rows)
        profiles[h]=summary(rows)
        ledger.extend(entries)
        require(h!='local' or rows[0]['binary']==digest,'local release')
    for name,obj in [("profile",profiles),("prior",prior),('delivery',ledger),('replays',reports),('summary',data),('calls',detail)]:
        path=e/(name+'.json')
        payload=json.dumps(obj,indent=2,sort_keys=True,allow_nan=False)+'\n'
        if '--write' in sys.argv:
            path.write_text(payload)
        require(path.read_text()==payload,'stale '+name)
    reviews=verify(e,lambda _:data)
    require(reviews==len(reports)+sum(sum(misses(v).values()) for v in data.values()),'review count')
    print("Phase 46 delivery misses",len(prior))
    print('New delivery misses',len(ledger))
    failures={}
    for k in ('control','direct'):
        batch=sum(misses(d)[k] for d in data.values())
        single=sum(d[k]['slow_calls'] for d in data.values())
        print(k,'batch misses',batch,'status calls above',limit,single)
        failures[k]=batch+single
    print('Replay reviews',reports)
    failed=bool(reports or failures['direct'])
    print('Individual qualification','FAIL' if failed else 'PASS')
    if '--strict' in sys.argv and (failed or failures['control']):
        sys.exit(1)
    if '--check-candidate' in sys.argv and failed:
        sys.exit(1)


if __name__=='__main__':
    main()
