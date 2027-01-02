"""Inject a failed dispatch event only into a disposable loopback pair."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pairs


class Dispatch(unittest.TestCase):
    def wait_for(self, probe):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                if probe():
                    return
            except ConnectionRefusedError:
                pass
            time.sleep(.01)
        self.fail('condition not reached within five seconds')

    def test_event_failure_rolls_back_before_handoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp)/'log'
            port = pairs.ports()
            args = [root/'bP/appliance-core', '--loopback-pair', 'A,B', '--loopback-bps', '0',
                    '--db-dir', tmp, '--api-port', str(port), '--tx-gap', '0', '--services-dir',
                    root/'P/src/appliance-core/tests/fixtures/services', '--services-unlocked',
                    '--rx-service', 'mars']
            with log.open('w') as stderr:
                process = subprocess.Popen(args, cwd=tmp, stderr=stderr, stdout=subprocess.DEVNULL,
                                           env=dict(PATH=os.environ['PATH'], HOME=tmp))
                try:
                    for p in (port, port+1):
                        self.wait_for(lambda: pairs.call(p, cmd='status')['modem_ready'])
                        pairs.release(p)
                    with closing(sqlite3.connect(Path(tmp)/'A.db', isolation_level=None)) as db:
                        db.execute("""CREATE TRIGGER reject_attempt BEFORE INSERT ON events
                                   WHEN NEW.text LIKE 'sending, attempt %'
                                   BEGIN SELECT RAISE(ABORT, 'dispatch fault'); END""")
                        msg = pairs.call(port, **pairs.request, prec='O')
                        self.assertTrue(msg['ok'], msg)
                        self.wait_for(lambda: 'dispatch fault' in log.read_text())
                        def state():
                            return db.execute('SELECT state,attempts,sends FROM messages WHERE id=?',
                                              (msg['id'],)).fetchone()
                        self.assertEqual(state(), ('queued', 0, 0))
                        self.assertFalse(pairs.call(port+1, cmd='get', id=msg['id']).get('messages'))
                        db.execute('DROP TRIGGER reject_attempt')
                        self.wait_for(lambda: state() == ('acked', 1, 1))
                        self.assertEqual(db.execute("SELECT count(*) FROM events WHERE msg_id=? "
                                                    "AND text LIKE 'sending, attempt %'",
                                                    (msg['id'],)).fetchone(), (1,))
                finally:
                    pairs.stop(process)


if __name__ == '__main__':
    root = Path(sys.argv.pop()).resolve()
    unittest.main()
