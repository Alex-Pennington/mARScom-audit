"""Check a staged ARM64 ZIP without extracting or executing its contents."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile


def inspect(path):
    pins = json.loads(Path(__file__).with_name('pins.json').read_text())
    wheel = json.loads(Path(__file__).with_name('wheel.json').read_text())
    expected = dict(pins['binaries'])
    expected.update({k: v for k, v in pins['files'].items() if k != 'job.yaml'})
    expected.update({'pylib/'+k: v for k, v in wheel['binaries'].items()})
    with path.open('rb') as stream:
        sha = hashlib.file_digest(stream, 'sha256').hexdigest()
        if sha != pins['bundle']['sha256']:
            raise ValueError('ZIP differs from the registered bundle')
        stream.seek(0)
        with zipfile.ZipFile(stream) as z:
            if len(set(z.namelist())) != len(z.infolist()) or z.testzip() is not None:
                raise ValueError('duplicate or damaged member')
            for name, want in expected.items():
                data = z.read(name)
                if hashlib.sha256(data).hexdigest() != want:
                    raise ValueError(f'digest mismatch: {name}')
                if name.startswith(('build/', 'pylib/')) and (
                    data[:6] != b'\x7fELF\x02\x01' or data[18:20] != b'\xb7\0'
                ):
                    raise ValueError(f'expected ARM64 ELF: {name}')
            return dict(sha256=sha, files=len(z.infolist()), checked_members=len(expected),
                        unpacked_bytes=sum(i.file_size for i in z.infolist()))


if __name__ == '__main__':
    print(json.dumps(inspect(Path(sys.argv[1]))))
