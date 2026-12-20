"""Exercise both worker comparisons on synthetic records, never hardware receipts."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import compare


def main(workloads):
    plan = compare.plans(workloads)
    tasks = dict(plan['peak'])
    smoke = compare.PINS['short']['smoke']['task']
    tasks[smoke] = plan['short'][smoke]
    sys.path.insert(0, str(workloads / 'modem-110-short'))
    from test_verify_task import good, Attempt
    here = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as tmp:
        arm, a, b = (Path(tmp) / n for n in ['arm', 'a', 'b'])
        for root, arch in [(arm, 'aarch64'), (a, 'x86_64'), (b, 'x86_64')]:
            for key in tasks:
                group, row, _ = key.split('/')
                dest = root / key
                dest.parent.mkdir(parents=True, exist_ok=True)
                if group == 'selfcheck':
                    dest.mkdir()
                    (dest / 'exit').write_text('0')
                    lines = (here / 'local-selfcheck.txt').read_text().splitlines()[:-1]
                    lines[-1] = f'PASS serial-iq ({arch})'
                    lines.append(f'selfcheck OK numpy=2.1.3 machine={arch} python=3.12')
                    (dest / 'runner.log').write_text('\n'.join(lines))
                    continue
                r = good(group, row)
                r['run_time']['host_type'] = {'machine': arch}
                r['run_time']['memory']['limit_mb'] = 448 if group == 'smoke' else 480
                Attempt(tmp, group, r).dir.rename(dest)
        args = [sys.executable, '-B', str(here / 'compare.py'), str(workloads),
                str(arm), '--workers', str(a), str(b)]
        def verify(expected, between=None):
            run = subprocess.run(args, text=True, capture_output=True)
            compare.require(run.returncode == int(any(expected)), run.stderr)
            report = json.loads(run.stdout)
            compare.require(report['different_tasks_per_worker'] == expected, run.stdout)
            compare.require(report['differences_between_workers'] == (between or {}), run.stdout)
            compare.require(report['differences_from_pi'] == [
                {smoke: ['received_sha256']} if count else {} for count in expected], run.stdout)
            left, right = report['worker_decoded_sha256']
            compare.require((left != right) == bool(between), run.stdout)
        verify([0, 0])
        # The peak job runs before the main smoke is available.
        from shutil import copytree
        peak = Path(tmp) / 'peak'
        for task in plan['peak']:
            copytree(arm / task, peak / task)
        result = subprocess.run([sys.executable, '-B', str(here / 'compare.py'),
                                 str(workloads), str(peak), '--peak'],
                                text=True, capture_output=True, check=True)
        report = json.loads(result.stdout)
        compare.require(report['verified_modem_tasks'] == 4, 'expected four modem records')
        compare.require(report['groups']['knownbad']['passed'] == 2, 'missing stepped controls')
        compare.require(set(report['manifest_sha256']) == {'peak'}, 'unexpected manifest')
        file, = (b / smoke / 'records').glob('*.json')
        data = json.loads(file.read_text())
        data['received_sha256'] = 'c'*64
        file.write_text(json.dumps(data))
        changed = {smoke: ['received_sha256']}
        verify([0, 1], changed)
        other, = (a / smoke / 'records').glob('*.json')
        other.write_text(file.read_text())
        verify([1, 1])
        data['received_sha256'] = 'd'*64
        other.write_text(json.dumps(data))
        verify([1, 1], changed)
        for root in (a, b):
            (root / smoke).rename(Path(tmp) / ('excluded-' + root.name))
        args[-4:-2] = [str(peak), '--peak-workers']
        verify([0, 0])
        print('synthetic pairwise agreement, shared and distinct mismatches, peak-only comparison passed')


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
