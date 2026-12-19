import unittest
from verify import overlap, here, lines, trace, analyze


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


    def test_reordered_query(self):
        self.t[50]=8
        with self.assertRaisesRegex(ValueError,'statement order'):
            trace(self.t)

    def test_wrong_step_total(self):
        self.t[51]+=1
        with self.assertRaisesRegex(ValueError,'step partition'):
            trace(self.t)

    def test_step_wait_outside_handler(self):
        self.t[53]=self.t[12]+1
        with self.assertRaisesRegex(ValueError,'nested wait'):
            trace(self.t)

    def test_extra_preemption(self):
        self.t[54]=self.t[48]+1
        with self.assertRaisesRegex(ValueError,'nested forced'):
            trace(self.t)

    def test_missing_ready_station(self):
        self.rows[0]['probe']['startup'].pop()
        with self.assertRaisesRegex(ValueError,'ready pair'):
            analyze(self.rows)

    def test_early_first_request(self):
        self.rows[0]['probe']['first_start']=0
        with self.assertRaisesRegex(ValueError,'startup overlap'):
            analyze(self.rows)

    def test_readiness_is_cold(self):
        t=self.rows[0]['probe']['startup'][0]['trace']
        self.assertEqual(trace(t,True)['prepares'],5)
        with self.assertRaisesRegex(ValueError,'prepare count'):
            trace(t)


    def test_overlap_bound(self):
        p=self.rows[0]['probe']
        a=p['startup'][0]
        t=a['trace']
        t[5:7]=[10,110]
        t[122]=80
        for left,right,expected in [(1,5,0),(30,90,40),(1,120,80)]:
            p['init'][1][:2]=[a['start']+left,a['start']+right]
            self.assertEqual(overlap(p)['registry_overlap_min_ns'],expected)

    def test_missing_reset(self):
        self.t[134]-=1
        with self.assertRaisesRegex(ValueError,'cursor counts'):
            trace(self.t)

    def test_value_cost_outside_usage(self):
        self.t[150]=self.t[34]+1
        with self.assertRaisesRegex(ValueError,'cursor partition'):
            trace(self.t)

    def test_missing_hold(self):
        self.t[113]=0
        with self.assertRaisesRegex(ValueError,'lock sample'):
            trace(self.t)

    def test_counts_outside_status(self):
        self.t[117]=self.t[113]+1
        with self.assertRaisesRegex(ValueError,'head locks'):
            trace(self.t)

    def test_parts_outside_usage(self):
        self.t[121]=self.t[34]+1
        with self.assertRaisesRegex(ValueError,'usage locks'):
            trace(self.t)

    def test_impossible_wait(self):
        self.t[112]=self.t[12]+1
        with self.assertRaisesRegex(ValueError,'lock wait'):
            trace(self.t)

    def test_missing_engine(self):
        self.rows[0]['probe']['init'].pop()
        with self.assertRaisesRegex(ValueError,'engine count'):
            analyze(self.rows)

    def test_engine_order(self):
        p=self.rows[0]['probe']
        p['init'].reverse()
        with self.assertRaisesRegex(ValueError,'engine order'):
            analyze(self.rows)

    def test_late_engine(self):
        p=self.rows[0]['probe']
        p['init'][1][1]=p['first_start']
        with self.assertRaisesRegex(ValueError,'engine after accept'):
            analyze(self.rows)


if __name__=='__main__':
    unittest.main()
