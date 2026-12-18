import unittest
from analyze import ROOT, decode, groups, interval, lines, polls, status_report


class Trace(unittest.TestCase):
    def test_overlaps_are_not_added(self):
        call = ['get',0,10,15,100,8,20,25,30,70,10,8,5,20,15,1,2,1]
        v = interval([call],[(None,35,15,0),(None,40,15,0)])
        self.assertEqual(v['sync_any'],20/1e6)
        self.assertEqual(v['dispatch'],0)
        self.assertAlmostEqual(v['elapsed'],sum(v[k] for k in
            ['between','connect','dispatch','startup','read','handler','response']))

    def test_reject_mismatched_poll(self):
        r = lines(ROOT/'evidence/concurrent.jsonl')[0]
        r['deliveries'][0][3] += 1
        with self.assertRaisesRegex(ValueError,'poll boundary'):
            list(decode(r))

    def test_reject_missing_sleep(self):
        rows = lines(ROOT/'evidence/polls.jsonl')
        next(r for r in rows if r['polls'])['polls'].pop()
        with self.assertRaisesRegex(ValueError,'poll sleeps'):
            polls(rows)

    def test_reject_missing_send_flush(self):
        r = lines(ROOT/'evidence/concurrent.jsonl')[0]
        r['calls'][100][-1] = 0
        with self.assertRaisesRegex(ValueError,'durable send'):
            list(decode(r))

    def test_status_order_and_binary(self):
        rows = lines(ROOT/'evidence/status-busy.jsonl')
        with self.assertRaises(ValueError):
            groups(rows,'wrong',True)
        rows[0]['reuse']=True
        with self.assertRaisesRegex(ValueError,'reuse order'):
            status_report(rows,rows[0]['binary'])


if __name__ == '__main__':
    unittest.main()
