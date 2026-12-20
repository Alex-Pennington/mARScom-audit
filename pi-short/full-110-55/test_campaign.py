"""Run the entire primary task list on synthetic checker fixtures. No cluster access."""
from pathlib import Path
import sys
import tempfile

import compare


def main(workloads):
    tasks = compare.plans(workloads)['short']
    sys.path.insert(0, str(workloads / 'modem-110-short'))
    from test_verify_task import good, Attempt
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for key in tasks:
            group, row, _ = key.split('/')
            record = good(group, row)
            record['run_time']['host_type'] = {'machine': 'aarch64'}
            if group == 'knownbad':
                pc = record['precheck']
                snr = pc['snr_row_db']
                sync = record['kind'] == 'sync'
                used = -10 if sync or snr >= 40 else snr - 10
                pc.update(snr_used_db=used, offset_db=snr-used)
                pc['steps'][0].update(snr_db=used, offset_db=snr-used)
                record['channel']['snr_db'] = used
                if sync:
                    record['receiver'].update(acquired=False, eom=False)
            dest = root / key
            dest.parent.mkdir(parents=True, exist_ok=True)
            Attempt(tmp, group, record).dir.rename(dest)
        outputs = compare.collect(workloads, tasks, root, 'aarch64', campaign=True)
        compare.require(len(outputs) == 274, 'incomplete campaign')
        print('274 synthetic attempts accepted')
        (root / key / 'exit').unlink()
        try:
            compare.collect(workloads, tasks, root, 'aarch64', campaign=True)
        except ValueError as e:
            compare.require('missing or extra' in str(e), str(e))
            print('missing attempt rejected')
        else:
            raise AssertionError('accepted incomplete campaign')


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
