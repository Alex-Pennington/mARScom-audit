// Linux diagnostic only. Measure wall time and runnable wait around fdatasync.
// Run only on the disposable benchmark pair. No database content is read.
#define _GNU_SOURCE
#include <errno.h>
#include <string.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <stdio.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

static long long now_ns(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}

static long long wait_ns(void) {
    long long v = -1;
    FILE *fp = fopen("/proc/thread-self/schedstat", "r");
    if (fp) {
        if (fscanf(fp, "%*s %lld", &v) != 1) v = -1;
        fclose(fp);
    }
    return v;
}

int fdatasync(int fd) {
    long long w = wait_ns(), a = now_ns();
    int rc = syscall(SYS_fdatasync, fd);
    int saved = errno;
    long long b = now_ns(), end = wait_ns();
    char path[64], name[4096];
    struct stat info;
    snprintf(path, sizeof path, "/proc/self/fd/%d", fd);
    ssize_t n = readlink(path, name, sizeof name - 1);
    if (n > 0) name[n] = 0;
    const char *base = n > 0 ? strrchr(name, '/') : NULL;
    if (rc || !base || fstat(fd, &info)) {
        dprintf(2, "WAL17 ERROR\n");
    } else if (!strcmp(base, "/A.db-wal") || !strcmp(base, "/B.db-wal")) {
        dprintf(2, "WAL17 %c %llu %lld %lld %lld\n", base[1],
                (unsigned long long) info.st_dev, a, b, w < 0 || end < 0 ? -1 : end-w);
    }
    errno = saved;
    return rc;
}
