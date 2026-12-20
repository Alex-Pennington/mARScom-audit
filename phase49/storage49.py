"""Two uninstrumented split-device passes and a separate balanced WAL comparison."""
import json
import os
from pathlib import Path
import sys
import tempfile

audit = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(audit/'phase48'),str(audit)]
from analyze import lines, plan, report, require
from gangleri import check
from ledger import ledger
from phase17.storage import volume, distinct
from phase32.collect import run
from phase46confirm.run import collect


def inventory(pair, other):
    a,b = volume(pair),volume(other)
    distinct(a,b)
    # Namespaces on the same NVMe controller are not independent disks.
    def controller(v):
        device = (Path('/sys/dev/block')/v['disk']).resolve(strict=True)
        return (device/'device').resolve(strict=True)
    require(controller(a)!=controller(b),'shared device controller')
    store = Path('/srv/greybeard-store')
    if store.is_mount():
        protected = volume(store)
        for v in (a,b):
            distinct(v,protected)
    for p in (pair,other):
        require(os.access(p,os.W_OK|os.X_OK),'scratch permissions')
    return dict(pair=a,writer=b)


def validate(rows, devices, trace=False):
    a,b = devices['pair'],devices['writer']
    distinct(a,b)
    schedule = plan*4 if trace else [(None,True)]*64
    require(len(rows)==len(schedule),'incomplete series')
    for row,(_,split) in zip(rows,schedule):
        require(row['pair_device']==a['dev'] and
                row['writer_devices']==[(b if split else a)['dev']]*2,'misplaced files')
        require('writer_io' not in row,'unexpected writer priority')
        if trace:
            row['storage'] = 'split' if split else 'same'


def measure(mode, other, launcher):
    root = Path.cwd()
    local = root/'timing'
    require(Path(tempfile.gettempdir()).samefile(local),'TMPDIR fallback')
    devices = inventory(local,other)
    require(devices==json.loads(Path('devices.json').read_text()),'mount changed')
    os.environ['MARS49_PAIR_DEV'] = str(devices['pair']['dev'])
    args = root,root/'mARScom-apps/appliance',launcher,root/'short-slice'
    if mode=='release':
        collect(*args,writer_dir=other)
        return
    require(mode=='trace','mode')
    os.environ['TRACE48_LIBRARY'] = str(root/'sync.so')
    os.environ['MARS47_CLIENT_TIMING'] = '1'
    for i,(client,split) in enumerate(plan*4,1):
        script = audit/'phase48'/('direct48.py' if client=='direct' else 'observe48.py')
        run(*args[:3],sequence=['idle'],slice_tool=args[3],batch_idle=True,lowest=True,
            foreground_cpu='2,3',trial_script=script,writer_dir=other if split else local,
            diagnose=lambda *_:dict(mode=client,position=i,diagnostic=True))


def review(folder, digest, source):
    devices = json.loads((folder/'devices.json').read_text())
    validate(lines(folder/'measurements.jsonl'),devices)
    release = check(folder,expected_source=source,expected_digest=digest)
    require((folder/'qualification.exit').read_text().strip()==str(int(not release['passed'])),
            'wrong release exit')
    rows = lines(folder/'trace.jsonl')
    validate(rows,devices,True)
    require(all(b['binary']==digest for b in rows),'trace build')
    arms = report(rows,storage=True)
    for arm in arms.values():
        arm['syncs_s'] = arm['cycles']/arm['seconds']
        arm['hashes_s'] = arm['hashes']/arm['seconds']
    return dict(release=release,observations=ledger(arms),arms=arms)


if __name__=='__main__':
    mode,x,y = sys.argv[1:]
    if mode=='inventory':
        print(json.dumps(inventory(Path(x),Path(y))))
    elif mode=='review':
        print(json.dumps(review(Path.cwd(),x,y),indent=2))
    else:
        measure(mode,Path(x),Path(y))
