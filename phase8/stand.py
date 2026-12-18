"""Exercise the assembled station stand in a private synthetic process environment."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
from unittest.mock import patch

station, core, binaries, web, output = map(lambda s: Path(s).resolve(), sys.argv[1:6])
case = sys.argv[6]
if case not in ('pair', 'relay', 'traffic'):
    raise SystemExit('choose pair, traffic or relay')
output.mkdir(parents=True, exist_ok=False)
os.environ['TMPDIR'] = tempfile.tempdir = '/tmp'
sys.path.insert(0, str(station/'tests'))
import rt_stand as rt


class LocalUnits(rt.Units):
    """One session per process. Emulate unit membership only in --test-fakes fixtures."""
    def __init__(self, *args):
        super().__init__(*args)
        self.running = {}
        self.spec = {}

    def start(self, kind, argv, cwd, env=None):
        self.spec[kind] = argv, cwd, env
        e = dict(PATH=os.environ['PATH'], OPENBLAS_NUM_THREADS='1')
        e.update(env or {})
        if kind.endswith('-key'):
            group = '/test/' + self.name(kind[:-3] + 'rx')
            e.update(GALE_KEY_TEST_CONTROLLER_CGROUP=group, GALE_KEY_TEST_PEER_CGROUP='0::'+group)
        with open(Path(self.logdir)/(kind+'.log'), 'ab') as f:
            proc = subprocess.Popen(argv, cwd=cwd, env=e, stdout=f, stderr=f, start_new_session=True)
        self.running[kind] = proc
        if kind.endswith('-core'):
            path = Path(e['GALE_RX_PROC'])/str(proc.pid)
            path.mkdir(parents=True)
            (path/'cgroup').write_text('0::/test/'+self.name(kind)+'\n')
        return self.name(kind)

    def stop(self, kind):
        proc = self.running.pop(kind)
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(proc.pid, sig)
                proc.wait(timeout=5)
            except ProcessLookupError:
                proc.wait()
                break
            except subprocess.TimeoutExpired:
                continue
        if kind.endswith('-core'):
            (Path(self.spec[kind][2]['GALE_RX_PROC'])/str(proc.pid)/'cgroup').unlink(missing_ok=True)

    def restart(self, kind):
        self.stop(kind)
        self.start(kind, *self.spec[kind])

    def stop_all(self):
        for kind in reversed(list(self.running)):
            self.stop(kind)


build = rt.Station.build
def configure(x):
    build(x)
    x.env['GALE_RX_PROC'] = x.p('proc')
    x.rx_conf['core-cgroup'] = '/test/'+x.units.name(x.kind('core'))
    x.write_rx_conf()


def run(stand):
    a, b = rt.STATIONS
    env = dict(PATH=os.environ['PATH'], HOME=stand.root, GALE_RT_OUT=str(output),
               GALE_RT_JSON=str(output/'report.json'), GALE_RT_SERVICE=rt.SERVICE,
               GALE_RT_SEND='ui', GALE_RT_RECEIPT='ui', GALE_RT_BOOK='1', GALE_RT_WAIT_MS='60000')
    if 'GALE_CHROME' in os.environ:
        env['GALE_CHROME'] = os.environ['GALE_CHROME']
    for s in (a, b):
        prefix = 'GALE_'+s['key'].upper()
        env.update({prefix:s['call'], prefix+'_ADDR':rt.address(s), prefix+'_API':str(s['api']),
                    prefix+'_URL':f"http://127.0.0.1:{s['web']}"})
    pattern = 'round trip both ways|kiosk standing grant'
    if case == 'traffic':
        env['GALE_PHASE8'] = 'local-fixture'
        pattern = 'protected traffic on simulated radios'
    if case == 'relay':
        c = rt.RELAY_DEST
        env.update(GALE_C_ADDR=rt.address(c), GALE_C_API=str(c['api']),
                   GALE_C_URL=f"http://127.0.0.1:{c['web']}")
        pattern = 'T1: standing routing'
    subprocess.run([web/'node_modules/.bin/playwright','test','-c','playwright.roundtrip.config.ts',
                    '--grep',pattern,'--timeout','600000','--output',output/'pw'],
                   env=env, cwd=web, check=True, timeout=700)
    stats = json.loads((output/'report.json').read_text())['stats']
    if stats['expected'] != (2 if case == 'pair' else 1) or any(
            stats[n] for n in ('unexpected', 'flaky', 'skipped')):
        raise RuntimeError(stats)
    log = Path(stand.st[0].p(f'gk/state/{rt.gale_key.LOG_NAME}'))
    actions = [json.loads(line) for line in log.read_text().splitlines()]
    keys = [x for x in actions if x['event'] == 'key-up' and x.get('service') == rt.SERVICE]
    if case == 'relay':
        from agent_walk import finish_relay
        missing = {'routing','auto_qsl','ale'} - {x.get('standing') for x in keys}
        if missing:
            raise RuntimeError(f'No automatic key evidence for {missing}')
        finish_relay(stand.st[0], rt.SERVICE, env['GALE_C_ADDR'])
    elif len(keys) < (3 if case == 'traffic' else 2):
        raise RuntimeError('Missing operator keys')
    result = dict(case=case, passed=stats['expected'], elapsed_ms=stats['duration'],
                  keys=[{k:x.get(k) for k in ('standing','service','channel','seconds')} for x in keys])
    if case == 'pair':
        walk = json.loads((output/'playwright.json').read_text())
        result['steps'] = [{k:x[k] for k in ('name','ms','ok')} for x in walk['steps']]
    (output/'summary.json').write_text(json.dumps(result, indent=2)+'\n')


with patch.object(rt, 'Units', LocalUnits), patch.object(rt.Station, 'build', configure), \
     patch.object(rt, 'systemd_user_ok', lambda: True):
    stand = rt.Stand(str(core), str(binaries), str(web/'dist'), lqa=True, relay=case == 'relay')
    try:
        stand.up()
        run(stand)
    except BaseException:
        for path in Path(stand.logdir).glob('*.log'):
            print(path.name, path.read_text(errors='replace')[-500:], file=sys.stderr)
        raise
    finally:
        stand.close()
        stand.remove()
