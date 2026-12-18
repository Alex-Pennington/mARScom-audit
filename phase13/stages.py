"""Linux diagnostic builds for disposable instant loopback fixtures only."""
import csv
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pairs


def instrument(stack, probe):
    # Relink a separate executable using a temporary instrumented translation
    # unit. Do not overwrite the release binary or its link dependency file.
    source = stack/'P/src/appliance-core/src'
    text = (source/'core.cpp').read_text()
    def before(token, snippet):
        nonlocal text
        if text.count(token)!=1:
            raise ValueError(token)
        text = text.replace(token,snippet+'\n'+token)
    before('    m.world = rt.service;', '    const auto begin13 = stamp13();')
    before('    return m.id;', '    mark13(m.id, "admit", begin13);')
    before('    store_.mark_sending(f.id);','    mark13(f.id, "dispatch");')
    before('    if (modem_->send(bytes)) {','    mark13(f.id, "send");')
    before('            m.state = "received";','            mark13(f.id, "receive");')
    # End of the addressed message path, after ACK metadata is durable.
    pos = text.index('\n    }\n}',text.index('// A QSL receipt in a frame'))
    text = text[:pos]+'\n        mark13(f.id, "stored");'+text[pos:]
    code = probe/'instrument.cpp'
    code.write_text(r"""
#include <cstdio>
#include <string>
#include <time.h>
static long long stamp13() {
    timespec ts{};
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec*1000000000LL + ts.tv_nsec;
}
static void mark13(const std::string& id, const char* stage, long long begin = 0) {
    fprintf(stderr, "M13 %s %s %lld %lld\n", id.c_str(), stage, stamp13(), begin);
}
"""+text)
    build = stack/'bP'
    flags = (build/'CMakeFiles/pna_core.dir/flags.make').read_text().splitlines()
    opts = [o for s in flags if s.startswith('CXX_') for o in shlex.split(s.split('=',1)[1])]
    obj = probe/'instrument.o'
    link = shlex.split((build/'CMakeFiles/appliance-core.dir/link.txt').read_text())
    subprocess.run([link[0],*opts,'-I'+str(source),'-c',code,'-o',obj],cwd=build,check=True)
    link = [arg for arg in link if not arg.startswith('-Wl,--dependency-file=')]
    link.insert(link.index('libpna_core.a'),str(obj))
    link[link.index('-o')+1] = str(probe/'bP/appliance-core')
    subprocess.run(link,cwd=build,check=True)


def collect(probe):
    original = pairs.call
    def call(port, **args):
        value = original(port,**args)
        if args['cmd']=='get' and value.get('messages') and value['messages'][0]['state']=='received':
            print('M13',args['id'],'observed',time.monotonic_ns(),0,file=sys.stderr)
        return value
    def record(event, mode, trial, elapsed, ok, **extra):
        if not ok:
            raise ValueError(event)
    pairs.call = call
    pairs.phoenix(probe,None,False,record,25)


def build(stack,probe):
    (probe/'bP').mkdir()
    for name in ['P','contracts']:
        (probe/name).symlink_to(stack/name)
    instrument(stack,probe)


def measure(probe):
    data = subprocess.run([sys.executable,'-B',__file__,probe,'collect'],
                          stderr=subprocess.PIPE,text=True,check=True)
    groups = {}
    for line in data.stderr.splitlines():
        if line.startswith('M13 '):
            _,key,stage,end,start = line.split()
            row = groups.setdefault(key,{})
            row[stage] = int(end)
            if stage=='admit':
                row['begin'] = int(start)
    if len(groups)!=100:
        raise ValueError('incomplete event stream')
    writer = csv.writer(sys.stdout,lineterminator='\n')
    writer.writerow(['prec','admission','scheduler','mark_sending','transport','receipt','visibility'])
    for i,row in enumerate(groups.values()):
        times = [row[k] for k in 'begin admit dispatch send receive stored observed'.split()]
        if times!=sorted(times):
            raise ValueError('timestamp order')
        writer.writerow(['ZOPR'[i%4],*[round((b-a)/1e6,6) for a,b in zip(times,times[1:])]])


if __name__=='__main__':
    root = Path(sys.argv[1]).resolve()
    if sys.argv[2:]==['collect']:
        collect(root)
    elif sys.argv[2:]==['measure']:
        measure(root)
    elif len(sys.argv)==4 and sys.argv[2]=='build':
        dest = Path(sys.argv[3]).resolve()
        dest.mkdir()
        build(root,dest)
    elif len(sys.argv)==2:
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp)
            build(root,probe)
            measure(probe)
    else:
        raise SystemExit('use STACK, STACK build NEW_DIR or DIR measure')
