// Diagnostic fixture only. Build from the Audit tree, never preload a live host.
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <stdio.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static long long stamp(clockid_t);
struct io51 { long long writes, write_ms, flushes, flush_ms; };
struct sample51 { struct io51 io; long long size, reserve_ns; };

static struct io51 snapshot51(void) {
    FILE *f = fopen(getenv("STAT51"), "r");
    long long fields[17];
    if (!f) _exit(112);
    for (int i=0; i<17; ++i)
        if (fscanf(f,"%lld", &fields[i])!=1) _exit(113);
    fclose(f);
    return (struct io51){fields[4],fields[7],fields[15],fields[16]};
}

static struct sample51 prepare51(int fd, const char *base) {
    static atomic_int seen[2];
    struct stat s;
    if (fstat(fd,&s)) _exit(114);
    long long cost = 0;
    if (base[5] && !atomic_exchange(&seen[base[1]=='B'],1) && getenv("RESERVE51")) {
        long long start = stamp(CLOCK_MONOTONIC);
        if (fallocate(fd,FALLOC_FL_KEEP_SIZE,0,4*1024*1024)) _exit(115);
        cost = stamp(CLOCK_MONOTONIC)-start;
        struct stat after;
        if (fstat(fd,&after) || s.st_size!=after.st_size) _exit(116);
    }
    return (struct sample51){snapshot51(),s.st_size,cost};
}

static void finish51(struct sample51 b, long long tick) {
    struct io51 a = snapshot51();
    char line[320];
    int n = snprintf(line,sizeof line,
        "WAL51 %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld\n",
        tick,b.size,b.reserve_ns,b.io.writes,b.io.write_ms,b.io.flushes,b.io.flush_ms,
        a.writes,a.write_ms,a.flushes,a.flush_ms);
    if (n<=0 || n>=(int)sizeof line || write(2,line,n)!=n) _exit(117);
}

#define WAL51
#include "../phase48/sync.c"
