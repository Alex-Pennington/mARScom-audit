#pragma once
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <fcntl.h>
#include <netinet/in.h>
#include <sys/resource.h>
#include <unistd.h>
#include <string>

namespace audit45 {
using ns=long long;
inline ns stamp(clockid_t id=CLOCK_MONOTONIC) {
    timespec ts{};
    if (clock_gettime(id,&ts)) std::abort();
    return ts.tv_sec*1000000000LL+ts.tv_nsec;
}
struct Point {
    ns wall,cpu,wait,forced;
};
inline Point sample() {
    static thread_local int fd=open("/proc/thread-self/schedstat",O_RDONLY|O_CLOEXEC);
    char buf[128]{};
    ns used,wait;
    rusage ru{};
    if (pread(fd,buf,sizeof(buf)-1,0)<=0 || sscanf(buf,"%lld %lld",&used,&wait)!=2 ||
        getrusage(RUSAGE_THREAD,&ru)) std::abort();
    return {stamp(),stamp(CLOCK_THREAD_CPUTIME_ID),wait,ru.ru_nivcsw};
}
struct Trace {
    Point points[40]{};
    int count=0, kind=0;
    bool queued=false;
    void mark() {
        if (count==40) std::abort();
        points[count++]=sample();
    }
    void emit(int fd) {
        if (!kind) return;
        sockaddr_in peer{}, local{};
        socklen_t len=sizeof(peer);
        if (getpeername(fd,(sockaddr*)&peer,&len) || getsockname(fd,(sockaddr*)&local,&len))
            std::abort();
        std::string s;
        for (int i=0;i<count;i++) {
            auto& x=points[i];
            for (ns v:{x.wall,x.cpu,x.wait,x.forced}) s+=" "+std::to_string(v);
        }
        fprintf(stderr,"PATH45 %u %u %d %d%s\n",unsigned(ntohs(local.sin_port)),
                unsigned(ntohs(peer.sin_port)),kind,int(queued),s.c_str());
    }
};
inline thread_local Trace tr;
inline void mark() { tr.mark(); }
}

namespace audit45 {
inline void delivery(const std::string& id, const char* stage) {
    fprintf(stderr,"DEL45 %s %s %lld\n",id.c_str(),stage,stamp());
}
}
