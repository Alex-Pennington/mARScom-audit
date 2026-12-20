"""Check WAL recovery after a disposable writer exits with an uncommitted insert."""
from pathlib import Path
import os
import sqlite3
import subprocess
import sys
import tempfile

writer = """
import os, sqlite3
db = sqlite3.connect("A.db")
if db.execute("PRAGMA journal_mode=WAL").fetchone()!=('wal',):
    raise RuntimeError("WAL unavailable")
db.execute("PRAGMA synchronous=FULL")
db.execute("CREATE TABLE fixture(id INTEGER PRIMARY KEY)")
db.execute("INSERT INTO fixture VALUES(1)")
db.commit()
db.execute("INSERT INTO fixture VALUES(2)")
os._exit(0)
"""


def check(library, stat):
    for reserve in (False, True):
        with tempfile.TemporaryDirectory() as root:
            env = dict(os.environ, LD_PRELOAD=str(library), STAT51=str(stat))
            env.pop('RESERVE51',None)
            if reserve:
                env['RESERVE51'] = '1'
            output = subprocess.run([sys.executable,'-IBc',writer],cwd=root,env=env,
                                    check=True,capture_output=True,text=True)
            samples = [line.split() for line in output.stderr.splitlines() if line.startswith('WAL51 ')]
            if not samples or sum(int(row[3])>0 for row in samples)!=int(reserve):
                raise ValueError('wrong reservation count')
            db = sqlite3.connect(Path(root)/'A.db')
            try:
                if db.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:
                    raise ValueError('integrity check')
                if db.execute('SELECT id FROM fixture').fetchall()!=[(1,)]:
                    raise ValueError('commit or rollback failure')
            finally:
                db.close()
    print('WAL recovery passed in both arms')


if __name__ == '__main__':
    check(*(Path(name).resolve(strict=True) for name in sys.argv[1:]))
