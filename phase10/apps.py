"""Time synthetic app operations in a disposable pair after checking their results."""
import base64
import csv
import hashlib
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pairs

SIZES = (1, 64, 512, 1024)
MODES = dict(chat='CHAT', bundle_make='BUNDLE', form_list='FORMS', bbs_get='BBS', activity_counters='SESSION',
             **{f'file-{size}': 'FILE' for size in SIZES})


def call(port, cmd, **values):
    response = pairs.call(port, cmd=cmd, **values)
    if not response.get('ok'):
        raise RuntimeError(cmd)
    return response


def transfer(port, size, digest):
    body = bytes((i*37+size) % 256 for i in range(size))
    request = dict(pairs.request, cmd='send_file', prec='R', file_name='probe.bin',
                   file_b64=base64.b64encode(body).decode('ascii'))
    start = time.monotonic()
    message = call(port, **request)
    while time.monotonic()-start < 10:
        peer = pairs.call(port+1, cmd='get_file', id=message['id'])
        local = call(port, 'get', id=message['id'])['messages'][0]
        if peer.get('ok') and local['state']=='acked':
            elapsed = time.monotonic()-start
            data = base64.b64decode(peer['file_b64'], validate=True)
            if data != body or hashlib.sha256(data).hexdigest() != digest:
                raise ValueError('file mismatch')
            return elapsed
        time.sleep(.002)
    raise TimeoutError('missing file or ACK')


def chat(port, trial):
    start = time.monotonic()
    msg = call(port, 'send_chat', to_station='B', call='B', station='A',
               text=f'PROBE {trial}', service='mars')
    while time.monotonic()-start < 5:
        peer = pairs.call(port+1, cmd='get', id=msg['id']).get('messages')
        if peer and call(port, 'get', id=msg['id'])['messages'][0]['state']=='acked':
            if peer[0]['state']!='received' or peer[0]['body']!=msg['message']:
                raise ValueError('chat mismatch')
            return time.monotonic()-start
        time.sleep(.002)
    raise TimeoutError('missing chat or ACK')


def sample(root, fixture):
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(['mode','trial','duration_ms'])
    with pairs.stations(root.resolve(), None, False) as a:
        for i in range(1, 26):
            writer.writerow(['chat', i, round(chat(a, i)*1000, 6)])
            start = time.monotonic()
            bundle = call(a, 'bundle_make', service='mars', label='TEST')
            elapsed = time.monotonic()-start
            if not bundle['fingerprint'] or not bundle['text'] or len(bundle['text'].encode()) != bundle['bytes']:
                raise ValueError('invalid bundle')
            writer.writerow(['bundle_make', i, round(elapsed*1000, 6)])
            for size in SIZES:
                seconds = transfer(a, size, fixture['acked_files'][str(size)])
                writer.writerow([f'file-{size}', i, round(1000*seconds, 6)])
            for cmd in ('form_list', 'bbs_get', 'activity_counters'):
                start = time.monotonic()
                answer = call(a+1, cmd)
                duration = time.monotonic()-start
                if cmd == 'form_list':
                    ok = sorted(f['id'] for f in answer['forms']) == fixture['forms']
                elif cmd == 'bbs_get':
                    ok = answer['machine_mode'] is False
                else:
                    ok = answer['duplicates_session']==0 and answer['received_session']==5*i
                if not ok:
                    raise ValueError(cmd)
                writer.writerow([cmd, i, round(1000*duration, 6)])


if __name__ == '__main__':
    sample(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()))
