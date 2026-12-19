// Disposable Linux pair only. No station data is required.
#pragma once
#include "../phase25/meter.h"
#include "sync.h"
#include <sqlite3.h>
namespace delivery {
struct Lock {
    long long initial=probe::wait_ns(), start=probe::now(), acquired=0;
};
struct Transaction;
inline thread_local Transaction* current=nullptr;
struct Transaction {
    const char* phase;
    const std::string& id;
    Lock lock;
    long long start=probe::now(), begin=0, end=0, cpu=0;
    Transaction(const char* name,const std::string& key,Lock times)
        : phase(name),id(key),lock(times) {
        if (current) std::abort();
        current=this;
        timing::trace={};
        if (*phase=='R') timing::trace.wal_path="/B.db-wal";
    }
    ~Transaction() {
        current=nullptr;
        auto& t=timing::trace;
        auto wait=probe::wait_ns()-lock.initial;
        if (!end || !t.calls || id.empty()) std::abort();
        for (int i=0;i<t.calls;i++)
            fprintf(stderr,"WAL43 %s %s %lld %lld\n",id.c_str(),phase,t.starts[i],t.ends[i]);
        fprintf(stderr,"TX28 %s %s %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld\n",
                id.c_str(),phase,lock.start,lock.acquired,start,begin,end,cpu,wait,t.commit_wait,
                t.wal,t.wal_cpu,t.wal_wait,t.calls,t.other);
    }
};
}
#define EXEC28 (sqlite3* db,const char* sql,sqlite3_callback cb,void* ctx,char** err)
extern "C" int __real_sqlite3_exec EXEC28;
extern "C" int __wrap_sqlite3_exec EXEC28 {
    auto p=delivery::current;
    if (!p || !sql || strcmp(sql,"COMMIT")) return __real_sqlite3_exec(db,sql,cb,ctx,err);
    if (p->begin) std::abort();
    timing::Commit scope;
    auto a=meter::sample();
    int rc=__real_sqlite3_exec(db,sql,cb,ctx,err);
    auto b=meter::sample();
    if (rc!=SQLITE_OK) std::abort();
    p->begin=a.wall;
    p->end=b.wall;
    p->cpu=b.cpu-a.cpu;
    return rc;
}
