#pragma once
#include <ctime>
#include <sys/resource.h>
#include <cstdio>
#include <fcntl.h>
#include <unistd.h>
#include <string>

namespace trace41 {
using ns = long long;
inline ns stamp(clockid_t id=CLOCK_MONOTONIC) {
    timespec t{};
    clock_gettime(id,&t);
    return t.tv_sec*1000000000LL+t.tv_nsec;
}
inline ns cpu() {return stamp(CLOCK_THREAD_CPUTIME_ID);}
inline ns wait_ns() {
    static thread_local int fd = open("/proc/thread-self/schedstat",O_RDONLY|O_CLOEXEC);
    char buf[128]{};
    ns used,wait;
    if (pread(fd,buf,sizeof(buf)-1,0)<=0 || sscanf(buf,"%lld %lld",&used,&wait)!=2) return -1;
    return wait;
}
struct Bucket {
    ns elapsed=0, cost=0, prepares=0, steps=0, prepare_ns=0, step_ns=0, sql_cpu=0;
};
struct Switches {
    rusage usage{};
    Switches() {
        if (getrusage(RUSAGE_THREAD,&usage)) _exit(91);
    }
};
struct Step {
    ns id,wall,cost,wait,forced,yielded;
};
struct Trace {
    Step steps[64]{};
    int count=0;
    ns forced=0, yielded=0;
    ns accepted=0, readable=0, poll_wait=0, poll_start=0, base=0, base_cpu=0;
    Bucket buckets[5]{};
    int index=-1;
    void mark(int next) {
        auto t=stamp(), c=cpu();
        if (index>=0) {
            auto& b=buckets[index];
            b.elapsed+=t-base;
            b.cost+=c-base_cpu;
        }
        base=t;
        base_cpu=c;
        index=next;
    }
    std::string data() const {
        std::string s;
        for (auto& b:buckets)
            for (ns v:{b.elapsed,b.cost,b.prepares,b.steps,b.prepare_ns,b.step_ns,b.sql_cpu})
                s+=" "+std::to_string(v);
        s+=" "+std::to_string(forced)+" "+std::to_string(yielded);
        for (int i=0;i<count;i++) {
            auto& x=steps[i];
            for (ns v:{x.id,x.wall,x.cost,x.wait,x.forced,x.yielded})
                s+=" "+std::to_string(v);
        }
        return s;
    }
};
inline thread_local Trace tr;
struct Query {
    int index=tr.index;
    bool prepare;
    ns t=0,c=0;
    Query(bool p):prepare(p) {
        if (index>=0) {t=stamp(); c=cpu();}
    }
    ~Query() {
        if (index<0) return;
        auto& b=tr.buckets[index];
        b.sql_cpu+=cpu()-c;
        if (prepare) {++b.prepares; b.prepare_ns+=stamp()-t;}
        else {++b.steps; b.step_ns+=stamp()-t;}
    }
};
}
