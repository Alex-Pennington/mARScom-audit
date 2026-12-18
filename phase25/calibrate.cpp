// Positive controls in an isolated temporary database. Never run against a station.
#include "meter.h"
#include <sqlite3.h>
#include <thread>
#include <chrono>
#include <future>
using namespace std::chrono_literals;
using namespace meter;
void verify(Stage s) {
    const auto& b=current.buckets[s];
    if (!b.calls || b.wall<10000000 || !b.voluntary || b.wall<=b.cpu)
        throw std::runtime_error("missing blocked interval");
}
int main(int argc,char** argv) {
    if (argc!=2) return 2;
    sqlite3 *a=nullptr,*b=nullptr;
    if (sqlite3_open(argv[1],&a) || sqlite3_open(argv[1],&b) ||
        sqlite3_exec(a,"create table t(i); begin exclusive",nullptr,nullptr,nullptr) ||
        sqlite3_busy_timeout(b,30)) return 3;
    current.begin();
    int rc=sqlite3_exec(b,"create table if not exists t(i)",nullptr,nullptr,nullptr);
    current.end();
    if (rc!=SQLITE_BUSY) return 4;
    verify(schema);
    sqlite3_close(b);
    sqlite3_close(a);
    std::mutex lock;
    std::promise<void> held;
    std::thread other([&]{
        std::lock_guard<std::mutex> guard(lock);
        held.set_value();
        std::this_thread::sleep_for(50ms);
    });
    held.get_future().wait();
    auto start=current.begin();
    current.transition(message);
    { std::lock_guard<std::mutex> guard(lock); }
    auto end=current.end();
    other.join();
    verify(mutex);
    long long total=0;
    for (auto& x:current.buckets) total+=x.wall;
    if (total!=end-start || current.buckets[schema].calls) return 5;
    puts("SQLite busy, mutex contention, reset and exclusive accounting passed");
}
