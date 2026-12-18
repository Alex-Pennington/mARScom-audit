// Linux diagnostic only. Measure wall time and runnable wait around fdatasync.
// Run only on the disposable benchmark pair. No database content is read.
#define _GNU_SOURCE
#include <errno.h>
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
    dprintf(2, "SYNC16 %lld %lld %lld %d\n", a, b, w < 0 || end < 0 ? -1 : end-w, rc);
    errno = saved;
    return rc;
}
