"""Compare release gates with an independent size-matched TCP control."""
from pathlib import Path
import sys
import json

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from phase46.verify import hosts, lines, release, require, misses, limit, stats


def sample(p):
    require(p['cpus']==[2,3],'control placement')
    require(type(p['bytes']) is int and 0<p['bytes']<65536,'response size')
    require(len(p['steal'])==2 and all(type(t) is int and t>=0 for t in p['steal'])
            and type(p['hz']) is int and p['hz']>0,'steal counters')
    require(len(p['ns'])==100 and all(type(t) is int and t>0 for t in p['ns']),'control calls')


def report(host,rows):
    scores,ledger=release(host,rows)
    for row in rows:
        sample(row['probe'])
    require(len({(r['probe']['bytes'],r['probe']['hz']) for r in rows})==1,'mixed control')
    if host=='local':
        prior=lines(here.parent/'phase46reads/evidence/local.jsonl')[0]
        require(prior['binary']==rows[0]['binary'],'changed release')
    result={}
    for mode,score in scores.items():
        group=[r['probe'] for r in rows if r['probe']['mode']==mode]
        first=[p['ns'][0] for p in group]
        rest=[t for p in group for t in p['ns'][1:]]
        slow=[dict(batch=i,position=j,ns=t,window_ticks=p['steal'])
              for i,p in enumerate(group,1) for j,t in enumerate(p['ns'],1) if t>round(limit*1e6)]
        result[mode]=dict(release=score,batch_misses=misses(scores)[mode],first=stats(first),
                          later=stats(rest),slow=slow,later_slow=sum(x['position']>1 for x in slow))
    return dict(scores=result,delivery=ledger)


def main():
    e=here/'evidence'
    results={h:report(h,lines(e/(h+'.jsonl'))) for h in hosts}
    encoded=json.dumps(results,sort_keys=True,indent=2,allow_nan=False)+'\n'
    out=e/'results.json'
    if '--write' in sys.argv:
        out.write_text(encoded)
    require(out.read_text()==encoded,'stale evidence')
    failures=0
    for h,res in results.items():
        for mode,r in res['scores'].items():
            s=r['release']
            print(h,mode,'batch misses',r['batch_misses'],'status misses',s['slow_calls'],
                  'peak ms',s['peak_status_ms'],'control misses after first',r['later_slow'],
                  'control peak after first ms',r['later']['peak']/1e6)
            failures+=s['slow_calls']+r['batch_misses']
    print('Release qualification','FAIL' if failures else 'PASS')
    if failures and '--strict' in sys.argv:
        sys.exit(1)


if __name__=='__main__':
    main()
