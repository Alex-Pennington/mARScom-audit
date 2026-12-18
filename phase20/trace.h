// Disposable Linux fixture only. Never emit request text, SQL or data.
#pragma once
#include <cstdio>
#include <ctime>
#include <mutex>
#include <netinet/in.h>
#include <sys/socket.h>
#include <stdexcept>

namespace trace20 {
using ns = long long;
inline ns now() {
    timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}
inline ns wait() {
    auto f = fopen("/proc/thread-self/schedstat", "r");
    ns value = -1;
    if (f) {
        if (fscanf(f,"%*s %lld",&value) != 1) value = -1;
        fclose(f);
    }
    if (value < 0) throw std::runtime_error("missing schedstat");
    return value;
}
struct Counters {
    ns mutex = 0, sql = 0, sync = 0;
    int locks = 0, calls = 0, flushes = 0;
};
inline thread_local Counters counters;
struct Handler {
    ns accepted, started, ready, queued, begin;
    int port;
    Handler(int fd, ns a, ns b) : accepted(a), started(b), ready(now()) {
        sockaddr_in client{};
        socklen_t size = sizeof client;
        if (getpeername(fd, reinterpret_cast<sockaddr*>(&client), &size)) throw std::runtime_error("peer");
        port = ntohs(client.sin_port);
        counters = {};
        queued = wait();
        begin = now();
    }
    void finish() {
        auto end = now(), delta = wait()-queued;
        auto c = counters;
        dprintf(2,"REQ20 %d %lld %lld %lld %lld %lld %lld %lld %lld %lld %d %d %d\n",
                port, accepted, started, ready, begin, end, delta, c.mutex, c.sql,
                c.sync, c.locks, c.calls, c.flushes);
    }
};
}
