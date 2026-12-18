// GNU ld redirects references from the executable and static libraries only.
#include "meter.h"
#include <sqlite3.h>
#include <pthread.h>
#include <cstring>
#define WRAP(fn,stage,params,args) \
    extern "C" int __real_##fn params; \
    extern "C" int __wrap_##fn params { \
        if (!meter::current.active) return __real_##fn args; \
        meter::Scope span(meter::stage); \
        return __real_##fn args; \
    }
WRAP(pthread_mutex_lock,mutex,(pthread_mutex_t* m),(m))
WRAP(sqlite3_open,open_db,(const char* f, sqlite3** db),(f,db))
namespace meter {
Stage ddl(const char* sql) {
#ifdef TRACE_ADMISSION
    // Phase 26 labels these slots only on send requests.
    if (sql && !std::strcmp(sql,"BEGIN IMMEDIATE")) return schema;
    if (sql && !std::strcmp(sql,"COMMIT")) return purge;
    return receipts;
#else
    if (sql && std::strstr(sql,"inbox_purge")) return purge;
    if (sql && std::strstr(sql,"inbox_receipts_msg")) return index_check;
    if (sql && std::strstr(sql,"inbox_receipts")) return receipts;
    return schema;
#endif
}
}
#ifdef TIMING27
#define TIMING_STATE_ONLY
#include "../phase27/sync.h"
#define EXEC_PARAMS (sqlite3* db,const char* sql,sqlite3_callback cb,void* ctx,char** e)
extern "C" int __real_sqlite3_exec EXEC_PARAMS;
extern "C" int __wrap_sqlite3_exec EXEC_PARAMS {
    if (!meter::current.active) return __real_sqlite3_exec(db,sql,cb,ctx,e);
    auto stage=meter::ddl(sql);
    meter::Scope span(stage);
    if (stage==meter::purge) {
        timing::Commit commit;
        return __real_sqlite3_exec(db,sql,cb,ctx,e);
    }
    return __real_sqlite3_exec(db,sql,cb,ctx,e);
}
#else
WRAP(sqlite3_exec,ddl(sql),(sqlite3* db,const char* sql,sqlite3_callback cb,void* ctx,char** e),(db,sql,cb,ctx,e))
#endif
WRAP(sqlite3_prepare_v2,prepare,(sqlite3* db,const char* sql,int n,sqlite3_stmt** s,const char** end),(db,sql,n,s,end))
WRAP(sqlite3_step,step,(sqlite3_stmt* s),(s))
WRAP(sqlite3_finalize,cleanup,(sqlite3_stmt* s),(s))
WRAP(sqlite3_close,cleanup,(sqlite3* db),(db))
