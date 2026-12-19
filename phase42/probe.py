from pathlib import Path
import shlex
import subprocess
import sys

root,out=(Path(x).resolve() for x in sys.argv[1:])
out.mkdir()
(out/'bP').mkdir()
for d in ('P','contracts'):
    (out/d).symlink_to(root/d,target_is_directory=True)
src=root/'P/src/appliance-core/src'
code=(src/'line_server.cpp').read_text()
def replace(anchor, replacement):
    global code
    if code.count(anchor)!=1:
        raise ValueError(anchor)
    code=code.replace(anchor,replacement)

here=Path(__file__).resolve().parent
replace('namespace pna {','#include <netinet/in.h>\nnamespace pna {')
replace('int fd = -1;', 'int fd = -1; trace42::tr = {};')
replace('                if (wait_readable(listen_fd_, 200) != 1) continue;', '''
                auto& tr = trace42::tr;
                auto before = trace42::wait_ns();
                tr.poll_start = trace42::stamp();
                if (wait_readable(listen_fd_, 200) != 1) continue;
                tr.readable = trace42::stamp();
                tr.poll_wait = before<0 ? -1 : trace42::wait_ns()-before;''')
replace('                fd = accept(listen_fd_, nullptr, nullptr);',
        '                fd = accept(listen_fd_, nullptr, nullptr); tr.accepted=trace42::stamp();')
replace(r'if (!send_all(fd, handler_(line) + "\n")) {',r'''
            auto& tr = trace42::tr;
            auto w = trace42::wait_ns();
            trace42::Switches initial;
            tr.mark(0);
            auto start = tr.base;
            auto response = handler_(line) + "\n";
            tr.mark(-1);
            auto ready = tr.base;
            trace42::Switches last;
            tr.forced=last.usage.ru_nivcsw-initial.usage.ru_nivcsw;
            tr.yielded=last.usage.ru_nvcsw-initial.usage.ru_nvcsw;
            auto delay = w<0 ? -1 : trace42::wait_ns()-w;
            bool sent = send_all(fd, response);
            auto done = trace42::stamp();
            if (line == R"({"cmd": "status"})") {
                sockaddr_in peer{}, local{};
                socklen_t len = sizeof(peer);
                if (!getpeername(fd,(sockaddr*)&peer,&len) &&
                    !getsockname(fd,(sockaddr*)&local,&len))
                    fprintf(stderr,"TRACE42 %u %u %lld %lld %lld %lld %lld %lld %lld %lld%s\n",
                        unsigned(ntohs(local.sin_port)),unsigned(ntohs(peer.sin_port)),
                        tr.accepted,start,ready,done,tr.accepted-tr.readable,
                        tr.readable-tr.poll_start,tr.poll_wait,delay,tr.data().c_str());
            }
            if (!sent) {''')
(out/'line.cpp').write_text(code)
code=(src/'api_station.cpp').read_text()
replace('const StatusHead s = host.status_head();',
        'trace42::tr.mark(1); const StatusHead s = host.status_head(); trace42::tr.mark(2);')
replace('host.usage_sources(srcs, sent_ids);',
        'trace42::tr.mark(3); host.usage_sources(srcs, sent_ids); trace42::tr.mark(2);')
replace('w.field("advisor", host.advisor_name());',
        'trace42::tr.mark(4); w.field("advisor", host.advisor_name());')
(out/'station.cpp').write_text(code)
# Recompile only the instrumented units with the release include paths.
def lock(function,guard,site):
    start=code.index(function)
    end=code.index('\n}',start)
    body=code[start:end]
    if body.count(guard)!=1:
        raise ValueError(function)
    replace(body,body.replace(guard,'trace42::Acquisition sample(trace42::'+site+');\n    '+
                              guard+'\n    trace42::Held holding(sample);'))


units=[]
for name in ('core','store','bbs'):
    code=(src/(name+'.cpp')).read_text()
    if name=='core':
        for fn,site in [('CoreStatus Core::status() {','Status'),('Core::part_asks() {','Parts')]:
            lock(fn,'std::lock_guard<std::mutex> g(mu_);',site)
    elif name=='store':
        lock('QueueCounts Store::counts() {','std::lock_guard<std::mutex> lock(counts_->mu);','Counts')
    else:
        lock('Engine& engine(Core& core) {','std::lock_guard<std::mutex> g(g_mu);','Registry')
        lock('Settings Engine::settings() {','std::lock_guard<std::recursive_mutex> g(mu_);','Settings')
        lock('int Engine::auto_sent_last_hour() {','std::lock_guard<std::recursive_mutex> g(mu_);','Auto')
        replace('if (!e) e = std::make_unique<Engine>(core);',r'''if (!e) {
        auto w=trace42::wait_ns(), c=trace42::cpu(), t=trace42::stamp();
        e=std::make_unique<Engine>(core);
        auto end=trace42::stamp(), cost=trace42::cpu()-c;
        fprintf(stderr,"INIT42 %lld %lld %lld %lld\n",t,end,cost,w<0 ? -1 : trace42::wait_ns()-w);
    }''')
    unit=out/(name+'.cpp')
    unit.write_text(code)
    units.append(unit)
flags=(root/'bP/CMakeFiles/pna_core.dir/flags.make').read_text().splitlines()
includes=shlex.split(next(x.split('=',1)[1] for x in flags if x.startswith('CXX_INCLUDES =')))
subprocess.run(['c++' ,'-std=c++17','-O3','-DNDEBUG','-fPIC','-I',src,'-include',here/'trace.h',
                *includes,*units,out/'line.cpp',out/'station.cpp',here/'wrap.cpp',
                '-Wl,--wrap=sqlite3_prepare_v2,--wrap=sqlite3_step,--wrap=sqlite3_reset,--wrap=sqlite3_clear_bindings,--wrap=sqlite3_column_text,--wrap=sqlite3_column_bytes,--wrap=sqlite3_column_int64',
                'CMakeFiles/appliance-core.dir/src/main.cpp.o','CMakeFiles/pna_core_startup.dir/src/core_startup.cpp.o',
                'libpna_core.a','libpna_ale.a','-l:libsqlite3.so.0','-lcrypto','-lz','-lexpat','-ldl','-pthread',
                '-o',out/'bP/appliance-core'],cwd=root/'bP',check=True)
