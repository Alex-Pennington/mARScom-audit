// Linux only. Trace simulated BBS claim costs and SQLite checkpoint syncs.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

typedef struct sqlite3_stmt sqlite3_stmt;
extern const char *sqlite3_sql(sqlite3_stmt *);

static long long now_ns(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}

static _Thread_local int claiming;

int sqlite3_step(sqlite3_stmt *s) {
    int (*step)(sqlite3_stmt *) = dlsym(RTLD_NEXT, "sqlite3_step");
    const char *sql = sqlite3_sql(s);
    if (!sql || !strstr(sql, "INSERT OR IGNORE INTO bbs_seen")) return step(s);
    long long a = now_ns();
    claiming = 1;
    int rc = step(s);
    claiming = 0;
    dprintf(2,"CLAIM18 %lld %lld\n",a,now_ns());
    return rc;
}

int fdatasync(int fd) {
    char path[64], name[4096];
    snprintf(path,sizeof path,"/proc/self/fd/%d",fd);
    ssize_t n = readlink(path,name,sizeof name-1);
    long long a = now_ns();
    int rc = syscall(SYS_fdatasync,fd);
    int saved = errno;
    if (claiming) dprintf(2,"CLAIMSYNC18 %lld %lld\n",a,now_ns());
    if (n >= 3 && !memcmp(name+n-3,".db",3))
        dprintf(2,"DB18 %lld %lld\n",a,now_ns());
    errno = saved;
    return rc;
}
