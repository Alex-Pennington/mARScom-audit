"""Instrument only a second executable assembled from the release source."""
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
here=Path(__file__).resolve().parent
units=[]


def unit(name,changes):
    code=(src/name).read_text()
    for site,replacement in changes:
        if code.count(site)!=1:
            raise ValueError((name,site,code.count(site)))
        code=code.replace(site,replacement)
    (out/name).write_text(code)
    units.append(out/name)


def before(site):
    return site,'audit44::mark(); '+site


def after(site):
    return site,site+' audit44::mark();'


unit('line_server.cpp',[
    ('int fd = -1;', 'int fd = -1; audit44::tr={}; audit44::mark();'),
    after('            std::lock_guard<std::mutex> leader(accept_mu_);'),
    ('pending_.pop_front();','pending_.pop_front(); audit44::tr.queued=true;'),
    before('                if (wait_readable(listen_fd_, 200) != 1) continue;'),
    before('                fd = accept(listen_fd_, nullptr, nullptr);'),
    after('                fd = accept(listen_fd_, nullptr, nullptr);'),
    before('            client_loop(fd);'),
    (r'if (!send_all(fd, handler_(line) + "\n")) {',r'''audit44::mark();
            auto response=handler_(line)+"\n";
            audit44::mark();
            bool delivered=send_all(fd,response);
            audit44::mark();
            audit44::tr.emit(fd);
            if (!delivered) {''')])
unit('api_server.cpp',[
    after('std::string ApiServer::handle(Core& core, const std::string& line) {'),
    after('std::string ApiServer::handle_call(Core& core, const std::string& line) {'),
    ('if (cmd == "send_acp127") return send_acp127(core, req);',
     'if (cmd == "send_acp127") { audit44::tr.kind=2; audit44::mark(); return send_acp127(core, req); }'),
    before('std::string id = core.submit_acp127(req["to_station"], m, text, &err,'),
    before('if (cfg_.instant_loopback) return admit(to, msg.prec, text, error, options, render);')])
unit('core.cpp',[
    before('Route rt = route_for(o.service, to, o.channel, o.route_service);'),
    after('const std::string source = service_address(rt.service, &why_no_address);'),
    ('std::lock_guard<std::mutex> g(mu_);\n    if (!o.resend_of.empty()) {',
     'audit44::mark(); std::lock_guard<std::mutex> g(mu_); audit44::mark();\n    if (!o.resend_of.empty()) {')])
unit('api_station.cpp',[
    ('const StatusHead s = host.status_head();',
     'audit44::tr.kind=1; audit44::mark(); const StatusHead s = host.status_head(); audit44::mark();'),
    ('host.usage_sources(srcs, sent_ids);',
     'audit44::mark(); host.usage_sources(srcs, sent_ids); audit44::mark();'),
    before('w.field("advisor", host.advisor_name());')])
flags=(root/'bP/CMakeFiles/pna_core.dir/flags.make').read_text().splitlines()
includes=shlex.split(next(x.split('=',1)[1] for x in flags if x.startswith('CXX_INCLUDES =')))
subprocess.run(['c++','-std=c++17','-O3','-DNDEBUG','-fPIC','-I',src,*includes,
                '-include',here/'trace.h',*units,
                'CMakeFiles/appliance-core.dir/src/main.cpp.o','CMakeFiles/pna_core_startup.dir/src/core_startup.cpp.o',
                'libpna_core.a','libpna_ale.a','-l:libsqlite3.so.0','-lcrypto','-lz','-lexpat','-ldl','-pthread',
                '-o',out/'bP/appliance-core'],cwd=root/'bP',check=True)
