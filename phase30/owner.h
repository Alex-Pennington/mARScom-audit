#pragma once
#include "../phase29/handoff.h"
#include <deque>
#include <algorithm>
namespace owner {
using Time=long long;
struct Span {Time start,end;const char* name;};
inline std::mutex guard;
inline std::map<const void*,std::deque<Span>> spans;
struct Hold {
    std::mutex& key;
    const char* name;
    Time start=probe::now();
    ~Hold() {
        auto end=probe::now();
        std::lock_guard<std::mutex> lock(guard);
        auto& q=spans[&key];
        q.push_back({start,end,name});
        if (q.size()>512) q.pop_front();
    }
};
inline void observe(std::mutex& key,Time start,Time acquired) {
    auto& a=hop::flight;
    if (a.leg!='A') return;
    std::lock_guard<std::mutex> lock(guard);
    auto& q=spans[&key];
    Time tx=0,tick=0,view=0,other=0;
    for (auto it=q.rbegin();it!=q.rend() && it->end>start;++it) {
        auto overlap=std::min(acquired,it->end)-std::max(start,it->start);
        if (overlap<=0) continue;
        std::string name=it->name;
        (name=="handle_tx_done"?tx:name=="tick"?tick:name=="message_view"?view:other)+=overlap;
    }
    fprintf(stderr,"OWNER30 %s %lld %lld %lld %lld %lld %lld\n",a.id.c_str(),a.chunks,
            acquired-start,tx,tick,view,other);
}
}
