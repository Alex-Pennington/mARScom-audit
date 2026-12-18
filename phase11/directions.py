"""Exercise both directions on real link processes using synthetic payloads and audio."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time


def emit(mode, direction, start):
    print(json.dumps([mode, direction, round((time.monotonic()-start)*1000, 6)]), flush=True)


def arq():
    import test_arq_ctl as rig
    for mode in sorted(rig.aq.appa_tx.MODES):
        pair = rig.RadioPair()
        # Match the upstream slow-mode fixture so a 75 bps burst fits.
        pair.TIMERS = dict(pair.TIMERS, **{"s5066-max-tx-ms": "20000"})
        try:
            pair.start_pair(fixed=mode)
            pair.assertEqual(pair.mb.set_tx_mode(mode), (True, ''))
            for direction, sender, receiver, manager in (
                ('A>B', pair.a, pair.b, pair.ma), ('B>A', pair.b, pair.a, pair.mb)):
                payload = f'probe {direction} {mode}'.encode()
                offset = len(manager.tx)
                start = time.monotonic()
                pair.assertIsNone(manager.submit(direction, rig.SVC, 'operator', rig.req_of(payload)))
                pair.pump(lambda: sender.sis.answers, 40, 'confirmation')
                pair.assertIsNone(sender.sis.answers[-1][2])
                pair.assertEqual([v['updu'] for _,v in receiver.indications], [payload])
                pair.assertEqual({x['mode'] for x in list(manager.tx)[offset:]}, {mode})
                emit('ARQ '+mode, direction, start)
        finally:
            pair.doCleanups()


def ale():
    import test_ale_link as rig
    for direction, a, b in (('A>B','a','b'), ('B>A','b','a')):
        for aqc in (False, True):
            pair = rig.AlePair('probe', 26, extra=('--aqc-resource','15') if aqc else ())
            try:
                caller, peer = pair.ctl[a], pair.ctl[b]
                dst, src = 'TS'+b.upper(), 'TS'+a.upper()
                start = time.monotonic()
                caller.send(f'LINK {dst}' + (' AQC 15' if aqc else ''))
                for ctl, address, role in ((caller,dst,'caller'),(peer,src,'called')):
                    line = ctl.wait(f'^LINKED {address} {role}', 30)[1]
                    if not line or (aqc and 'aqc_resource=15' not in line):
                        raise ValueError('link not established')
                emit('aqc-ale' if aqc else 'ale', direction, start)
                if aqc:
                    start = time.monotonic()
                    caller.send(f'CHANNEL {dst} 1 2 USB LSB')
                    if peer.wait('^CHANNEL_OFFER ',10)[1] != f'CHANNEL_OFFER {src} 1 2 USB LSB':
                        raise ValueError('wrong channel offer')
                    peer.send(f'CHANNEL-REPLY {src} ACK')
                    if caller.wait('^CHANNEL_RESULT ',10)[1] != f'CHANNEL_RESULT {dst} accepted':
                        raise ValueError('missing acceptance')
                    emit('ale_follow_on', direction, start)
            finally:
                pair.close()


if __name__ == '__main__':
    tests, build = (Path(p).resolve() for p in sys.argv[1:3])
    sys.path.insert(0, str(tests))
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(ALE_LINK=str(build/'ale-link'), S5066_BUILD=str(build), TMPDIR=tmp)
        {'arq':arq, 'ale':ale}[sys.argv[3]]()
