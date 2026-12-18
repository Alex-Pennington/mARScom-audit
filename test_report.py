import unittest
import tempfile
import shutil
from pathlib import Path
from report import stats, verify, HERE, read, verify_link


class Results(unittest.TestCase):
    def test_denominators(self):
        rows = [dict(duration_ms=i, result='pass') for i in range(1,21)]
        self.assertEqual(stats(rows[:3]), [3,0,2,'',1,3])
        rows.append(dict(duration_ms=1000, result='fail'))
        self.assertEqual(stats(rows), [20,1,10.5,19,1,20])
        self.assertEqual(stats(rows[-1:]), [0,1,'','','',''])

    def test_committed_evidence(self):
        self.assertEqual(len(verify(HERE/'baseline')), 117)

    def test_link(self):
        self.assertEqual(len(verify_link(HERE/'link-series',read(HERE/'baseline/manifest.json'))),15)

    def test_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'copy'
            shutil.copytree(HERE/'baseline',path)
            (path/'samples.jsonl').write_text('')
            with self.assertRaisesRegex(ValueError,'hash mismatch'):
                verify(path)


if __name__=='__main__':
    unittest.main()
