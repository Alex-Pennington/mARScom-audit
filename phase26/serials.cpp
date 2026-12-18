// Time allocation inside an existing transaction, as in instant loopback.
// Deliberately exclude durable commits here. Release gates always include them.
#include "store.h"
#include <ctime>
#include <iostream>
#include <stdexcept>

long long thread_ns() {
    timespec t{};
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t)) throw std::runtime_error("thread clock");
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    pna::Store db(argv[1]);
    auto reserve = [&](int i) {
        if (db.next_counter("acp127.channel.QXA",999) != i%999+1 ||
            db.next_counter("acp127.station.RXCCCC",9999) != i%9999+1 ||
            db.next_seq() != i+1) throw std::runtime_error("counter changed");
    };
    long long elapsed=0;
    constexpr int n=12000;
    db.atomic([&] {
        reserve(0);
        auto start=thread_ns();
        for (int i=1; i<=n; ++i) reserve(i);
        elapsed=thread_ns()-start;
    });
    std::cout << elapsed/n << "\n";
}
