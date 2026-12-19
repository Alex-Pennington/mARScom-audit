import unittest
from verify import matched, analyze, here, history, limit, lines, spikes


from qualify import check


class Individual(unittest.TestCase):
    def setUp(self):
        self.rows = lines(here/'evidence/local.jsonl')

    def test_counter_alignment(self):
        sample = lines(here/'evidence/split/local.jsonl')
        sample[1]['client_counters'].pop()
        with self.assertRaisesRegex(ValueError,'missing counters'):
            matched(sample)

    def test_server_mask(self):
        sample = lines(here/'evidence/split/local.jsonl')
        sample[1]['server'] = [2]
        with self.assertRaisesRegex(ValueError,'server mask'):
            matched(sample)

    def test_qualification_detects_one_above_reference(self):
        group = lines(here/'evidence/dual/hosted.jsonl')
        self.assertEqual(check(group,'dual'),(0,[]))
        group[0]['status'][99] = limit + 0.001
        batch, slow = check(group,'dual')
        self.assertEqual(batch,0)
        self.assertEqual([(x['batch'],x['trial']) for x in slow], [(1,100)])

    def test_original(self):
        self.assertEqual({h:len(r) for h,r in history().items()},
                         {'local':16, 'hosted':3, 'repeat':7})

    def test_single_call_even_when_gate_passes(self):
        row = self.rows[1]
        row['status'] = [limit]*100
        self.assertEqual(spikes([row]), [])
        row['status'][34] = limit+1
        self.assertEqual(spikes([row])[0]['trial'], 35)
        result, detail = analyze(self.rows)
        self.assertEqual(result['separate']['release']['status_p95_ms']['values'][0],limit)
        self.assertEqual(detail['separate']['release'][0]['trial'],35)

    def test_missing_or_swapped(self):
        with self.assertRaisesRegex(ValueError,'order'):
            analyze(self.rows[:-1])
        self.rows[1]['cpus'] = [0,1]
        with self.assertRaisesRegex(ValueError,'order'):
            analyze(self.rows)

    def test_mixed_release(self):
        self.rows[1]['binary'] = '00'*32
        with self.assertRaisesRegex(ValueError,'binary'):
            analyze(self.rows)

    def test_writer_stays_on_original_cpu(self):
        self.rows[1]['writers'][1]['cpu'] = 2
        with self.assertRaisesRegex(ValueError,'policy'):
            analyze(self.rows)

    def test_no_pacing(self):
        self.rows[0]['min_pauses'] = [100,100]
        with self.assertRaisesRegex(ValueError,'paced writer'):
            analyze(self.rows)

    def test_incomplete_probe(self):
        self.rows[0]['probe']['calls'].pop()
        with self.assertRaisesRegex(ValueError,'probe count'):
            analyze(self.rows)

    def test_stalled_writer(self):
        self.rows[1]['probe']['growth'][0] = 0
        with self.assertRaisesRegex(ValueError,'progress'):
            analyze(self.rows)


if __name__ == '__main__':
    unittest.main()
