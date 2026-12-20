// Disposable benchmark child only. Preserve the syscall, its return value and errno.
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

static long long stamp(clockid_t clock) {
    struct timespec t;
    if (clock_gettime(clock, &t)) _exit(120);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}

static long long wait_ns(void) {
    long long wait;
    FILE *f = fopen("/proc/thread-self/schedstat", "r");
    if (!f || fscanf(f, "%*s %lld", &wait) != 1) _exit(121);
    fclose(f);
    return wait;
}

#include <dlfcn.h>
#include <pthread.h>
typedef struct sqlite3_stmt sqlite3_stmt;
typedef struct sqlite3 sqlite3;
typedef int (*callback)(void *,int,char **,char **);
static int (*step_fn)(sqlite3_stmt *);
static const char *(*sql_fn)(sqlite3_stmt *);
static int (*exec_fn)(sqlite3 *,const char *,callback,void *,char **);
static pthread_once_t once = PTHREAD_ONCE_INIT;
static void resolve(void) {
    step_fn = dlsym(RTLD_NEXT, "sqlite3_step");
    sql_fn = dlsym(RTLD_NEXT, "sqlite3_sql");
    exec_fn = dlsym(RTLD_NEXT, "sqlite3_exec");
    if (!step_fn || !sql_fn || !exec_fn) _exit(123);
}
static _Thread_local char stage;
static _Thread_local long long started, queued;

int sqlite3_exec(sqlite3 *db, const char *sql, callback cb, void *data, char **err) {
    pthread_once(&once,resolve);
    int begin = sql && !strcmp(sql,"BEGIN IMMEDIATE");
    if (begin) {
        stage = 'U';
        queued = wait_ns();
        started = stamp(CLOCK_MONOTONIC);
    }
    int rc = exec_fn(db,sql,cb,data,err);
    if ((begin && rc) || (sql && (!strcmp(sql,"COMMIT") || !strcmp(sql,"ROLLBACK")))) {
        stage = 0;
        started = 0;
    }
    return rc;
}

#define PREFIX(x) !strncmp(sql,x,sizeof(x)-1)
int sqlite3_step(sqlite3_stmt *stmt) {
    pthread_once(&once,resolve);
    const char *sql = sql_fn(stmt);
    if (started && sql) {
        if (PREFIX("INSERT INTO messages(")) stage='I';
        else if (PREFIX("UPDATE messages SET state = 'sending'")) stage='S';
        else if (PREFIX("UPDATE messages SET state = ?, sends")) stage='T';
        else if (PREFIX("UPDATE messages SET state = ?, last_error")) stage='K';
    }
    return step_fn(stmt);
}

static int flush(int fd, long op) {
    char path[64], file[4096];
    snprintf(path, sizeof path, "/proc/self/fd/%d", fd);
    ssize_t n = readlink(path, file, sizeof(file)-1);
    if (n < 0) return syscall(op,fd);
    file[n] = 0;
    char *base = strrchr(file, '/');
    if (!base || (strcmp(base,"/A.db-wal") && strcmp(base,"/B.db-wal") &&
                  strcmp(base,"/A.db") && strcmp(base,"/B.db"))) return syscall(op,fd);
#ifdef WAL51
    struct sample51 before = prepare51(fd,base);
#endif
    long long wait = wait_ns(), cpu = stamp(CLOCK_THREAD_CPUTIME_ID);
    long long t0 = stamp(CLOCK_MONOTONIC);
    int rc = syscall(op, fd);
    int saved = errno;
    long long t1 = stamp(CLOCK_MONOTONIC);
    cpu = stamp(CLOCK_THREAD_CPUTIME_ID)-cpu;
    wait = wait_ns()-wait;
#ifdef WAL51
    finish51(before,t0);
#endif
    char row[200];
    int size = snprintf(row,sizeof row,"SYNC48 %c %c %lld %lld %lld %lld %d %c %lld %lld\n",
                        base[1],base[5] ? 'W':'D',t0,t1,cpu,wait,rc,stage ? stage : 'X',
                        started ? t0-started : 0, started ? wait_ns()-queued : 0);
    if (size <= 0 || size >= (int)sizeof row || write(2,row,size)!=size) _exit(122);
    errno = saved;
    return rc;
}
int fdatasync(int fd) { return flush(fd,SYS_fdatasync); }
int fsync(int fd) { return flush(fd,SYS_fsync); }
