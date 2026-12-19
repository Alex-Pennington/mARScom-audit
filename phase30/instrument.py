from pathlib import Path
import re

def inject(code):
    # Lifetime ends before lock_guard releases mu_. Never count a CV wait as a hold.
    code=re.sub(r'std::lock_guard<std::mutex> (\w+)\(mu_\);',
                r'\g<0> owner::Hold hold_\1{mu_,__func__};',code)
    for site,add in [
        ('hop::chunk(sample28.start,sample28.acquired,sample28.initial);',
         'owner::observe(mu_,sample28.start,sample28.acquired);'),
        ('auto m = store_.get(id);\n    if (!m && cfg_.instant_loopback',
         '')]:
        if code.count(site)!=1:
            raise ValueError(site)
        if add:
            code=code.replace(site,site+' '+add)
    # message_view may park on a condition. Account only the two locked sections.
    site='auto m = store_.get(id);\n    if (!m && cfg_.instant_loopback'
    code=code.replace(site,'auto m = [&]{ owner::Hold read{mu_,"message_view"}; return store_.get(id); }();\n    if (!m && cfg_.instant_loopback')
    site='auto receipt = m->direction == "out"'
    if code.count(site)!=1: raise ValueError(site)
    code=code.replace(site,'owner::Hold view{mu_,__func__}; '+site)
    # Count incomplete chunks but do not report a mutex acquisition for them.
    site='pair_parser_.dropped() == dropped)\n            return;'
    if 'pair_parser_.feed' in code:
        if code.count(site)!=1: raise ValueError(site)
        code=code.replace(site,'pair_parser_.dropped() == dropped) { ++hop::flight.chunks; return; }')
    return '#include "'+str(Path(__file__).with_name('owner.h').resolve())+'"\n'+code
