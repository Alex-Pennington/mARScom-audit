"""Relink a diagnostic-only core. Never enable logging on a deployed station."""
from pathlib import Path
import subprocess
import sys

root, out = (Path(x).resolve() for x in sys.argv[1:])
src = root/'P/src/appliance-core/src'
build = root/'bP'
(out/'bP').mkdir(parents=True)
for name in ('P','contracts'):
    (out/name).symlink_to(root/name, target_is_directory=True)
code = (src/'core.cpp').read_text()
prefix = r'''
#include <cstdio>
#include <ctime>
#include <string>
static long long stamp22() {
    timespec t{};
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}
static void event22(const std::string& id, const char* stage, long long when=stamp22()) {
    fprintf(stderr, "ACK22 %s %s %lld\n", id.c_str(), stage, when);
}
'''
for site, extra in [
    ('void Core::handle_tx_done(bool ok, const std::string& err) {', 'auto entered22 = stamp22();'),
    ('Frame f = *on_air_;', '''if (f.type != FrameType::Ack) {
        event22(f.id,"tx_callback",entered22);
        event22(f.id,"tx_locked");
    }'''),
    ('                store_.atomic(insert);\n                ++received_generation_;', 'event22(f.id,"received");'),
    ('            acks_.push_back(a);\n            wake_loopback_locked();', 'event22(f.id,"queued");'),
    ('        Answer a = acks_.front();', 'event22(a.f.id,"selected");'),
    ('            on_air_ = a.f;', 'event22(a.f.id,"submitted");'),
    ('        if (f.type == FrameType::Ack) {\n            auto m = store_.get(f.id);', 'event22(f.id,"observed");'),
    ('                            record_event(f.id, event);\n                        });', 'event22(f.id,"committed");'),
]:
    if code.count(site) != 1:
        raise ValueError(site)
    code = code.replace(site,site+'\n'+extra)
(out/'core.cpp').write_text(prefix + code)
subprocess.run(['c++','-std=c++17','-O3','-DNDEBUG','-fPIC','-I',src,'-c',out/'core.cpp',
                '-o',out/'core.o'],check=True)
subprocess.run(['c++','-o',out/'bP/appliance-core',out/'core.o',
    'CMakeFiles/appliance-core.dir/src/main.cpp.o','CMakeFiles/pna_core_startup.dir/src/core_startup.cpp.o',
    'libpna_core.a','libpna_ale.a','-l:libsqlite3.so.0','-lcrypto','-lz','-lexpat','-ldl','-pthread'],
    cwd=build,check=True)
