"""Local diagnostic for modem #32. Run from a clean checkout with trusted native tools."""
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
from unittest.mock import patch


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main(src, build):
    pin = json.loads(Path(__file__).with_name('pins.json').read_text())['modem']
    if subprocess.check_output(['git', '-C', src, 'rev-parse', 'HEAD'], text=True).strip() != pin:
        raise ValueError('wrong checkout')
    if subprocess.check_output(['git', '-C', src, 'status', '--porcelain']):
        raise ValueError('dirty checkout')
    sys.path.insert(0, str(src / 'conformance'))
    import runner_lib as runner
    tools = runner.Tools(build)
    row = '110A-2400L-2f-2ms-5hz'
    steps = []
    report = dict(modem=pin, row=row, seeds=[1, 1], architecture=platform.machine(),
                  numpy=runner.np.__version__, steps=steps,
                  binaries={n: digest(tools.path(n)) for n in ('modem_tx_wav','m110d_chan','m110a_rx')})
    convert, channel, iq, receive = runner.convert_wav, runner.run_m110d_chan, runner.iq_blocks, runner.receive

    def trace_convert(source, *args, **kwargs):
        if source.name == 'tx.wav':
            report['tx_wav'] = digest(source)
        return convert(source, *args, **kwargs)

    def trace_channel(tools, args, seed, source, dest):
        step = dict(channel_input=digest(source))
        result = channel(tools, args, seed, source, dest)
        step['channel_output'] = digest(dest)
        steps.append(step)
        return result

    def trace_iq(source):
        steps[-1]['receiver_wav'] = digest(source)
        h = hashlib.sha256()
        for block in iq(source):
            h.update(block)
            yield block
        steps[-1]['iq'] = h.hexdigest()

    def trace_receive(*args, **kwargs):
        result = receive(*args, **kwargs)
        steps[-1]['received'] = digest(result[0])
        return result

    with tempfile.TemporaryDirectory() as tmp, patch.multiple(
            runner, convert_wav=trace_convert, run_m110d_chan=trace_channel,
            iq_blocks=trace_iq, receive=trace_receive):
        rec, code = runner.run_line(row, build=build, out=Path(tmp)/'records', work=Path(tmp)/'scratch',
                                    precheck='known-bad', seconds=30, data_seed=1, chan_seed=1,
                                    max_rss_mb=480, modem_commit=pin, git_metadata=False)
        if code or not rec['precheck']['satisfied'] or steps[-1]['received'] != rec['received_sha256']:
            raise ValueError('invalid control or incomplete trace')
        for step, score in zip(steps, rec['precheck']['steps'], strict=True):
            if 'iq' not in step:
                raise ValueError('incomplete IQ stream')
            step.update(score)
        report['data_sha256'] = rec['data']['sha256']
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main(*(Path(arg).resolve() for arg in sys.argv[1:]))
