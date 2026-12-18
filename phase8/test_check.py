"""Mutation checks for the Phase 8 evidence verifier."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from check import check


class Coverage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'results'
        shutil.copytree(Path(__file__).parent/'results', self.root)

    def reject(self, case, mutate):
        path = self.root/case/'summary.json'
        data = json.loads(path.read_text())
        mutate(data)
        path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            check(self.root)

    def test_archive(self):
        check(self.root)

    def test_missing_receipt(self):
        self.reject('pair', lambda r: r['steps'].pop())

    def test_wrong_service(self):
        self.reject('traffic', lambda r: r['keys'][0].update(service='different'))

    def test_missing_grant(self):
        self.reject('relay', lambda r: r['keys'].pop())

    def test_failed_step(self):
        self.reject('pair', lambda r: r['steps'][4].update(ok=False))

    def test_skipped_walk(self):
        self.reject('pair', lambda r: r.update(passed=1))


if __name__ == '__main__':
    unittest.main()
