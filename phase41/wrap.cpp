#include "trace.h"
#include <cstring>
extern "C" {
struct sqlite3;
struct sqlite3_stmt;
int __real_sqlite3_prepare_v2(sqlite3*,const char*,int,sqlite3_stmt**,const char**);
const char* sqlite3_sql(sqlite3_stmt*);
int __real_sqlite3_step(sqlite3_stmt*);
int __wrap_sqlite3_prepare_v2(sqlite3* db,const char* sql,int n,sqlite3_stmt** stmt,const char** tail) {
    trace41::Query timer(true);
    return __real_sqlite3_prepare_v2(db,sql,n,stmt,tail);
}
int __wrap_sqlite3_step(sqlite3_stmt* stmt) {
    using namespace trace41;
    if (tr.index<0) return __real_sqlite3_step(stmt);
    if (tr.count==64) _exit(92);
    auto& x=tr.steps[tr.count++];
    // Export only stable statement categories. No text or parameters.
    const char* keys[]={"GROUP BY state","COUNT(DISTINCT r.receipt_msg_id)",
        "NOT EXISTS (SELECT 1 FROM out_receipts","FROM part_asks","FROM bbs_meta",
        "FROM bbs_auto","FROM duty","FROM nets","FROM schedules"};
    const char* sql=sqlite3_sql(stmt);
    for (int i=0;i<9;i++)
        if (sql && std::strstr(sql,keys[i])) { x.id=i+1; break; }
    auto before=wait_ns();
    Switches first;
    auto c=cpu(), t=stamp();
    int rc=__real_sqlite3_step(stmt);
    x.wall=stamp()-t;
    x.cost=cpu()-c;
    Switches last;
    x.wait=before<0 ? -1 : wait_ns()-before;
    x.forced=last.usage.ru_nivcsw-first.usage.ru_nivcsw;
    x.yielded=last.usage.ru_nvcsw-first.usage.ru_nvcsw;
    auto& b=tr.buckets[tr.index];
    ++b.steps;
    b.step_ns+=x.wall;
    b.sql_cpu+=x.cost;
    return rc;
}
}
