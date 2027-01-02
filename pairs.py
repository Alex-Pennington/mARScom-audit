"""Temporary, local-only Phoenix stations and Greybeard simulator."""
import contextlib
import json
import os
from pathlib import Path
import random
import socket
import subprocess
import sys
import tempfile
import time

from jsonschema import Draft202012Validator

clock = time.perf_counter
request = dict(cmd='send_acp127', service='mars', to_station='B', channel='QXA',
               routing='RXAAAA', originator_ri='RXCCCC', to='RXAAAA/TEST STATION TWO',
               text='SYNTHETIC MESSAGE ONE')
request['from'] = 'RXCCCC/TEST STATION ONE'


def call(port, **message):
    with socket.create_connection(('127.0.0.1', port), timeout=4) as s:
        s.sendall(json.dumps(message).encode() + b'\n')
        with s.makefile('rb') as f:
            return json.loads(f.readline())


def release(port):
    """Each start of the core is in EMCON: release it with the two steps, the question and then
    the yes (apps appliance/docs/api.md, "emcon"). Raises when EMCON is still on."""
    asked = call(port, cmd='emcon', on='N')
    if asked.get('prepare_id'):
        call(port, cmd='emcon', on='N', prepare_id=asked['prepare_id'], confirm='Y')
    status = call(port, cmd='status')
    if status.get('emcon') is not False:
        raise RuntimeError('still in EMCON after the release')


def setup(root):
    os.environ['S5066_NODE'] = str(root/'bG/s5066-node')
    os.environ['S5066_CHANNEL'] = str(root/'bG/s5066-channel')
    sys.path.insert(0, str(root/'G/tests'))
    import test_s5066_arq as sim
    sim.RATE, sim.DELAY_MS, sim.TURN_MS = 2400, 50, 100
    return sim


def ports():
    for _ in range(100):
        with socket.socket() as a, socket.socket() as b:
            a.bind(('127.0.0.1', 0))
            port = a.getsockname()[1]
            try:
                b.bind(('127.0.0.1', port+1))
                return port
            except (OSError, OverflowError):
                continue
    raise RuntimeError('no adjacent ports')


def stop(p):
    p.terminate()
    try:
        p.wait(5)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()


@contextlib.contextmanager
def stations(root, sim, linked):
    with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
        base = Path(tmp)
        fixture = root/'P/src/appliance-core/tests/fixtures/services'
        args = [root/'bP/appliance-core', '--services-dir', fixture, '--services-unlocked',
                '--rx-service', 'mars', '--tx-gap', '0']
        if linked:
            link = sim.Link('pair', seed=1)
            stack.callback(link.close)
        port = ports()
        for i, name in enumerate('AB' if linked else 'A'):
            db = base/name
            db.mkdir()
            if linked:
                peers = db/'peers'
                peers.write_text('A 0.0.1.1\nB 0.0.1.2\n')
                driver = ['--station', name, '--link', 's5066', '--s5066-port', str(link.sis[name.lower()]),
                          '--s5066-peers', peers, '--s5066-confirm', 'client']
            else:
                driver = ['--loopback-pair', 'A,B', '--loopback-bps', '0']
            p = subprocess.Popen(args+driver+['--db-dir', db, '--api-port', str(port+i)],
                                 cwd=db, env={'PATH':os.environ['PATH'], 'HOME':str(db)},
                                 stdout=subprocess.DEVNULL)
            stack.callback(stop, p)
        for target in (port, port+1):
            for _ in range(150):
                try:
                    if call(target, cmd='status')['modem_ready']:
                        break
                except OSError:
                    pass
                time.sleep(.1)
            else:
                raise RuntimeError('modem unavailable')
        for target in (port, port+1):
            release(target)
        yield port


def phoenix(root, sim, linked, record, repeats):
    usage = Draft202012Validator(json.loads((root/'contracts/usage.schema.json').read_text()))
    with stations(root, sim, linked) as a:
        if not linked:
            for i in range(1, 101):
                start = clock()
                reply = call(a, cmd='status')
                elapsed = clock()-start
                usage.validate(reply['usage'])
                record('status', 'loopback', i, elapsed, reply['ok'])
        for i in range(1, repeats+1):
            for prec in ('R' if linked else 'ZOPR'):
                mode = 'ACP127-'+prec
                start = clock()
                reply = call(a, **request, prec=prec)
                elapsed = clock()-start
                if not reply['ok']:
                    raise RuntimeError(reply.get('error'))
                if not linked:
                    record('enqueue', mode, i, elapsed, True)
                for target, state, event in [(a+1, 'received', 'sis_inbox' if linked else 'inbox'),
                                             (a, 'acked', 'sis_ack' if linked else 'frame_ack')]:
                    while clock()-start < (45 if linked else 5):
                        result = call(target, cmd='get', id=reply['id'])
                        messages = result.get('messages') or []
                        if messages and messages[0]['state']==state:
                            msg = messages[0]
                            exact = (msg['body']==reply['message'] and msg['id']==reply['id']
                                     and msg['prec']==prec and msg['service']=='mars')
                            record(event, mode, i, clock()-start, exact, bytes=len(msg['body'].encode()))
                            break
                        time.sleep(.02 if linked else .002)
                    else:
                        raise TimeoutError(event)


def arq(sim, record, repeats):
    for loss, seed in [(0, 1), (.10, 10)]:
        for trial in range(1, repeats+1):
            link = sim.Link('probe', loss=loss, seed=seed)
            data = random.Random(17).randbytes(768)
            try:
                a, b = link.client('a', 3), link.client('b', 3)
                start = clock()
                a.send(sim.unidata(3, sim.ADDR_B, data))
                events = sim.gather({'a':a, 'b':b}, lambda e: len({x[1] for x in e})==2, 60)
                elapsed = clock()-start
                a.close()
                b.close()
            finally:
                link.close()
            received = [p for _,n,p in events if n=='b' and p['type']==sim.sis.UNIDATA_INDICATION]
            confirmed = [p for _,n,p in events if n=='a' and p['type']==sim.sis.UNIDATA_CONFIRM]
            ok = (len(received)==len(confirmed)==1 and received[0]['updu']==confirmed[0]['data']==data)
            _, again = sim.count_data(link.frames, sim.ADDR_A)
            lost = sum(link.stats[d]['lost'] for d in ('a_to_b','b_to_a'))
            record('arq', 'loss-'+str(int(loss*100)), trial, elapsed, ok,
                   bytes=len(data), seed=seed, lost=lost, retransmits=again)
