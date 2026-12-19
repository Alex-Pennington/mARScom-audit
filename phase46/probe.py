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
    return site,'audit45::mark(); '+site


def after(site):
    return site,site+' audit45::mark();'


unit('line_server.cpp',[
    ('int fd = -1;', 'int fd = -1; audit45::tr={}; audit45::mark();'),
    after('            std::lock_guard<std::mutex> leader(accept_mu_);'),
    ('pending_.pop_front();','pending_.pop_front(); audit45::tr.queued=true;'),
    before('                if (wait_readable(listen_fd_, 200) != 1) continue;'),
    before('                fd = accept(listen_fd_, nullptr, nullptr);'),
    after('                fd = accept(listen_fd_, nullptr, nullptr);'),
    before('            client_loop(fd);'),
    (r'if (!send_all(fd, handler_(line) + "\n")) {',r'''audit45::mark();
            auto response=handler_(line)+"\n";
            audit45::mark();
            bool delivered=send_all(fd,response);
            audit45::mark();
            audit45::tr.emit(fd);
            if (!delivered) {''')])
unit('route.cpp',[

        ('const std::string to = clean_call(ask.to);','meter46::checkpoint(1); const std::string to = clean_call(ask.to);'),
        ('if (!all && book && !to.empty())','meter46::checkpoint(2); if (!all && book && !to.empty())'),
        ('std::string svc = ask.service;', 'meter46::checkpoint(3); std::string svc = ask.service;')])
unit('api_server.cpp',[
    ('auto view = core.message_view(req["id"]);','meter46::Get timer46{req["id"]}; auto view = core.message_view(req["id"]); timer46.view=audit45::sample();'),
    after('std::string ApiServer::handle(Core& core, const std::string& line) {'),
    after('std::string ApiServer::handle_call(Core& core, const std::string& line) {'),
    ('if (cmd == "send_acp127") return send_acp127(core, req);',
     'if (cmd == "send_acp127") { audit45::tr.kind=2; audit45::mark(); return send_acp127(core, req); }'),
    before('std::string id = core.submit_acp127(req["to_station"], m, text, &err,'),
    before('if (cfg_.instant_loopback) return admit(to, msg.prec, text, error, options, render);')])
unit('core.cpp',[
    ('Route rt = route_for(o.service, to, o.channel, o.route_service);',
     'audit45::mark(); meter46::checkpoint(0); Route rt = route_for(o.service, to, o.channel, o.route_service); audit45::mark();'),
    ('const std::string source = service_address(rt.service, &why_no_address);',
     'audit45::mark(); const std::string source = service_address(rt.service, &why_no_address); audit45::mark();'),
    ('if (cfg_.instant_loopback) store_.atomic(insert);',
     'if (cfg_.instant_loopback) { audit45::mark(); meter46::start("enqueue"); store_.atomic(insert); audit45::mark(); meter46::finish(m.id,audit45::tr.points[audit45::tr.count-1]); meter46::report_route(m.id); }'),
    before('        // The final serial can have more digits than the validation placeholder.'),
    before('        m.id = cfg_.station + "-" + std::to_string(store_.next_seq());\n        store_.insert(m);'),
    ('        record_event(m.id, event);\n    };','        record_event(m.id, event); audit45::mark();\n    };'),
    after('if (!held) wake_loopback_locked();'),
    ('store_.atomic([&] {\n            store_.mark_sending(f.id);',
     'meter46::event(f.id,"attempt"); store_.atomic([&] {\n            store_.mark_sending(f.id);'),
    ('if (modem_->send(bytes)) {','meter46::event(f.id,"handoff"); if (modem_->send(bytes)) {'),
    ('                store_.atomic(insert);\n                if (auto it = arrivals_',
     '                meter46::event(f.id,"rx"); store_.atomic(insert); meter46::event(f.id,"received");\n                if (auto it = arrivals_'),
    ('store_.atomic([&] {\n                            if (on_air_',
     'meter46::event(f.id,"ack"); store_.atomic([&] {\n                            if (on_air_'),
    ('record_event(f.id, event);\n                        });',
     'record_event(f.id, event);\n                        }); meter46::event(f.id,"acked");'),
    ('std::lock_guard<std::mutex> g(mu_);\n    if (!o.resend_of.empty()) {',
     'audit45::mark(); std::lock_guard<std::mutex> g(mu_); audit45::mark();\n    if (!o.resend_of.empty()) {')])
unit('api_station.cpp',[
    ('const StatusHead s = host.status_head();',
     'audit45::tr.kind=1; audit45::mark(); const StatusHead s = host.status_head(); audit45::mark();'),
    ('host.usage_sources(srcs, sent_ids);',
     'audit45::mark(); host.usage_sources(srcs, sent_ids); audit45::mark();'),
    before('w.field("advisor", host.advisor_name());')])
flags=(root/'bP/CMakeFiles/pna_core.dir/flags.make').read_text().splitlines()
includes=shlex.split(next(x.split('=',1)[1] for x in flags if x.startswith('CXX_INCLUDES =')))
subprocess.run(['c++','-std=c++17','-O3','-DNDEBUG','-fPIC','-I',src,*includes,
                '-include',here/'meter.h',*units,here/'sql.cpp',
                '-Wl,--wrap=sqlite3_exec,--wrap=sqlite3_step,--wrap=sqlite3_prepare_v2,--export-dynamic-symbol=fsync,--export-dynamic-symbol=fdatasync',
                'CMakeFiles/appliance-core.dir/src/main.cpp.o','CMakeFiles/pna_core_startup.dir/src/core_startup.cpp.o',
                'libpna_core.a','libpna_ale.a','-l:libsqlite3.so.0','-lcrypto','-lz','-lexpat','-ldl','-pthread',
                '-o',out/'bP/appliance-core'],cwd=root/'bP',check=True)
