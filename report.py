"""Validate evidence, retain failed trials and summarize successful durations."""
from collections import defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent
CONTRACTS = HERE.parent/'contracts'


def require(condition, text):
    if not condition:
        raise ValueError(text)


def read(path):
    return json.loads(path.read_text())


def verify(path):
    manifest = read(path/'manifest.json')
    require(manifest['revisions']==read(HERE/'pins.json'), 'revision mismatch')
    require(set(manifest['results'])=={'samples.jsonl','ale.json'}, 'missing evidence')
    for base, key in [(path,'results'), (HERE,'runner')]:
        for name, digest in manifest[key].items():
            require(Path(name).name==name and hashlib.sha256((base/name).read_bytes()).hexdigest()==digest,
                    f'hash mismatch for {name}')
    validator = Draft202012Validator(read(CONTRACTS/'observation.schema.json'))
    profile = read(HERE/'profile.json')
    expected = {('channel','8MSps'):10, ('status','loopback'):100}
    for rate in [75,150,300,600,1200,2400,4800]:
        for il in ('S' if rate==4800 else 'SL'):
            expected['decode',str(rate)+il] = profile['decode_repeats']
    for rate in [3200,4800,6400,8000,9600,12800]:
        for il in (['US'] if rate==12800 else ['US','VS','S','M','L','VL']):
            expected['decode',f'C{rate}{il}'] = profile['decode_repeats']
    for wid in range(14):
        for il in ('USML' if wid else 'SML'):
            expected['decode',f'D{wid}{il}'] = profile['decode_repeats']
    for prec in 'ZOPR':
        for stage in ('enqueue','inbox','frame_ack'):
            expected[stage,'ACP127-'+prec] = profile['per_precedence']
    for stage in ('sis_inbox','sis_ack'):
        expected[stage,'ACP127-R'] = profile['linked_messages']
    for loss in ('loss-0','loss-10'):
        expected['arq',loss] = profile['per_loss']
    groups = defaultdict(list)
    for line in (path/'samples.jsonl').read_text().splitlines():
        row = json.loads(line)
        validator.validate(row)
        require(row['run_id']==manifest['run_id'], 'mixed runs')
        require(math.isfinite(row['duration_ms']) and row['duration_ms']>0,'invalid duration')
        if row['scenario']=='decode':
            require(row['bytes']==64,'wrong decoder input')
        if row['scenario']=='arq':
            require(row['bytes']==768 and row['seed']=={'loss-0':1,'loss-10':10}[row['mode']], 'wrong channel')
        groups[row['scenario'],row['mode']].append(row)
    require(groups.keys()==expected.keys(), 'missing or unexpected scenarios')
    for key,n in expected.items():
        require([r['trial'] for r in groups[key]]==list(range(1,n+1)), f'trials incomplete or duplicated {key}')
    for prec in 'ZOPR':
        for trials in zip(*(groups[s,'ACP127-'+prec] for s in ['enqueue','inbox','frame_ack'])):
            times = [r['duration_ms'] for r in trials]
            require(times==sorted(times),'inconsistent observation order')
    for x,y in zip(groups['sis_inbox','ACP127-R'],groups['sis_ack','ACP127-R']):
        require(x['duration_ms']<=y['duration_ms'],'inconsistent SIS observations')
    ale = read(path/'ale.json')
    require([r['snr_db'] for r in ale]==[-4,-6,-7,-8], 'missing SNR points')
    require(all(0<=r['found']<=r['sent']==480 and r['false_words']>=0 for r in ale),'invalid words')
    return groups


def stats(rows):
    t = sorted(r['duration_ms'] for r in rows if r['result']=='pass')
    if not t:
        return [0,len(rows),'','','','']
    return [len(t),len(rows)-len(t),round(statistics.median(t),4),
            t[math.ceil(.95*len(t))-1] if len(t)>=20 else '',t[0],t[-1]]


def verify_link(path, primary):
    data = read(path/'manifest.json')
    require(data['G']==primary['revisions']['G'],'wrong link source')
    require(all(primary['binaries'][k]==v for k,v in data['binaries'].items()),'link binaries differ')
    for f,field in [(HERE/'transfer.py','runner'),(path/'transfers.csv','csv_sha256')]:
        require(hashlib.sha256(f.read_bytes()).hexdigest()==data[field],'link digest mismatch')
    with (path/'transfers.csv').open() as f:
        rows = list(csv.DictReader(f))
    require(len(rows)==15 and {(int(r['trial']),r['path']) for r in rows}==
            {(i,m) for i in range(1,6) for m in ('first-arq','repeat-arq','non-arq')},'missing link trials')
    for r in rows:
        require(r['bytes']=='128' and float(r['indication_ms'])>0, 'link input or time')
        if r['path']=='non-arq':
            require(not r['node_confirm_ms'],'non-ARQ confirmation')
        else:
            require(float(r['node_confirm_ms'])>=float(r['indication_ms']), 'confirmation order')
    return rows


def report(path):
    groups = verify(path)
    layers = read(CONTRACTS/'scenarios.json')
    failures = 0
    with (path/'summary.csv').open('w', newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['scenario','mode','layer','pass','fail','median_ms','p95_ms','min_ms','max_ms',
                    'goodput_bps','retransmits','lost_frames'])
        for (scenario,mode),rows in sorted(groups.items()):
            values = stats(rows)
            failures += values[1]
            more = ['','','']
            if scenario=='arq':
                more = [round(8000*sum(r['bytes'] for r in rows if r['result']=='pass')/
                              sum(r['duration_ms'] for r in rows),2),
                        sum(r['retransmits'] for r in rows),sum(r['lost'] for r in rows)]
            w.writerow([scenario,mode,layers[scenario][0],*values,*more])
    print(len(groups),'groups,',sum(map(len,groups.values())),'observations,',failures,'failed checks')
    return failures


if __name__=='__main__':
    sys.exit(int(report(Path(sys.argv[1]))>0))
