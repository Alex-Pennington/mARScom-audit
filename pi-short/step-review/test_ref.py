"""Run 91-row checker challenges without modifying the cluster workload."""
from pathlib import Path
import json
import sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from step_check import check_steps
import matrix


def main(job,source):
    sys.path.insert(0,str(job))
    import verify_task as v
    table={r['id']:r for f in (source/'conformance/tables').glob('110?.json')
           for r in json.loads(f.read_text())['rows']}
    original=v.verify

    def reference(group,row,d,c,attempt):
        if group!='knownbad':
            return original(group,row,d,c,attempt)
        record,code=v.read_attempt(attempt,group,row,d,c)
        try:
            if code!=0:
                raise ValueError('exit')
            check_steps(json.loads(record.read_text()),table[row])
        except (KeyError,TypeError,ValueError) as exc:
            raise v.Reject(str(exc))

    with patch.object(v,'verify',reference):
        return matrix.main(job,source)


if __name__=='__main__':
    sys.exit(main(*[Path(p).resolve() for p in sys.argv[1:]]))
