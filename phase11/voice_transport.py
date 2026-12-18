"""Exercise framed MELPe transport independently of codec availability."""
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pairs


def run(root):
    sys.path.insert(0, str(root/'mARScom-apps/voice/tools'))
    import gale_voice as voice
    sim = pairs.setup(root)
    sis = sim.sis
    for idx, (rate, size, samples) in enumerate(voice.MELPE_PROFILES):
        mode = f'melpe-{rate}'
        coder = voice.decoder_problem(mode) is None
        for way, a, b, src, dst in [('A>B','a','b',sim.ADDR_A,sim.ADDR_B),
                                     ('B>A','b','a',sim.ADDR_B,sim.ADDR_A)]:
            link = sim.Link('clip', seed=1)
            try:
                sender, receiver = link.client(a,3), link.client(b,3)
                bits = (voice.run_melpe('encoder', rate, 73, bytes(samples*4)) if coder
                        else bytes((i+ord(a))%256 for i in range(size*2)))
                payload = voice.MELPE_MAGIC+bytes([idx])+bits
                if voice.melpe_clip(payload[:-1]) is not None:
                    raise ValueError('truncated clip accepted')
                start = time.monotonic()
                sender.send(sis.unidata_request(3,dst,payload,tx=sis.ARQ,confirm=1))
                msg = receiver.recv(timeout=15)
                elapsed = time.monotonic()-start
                reply = sender.recv(timeout=10)
                if not (msg and msg['type']==sis.UNIDATA_INDICATION and msg['src']==src
                        and msg['updu']==payload and msg['tx']==sis.ARQ and reply
                        and reply['type']==sis.UNIDATA_CONFIRM and reply['data']==payload
                        and voice.melpe_clip(msg['updu'])==(mode,rate,samples*2)):
                    raise ValueError('voice delivery failed')
                if coder and len(voice.run_melpe('decoder',rate,32,bits)) != samples*4:
                    raise ValueError('wrong decoded sample count')
                print(json.dumps([mode,way,round(elapsed*1000,6),coder]),flush=True)
                sender.close()
                receiver.close()
            finally:
                link.close()


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())
