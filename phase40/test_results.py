import unittest
from verify import here, lines, trace, analyze


class Attribution(unittest.TestCase):
    def setUp(self):
        self.rows=lines(here/'evidence/local.jsonl')
        self.t=self.rows[0]['probe']['calls'][0]

    def test_partition(self):
        r=trace(self.t)
        self.assertEqual(r['non_sql_wall']+r['step_wall']+r['prepare_wall'],self.t[6]-self.t[5])
        self.assertEqual(r['client_to_poll_return']+r['poll_to_accept'],self.t[4])

    def test_unexpected_prepare(self):
        self.t[15]=1
        with self.assertRaisesRegex(ValueError,"prepare count"):
            trace(self.t)

    def test_missing_step(self):
        self.t[23]-=1
        with self.assertRaisesRegex(ValueError,"query telemetry"):
            trace(self.t)

    def test_missing_counter(self):
        with self.assertRaisesRegex(ValueError,'shape'):
            trace(self.t[:-1])

    def test_overlap(self):
        self.t[17]=self.t[13]+1
        with self.assertRaisesRegex(ValueError,'bucket'):
            trace(self.t)

    def test_order(self):
        self.t[9]=self.t[4]+1
        with self.assertRaisesRegex(ValueError,'ordering'):
            trace(self.t)

    def test_partition_drift(self):
        self.t[13]+=1
        with self.assertRaisesRegex(ValueError,'partition'):
            trace(self.t)

    def test_bad_counter(self):
        self.t[11]=-1
        with self.assertRaisesRegex(ValueError,'shape'):
            trace(self.t)

    def test_missing_trace(self):
        self.rows[0]['probe']['calls'].pop()
        with self.assertRaisesRegex(ValueError,'trace count'):
            analyze(self.rows)


if __name__=='__main__':
    unittest.main()
