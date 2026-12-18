"""Relink the diagnostic translation units without changing the release executable."""
from pathlib import Path
import subprocess
import sys
import os
from stages import FLAGS

here=Path(__file__).resolve().parent
includes=['-I',os.environ['SQLITE_INCLUDE']] if 'SQLITE_INCLUDE' in os.environ else []

timing = sys.argv[-1]=="--timing"
if timing: sys.argv.pop()
root, out = (Path(x).resolve() for x in sys.argv[1:])
src = root/'P/src/appliance-core/src'
build = root/'bP'
targeted = 'arrival->ready.wait_for' in (src/'core.cpp').read_text()
(out/'bP').mkdir(parents=True)
for name in ('P','contracts'):
    (out/name).symlink_to(root/name, target_is_directory=True)


def instrument(name, changes):
    code = (src/name).read_text()
    for site, extra in changes:
        if code.count(site)!=1:
            raise ValueError(site)
        code = code.replace(site,site+'\n'+extra)
    if targeted and name=='line_server.cpp':
        code=code.replace('API25 %u','API26 %u')
    if name=='line_server.cpp':
        if timing:
            code=code.replace('auto ready=meter', 'timing::trace={}; auto ready=meter')
            site='fprintf(stderr,"API26'
            if code.count(site)!=1: raise ValueError("missing admission probe")
            code=code.replace(site, r'''auto& z=timing::trace;
        fprintf(stderr,"SYNC27 %u %lld %lld %lld %lld %lld %lld\n",unsigned(ntohs(remote.sin_port)),
                z.commit_wait,z.wal,z.wal_cpu,z.wal_wait,z.calls,z.other);
        '''+site)
        code=code.replace('send_all(fd, handler_(line)', 'send_all(fd, response')
    (out/name).write_text(code)
    subprocess.run(['c++','-std=c++17','-O3','-DNDEBUG','-fPIC','-I',src,
                    '-include',here/'meter.h',*(['-include',here.parent/'phase27/sync.h'] if timing and name=='line_server.cpp' else []),*includes,'-c',out/name,
                    '-o',out/(Path(name).stem+'.o')],check=True)


instrument('loopback_modem.cpp', [
    ('pending_.push_back(bytes);','probe::post(this);'),
    ('std::unique_lock<std::mutex> lk(mu_);','auto parked23 = probe::wait_ns();'),
    ('cv_.wait(lk, [this] { return !running_ || !pending_.empty(); });',
     'if (running_) probe::wake(this, parked23, probe::now());'),
    ('if (!peer->open || !peer->cb.on_rx) continue;', 'probe::rx.entered = probe::now();')
])
instrument('api_server.cpp', [
    ('    if (cmd == "get") {','meter::current.transition(meter::view);'),
    ('auto view = core.message_view(req["id"]);','meter::current.transition(meter::message);'),
    ('write_message(w, core, view->message, false, &*view);','meter::current.transition(meter::extras);'),
    ('write_inbox_extras(w, core, *view, rd == "Y" || rd == "y" || rd == "true" || rd == "1");',
     'meter::current.transition(meter::finish);')
])
instrument('core.cpp', [
    ('++arrival->readers;\n        try {' if targeted else 'auto generation = received_generation_;',
     'meter::Scope waiting25(meter::arrival);'),
    ('        Answer a = acks_.front();','probe::dispatch=a.f.id;'),
    ('void Core::handle_rx(const std::string& bytes) {\n    raw_rx(bytes);','auto lock23=probe::now();'),
    ('    std::lock_guard<std::mutex> g(mu_);\n    // The air heard now restarts the gap; a late decode\'s bytes do not (kLateDecodeS).',
     'probe::rx.locks+=probe::now()-lock23; ++probe::rx.chunks;'),
    ('        if (f.type == FrameType::Ack) {','probe::observed(f.id);'),
    ('                            record_event(f.id, event);\n                        });',
     'fprintf(stderr,"COMMIT23 %s %lld\\n", f.id.c_str(),probe::now());')
])
instrument('line_server.cpp', [
    ('#include <sys/socket.h>', '#include <netinet/in.h>'),
    ('void LineServer::client_loop(int fd) {', """
        auto entered=probe::now();
        sockaddr_in remote{};
        socklen_t size=sizeof(remote);
        if (getpeername(fd,reinterpret_cast<sockaddr*>(&remote),&size)) throw std::runtime_error("peer");
        auto initial=probe::wait_ns();
    """),
    ('== std::string::npos) continue;', """
        auto ready=meter::current.begin();
        auto response=handler_(line);
        auto done=meter::current.end();
        auto delay=probe::wait_ns()-initial;
        fprintf(stderr,"API25 %u %lld %lld %lld %lld%s\\n",unsigned(ntohs(remote.sin_port)),entered,ready,done,delay,meter::current.serialize().c_str());
    """)
])
subprocess.run(['c++','-std=c++17','-O3',*includes,*(['-DTRACE_ADMISSION'] if targeted else []),
                *(['-DTIMING27'] if timing else []),'-c',here/'wrap.cpp','-o',out/'wrap.o'],check=True)
subprocess.run(['c++',*FLAGS,*(['-Wl,--export-dynamic-symbol=fsync,--export-dynamic-symbol=fdatasync'] if timing else []),'-o',out/'bP/appliance-core',out/'api_server.o',out/'wrap.o',out/'line_server.o',out/'core.o',out/'loopback_modem.o',
    'CMakeFiles/appliance-core.dir/src/main.cpp.o','CMakeFiles/pna_core_startup.dir/src/core_startup.cpp.o',
    'libpna_core.a','libpna_ale.a','-l:libsqlite3.so.0','-lcrypto','-lz','-lexpat','-ldl','-pthread'],
    cwd=build,check=True)
