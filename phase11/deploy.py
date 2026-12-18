"""Use a private process tree for fake deployment checks. No host process inspection."""
from pathlib import Path
import sys
import tempfile
import unittest

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root/'tests'))
import test_deploy_station as suite

with tempfile.TemporaryDirectory() as proc:
    # Individual process-identity tests install their own populated PROC fixture.
    suite.ds.PROC = proc
    result = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromModule(suite))
    if result.testsRun != 171 or result.skipped or not result.wasSuccessful():
        raise SystemExit(1)
