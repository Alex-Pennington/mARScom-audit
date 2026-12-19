"""Match two independent loaded runs and an unloaded replay to one release."""
import hashlib
import json
import math
from statistics import median
from phase33.verify import here,lines,matrix,replay_folder,require,table


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_inputs(logs,folder,digest):
    require(len(logs)>=2,'confirmation requires two runs')
    seen=set()
    runs=[]
    for path in logs:
        rows=lines(path)
        require(len(rows)==64 and all(r['binary']==digest for r in rows),'loaded release mismatch')
        runs.append(matrix(rows))
        # Compare the raw timing vectors, even across reordered JSON keys or copied files.
        for row in rows:
            vector=tuple(row['status']+row['delivery']['enqueue'])
            require(vector not in seen,'repeated batch in confirmation')
            seen.add(vector)
    meta=json.loads((folder/'manifest.json').read_text())
    require(meta['binaries']['bP/appliance-core']==digest,'replay release mismatch')
    samples=folder/'samples.jsonl'
    require(sha(samples)==meta['samples'],'damaged replay')
    rows=lines(samples)
    require(len(rows)==418 and all(r['run_id']==meta['run_id'] and r['result']=='pass'
            and 0<r['duration_ms']<math.inf for r in rows),'incomplete or failed replay')
    # Match full outcome identities, including trial order, against the Phase 1 records.
    def identities(data):
        return [{k:v for k,v in row.items() if k not in ('duration_ms','run_id')} for row in data]
    baseline=lines(here.parent/'baseline/samples.jsonl')
    keys={(r['scenario'],r['mode']) for r in rows}
    stages={'status','enqueue','inbox','frame_ack','sis_inbox','sis_ack','arq'}
    expected={(r['scenario'],r['mode']) for r in baseline if r['scenario'] in stages}
    require(keys==expected and len(keys)==17,'wrong replay profiles')
    for key in keys:
        def select(items):
            return identities([r for r in items if (r['scenario'],r['mode'])==key])
        require(select(rows)==select(baseline),'replay outcome drift')
    check=replay_folder(folder)
    values=[r['duration_ms'] for r in rows if (r['scenario'],r['mode'])==('enqueue','ACP127-P')]
    threshold=next(float(r['review_above_ms']) for r in table(here.parent/'phase10/report/measurements.csv')
                   if (r['scenario'],r['mode'],r['metric'])==('enqueue','ACP127-P','median_ms'))
    require(check['p95']<=check['limit'] and median(values)<=threshold,'priority P replay review')
    return runs,check
