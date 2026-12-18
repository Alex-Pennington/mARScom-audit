"""Offline, byte-checked receiver paths."""
from pathlib import Path
import re
import sys
from subprocess import run
from time import perf_counter
import json

payload = b'SYNTHETIC TEST FIXTURE 0001 ABCDEFGHIJKLMNOPQRSTUVWXYZ 012345678'
standard = [f'{r}{i}' for r in (75,150,300,600,1200,2400) for i in 'SL']+['4800S']
appc = [f'C{r}{i}' for r in (3200,4800,6400,8000,9600)
        for i in ('US','VS','S','M','L','VL')] + ['C12800US']
appd = [f'D{w}{i}' for w in range(14) for i in ('USML' if w else 'SML')]


def execute(*args):
    return run(args, check=True, capture_output=True, text=True, timeout=900).stdout


def receivers(root, tmp, record, repeats=3):
    g, m = root/'bG', root/'bM/bin'
    sys.path.insert(0, str(root/'G/third_party/m110-modem/test/harris'))
    import modem
    src, wav, iq = tmp/'test.bin', tmp/'test.wav', tmp/'test.cf32'
    src.write_bytes(payload)
    for mode in standard+appc+appd:
        if mode in standard:
            execute(m/'modem_tx_wav', '--mode', mode, src, wav)
            modem.to_iq(str(wav), str(iq))
        elif mode in appc:
            execute(g/'appc_tx', '--mode', mode[1:], '--out-rate', '48000',
                    '--in', src, '--out', wav)
        else:
            il = {'U':'us','S':'s','M':'m','L':'l'}[mode[-1]]
            execute(m/'m110d_tx', '--wid', mode[1:-1], '--il', il, '--in', src, '-o', wav)
        for i in range(1, repeats+1):
            start = perf_counter()
            if mode in standard:
                msgs = modem.run_rx(str(m/'m110a_rx'), str(iq))
                dt = perf_counter()-start
                b = msgs[0] if len(msgs)==1 else {}
                ok = (b.get('success')==b.get('eom')=='1' and b.get('mode')==mode
                      and bytes.fromhex(b.get('hex',''))==payload)
            elif mode in appc:
                text = execute(g/'appc_rx', '--out-dir', tmp, wav)
                dt = perf_counter()-start
                bursts = [b for b in map(json.loads, text.splitlines()) if b['type']=='burst']
                ok = (len(bursts)==1 and bursts[0]['clean'] and bursts[0]['eom']
                      and bursts[0]['mode']==mode[1:] and Path(bursts[0]['payload_file']).read_bytes()==payload)
            else:
                text = execute(m/'m110d_rx', wav)
                dt = perf_counter()-start
                kv = dict(l.split('=',1) for l in text.splitlines() if '=' in l)
                ok = (kv.get('wid')==mode[1:-1] and kv.get('eom')=='1'
                      and kv.get('interleaver')=={'us':'ultra-short','s':'short','m':'medium','l':'long'}[il]
                      and kv.get('text')==payload.decode())
            record('decode', mode, i, dt, ok, bytes=len(payload))


def channel(root, record):
    for i in range(1, 11):
        line = execute(root/'bG/bench_channel','8000000','5')
        pct = float(re.search(r'([0-9.]+)%',line)[1])
        record('channel','8MSps',i,5*pct/100,True,seed=1)


def ale(root, tmp, cpu, snr):
    text = execute('taskset','-c',str(cpu),sys.executable,'-IB',root/'G/tests/snr_sweep.py',
                   root/'bG/ale-rx',root/'bG/make_ale_wav',tmp/f'ale{snr}',f'--snrs={snr}',
                   '--tx','40','--seeds','3','--noise-mins','0')
    s,n,f,_,b = text.strip().splitlines()[1].split()
    return dict(snr_db=int(s),sent=int(n),found=int(f),false_words=int(b))
