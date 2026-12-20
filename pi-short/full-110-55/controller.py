"""Verify the public aggregate against the pinned workloads, without controller logs."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
from compare import plans, PINS, require

here = Path(__file__).resolve().parent
work = Path(sys.argv[1]).resolve()
tasks = plans(work)['short']
sys.path.insert(0, str(work / 'modem-110-short'))
import verify_task as v

body = Path(sys.argv[2]).read_text()
expected = json.loads((here/'primary.json').read_text())
require(expected['primary_request'] in body, 'wrong primary')
for pin in ('short', 'bundle'):
    require(PINS[pin]['sha256'] in body, pin)
table = body.split('```tsv\n')[1].split('```')[0]
digest = hashlib.sha256(table.encode()).hexdigest()
require(digest == 'dc25ee09030177801eb7d3ccefe392b1980ba17b673148ccd4cb86f33a565e53'
        and digest in body, 'TSV digest')
rows = v.load_table()
local = json.loads((here/'local-outcomes.json').read_text())
steps = json.loads((here/'x86-steps.json').read_text())
seen, failures, matches, controls = set(), {}, [], {}
totals = Counter()
for line in table.splitlines()[1:]:
    key, sha, errors, bits, verdict, history, board = line.split('\t')
    require(key in tasks and key not in seen, key)
    seen.add(key)
    group, row, seed = key.split('/')
    rate, kind, ber, snr = rows[row]
    n, e = int(bits), int(errors)
    require(n == rate * v.expected_seconds(group, row) // 8 * 8 and 0 <= e <= n, key)
    require(re.fullmatch('[0-9a-f]{64}', sha) and verdict in ('pass','fail'), key)
    totals[group + '_' + verdict] += 1
    if group == 'knownbad':
        ladder = []
        for part in history.split(';'):
            offset, count, result = re.fullmatch(r'\+(\d+)dB:(\d+):(pass|fail)', part).groups()
            ladder.append(dict(offset_db=int(offset), snr_db=snr-int(offset),
                               bit_errors=int(count), result=result))
        pc = dict(steps=ladder, snr_row_db=snr, satisfied=True,
                  offset_db=ladder[-1]['offset_db'], snr_used_db=ladder[-1]['snr_db'])
        v.check_known_bad_steps(pc, kind, ber, snr, n, e, verdict, False)
        if key in steps:
            ref = steps[key]
            require(ref[:-1] == ladder[:-1] and ref[-1]['offset_db'] == pc['offset_db']
                    and ref[-1]['bit_errors'] == local[key]['bit_errors'], key)
            controls[key] = dict(pi_steps=ladder, pi_received_sha256=sha,
                                 same_digest=sha == local[key]['received_sha256'],
                                 pi_minus_x86=e-ref[-1]['bit_errors'])
    else:
        require(not history, key)
        if group in ('zero','smoke'):
            require(e == 0 and verdict == 'pass', key)
        elif kind != 'sync':
            require((e <= v.pass_line_errors(ber,n)) == (verdict == 'pass'), key)
        if verdict == 'fail':
            failures[key] = (e,n)
        if key in local:
            require(sha == local[key]['received_sha256'] and e == local[key]['bit_errors']
                    and n == local[key]['bits_sent'], key)
            matches.append(key)
        if group == 'smoke':
            smoke = re.findall(r'\| [01] \| (\d+) \| `'+sha+r'` \| 0 \| pass \|', body)
            require(len(smoke) == len(set(smoke)) == 2 and board in smoke, key)
require(seen == set(tasks) and set(matches) | set(controls) == set(local), 'coverage')
require(failures == {k:(r['errors'],r['bits']) for k,r in expected['short_failures'].items()}, 'failures')
print(json.dumps(dict(source='https://github.com/Alex-Pennington/greybeard-pi-cluster/pull/1#issuecomment-7894855250',
                      primary=expected['primary_request'], table_sha256=digest, unique_ids=len(seen),
                      totals=totals, identical_smoke_boards=len(smoke), matching_x86=matches,
                      controls=controls), indent=2))
