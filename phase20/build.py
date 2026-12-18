"""Relink two translation units in a separate disposable Release tree."""
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parent
root, out = [Path(x).resolve() for x in sys.argv[1:]]
src = root/'P/src/appliance-core/src'
build = root/'bP'
(out/'bP').mkdir(parents=True)
for name in ('P','contracts'):
    (out/name).symlink_to(root/name, target_is_directory=True)
server = (src/'line_server.cpp').read_text()
pooled = 'void LineServer::worker_loop()' in server
prefix = 'namespace trace20 { thread_local long long accepted_at; }\n'
if pooled:
    # One process can host two listeners with different client locks.
    prefix += '''#include <map>
namespace trace20 {
std::map<int, ns> handoffs;
std::mutex timing_mu;
void push(int fd) {
    std::lock_guard<std::mutex> guard(timing_mu);
    handoffs[fd] = now();
}
void pop(int fd) {
    std::lock_guard<std::mutex> guard(timing_mu);
    accepted_at = handoffs.at(fd);
    handoffs.erase(fd);
}
}
'''
    handoff = [('pending_.push_back(fd);','trace20::push(fd); pending_.push_back(fd);'),
               ('active_.insert(fd);','active_.insert(fd); trace20::pop(fd);')]
else:
    handoff = [('[this, fd] { client_loop(fd); }',
                '[this, fd, accepted=trace20::now()] { trace20::accepted_at=accepted; client_loop(fd); }')]
for old, new in handoff + [
    ('KeyConnection conn;', 'auto started=trace20::now(); KeyConnection conn;'),
    ('if (!send_all(fd, handler_(line) +', '''trace20::Handler span(fd,trace20::accepted_at,started);
            auto reply = handler_(line);
            span.finish();
            if (!send_all(fd, reply +''')]:
    if server.count(old) != 1:
        raise ValueError(old)
    server = server.replace(old,new)
(out/'line_server.cpp').write_text(prefix+server)
core = (src/'core.cpp').read_text()
lock = 'std::lock_guard<std::mutex> g(mu_);'
if core.count(lock) < 10:
    raise ValueError('missing lock sites')
core = core.replace(lock, 'auto wait20=trace20::now(); '+lock+
                    ' trace20::counters.mutex+=trace20::now()-wait20; ++trace20::counters.locks;')
if pooled:
    site = 'std::optional<MessageView> Core::message_view(const std::string& id) {'
    guard = '    std::unique_lock<std::mutex> lock(mu_);'
    if core.count(site+'\n'+guard) != 1:
        raise ValueError('missing message view')
    core = core.replace(site+'\n'+guard,site+'\n    auto view_start=trace20::now();\n'+guard+
                        ' trace20::counters.mutex+=trace20::now()-view_start; ++trace20::counters.locks;')
(out/'core.cpp').write_text(core)
objects = []
for file in [out/'line_server.cpp', out/'core.cpp', here/'trace.cpp']:
    obj = out/(file.stem+'.o')
    subprocess.run(['c++','-O3','-DNDEBUG','-std=c++17','-fPIC','-I',src,'-include',here/'trace.h',
                    '-c',file,'-o',obj],check=True)
    objects.append(obj)
wrap = ['-Wl,--wrap=sqlite3_'+s for s in ('step','exec','prepare_v2')]
subprocess.run(['c++','-o',out/'bP/appliance-core',*objects,
    'CMakeFiles/appliance-core.dir/src/main.cpp.o','CMakeFiles/pna_core_startup.dir/src/core_startup.cpp.o',
    *wrap,'-Wl,--export-dynamic-symbol=fdatasync','libpna_core.a','libpna_ale.a',
    '-l:libsqlite3.so.0','-lcrypto','-lz','-lexpat','-ldl','-pthread'],cwd=build,check=True)
