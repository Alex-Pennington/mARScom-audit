"""Compare decoded outcomes of preselected attempts. No scheduling or admission decisions."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import yaml

PINS = json.loads(Path(__file__).with_name('pins.json').read_text())
FIELDS = ('record_class', 'row_id', 'seeds', 'channel', 'mode_run', 'bits_sent', 'bit_errors', 'received_sha256',
          'result', 'pass_line', 'alignment', 'precheck')


def require(value, reason):
    if not value:
        raise ValueError(reason)


def checked(path, expected):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, f'pin mismatch: {path}')
    return data


def plans(workloads, peak_only=False):
    short = workloads / 'modem-110-short'
    for name, digest in PINS['files'].items():
        if peak_only and name == "job.yaml":
            continue
        checked(short / name, digest)
    result = {}
    for name in (('peak',) if peak_only else ('short', 'peak')):
        path = workloads / ('modem-110-' + name) / 'job.yaml'
        spec = yaml.safe_load(checked(path, PINS[name]['sha256']))
        result[name] = {t['id']: t for t in spec['tasks']}
        require(len(result[name]) == PINS[name]['tasks'], 'wrong task count')
    return result


def check_vectors(log, arch):
    lines = log.read_text().splitlines()
    expected = ['pcg64-bytes'] + ['resample ' + x for x in
                ('5/1', '1/5', '5/6', '6/5', '1/6', '12/1', '2/1', '10/1')]
    expected.append(f'serial-iq ({arch})')
    require([s[5:] for s in lines if s.startswith('PASS ')] == expected, 'incomplete vector checks')
    require(not any(s.startswith('FAIL') for s in lines), 'failed vector')
    require(lines[-1].startswith(f'selfcheck OK numpy=2.1.3 machine={arch} '), 'wrong runtime')


def collect(workloads, tasks, root, arch, campaign=False, worker_cap=None):
    # Each directory contains only the chosen attempt for that task.
    found = {str(p.parent.relative_to(root)) for p in root.rglob('exit')}
    require(found == set(tasks), f'missing or extra attempts: {sorted(found ^ set(tasks))}')
    outputs = {}
    for key, task in tasks.items():
        d = root / key
        group, row, _ = key.split('/')
        job = 'short' if campaign or group == 'smoke' else 'peak'
        cap = PINS[job]['resources']['peak_ram_mib']
        if arch == 'x86_64' and worker_cap is not None:
            require(0 < worker_cap <= 512, 'unsupported worker cap')
            cap = worker_cap
        cmd = [sys.executable, '-IB', str(workloads / 'modem-110-short/verify_task.py'),
               '--group', group, '--row', row, '--data-seed', '1', '--chan-seed', '1',
               '--attempt-dir', str(d), '--max-rss-mb', str(cap)]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        require(p.returncode == 0, f'{key}: {p.stderr or p.stdout}')
        if group == 'selfcheck':
            check_vectors(d / 'runner.log', arch)
            continue
        record, = (d / 'records').glob('*.json')
        r = json.loads(record.read_text())
        require(r['run_time']['host_type']['machine'] == arch, f'{key}: wrong architecture')
        require(r['modem']['commit'] == PINS['modem'], f'{key}: wrong modem')
        require(r['conformance'] is False, f'{key}: unexpected conformance claim')
        if not campaign and group == 'short':
            require(r['result'] == 'pass', f'{key}: qualification short failed')
        outputs[key] = {k: r.get(k) for k in FIELDS}
        outputs[key]['data_sha256'] = r['data']['sha256']
    return outputs


def compare(left, right):
    require(left and left.keys() == right.keys(), 'task sets differ or empty')
    return {key: sorted(k for k in a.keys() | right[key].keys() if a.get(k) != right[key].get(k))
            for key, a in left.items() if a != right[key]}


def summary(outputs):
    encoded = json.dumps(outputs, sort_keys=True, separators=(',', ':'), allow_nan=False)
    failures = sum(k.startswith('short/') and v['result'] == 'fail' for k, v in outputs.items())
    counts = {}
    for key, record in outputs.items():
        group = key.split('/')[0]
        totals = counts.setdefault(group, dict(tasks=0, passed=0, failed=0))
        totals['tasks'] += 1
        # Known-bad decoding failure is a successful control after verification.
        expected = 'fail' if group == 'knownbad' else 'pass'
        totals['passed' if record['result'] == expected else 'failed'] += 1
    return dict(verified_modem_tasks=len(outputs), exploratory_failures=failures, groups=counts,
                decoded_sha256=hashlib.sha256(encoded.encode()).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workloads', type=Path, help='pinned workloads/mars-suite directory')
    parser.add_argument('attempts', type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--workers', nargs=2, type=Path)
    mode.add_argument('--peak-workers', nargs=2, type=Path,
                      help='compare both workers using just the five qualification tasks')
    mode.add_argument('--peak', action='store_true', help='Pi qualification without primary smoke')
    mode.add_argument('--campaign', action='store_true')
    mode.add_argument('--reference', choices=['aarch64', 'x86_64'])
    parser.add_argument('--worker-cap', type=int, help='reviewed x86 cap in MiB')
    args = parser.parse_args()
    if args.peak_workers:
        args.peak = True
        args.workers = args.peak_workers
    plan = plans(args.workloads, peak_only=args.peak)
    tasks = plan['short'] if args.campaign else dict(plan['peak'])
    if not args.campaign and not args.peak:
        smoke = PINS['short']['smoke']['task']
        tasks[smoke] = plan['short'][smoke]
    arch = args.reference or 'aarch64'
    records = collect(args.workloads, tasks, args.attempts, arch, args.campaign, args.worker_cap)
    report = summary(records)
    report['manifest_sha256'] = {name: PINS[name]['sha256'] for name in
                                 (['peak'] if args.peak else ['short'] if args.campaign else ['peak', 'short'])}
    report['modem'] = PINS['modem']
    differences = []
    if args.workers:
        require(not args.workers[0].samefile(args.workers[1]), 'duplicate worker directory')
        workers = []
        report['worker_decoded_sha256'] = []
        report['differences_from_pi'] = []
        for root in args.workers:
            other = collect(args.workloads, tasks, root, 'x86_64', worker_cap=args.worker_cap)
            workers.append(other)
            delta = compare(records, other)
            differences.append(len(delta))
            report['worker_decoded_sha256'].append(summary(other)['decoded_sha256'])
            report['differences_from_pi'].append(delta)
        report['differences_between_workers'] = compare(*workers)
        report['different_tasks_per_worker'] = differences
    print(json.dumps(report, indent=2))
    return int(any(differences))


if __name__ == '__main__':
    sys.exit(main())
