import fcntl
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

import shared
import window


class Capacity(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.readings = iter([])

    def pause(self, seconds):
        self.now += seconds

    def simulate(self, readings, reserve=2):
        seq = iter(dict(usage_usec=u, nr_throttled=t) for u, t in readings)
        with patch.object(window.Path, 'read_text', return_value='400000 100000'), \
                patch.object(window.os, 'sched_getaffinity', return_value=set(range(5))):
            return window.admit(len(readings)//2, lambda: next(seq), lambda: self.now, self.pause, reserve=reserve)

    def test_defer_throttled_and_full(self):
        r = self.simulate([(0,0),(100,1),(100,1),(3000100,1),(3000100,1),(4000100,1)])
        self.assertEqual(r['waited_s'], 3)

    def test_storage_counts_the_competing_cpu(self):
        series = [(0,0),(1500000,0),(1500000,0),(2000000,0)]
        self.assertEqual(self.simulate(series)['waited_s'], 1)
        self.assertEqual(self.simulate(series, reserve=3)['waited_s'], 2)

    def test_timeout(self):
        with self.assertRaises(TimeoutError):
            self.simulate([(0,0),(100,1)])

    def test_only_busy_jobs_share_the_directory(self):
        with tempfile.TemporaryDirectory() as d, patch.object(window, 'admit', return_value={}):
            def check_lock(args):
                other = os.open(d, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    if args[0] == 'busy':
                        fcntl.flock(other, fcntl.LOCK_SH | fcntl.LOCK_NB)
                    else:
                        with self.assertRaises(BlockingIOError):
                            fcntl.flock(other, fcntl.LOCK_SH | fcntl.LOCK_NB)
                finally:
                    os.close(other)
                return 0

            with patch.object(window.subprocess, 'call', side_effect=check_lock):
                for mode in ('busy', 'storage', 'time'):
                    self.assertEqual(window.run(d, mode, [mode]), 0)

    def test_failure_propagates_once(self):
        with tempfile.TemporaryDirectory() as d, patch.object(window, 'admit', return_value={}), \
                patch.object(window.subprocess, 'call', return_value=7) as run:
            self.assertEqual(window.run(d, 'time', [sys.executable]), 7)
            run.assert_called_once()

    def test_load_required(self):
        for counts in [[0]*3, [1,1,2], [None]*3]:
            with self.assertRaisesRegex(ValueError, 'load record'):
                shared.evaluate([dict(group_syncs=c) for c in counts])


if __name__ == '__main__':
    unittest.main()
