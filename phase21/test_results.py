import unittest
from results import E, diagnostic, hashes, lines, status, timing, delivery


class Results(unittest.TestCase):
    def test_status_rejects_mix_and_truncation(self):
        rows = lines(E/'busy.jsonl')
        ids = hashes(rows,timing.ORDER*3)
        with self.assertRaises(ValueError):
            status(rows,dict(ids,prior=ids['candidate']))
        rows[2]['ms'].pop()
        with self.assertRaisesRegex(ValueError,'invalid status'):
            status(rows,ids)

    def test_missing_writer(self):
        rows = lines(E/'shared.jsonl')
        rows[0]['group_syncs']=0
        with self.assertRaisesRegex(ValueError,'load'):
            delivery(rows)

    def test_missing_poll(self):
        rows = lines(E/'stress.jsonl')
        rows[0]['polls'].pop()
        with self.assertRaisesRegex(ValueError,'unmatched'):
            diagnostic(rows)

    def test_reversed_variants(self):
        rows = lines(E/'trace.jsonl')
        rows[0],rows[1]=rows[1],rows[0]
        with self.assertRaisesRegex(ValueError,'order'):
            diagnostic(rows)


if __name__=='__main__':
    unittest.main()
