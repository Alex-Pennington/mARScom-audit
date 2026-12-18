"""Summarize a new run without overwriting the historical comparison."""
import hashlib
import json
from pathlib import Path
import sys
from analyze import analyze, lines, polls, require, status_report, trace_report

out, root = (Path(p) for p in sys.argv[1:])
release, probe = [hashlib.sha256((r/'bP/appliance-core').read_bytes()).hexdigest()
                  for r in (root,out/'probe')]
require(release!=probe, 'instrumented binary used for release')
data = json.loads((out/'controls.json').read_text())
require(data['binary']==release,'different storage binary')
pressure = analyze(data,controls=True)
status = status_report(lines(out/'status.jsonl'),release)
report = dict(storage=pressure,status=status)
for mode in ('trace','polls'):
    rows = lines(out/(mode+'.jsonl'))
    report[mode] = trace_report(rows,probe)
report['sleep'] = polls(rows)
with (out/'summary.json').open('x') as f:
    print(json.dumps(report,indent=2),file=f)
require(all(sum(v['passed'].values())==18 for v in pressure.values()) and
        all(v['reviews']==0 for k,v in status.items() if k.endswith('-fresh')),
        'timing review required')
