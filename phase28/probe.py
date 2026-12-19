"""Relink Core and optionally the loopback modem in a new probe directory. Keep the baseline executable intact."""
from pathlib import Path
import os
import subprocess
import sys

owners=sys.argv[-1]=="--owners"
if owners: sys.argv.pop()
handoff=sys.argv[-1]=='--handoff'
if handoff: sys.argv.pop()
root,out=(Path(x).resolve() for x in sys.argv[1:])
out.mkdir()
(out/'bP').mkdir()
for d in ('P','contracts'):
    (out/d).symlink_to(root/d,target_is_directory=True)
src=root/'P/src/appliance-core/src'
code=(src/'core.cpp').read_text()


def replace(site,text):
    global code
    if code.count(site)!=1:
        raise ValueError(site)
    code=code.replace(site,text)


for after in ('if (!o.resend_of.empty()) {','// The air heard now restarts the gap;'):
    lock='std::lock_guard<std::mutex> g(mu_);'
    replace(lock+'\n    '+after,'delivery::Lock sample28;\n    '+lock+
            '\n    sample28.acquired=probe::now();\n    '+after)
replace('if (cfg_.instant_loopback) store_.atomic(insert);',
        'if (cfg_.instant_loopback) { delivery::Transaction tx("E",m.id,sample28); store_.atomic(insert); }')
replace('if (new_batch) {\n                store_.atomic(insert);',
        'if (new_batch) {\n                { delivery::Transaction tx("R",f.id,sample28); store_.atomic(insert); }')
site='const auto event = without_dial_tags("acked by " + f.src);'
replace(site,site+'\n                        { delivery::Transaction tx("A",f.id,sample28);')
site='record_event(f.id, event);\n                        });'
replace(site,site+' }')
extra=[]
if handoff:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from phase29.instrument import inject
    code,extra=inject(code,src,out)
    if owners:
        from phase30.instrument import inject as holders
        code=holders(code)
(out/'core.cpp').write_text(code)
includes=['-I',os.environ['SQLITE_INCLUDE']] if 'SQLITE_INCLUDE' in os.environ else []
subprocess.run(['c++','-std=c++17','-O3','-DNDEBUG','-fPIC','-I',src,*includes,
                '-include',Path(__file__).resolve().with_name('trace.h'),out/'core.cpp',*extra,
                '-Wl,--wrap=sqlite3_exec,--export-dynamic-symbol=fsync,--export-dynamic-symbol=fdatasync',
                'CMakeFiles/appliance-core.dir/src/main.cpp.o','CMakeFiles/pna_core_startup.dir/src/core_startup.cpp.o',
                'libpna_core.a','libpna_ale.a','-l:libsqlite3.so.0','-lcrypto','-lz','-lexpat','-ldl','-pthread',
                '-o',out/'bP/appliance-core'],cwd=root/'bP',check=True)
