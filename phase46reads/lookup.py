"""Check freshness and single-message GET cost with unrelated station history."""
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import json
import sqlite3
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pairs
from phase45.verify import stats, require


def check(root):
    with tempfile.TemporaryDirectory() as tmp, patch.object(tempfile,'tempdir',tmp), pairs.stations(root,None,False) as a:
        b=a+1
        sent=pairs.call(a,**pairs.request,prec='O')
        require(sent['ok'],'send')
        key=sent['id']
        def get():
            return pairs.call(b,cmd='get',id=key)
        for _ in range(100):
            if get()['ok'] and pairs.call(a,cmd='get',id=key)['messages'][0]['state']=='acked':
                break
            time.sleep(.01)
        else:
            raise ValueError('delivery')
        db,=Path(tmp).rglob('B.db')
        with closing(sqlite3.connect(db)) as c:
            def find(name):
                return pairs.call(b,cmd='book_get',name=name).get('entries',[])
            require(not find('ZZTEST'),'empty book')
            with c:
                c.executemany("INSERT INTO book(name,kind,call,world) VALUES (?,'station','ZZTEST','mars')",
                              [('ZZ2',),('ZZ1',)])
            require(find('ZZTEST')[0]['name']=='ZZ1','alias ordering')
            with c:
                c.execute("INSERT INTO book(name,kind,call,world) VALUES ('ZZTEST','station','ZZOTHER','mars')")
            require(find('ZZTEST')[0]['name']=='ZZTEST','name precedence')
            with c:
                c.execute("DELETE FROM book WHERE name LIKE 'ZZ%'")
            require(not find('ZZTEST'),'stale alias')
            with c:
                c.execute("INSERT OR REPLACE INTO inbox_flags(msg_id,tag) VALUES (?, 'focus')",(key,))
                c.execute("INSERT INTO bbs_routed(msg_id,rule,state,out_id,due,processed,at) VALUES (?,1,'queued','hop',1,1,1)",(key,))
                c.execute("INSERT INTO out_receipts VALUES ('hop','reply','C',5)")
                c.executemany("INSERT INTO bbs_qsl VALUES (?,?,?)",[(key,'Z',2),(key,'A',1)])
            item=get()['inbox'][0]
            require(item['tag']=='focus' and item['qsl']==['A','Z'] and
                    item['delivery_state']=='next_hop_receipted','target flags or forwarded receipt')
            with c:
                c.execute("DELETE FROM out_receipts WHERE out_id='hop'")
                c.execute("UPDATE inbox_flags SET tag='new' WHERE msg_id=?",(key,))
            reference=get()['inbox'][0]
            require(reference['tag']=='new' and reference['delivery_state']=='forward_queued','stale flags')
            def bench():
                times=[]
                for _ in range(30):
                    start=time.monotonic_ns()
                    result=get()
                    times.append(time.monotonic_ns()-start)
                    require(result['inbox']==[reference] and result['messages'][0]['body']==sent['message'],'metadata drift')
                return stats(times)
            empty=bench()
            with c:
                keys=[('extra'+str(i),) for i in range(5000)]
                c.executemany("INSERT INTO inbox_flags(msg_id,tag) VALUES (?,'noise')",keys)
                c.executemany("INSERT INTO frame_acks(msg_id,state,at) VALUES (?,'sent',1)",keys)
                c.executemany("INSERT INTO bbs_qsl VALUES (?,'Z',2)",keys)
            return dict(small=empty,history=bench())


if __name__=='__main__':
    print(json.dumps(check(Path(sys.argv[1]).resolve())))
