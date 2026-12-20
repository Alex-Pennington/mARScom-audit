"""Recover only fully observed ranks from the archived failed Munin diagnostic."""
from pathlib import Path
import hashlib
import json
import sys
from compare49 import compare, files
from storage49 import check, ledger, lines, plan
from storage49 import require, validate
from analyze import analyze, messages


def recover(folder):
    sums = {name:h for h,name in (s.split() for s in
            Path(__file__).with_name('munin.sha256').read_text().splitlines())}
    require(set(sums)==files-{'report.json'},'expected six source files')
    for name,h in sums.items():
        require(hashlib.sha256((folder/name).read_bytes()).hexdigest()==h,name)
    devices = json.loads((folder/'devices.json').read_text())
    batches = lines(folder/'measurements.jsonl')
    validate(batches,devices)
    digest = (folder/'binary.sha256').read_text().strip()
    release = check(folder,expected_source=sums['measurements.jsonl'],expected_digest=digest)
    require(not release['passed'] and (folder/'qualification.exit').read_text().strip()=='1',
            'unexpected release outcome')
    windows = []
    for b in batches:
        misses = {}
        for key in ('enqueue','inbox','frame_ack','priority_P_enqueue'):
            stage,offset = ('enqueue',2) if key=='priority_P_enqueue' else (key,1)
            value = sorted(b['delivery'][stage][offset::4])[23]
            if value>release['limits_ms'][key]:
                misses[key] = value
        if misses:
            p = b['probe']
            windows.append(dict(trial=p['trial'],batch=p['position'],misses=misses,
                writer_peak_ms=max(d for w in b['writers'] for _,_,d in w['cycles'])/1e6))
    rows = lines(folder/'trace.jsonl')
    validate(rows,devices,True)
    require(all(b['binary']==digest for b in rows),'trace binary')
    arms = analyze(rows,schedule=plan*4,storage=True)
    gaps = []
    comparison = compare(rows,gaps=gaps)
    require(len(gaps)==29,'unexpected gap count')
    for name,arm in arms.items():
        arm['syncs_s'] = arm['cycles']/arm['seconds']
        arm['hashes_s'] = arm['hashes']/arm['seconds']
        require(sum(v['ms'][name+'_over_limit'] for v in comparison.values())==
                len(arm['delivery_misses']),'gate comparison')
        for miss in arm['delivery_misses']:
            row = rows[miss['batch']-1]
            m = list(messages(row,gaps=[]))[miss['sample']-1]
            miss['client_wait_to_ack_ns'] = m['client_wait_ns']
            miss['operations_started_before_observation'] = [
                op for op in m['operations'] if op['offset_ns'] < round(miss['ms']*1e6)]
    observations = ledger(arms)
    for arm in arms.values():
        arm['delivery_count'] = len(arm.pop('delivery_misses'))
        arm['status_count'] = len(arm.pop('status_spikes'))
    return dict(sha256=sums,release=release,windows=windows,full_trace_valid=False,
                missing_markers=gaps,comparison=comparison,arms=arms,observations=observations)


if __name__=='__main__':
    print(json.dumps(recover(Path(sys.argv[1])),indent=2))
