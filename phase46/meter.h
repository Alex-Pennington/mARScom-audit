#pragma once
#include "../phase45/trace.h"
#include <cstring>

namespace meter46 {
using namespace audit45;
struct Get {
    const std::string id;
    Point start=sample(), view{};
    ~Get() {
        auto end=sample();
        fprintf(stderr,"GET46 %s %lld %lld %lld %lld %lld\n",id.c_str(),
                start.wall,view.wall,end.wall,end.cpu-start.cpu,end.wait-start.wait);
    }
};
inline thread_local Point route[4];
inline void checkpoint(int i) {
    if (tr.kind==2) route[i]=i ? sample() : tr.points[tr.count-1];
}
inline void report_route(const std::string& id) {
    std::string s;
    for (auto x:route)
        for (ns v:{x.wall,x.cpu-route[0].cpu,x.wait-route[0].wait})
            s+=" "+std::to_string(v);
    fprintf(stderr,"ROUTE46 %s%s\n",id.c_str(),s.c_str());
}
struct SQL {
    Point start;
    ns begin,step,prepare,other,commit,sync,cpu,wait,calls;
    const char* phase;
    bool committing;
};
inline thread_local SQL sql;
inline void start(const char* phase) {
    sql={};
    sql.phase=phase;
    sql.start=sample();
}
inline void finish(const std::string& id, Point end=sample()) {
    auto& x=sql;
    fprintf(stderr,"SQL46 %s %s %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld\n",
            id.c_str(),x.phase,x.start.wall,end.wall,end.cpu-x.start.cpu,end.wait-x.start.wait,
            x.begin,x.prepare,x.step,x.other,x.commit,x.sync,x.cpu,x.wait,x.calls);
    x.phase=nullptr;
}
inline void event(const std::string& id,const char* stage) {
    auto boundary=sample();
    delivery(id,stage);
    if (!strcmp(stage,"attempt") || !strcmp(stage,"rx") || !strcmp(stage,"ack")) start(stage);
    else finish(id,boundary);
}
}
