"""Score the write optimization with the original Phase 46 gates and trace checks."""
from pathlib import Path
import json
import sys
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase46.verify import (hosts, lines, release, require, replay_report, analyze,
                            summary, verify, misses, limit)


def history():
    previous=here.parent/'phase46reads/evidence'
    failures=[]
    for host in hosts:
        _,ledger=release(host,lines(previous/(host+'.jsonl')))
        failures.extend(ledger)
    require(len(failures)==7 and failures==json.loads((previous/'delivery.json').read_text()),'prior delivery')
    return failures


def crossover(e,digest):
    prior=here.parent/'phase46reads/evidence/replay/manifest.json'
    hashes={'prior':json.loads(prior.read_text())['binaries']['bP/appliance-core'],'candidate':digest}
    require(len(set(hashes.values()))==2,'same build')
    rows=lines(e/'paired.jsonl')
    require(len(rows)==64,'paired size')
    for i in range(32):
        builds=['prior','candidate'] if (i+i//4)%2==0 else ['candidate','prior']
        for row,build in zip(rows[2*i:2*i+2],builds):
            require(row['probe']['build']==build and row['binary']==hashes[build],'paired order')
    result={}
    for build in hashes:
        a,l=release('local',[r for r in rows if r['probe']['build']==build])
        result[build]=dict(summary=a,delivery=l)
    return result


def main():
    e=here/'evidence'
    digest=json.loads((e/'replay/manifest.json').read_text())['binaries']['bP/appliance-core']
    reports=replay_report(e/'replay',digest,[0,1])
    prior=history()
    comparison=crossover(e,digest)
    data,detail,ledger,profiles={},{},[],{}
    for h in hosts:
        rows=lines(e/(h+'.jsonl'))
        data[h],entries,detail[h]=analyze(h,rows)
        profiles[h]=summary(rows)
        ledger.extend(entries)
        require(h!='local' or rows[0]['binary']==digest,'local release')
    old=json.loads((here.parent/'phase46reads/evidence/profile.json').read_text())
    change={}
    for h in hosts:
        change[h]={}
        for stage in ['enqueue','attempt','rx','ack']:
            change[h][stage]={}
            for metric in ['prepare','step','wal','cpu','total']:
                values=[v[h][stage]['metrics'][metric] for v in (old,profiles)]
                require(all(x['count']==3200 for x in values),'transaction count')
                change[h][stage][metric]=dict(prior=values[0],candidate=values[1])
    for name,obj in [('transactions',change),("comparison",comparison),("profile",profiles),("prior",prior),('delivery',ledger),('replays',reports),('summary',data),('calls',detail)]:
        path=e/(name+'.json')
        payload=json.dumps(obj,indent=2,sort_keys=True,allow_nan=False)+'\n'
        if '--write' in sys.argv:
            path.write_text(payload)
        require(path.read_text()==payload,'stale '+name)
    reviews=verify(e,lambda _:data)
    require(reviews==len(reports)+sum(sum(misses(v).values()) for v in data.values()),'review count')
    print("Targeted read delivery misses",len(prior))
    print('New delivery misses',len(ledger))
    failures={}
    for k in ('control','direct'):
        batch=sum(misses(d)[k] for d in data.values())
        single=sum(d[k]['slow_calls'] for d in data.values())
        print(k,'batch misses',batch,'status calls above',limit,single)
        failures[k]=batch+single
    for build,r in comparison.items():
        a=r['summary']
        for k in ('control','direct'):
            batch=misses(a)[k]
            single=a[k]['slow_calls']
            print('Paired',build,k,'batch misses',batch,'individual status misses',single)
            if build=='candidate':
                failures[k]+=batch+single
    print('Replay reviews',reports)
    failed=bool(reports or failures['direct'])
    print('Individual qualification','FAIL' if failed else 'PASS')
    if '--strict' in sys.argv and (failed or failures['control']):
        sys.exit(1)
    if '--check-candidate' in sys.argv and failed:
        sys.exit(1)


if __name__=='__main__':
    main()
