import json
import unittest
from unittest.mock import Mock

from verify import followup, here, lines, history, limit, partition, spikes
from phase38.client import read, STATUS
from phase38.collect import join


class Trace(unittest.TestCase):
    sample = ([1,2],10,14,18,30,35,2)
    server = [1,2,12,16,22,32]

    def test_concurrent_completion(self):
        row, = join([self.sample],[self.server])
        self.assertEqual(row,[4,8,20,25,2,6,12,22,2])
        self.assertEqual(sum(partition(row).values()),25)

    def test_missing_duplicate_wrong_socket_or_time(self):
        for events in ([],[self.server]*2,[[1,3,12,16,22,32]],[[1,2,1,2,3,4]],
                       [[1,2,12,16,31,32]]):
            with self.assertRaises(ValueError):
                join([self.sample],events)

    def test_reuse(self):
        second = ([1,2],40,42,43,48,50,0)
        self.assertEqual(len(join([self.sample,second],[[1,2,41,44,45,46],self.server])),2)

    def test_bad_timeline(self):
        with self.assertRaises(ValueError):
            partition([4,8,20,25,2,6,12,11,2])

    def test_framing(self):
        sock = Mock()
        sock.recv.side_effect = [b'{"ok"',b': true}\n']
        self.assertEqual(json.loads(read(sock)),dict(ok=True))
        self.assertEqual(STATUS,json.dumps(dict(cmd='status')).encode()+b'\n')
        for chunks in ([b'{}',b''],[b'{}\n{}\n'],[b'x'*16384]*64):
            sock.recv.side_effect = chunks
            with self.assertRaises((EOFError,ValueError)):
                read(sock)

    def test_worker_counters(self):
        rows = lines(here/'evidence/wide.jsonl')
        rows[0]['probe']['calls'][0][-1] = -1
        with self.assertRaisesRegex(ValueError,'worker counters'):
            followup(rows)

    def test_followup_mask(self):
        rows = lines(here/'evidence/wide.jsonl')
        rows[1]['cpus'] = [2,3]
        with self.assertRaisesRegex(ValueError,'rotation'):
            followup(rows)

    def test_single(self):
        row = dict(status=[limit]*99+[limit+.001],times=[0,1,2],writers=[],throttles=0)
        self.assertEqual(spikes([row])[0]['trial'],100)
        self.assertEqual(len(history()['local']),4)


if __name__=='__main__':
    unittest.main()
