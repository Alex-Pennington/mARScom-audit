"""Recheck every synthetic trace, release gate and binary link in this archive."""
from pathlib import Path
import gzip
import hashlib
import json
import tempfile
from review import review, require
from confirm import summarize

here = Path(__file__).resolve().parent
e = here/'evidence'


def verify():
    for entry in (e/'SHA256SUMS').read_text().splitlines():
        digest, name = entry.split()
        require(hashlib.sha256((e/name).read_bytes()).hexdigest()==digest,'hash: '+name)
    for policy, traces in [('default',['trace']), ('idle',['trace','repeat'])]:
        folder = e/policy
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            (root/'replay').symlink_to(e/'replay')
            (root/'release.jsonl').symlink_to(folder/'release.jsonl')
            release = summarize(root, policy=='idle')
        require(release==json.loads((folder/'release.json').read_text()),'release')
        for name in traces:
            with gzip.open(folder/(name+'.jsonl.gz'),'rt') as f:
                rows = [json.loads(line) for line in f]
            result = review(rows)
            require(result['binary']==release['binary'] and result['writer_io']==policy, 'mix')
            require(result==json.loads((folder/(name+'.json')).read_text()), 'diagnostic')
        print(policy, 'evidence verified, qualification', 'PASS' if release['passed'] else 'FAIL')


if __name__=='__main__':
    verify()
