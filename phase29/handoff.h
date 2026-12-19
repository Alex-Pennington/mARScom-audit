#pragma once
#include "../phase25/meter.h"
#include <sys/syscall.h>
#include <unistd.h>
#include <cstdlib>

namespace hop {
using namespace probe;
struct Flight {
    std::string id;
    char leg=0;
    long long signal=0,tick=0,pick=0,send=0,post=0,pop=0,callback=0,last=0;
    long long scheduler=0,dispatch=0,queue=0,port=0,receive=0,base=0,locks=0,chunks=0;
};
inline thread_local Flight flight;
inline std::mutex gate;
inline std::map<const void*,long> tids;
inline std::map<const void*,Flight> slots;
inline void worker(const void* p) {
    std::lock_guard<std::mutex> g(gate);
    tids[p]=syscall(SYS_gettid);
}
// Read the target thread's Linux runnable delay at each cross-thread handoff.
inline long long target(const void* p) {
    char path[100];
    snprintf(path,sizeof(path),"/proc/self/task/%ld/schedstat",tids.at(p));
    auto f=fopen(path,"r");
    long long cpu,wait;
    if (!f || fscanf(f,"%lld %lld",&cpu,&wait)!=2) std::abort();
    fclose(f);
    return wait;
}
inline void signal(const void* core,const std::string& id,char leg) {
    std::lock_guard<std::mutex> g(gate);
    Flight a;
    a.id=id;
    a.leg=leg;
    a.scheduler=target(core);
    a.signal=now();
    if (!slots.emplace(core,a).second) std::abort();
}
inline void tick(const void* core) {
    std::lock_guard<std::mutex> g(gate);
    if (!slots.count(core)) return;
    auto& a=slots.at(core);
    if (!a.tick) {
        a.tick=now();
        a.dispatch=wait_ns();
        a.scheduler=a.dispatch-a.scheduler;
    }
}
inline void pick(const void* core,const std::string& id,char leg) {
    std::lock_guard<std::mutex> g(gate);
    flight=slots.at(core);
    slots.erase(core);
    if (flight.id!=id || flight.leg!=leg || !flight.tick) std::abort();
    flight.pick=now();
}
inline void post(const void* modem) {
    std::lock_guard<std::mutex> g(gate);
    flight.dispatch=wait_ns()-flight.dispatch;
    flight.queue=target(modem);
    flight.post=now();
    if (!slots.emplace(modem,flight).second) std::abort();
}
inline void pop(const void* modem) {
    auto t=now(),w=wait_ns();
    std::lock_guard<std::mutex> g(gate);
    flight=slots.at(modem);
    slots.erase(modem);
    flight.pop=t;
    flight.queue=w-flight.queue;
    flight.port=w;
}
inline void callback() {
    flight.callback=now();
    flight.base=wait_ns();
    flight.port=flight.base-flight.port;
}
inline void chunk(long long start,long long acquired,long long initial) {
    ++flight.chunks;
    flight.last=start;
    flight.locks+=acquired-start;
    flight.receive=initial-flight.base;
}
inline void complete() {
    auto& a=flight;
    fprintf(stderr,"HOP29 %s %c %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld\n",
            a.id.c_str(),a.leg,a.signal,a.tick,a.pick,a.send,a.post,a.pop,a.callback,a.last,
            a.scheduler,a.dispatch,a.queue,a.port,a.receive,a.locks,a.chunks);
}
}
