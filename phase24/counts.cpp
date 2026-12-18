// CPU cost in isolation. Each invocation uses a new disposable store.
#include "store.h"
#include <ctime>
#include <iostream>
#include <stdexcept>

long long cpu_ns() {
    timespec t{};
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t)) throw std::runtime_error("thread clock");
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    pna::Store store(argv[1]);
    for (int rows : {0, 100}) {
        for (int i = 0; i < rows; ++i) {
            pna::Message m;
            m.direction = "out";
            m.state = "queued";
            m.id = std::to_string(i);
            store.insert(m);
        }
        if (store.counts().queued != rows) return 1;
        auto start = cpu_ns();
        for (int i = 0; i < 5000; ++i)
            if (store.counts().queued != rows) return 1;
        std::cout << rows << "," << (cpu_ns() - start) / 5000 << "\n";
    }
}
