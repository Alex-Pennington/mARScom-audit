#pragma once
#include "../phase23/events.h"
#include <sys/resource.h>
#include <array>
#include <cstdlib>

namespace meter {
enum Stage { dispatch, view, arrival, message, extras, finish, mutex, open_db,
             schema, purge, receipts, index_check, prepare, step, cleanup, count };
struct Reading { long long wall, cpu, voluntary; };
inline Reading sample() {
    timespec t{};
    rusage r{};
    if (getrusage(RUSAGE_THREAD,&r) || clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t)) std::abort();
    return {probe::now(),t.tv_sec*1000000000LL+t.tv_nsec,r.ru_nvcsw};
}
struct Bucket { long long wall=0, cpu=0, voluntary=0, calls=0; };
struct Meter {
    bool active=false;
    Stage stage=dispatch;
    Reading last{};
    std::array<Bucket,count> buckets{};
    long long begin() {
        *this=Meter{};
        active=true;
        buckets[dispatch].calls=1;
        last=sample();
        return last.wall;
    }
    void transition(Stage next, bool call=true) {
        if (!active) return;
        auto t=sample();
        auto& b=buckets[stage];
        b.wall+=t.wall-last.wall;
        b.cpu+=t.cpu-last.cpu;
        b.voluntary+=t.voluntary-last.voluntary;
        last=t;
        stage=next;
        if (call) ++buckets[next].calls;
    }
    long long end() {
        transition(dispatch,false);
        active=false;
        return last.wall;
    }
    std::string serialize() const {
        std::string out;
        for (auto& b:buckets)
            for (auto v:{b.wall,b.cpu,b.voluntary,b.calls}) out+=" "+std::to_string(v);
        return out;
    }
};
inline thread_local Meter current;
struct Scope {
    Stage previous=current.stage;
    explicit Scope(Stage s) { current.transition(s); }
    ~Scope() { current.transition(previous,false); }
};
}
