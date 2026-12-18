"""Codec2 wall time including process startup, with locally generated audio only."""
import csv
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import wave


def run(voice):
    sys.path.insert(0, str(voice/'tools'))
    import gale_voice
    with tempfile.TemporaryDirectory() as tmp:
        src, bits, dst = (Path(tmp)/v for v in ('src.wav','clip.c2','out.wav'))
        subprocess.run([sys.executable, '-B', voice/'tests/make_speech_wav.py', src, '--secs', '20',
                        '--seed', '7'], check=True, stdout=subprocess.DEVNULL)
        writer = csv.writer(sys.stdout, lineterminator='\n')
        writer.writerow(['mode','trial','encode_ms','decode_ms'])
        for i in range(1, 6):
            for mode in ('1200', '700C'):
                start = time.monotonic()
                meta = gale_voice.encode(str(src), str(bits), mode)
                encode = time.monotonic()-start
                payload = bits.read_bytes()
                start = time.monotonic()
                decoded = gale_voice.decode(payload, str(dst))
                decode = time.monotonic()-start
                with wave.open(str(dst)) as wavefile:
                    if (meta != decoded or meta['codec2'] != mode or meta['frames'] != 500 or
                            wavefile.getnframes() != 160000 or wavefile.getframerate() != 8000 or
                            wavefile.getnchannels() != 1 or not any(wavefile.readframes(160000))):
                        raise ValueError('invalid Codec2 round trip')
                writer.writerow(['codec2-'+mode.lower(), i, round(encode*1000, 6), round(decode*1000, 6)])


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
