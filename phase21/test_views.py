"""Exercise concurrent reads against a disposable instant loopback pair."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import threading
import time
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pairs


def release(case, port):
    """Each start of the core is in EMCON: its release is a question and then a yes
    (apps appliance/docs/api.md, "emcon")."""
    asked = pairs.call(port, cmd='emcon', on='N')
    case.assertTrue(asked['ok'], asked)
    case.assertIs(asked['released'], False, asked)
    done = pairs.call(port, cmd='emcon', on='N', prepare_id=asked['prepare_id'], confirm='Y')
    case.assertTrue(done['ok'], done)
    case.assertIs(done['emcon'], False, done)


class Views(unittest.TestCase):
    def test_parallel_waiters_only_get_their_own_committed_message(self):
        with pairs.stations(root,None,False) as a, ThreadPoolExecutor(max_workers=8) as executor:
            release(self,a+1)
            self.assertTrue(pairs.call(a,cmd='emcon',on='Y')['ok'])
            messages = [pairs.call(a,**dict(pairs.request,text=f'SYNTHETIC VIEW {i}',prec='O'))
                        for i in range(4)]
            self.assertTrue(all(m['ok'] for m in messages))
            self.assertEqual(len(set(m['id'] for m in messages)),4)
            barrier = threading.Barrier(9,timeout=5)

            def read(msg):
                def get():
                    return pairs.call(a+1,cmd='get',id=msg['id'])
                self.assertFalse(get()['ok'])
                barrier.wait()
                until = time.monotonic()+10
                while time.monotonic()<until:
                    reply = get()
                    if reply['ok']:
                        self.assertEqual(reply['messages'][0]['id'],msg['id'])
                        self.assertEqual(reply['messages'][0]['body'],msg['message'])
                        self.assertEqual(reply['inbox'][0]['id'],msg['id'])
                        self.assertEqual(reply['messages'][0]['state'],'received')
                        self.assertEqual(reply['messages'][0]['receipt_for'],'')
                        self.assertIn('reception',reply)
                        return
                    time.sleep(.002)
                self.fail('message did not arrive')

            futures = [executor.submit(read,m) for m in messages*2]
            barrier.wait()
            release(self,a)
            for f in futures:
                f.result()
            self.assertFalse(pairs.call(a+1,cmd='get',id='NEVER-SENT')['ok'])


if __name__=='__main__':
    root=Path(sys.argv.pop()).resolve()
    unittest.main()
