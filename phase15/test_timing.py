import copy
import unittest
from contextlib import redirect_stdout
from io import StringIO

from timing import evaluate, ORDER, STAGES


class Gates(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(variant=v, binary=('aa' if v == 'prior' else 'bb') * 32,
                          ms={s: [float(i+1)]*100 for i, s in enumerate(STAGES)})
                     for v in ORDER for _ in range(3)]

    def test_nearest_rank(self):
        self.rows[3]['ms']['frame_ack'][1] = 100
        with redirect_stdout(StringIO()):
            self.assertEqual(evaluate(self.rows)['candidate', 'frame_ack'][0], 3)

    def test_independent_limits(self):
        for i, value in enumerate((10, 21, 28)):
            rows = copy.deepcopy(self.rows)
            for stage in STAGES[i:]:
                for index in (1, 5):
                    rows[4]['ms'][stage][index] = value
            with self.subTest(stage=STAGES[i]), redirect_stdout(StringIO()):
                with self.assertRaisesRegex(ValueError, 'timing review'):
                    evaluate(rows)

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            evaluate(self.rows[:-1])
        self.rows[1]['ms']['inbox'].pop()
        with self.assertRaises(ValueError):
            evaluate(self.rows)

    def test_order(self):
        self.rows[2]['ms']['frame_ack'][0] = 0.1
        with self.assertRaises(ValueError):
            evaluate(self.rows)


if __name__ == '__main__':
    unittest.main()
