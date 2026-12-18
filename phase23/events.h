// Linux-only, disposable two-station probe. No payload logging.
#include <cstdio>
#include <ctime>
#include <string>
#include <mutex>
#include <map>
#include <stdexcept>

namespace probe {
inline long long now() {
    timespec t{};
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}
inline long long wait_ns() {
    auto f = fopen("/proc/thread-self/schedstat","r");
    long long cpu, wait;
    if (!f || fscanf(f,"%lld %lld",&cpu,&wait)!=2) throw std::runtime_error("schedstat");
    fclose(f);
    return wait;
}
struct Record {
    std::string id;
    long long posted=0, awake=0, entered=0, locks=0, chunks=0, parked_wait=0, awake_wait=0;
};
inline std::mutex guard;
inline std::map<const void*, Record> slots;
inline thread_local std::string dispatch;
inline thread_local Record rx;

inline void post(const void* modem) {
    std::lock_guard<std::mutex> g(guard);
    auto& slot=slots[modem];
    slot.id=dispatch;
    dispatch.clear();
    slot.posted=now();
}
inline void wake(const void* modem, long long parked, long long awake) {
    std::lock_guard<std::mutex> g(guard);
    rx=slots.at(modem);
    rx.awake=awake;
    rx.parked_wait=parked;
    rx.awake_wait=wait_ns();
}
inline void observed(const std::string& id) {
    auto seen=now();
    auto end_wait=wait_ns();
    if (id!=rx.id) throw std::runtime_error("unexpected ACK");
    fprintf(stderr,"MODEM23 %s %lld %lld %lld %lld %lld %lld %lld %lld\n",id.c_str(),
        rx.posted,rx.awake,rx.entered,seen,rx.locks,rx.chunks,
        rx.awake_wait-rx.parked_wait,end_wait-rx.awake_wait);
}
}
