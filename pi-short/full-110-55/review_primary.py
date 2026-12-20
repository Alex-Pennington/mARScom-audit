"""Reconcile public totals and named failures against registered tasks, without inferring receipts."""
from collections import Counter
from pathlib import Path
import json
import sys
from compare import plans, require, PINS

plan = plans(Path(sys.argv[1]))
require(PINS['short']['sha256'].startswith('3d12e63a') and
        PINS['bundle']['sha256'].startswith('f20bf647'), 'reported prefix mismatch')
require(len(plan['peak']) == 5 and 300692 / 1024 < 480 and 305.5 < 448, 'peak check')
counts = Counter(k.split('/')[0] for k in plan['short'])
require(counts == dict(smoke=1, zero=91, knownbad=91, short=79+12), 'group totals')
failures = {}
for row, variants, bits, errors, issues in [
    ('300L-2f-5ms-5hz', 'ABD', 18000, [5038,6078,5038], [31,33]),
    ('150L-2f-5ms-5hz', 'ABD', 9000, [2364,2428,2364], [31,33]),
    ('4800Z-2f-2ms-0p5hz', 'ABD', 288000, [42440,38120,42440], [34]),
    ('C-9600VL-doppler-sweep', 'BD', 2880000, [2824701,2838450], [30]),
    ('D-static-3k-wid2L', 'D', 90000, [912], [35]),
]:
    for variant, n in zip(variants, errors, strict=True):
        key = f'short/110{variant}-{row}/d1c1'
        require(key in plan['short'] and key not in failures and 0 < n <= bits, key)
        failures[key] = dict(errors=n, bits=bits, modem_issues=issues)
require(len(failures) == 12, 'failure count')
local = json.loads(Path(__file__).with_name('local-outcomes.json').read_text())
controls = {}
for row, arm, tyr in [('110A-2400L-2f-2ms-5hz',2692,3041), ('110B-2400L-2f-5ms-1hz',72000,34223)]:
    key = f'knownbad/{row}/d1c1'
    require(key in plan['peak'], key)
    x = local[key]['bit_errors']
    controls[key] = dict(pi_errors=arm, local_x86_errors=x, tyr_x86_errors=tyr,
                         tyr_revision="91095e1" if row.startswith("110B") else "unspecified", pi_minus_local=arm-x)
print(json.dumps(dict(peak_request='1797796402787754250-3a583896ee9d',
    primary_request='1797797441279300986-e8bc8f95e0a5',
    scope='Published totals and named cases only. See controller.json for the subsequent public TSV review.',
    expected_unique_ids=sum(counts.values()), registered=counts,
    reported_accepted=274, reported_short_pass=79, short_failures=failures,
    qualification_controls=controls), indent=2))
