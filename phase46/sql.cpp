#include "meter.h"
#include <sqlite3.h>
#include <sys/syscall.h>
#include <cerrno>

namespace meter46 {
int flush(int fd,long number) {
    if (!sql.committing) return syscall(number,fd);
    auto a=sample();
    int rc=syscall(number,fd);
    int saved=errno;
    auto b=sample();
    char path[64], name[4096];
    snprintf(path,sizeof path,"/proc/self/fd/%d",fd);
    auto n=readlink(path,name,sizeof(name)-1);
    if (n<=0 || n>=4095 || rc) std::abort();
    name[n]=0;
    auto base=strrchr(name,'/');
    if (base && !strcmp(base,!strcmp(sql.phase,"rx")?"/B.db-wal":"/A.db-wal")) {
        sql.sync+=b.wall-a.wall;
        sql.cpu+=b.cpu-a.cpu;
        sql.wait+=b.wait-a.wait;
        ++sql.calls;
    }
    errno=saved;
    return rc;
}
}
extern "C" int fdatasync(int fd) { return meter46::flush(fd,SYS_fdatasync); }
extern "C" int fsync(int fd) { return meter46::flush(fd,SYS_fsync); }

using meter46::sql;
using audit45::stamp;
extern "C" int __real_sqlite3_exec(sqlite3*,const char*,sqlite3_callback,void*,char**);
extern "C" int __wrap_sqlite3_exec(sqlite3* db,const char* text,sqlite3_callback cb,void* ctx,char** err) {
    if (!sql.phase) return __real_sqlite3_exec(db,text,cb,ctx,err);
    sql.committing=!strcmp(text,"COMMIT");
    auto a=stamp();
    int rc=__real_sqlite3_exec(db,text,cb,ctx,err);
    auto elapsed=stamp()-a;
    if (sql.committing) sql.commit+=elapsed;
    else if (!strcmp(text,"BEGIN IMMEDIATE")) sql.begin+=elapsed;
    else sql.other+=elapsed;
    sql.committing=false;
    return rc;
}
extern "C" int __real_sqlite3_step(sqlite3_stmt*);
extern "C" int __wrap_sqlite3_step(sqlite3_stmt* s) {
    if (!sql.phase) return __real_sqlite3_step(s);
    auto a=stamp();
    int rc=__real_sqlite3_step(s);
    sql.step+=stamp()-a;
    return rc;
}
extern "C" int __real_sqlite3_prepare_v2(sqlite3*,const char*,int,sqlite3_stmt**,const char**);
extern "C" int __wrap_sqlite3_prepare_v2(sqlite3* db,const char* text,int n,sqlite3_stmt** s,const char** tail) {
    if (!sql.phase) return __real_sqlite3_prepare_v2(db,text,n,s,tail);
    auto a=stamp();
    int rc=__real_sqlite3_prepare_v2(db,text,n,s,tail);
    sql.prepare+=stamp()-a;
    return rc;
}
