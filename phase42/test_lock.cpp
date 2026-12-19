// Synthetic control for the two timers. Never linked into a station or probe.
#include "trace.h"
#include <chrono>
#include <future>
#include <iostream>
#include <mutex>
#include <thread>

int main() {
    using namespace trace42;
    using namespace std::chrono_literals;
    std::mutex gate;
    std::promise<void> entered;
    std::unique_lock<std::mutex> owner(gate);
    auto waiter = std::async(std::launch::async, [&] {
        tr.mark(1);
        {
            Acquisition a(Status);
            entered.set_value();
            std::lock_guard<std::mutex> lock(gate);
            Held h(a);
            std::this_thread::sleep_for(5ms);
        }
        tr.mark(-1);
        return tr.locks[Status];
    });
    entered.get_future().wait();
    std::this_thread::sleep_for(20ms);
    owner.unlock();
    auto result=waiter.get();
    std::cout << "acquisition ns " << result.elapsed << " held ns " << result.held << '\n';
    if (result.elapsed<20000000 || result.held<5000000 || result.wait<0) return 1;
    // A delay inside a critical section must be accounted for separately.
    tr.mark(3);
    {
        Acquisition a(Settings);
        std::lock_guard<std::mutex> lock(gate);
        Held h(a);
        std::this_thread::sleep_for(20ms);
    }
    tr.mark(-1);
    auto second=tr.locks[Settings];
    std::cout << "acquisition ns " << second.elapsed << " held ns " << second.held << '\n';
    return second.held<20000000 || second.elapsed+second.held>tr.buckets[3].elapsed;
}
