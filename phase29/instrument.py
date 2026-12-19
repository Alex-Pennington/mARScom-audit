"""Inject handoff marks into disposable source copies only."""
from pathlib import Path


def inject(code,src,out):
    header=Path(__file__).with_name('handoff.h').resolve()
    def after(s,site,extra):
        if s.count(site)!=1:
            raise ValueError(site)
        return s.replace(site,site+'\n    '+extra)

    for site,mark in [
        ('void Core::loop() {','hop::worker(this);'),
        ('void Core::tick() {\n    std::lock_guard<std::mutex> g(mu_);','hop::tick(this);'),
        ('Answer a = acks_.front();',"""hop::pick(this,a.f.id,'A');"""),
        ('f.id = next->id;',"""hop::pick(this,next->id,'R');"""),
        ('// can deliver to a peer. No callback or modem I/O inside the transaction.',
         'delivery::Lock attempt29; attempt29.acquired=probe::now(); delivery::Transaction tx29("D",f.id,attempt29);'),
        ('sample28.acquired=probe::now();\n    // The air heard now restarts the gap; a late decode\'s bytes do not (kLateDecodeS).',
         'hop::chunk(sample28.start,sample28.acquired,sample28.initial);')
    ]:
        code=after(code,site,mark)
    for site,mark in [
        ('if (!held) wake_loopback_locked();',"if (!held) hop::signal(this,m.id,'R');"),
        ('acks_.push_back(a);\n            wake_loopback_locked();',"hop::signal(this,a.f.id,'A');")
    ]:
        if code.count(site)!=1:
            raise ValueError(site)
        code=code.replace(site,mark+'\n    '+site)
    if code.count('if (modem_->send(')!=2:
        raise ValueError('send sites')
    code=code.replace('if (modem_->send(', 'hop::flight.send=probe::now(); if (modem_->send(')
    modem=(src/'loopback_modem.cpp').read_text()
    for site,mark in [('void LoopbackModem::run() {','hop::worker(this);'),
                      ('pending_.push_back(bytes);','hop::post(this);'),
                      ('pending_.pop_front();','hop::pop(this);'),
                      ('if (!peer->open || !peer->cb.on_rx) continue;', 'hop::callback();'),
                      ('deliver(bytes);','hop::complete();')]:
        modem=after(modem,site,mark)
    path=out/'loopback_modem.cpp'
    path.write_text(modem)
    import subprocess
    obj=out/'loopback.o'
    subprocess.run(['c++','-std=c++17','-O3','-DNDEBUG','-fPIC','-I',src,'-include',header,'-c',path,'-o',obj],check=True)
    return code,['-include',header,obj]
