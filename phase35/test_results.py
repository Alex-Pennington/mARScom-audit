import unittest
from verify import here, history, lines, summarize


class Comparison(unittest.TestCase):
    def setUp(self):
        self.rows = lines(here/'evidence/local.jsonl')

    def test_original_reviews(self):
        self.assertEqual(len(history()), 17)

    def test_missing_or_switched_arm(self):
        with self.assertRaisesRegex(ValueError, 'rotation'):
            summarize(self.rows[:-1])
        self.rows[0], self.rows[1] = self.rows[1], self.rows[0]
        with self.assertRaisesRegex(ValueError, 'rotation'):
            summarize(self.rows)

    def test_require_both_workers(self):
        self.rows[1]['min_pauses'][1] = 0
        with self.assertRaisesRegex(ValueError, 'checkpoints'):
            summarize(self.rows)

    def test_no_cpu_substitution(self):
        self.rows[1]['cpus'] = [0]
        with self.assertRaisesRegex(ValueError, 'foreground'):
            summarize(self.rows)

    def test_same_release(self):
        self.rows[-1]['binary'] = '00'*32
        with self.assertRaisesRegex(ValueError, 'release changed'):
            summarize(self.rows)

    def test_six_slow_calls_fail_p95(self):
        self.rows[1]['status'][-6:] = [20.0]*6
        score = summarize(self.rows)['reserve-paced']['release']['status_p95_ms']
        self.assertGreaterEqual(score['values'][0], 20)
        self.assertLess(score['passed'], 8)


if __name__ == '__main__':
    unittest.main()
