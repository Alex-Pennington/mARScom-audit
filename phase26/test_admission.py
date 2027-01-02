"""Validate durable admission failure and restart on two disposable files."""
from contextlib import closing, contextmanager
from pathlib import Path
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pairs


@contextmanager
def station(tmp):
    port=pairs.ports()
    args=[root/'bP/appliance-core','--loopback-pair','A,B','--loopback-bps','0',
          '--db-dir',tmp,'--api-port',str(port),'--tx-gap','0','--services-dir',
          root/'P/src/appliance-core/tests/fixtures/services','--services-unlocked','--rx-service','mars']
    p=subprocess.Popen(args,cwd=tmp,stdout=subprocess.DEVNULL,env=dict(PATH=os.environ['PATH'],HOME=tmp))
    try:
        for target in (port,port+1):
            for _ in range(200):
                try:
                    if pairs.call(target,cmd='status')['modem_ready']:
                        break
                except OSError:
                    pass
                time.sleep(.025)
            else:
                raise RuntimeError('station unavailable')
            pairs.release(target)
        yield port
    finally:
        pairs.stop(p)


class Admission(unittest.TestCase):
    def test_rollback_and_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            with station(tmp) as port, closing(sqlite3.connect(path/'A.db',isolation_level=None)) as db:
                for name in 'AB':
                    with closing(sqlite3.connect(path/(name+'.db'))) as check:
                        objects=set(check.execute("SELECT name FROM sqlite_master WHERE name LIKE 'inbox_%'"))
                        self.assertTrue({(x,) for x in ('inbox_flags','inbox_purge','inbox_receipts',
                                                       'inbox_receipts_msg')}<=objects)
                def counters():
                    return db.execute("SELECT key,value FROM meta WHERE key='seq' OR key LIKE 'counter:%' "
                                      "ORDER BY key").fetchall()
                before=counters()
                db.execute("""CREATE TRIGGER fail_send BEFORE INSERT ON messages WHEN NEW.direction='out'
                              BEGIN SELECT RAISE(ABORT,'admission fault'); END""")
                bad=pairs.call(port,**pairs.request,prec='O')
                self.assertFalse(bad['ok'])
                self.assertIn('admission fault',bad['error'])
                self.assertEqual(before,counters())
                self.assertEqual(db.execute('SELECT count(*) FROM messages').fetchone(),(0,))
                db.execute('DROP TRIGGER fail_send')
                ok=pairs.call(port,**pairs.request,prec='O')
                self.assertTrue(ok['ok'],ok)
                self.assertEqual(ok['id'],'A-1')
                for _ in range(200):
                    r=pairs.call(port+1,cmd='get',id=ok['id'])
                    if r.get('messages'):
                        self.assertEqual(r['inbox'][0]['id'],ok['id'])
                        break
                    time.sleep(.005)
                else:
                    self.fail('receiver never observed commit')
                db.execute("INSERT INTO inbox_flags(msg_id,tag) VALUES('legacy','keep')")
                after=counters()
                self.assertEqual(dict(after).get('seq'),1)
            with station(tmp), closing(sqlite3.connect(path/'A.db')) as db:
                self.assertEqual(counters(),after)
                self.assertEqual(db.execute("SELECT tag FROM inbox_flags WHERE msg_id='legacy'").fetchone(),('keep',))


if __name__=='__main__':
    root=Path(sys.argv.pop()).resolve()
    unittest.main()
