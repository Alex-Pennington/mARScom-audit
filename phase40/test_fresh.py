"""Poll the real API across an external commit and a clock-only expiry."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pairs


class Freshness(unittest.TestCase):
    def test_status(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(tempfile,'tempdir',tmp), \
             pairs.stations(root,None,False) as port, ThreadPoolExecutor(4) as pool:
            db, = Path(tmp).rglob('A.db')

            def poll(target):
                r = pairs.call(target,cmd='status')
                sources = {s['source']:s for s in r['usage']['sources']}
                return (r['on_duty'],r['net'],sources['bbs_auto']['active'],
                        sources['bbs_auto']['used'],sources['parts_resend']['used'],r['usage']['used'])

            empty = ('','',False,0,0,0)
            self.assertEqual(poll(port),empty)
            with closing(sqlite3.connect(db)) as con:
                with con:
                    con.execute("INSERT INTO duty(op,on_at,off_at) VALUES('Alice',1,0)")
                    con.execute("INSERT INTO nets(id,closed_at) VALUES('loop',0)")
                    con.execute("INSERT OR REPLACE INTO bbs_meta VALUES('machine_mode','true')")
                    cutoff = int(time.time()) - 3595
                    con.execute("INSERT INTO bbs_auto VALUES(?,'test','bbs')",(cutoff,))
                    con.execute("INSERT INTO part_asks VALUES('r',1,'A','test','t','sent','part',1,?)",
                                (cutoff,))
                    self.assertEqual(poll(port),empty)
                for result in pool.map(poll,[port]*16):
                    self.assertEqual(result,('Alice','loop',True,1,1,2))
                self.assertEqual(poll(port+1),empty)
                time.sleep(max(0,cutoff+3600.2-time.time()))
                self.assertEqual(poll(port),('Alice','loop',True,0,0,0))
                with con:
                    con.execute("UPDATE duty SET off_at=2")
                    con.execute("UPDATE nets SET closed_at=2")
                    con.execute("UPDATE bbs_meta SET v='false' WHERE k='machine_mode'")
                self.assertEqual(poll(port),empty)


if __name__ == '__main__':
    root = Path(sys.argv.pop()).resolve()
    unittest.main()
