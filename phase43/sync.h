// Only linked into the disposable Linux timing executable.
#pragma once
#include <sys/syscall.h>
#include <unistd.h>
#include <cerrno>
#include <cstring>
namespace timing {
struct Trace {
    bool active=false;
    long long starts[32]{}, ends[32]{};
    const char* wal_path="/A.db-wal";
    long long commit_wait=0, wal=0, wal_wait=0, wal_cpu=0, calls=0, other=0;
};
inline thread_local Trace trace;
struct Commit {
    long long start;
    Commit() : start(probe::wait_ns()) { trace.active=true; }
    ~Commit() {
        trace.active=false;
        trace.commit_wait+=probe::wait_ns()-start;
    }
};
inline int sync(int fd, long number) {
    if (!trace.active) return syscall(number,fd);
    auto wait=probe::wait_ns();
    auto a=meter::sample();
    int rc=syscall(number,fd);
    int saved=errno;
    auto b=meter::sample();
    auto delay=probe::wait_ns()-wait;
    char path[64], name[4096];
    snprintf(path,sizeof path,"/proc/self/fd/%d",fd);
    auto n=readlink(path,name,sizeof(name)-1);
    if (n<=0 || n>=4095 || rc) std::abort();
    name[n]=0;
    auto base=strrchr(name,'/');
    if (base && !strcmp(base,trace.wal_path)) {
        if (trace.calls==32) std::abort();
        trace.starts[trace.calls]=a.wall;
        trace.ends[trace.calls]=b.wall;
        ++trace.calls;
        trace.wal+=b.wall-a.wall;
        trace.wal_cpu+=b.cpu-a.cpu;
        trace.wal_wait+=delay;
    } else trace.other+=b.wall-a.wall;
    errno=saved;
    return rc;
}
}
#ifndef TIMING_STATE_ONLY
extern "C" int fdatasync(int fd) { return timing::sync(fd,SYS_fdatasync); }
extern "C" int fsync(int fd) { return timing::sync(fd,SYS_fsync); }
#endif
