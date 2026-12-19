#include "trace.h"
extern "C" {
struct sqlite3;
struct sqlite3_stmt;
int __real_sqlite3_prepare_v2(sqlite3*,const char*,int,sqlite3_stmt**,const char**);
int __real_sqlite3_step(sqlite3_stmt*);
int __wrap_sqlite3_prepare_v2(sqlite3* db,const char* sql,int n,sqlite3_stmt** stmt,const char** tail) {
    trace39::Query timer(true);
    return __real_sqlite3_prepare_v2(db,sql,n,stmt,tail);
}
int __wrap_sqlite3_step(sqlite3_stmt* stmt) {
    trace39::Query timer(false);
    return __real_sqlite3_step(stmt);
}
}
