from pathlib import Path
import os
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
replace('int fd = -1;', 'int fd = -1; trace41::tr = {};')
replace('                if (wait_readable(listen_fd_, 200) != 1) continue;', '''
                auto& tr = trace41::tr;
                auto before = trace41::wait_ns();
                tr.poll_start = trace41::stamp();
                if (wait_readable(listen_fd_, 200) != 1) continue;
                tr.readable = trace41::stamp();
                tr.poll_wait = before<0 ? -1 : trace41::wait_ns()-before;''')
replace('                fd = accept(listen_fd_, nullptr, nullptr);',
        '                fd = accept(listen_fd_, nullptr, nullptr); tr.accepted=trace41::stamp();')
replace(r'if (!send_all(fd, handler_(line) + "\n")) {',r'''
            auto& tr = trace41::tr;
            auto w = trace41::wait_ns();
            trace41::Switches initial;
            tr.mark(0);
            auto start = tr.base;
            auto response = handler_(line) + "\n";
            tr.mark(-1);
            auto ready = tr.base;
            trace41::Switches last;
            tr.forced=last.usage.ru_nivcsw-initial.usage.ru_nivcsw;
            tr.yielded=last.usage.ru_nvcsw-initial.usage.ru_nvcsw;
            auto delay = w<0 ? -1 : trace41::wait_ns()-w;
            bool sent = send_all(fd, response);
            auto done = trace41::stamp();
            if (line == R"({"cmd": "status"})") {
                sockaddr_in peer{}, local{};
                socklen_t len = sizeof(peer);
                if (!getpeername(fd,(sockaddr*)&peer,&len) &&
                    !getsockname(fd,(sockaddr*)&local,&len))
                    fprintf(stderr,"TRACE41 %u %u %lld %lld %lld %lld %lld %lld %lld %lld%s\n",
                        unsigned(ntohs(local.sin_port)),unsigned(ntohs(peer.sin_port)),
                        tr.accepted,start,ready,done,tr.accepted-tr.readable,
                        tr.readable-tr.poll_start,tr.poll_wait,delay,tr.data().c_str());
            }
            if (!sent) {''')
(out/'line.cpp').write_text(code)
code=(src/'api_station.cpp').read_text()
replace('const StatusHead s = host.status_head();',
        'trace41::tr.mark(1); const StatusHead s = host.status_head(); trace41::tr.mark(2);')
replace('host.usage_sources(srcs, sent_ids);',
        'trace41::tr.mark(3); host.usage_sources(srcs, sent_ids); trace41::tr.mark(2);')
replace('w.field("advisor", host.advisor_name());',
        'trace41::tr.mark(4); w.field("advisor", host.advisor_name());')
(out/'station.cpp').write_text(code)
subprocess.run(['c++','-std=c++17','-O3','-DNDEBUG','-fPIC','-I',src,'-include',here/'trace.h',
                out/'line.cpp',out/'station.cpp',here/'wrap.cpp',
                '-Wl,--wrap=sqlite3_prepare_v2,--wrap=sqlite3_step',
                'CMakeFiles/appliance-core.dir/src/main.cpp.o','CMakeFiles/pna_core_startup.dir/src/core_startup.cpp.o',
                'libpna_core.a','libpna_ale.a','-l:libsqlite3.so.0','-lcrypto','-lz','-lexpat','-ldl','-pthread',
                '-o',out/'bP/appliance-core'],cwd=root/'bP',check=True)
