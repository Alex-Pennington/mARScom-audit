import json
from pathlib import Path
import tempfile
import unittest
from copy import deepcopy

import compare


class Evidence(unittest.TestCase):
    def setUp(self):
        self.ref = {'row': dict(received_sha256='a'*64, data_sha256='b'*64, bit_errors=3,
                                result='fail', precheck={'steps': [10, 20]})}

    def test_equal(self):
        self.assertEqual(compare.compare(self.ref, deepcopy(self.ref)), {})

    def test_each_difference(self):
        for key in self.ref['row']:
            with self.subTest(field=key):
                altered = deepcopy(self.ref)
                altered['row'][key] = None
                self.assertEqual(compare.compare(self.ref, altered), {'row': [key]})

    def test_missing(self):
        for other in [{}, {'unrelated': {}}]:
            with self.assertRaises(ValueError):
                compare.compare(self.ref, other)

    def test_log(self):
        log = Path(__file__).with_name('local-selfcheck.txt')
        compare.check_vectors(log, 'x86_64')
        with self.assertRaises(ValueError):
            compare.check_vectors(log, 'aarch64')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'log'
            text = log.read_text()
            for altered in [text.split('\n', 1)[1], 'FAIL test\n'+text,
                            text.replace('2.1.3 ', '2.2.0 '), text.replace('PASS', 'SKIP', 1)]:
                path.write_text(altered)
                with self.assertRaises(ValueError):
                    compare.check_vectors(path, 'x86_64')

    def test_expected_control_is_not_an_exploratory_failure(self):
        result = compare.summary({'knownbad/x/d1c1': {'result': 'fail'},
                                  'short/x/d1c1': {'result': 'fail'},
                                  'short/y/d1c1': {'result': 'pass'}})
        self.assertEqual(result['exploratory_failures'], 1)
        self.assertEqual(result['groups']['knownbad']['passed'], 1)
        self.assertEqual(result['groups']['short'], dict(tasks=2, passed=1, failed=1))

    def test_hash(self):
        path = Path(__file__).with_name('pins.json')
        with self.assertRaises(ValueError):
            compare.checked(path, '0'*64)


if __name__ == '__main__':
    unittest.main()
