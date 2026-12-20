"""Reconcile the published aggregate with the pinned task list and local reference."""
import json
import math
from pathlib import Path
import sys
from compare import PINS, plans, require

HERE = Path(__file__).resolve().parent


def review(workloads):
    report = json.loads((HERE/'pi-retry.json').read_text())
    local = json.loads((HERE/'local-outcomes.json').read_text())
    rows = report['observations']
    require(set(rows) == set(plans(workloads, peak_only=True)['peak']), 'wrong task set')
    require(PINS['peak']['sha256'].startswith(report['manifest_prefix']), 'manifest mismatch')
    require(PINS['bundle']['sha256'].startswith(report['bundle_prefix']), 'bundle mismatch')
    require(report['swap_used'] == 0, 'swap in use')
    table = {line.split()[0]: line.split() for line in
             (workloads/'modem-110-short/row_table.tsv').read_text().splitlines()}
    peak = max(r['peak_mib'] for r in rows.values() if 'peak_mib' in r)
    results = {}
    for key, arm in rows.items():
        if 'bits_sent' not in arm:
            results[key] = arm['result']
            continue
        ref = local[key]
        require(arm['bits_sent'] == ref['bits_sent'], 'bit count mismatch')
        digest = ref['received_sha256']
        if 'received_sha256' in arm:
            match = 'equal' if digest == arm['received_sha256'] else 'different'
        else:
            same = digest.startswith(arm['digest_prefix']) and digest.endswith(arm['digest_suffix'])
            match = 'partial match' if same else 'different'
        result = dict(digest=match, error_delta_arm_minus_x86=arm['bit_errors']-ref['bit_errors'])
        if key.startswith('knownbad/'):
            limit = math.floor(float(table[key.split('/')[1]][3]) * arm['bits_sent'])
            require(arm['offset_db'] == ref['offset_db'], 'different control steps')
            result.update(max_errors=limit, both_exceed_limit=min(arm['bit_errors'], ref['bit_errors']) > limit)
        results[key] = result
    return dict(measured_peak_mib=peak, provisional_floor_mib=max(675, math.ceil(1.5*peak)),
                observed_under_short_cap=peak <= PINS['short']['resources']['peak_ram_mib'],
                comparisons=results)


if __name__ == '__main__':
    print(json.dumps(review(Path(sys.argv[1])), indent=2))
