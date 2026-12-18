#include "trace.h"
#include <cerrno>
#include <sys/syscall.h>
#include <unistd.h>

namespace {
struct SQL {
    trace20::ns begin = trace20::now();
    ~SQL() {
        trace20::counters.sql += trace20::now()-begin;
        ++trace20::counters.calls;
    }
};
}
extern "C" {
struct sqlite3;
struct sqlite3_stmt;
using Callback = int (*)(void*,int,char**,char**);
int __real_sqlite3_step(sqlite3_stmt*);
int __real_sqlite3_exec(sqlite3*,const char*,Callback,void*,char**);
int __real_sqlite3_prepare_v2(sqlite3*,const char*,int,sqlite3_stmt**,const char**);
int __wrap_sqlite3_step(sqlite3_stmt* s) {
    SQL timer;
    return __real_sqlite3_step(s);
}
int __wrap_sqlite3_exec(sqlite3* db,const char* s,Callback cb,void* p,char** e) {
    SQL timer;
    return __real_sqlite3_exec(db,s,cb,p,e);
}
int __wrap_sqlite3_prepare_v2(sqlite3* db,const char* s,int n,sqlite3_stmt** stmt,const char** rest) {
    SQL timer;
    return __real_sqlite3_prepare_v2(db,s,n,stmt,rest);
}
int fdatasync(int fd) {
    auto start = trace20::now();
    int result = syscall(SYS_fdatasync,fd);
    int saved = errno;
    auto end = trace20::now();
    trace20::counters.sync += end-start;
    ++trace20::counters.flushes;
    dprintf(2,"SYNC20 %lld %lld %d\n", start,end,result);
    errno = saved;
    return result;
}
}
