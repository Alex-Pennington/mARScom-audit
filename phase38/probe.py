from pathlib import Path
import os
import subprocess
import sys

cpu = sys.argv[-1]=='--cpu'
if cpu: sys.argv.pop()
root,out=(Path(x).resolve() for x in sys.argv[1:])
out.mkdir()
(out/'bP').mkdir()
for d in ('P','contracts'):
    (out/d).symlink_to(root/d,target_is_directory=True)
src=root/'P/src/appliance-core/src'
code=(src/'line_server.cpp').read_text()
def replace(anchor, replacement):
    global code
    if code.count(anchor)!=1:
        raise ValueError(anchor)
    code=code.replace(anchor,replacement)

replace('namespace pna {', r'''
#include <netinet/in.h>
#include <cstdio>
#include <ctime>
namespace pna {
static thread_local long long accepted;
static long long stamp() {
    timespec t{};
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}
''')
replace('int fd = -1;', 'int fd = -1; accepted = 0;')
replace('                fd = accept(listen_fd_, nullptr, nullptr);',
        '                fd = accept(listen_fd_, nullptr, nullptr); accepted = stamp();')
replace(r'if (!send_all(fd, handler_(line) + "\n")) {', r'''
            auto start = stamp();
            auto response = handler_(line) + "\n";
            auto ready = stamp();
            bool sent = send_all(fd, response);
            auto done = stamp();
            if (line == R"({"cmd": "status"})") {
                sockaddr_in peer{}, local{};
                socklen_t len = sizeof(peer);
                if (!getpeername(fd,(sockaddr*)&peer,&len) &&
                    !getsockname(fd,(sockaddr*)&local,&len))
                    fprintf(stderr,"TRACE38 %u %u %lld %lld %lld %lld\n",
                        unsigned(ntohs(local.sin_port)), unsigned(ntohs(peer.sin_port)),
                        accepted, start, ready, done);
            }
            if (!sent) {''')
if cpu:
    replace('#include <ctime>', r"""
#include <ctime>
#include <fcntl.h>
#include <unistd.h>
static long long worker_wait() {
    thread_local int fd = open("/proc/thread-self/schedstat", O_RDONLY|O_CLOEXEC);
    char buf[128]{};
    long long used, wait;
    if (pread(fd,buf,sizeof(buf)-1,0)<=0 || sscanf(buf,"%lld %lld",&used,&wait)!=2) return -1;
    return wait;
}
static long long worker_cpu() {
    timespec t{};
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}
""")
    replace('auto start = stamp();', 'auto w = worker_wait(), c = worker_cpu(), start = stamp();')
    replace('auto ready = stamp();', 'auto ready = stamp(), cost = worker_cpu()-c, after = worker_wait();')
    replace(r'%lld %lld %lld %lld\n', r'%lld %lld %lld %lld %lld %lld\n')
    replace('accepted, start, ready, done);','accepted, start, ready, done, cost, w<0 ? -1LL : after-w);')
(out/'line.cpp').write_text(code)
subprocess.run(['c++','-std=c++17','-O3','-DNDEBUG','-fPIC','-I',src,out/'line.cpp',
                'CMakeFiles/appliance-core.dir/src/main.cpp.o','CMakeFiles/pna_core_startup.dir/src/core_startup.cpp.o',
                'libpna_core.a','libpna_ale.a','-l:libsqlite3.so.0','-lcrypto','-lz','-lexpat','-ldl','-pthread',
                '-o',out/'bP/appliance-core'],cwd=root/'bP',check=True)
