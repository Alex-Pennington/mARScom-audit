"""Black-box integration checks using two disposable instant-loopback stations."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pairs


class QueueTest(unittest.TestCase):
    def setUp(self):
        self.a = self.enterContext(pairs.stations(root, None, False))
        self.b = self.a + 1

    def command(self, cmd, **fields):
        reply = pairs.call(self.a, cmd=cmd, **fields)
        self.assertTrue(reply['ok'], reply)
        return reply

    def send(self, n):
        req = dict(pairs.request, prec='ZOPR'[n % 4], text=f'SYNTHETIC MESSAGE {n}')
        return self.command(**req)

    def state(self, port, msg):
        rows = pairs.call(port, cmd='get', id=msg['id']).get('messages', [])
        if not rows:
            return None
        self.assertEqual(rows[0]['body'], msg['message'])
        return rows[0]['state']

    def delivered(self, messages):
        deadline = time.monotonic() + 10
        for msg in messages:
            while time.monotonic() < deadline and self.state(self.a, msg) != 'acked':
                time.sleep(.005)
            self.assertEqual(self.state(self.a, msg), 'acked')
            self.assertEqual(self.state(self.b, msg), 'received')

    def test_emcon_and_burst(self):
        self.command('emcon', on='Y')
        batch = [self.send(i) for i in range(16)]
        time.sleep(.25)
        for msg in batch:
            self.assertEqual(self.state(self.a, msg), 'queued')
            self.assertIsNone(self.state(self.b, msg))
        self.command('emcon', on='N')
        self.delivered(batch)

    def test_peer_emcon_holds_ack(self):
        self.assertTrue(pairs.call(self.b, cmd='emcon', on='Y')['ok'])
        msg = self.send(4)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and self.state(self.b, msg) != 'received':
            time.sleep(.01)
        self.assertEqual(self.state(self.b, msg), 'received')
        time.sleep(.25)
        self.assertEqual(self.state(self.a, msg), 'sent')
        self.assertTrue(pairs.call(self.b, cmd='emcon', on='N')['ok'])
        self.delivered([msg])

    def test_hold_cancel_requeue(self):
        self.command('emcon', on='Y')
        held, cancelled = self.send(1), self.send(2)
        self.command('hold', id=held['id'])
        self.command('cancel', id=cancelled['id'])
        self.command('emcon', on='N')
        self.delivered([self.send(3)])
        for msg, state in [(held, 'held'), (cancelled, 'cancelled')]:
            self.assertEqual(self.state(self.a, msg), state)
            self.assertIsNone(self.state(self.b, msg))
        self.command('release', id=held['id'])
        self.command('requeue', id=cancelled['id'])
        self.delivered([held, cancelled])


class GapTest(unittest.TestCase):
    def test_explicit_turnaround(self):
        # Instant delivery still owes a configured radio turnaround before the ACK.
        with tempfile.TemporaryDirectory() as db:
            port = pairs.ports()
            args = [root/'bP/appliance-core', '--loopback-pair', 'A,B', '--loopback-bps', '0',
                    '--db-dir', db, '--api-port', str(port), '--tx-gap', '1', '--services-dir',
                    root/'P/src/appliance-core/tests/fixtures/services', '--services-unlocked',
                    '--rx-service', 'mars']
            proc = subprocess.Popen(args, cwd=db, env=dict(PATH=os.environ['PATH'], HOME=db),
                                    stdout=subprocess.DEVNULL)
            try:
                for peer in (port, port+1):
                    for _ in range(100):
                        try:
                            if pairs.call(peer, cmd='status')['modem_ready']:
                                break
                        except OSError:
                            pass
                        time.sleep(.05)
                    else:
                        self.fail('loopback unavailable')
                start = time.monotonic()
                msg = pairs.call(port, **pairs.request, prec='R')
                self.assertTrue(msg['ok'])
                while time.monotonic()-start < 5:
                    row = pairs.call(port, cmd='get', id=msg['id'])['messages'][0]
                    if row['state'] == 'acked':
                        break
                    time.sleep(.01)
                else:
                    self.fail('missing ACK')
                self.assertGreaterEqual(time.monotonic()-start, 1)
            finally:
                pairs.stop(proc)
            self.assertEqual(proc.returncode, 0)


if __name__ == '__main__':
    root = Path(sys.argv.pop()).resolve()
    unittest.main()
