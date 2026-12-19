// Diagnostic only. Inherit one private loopback listener and a synthetic
// response on stdin. Never interpret commands or touch the station database.
#include <stdio.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <unistd.h>
#include <string.h>

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    int listener = atoi(argv[1]);
    char buf[4096], reply[65536];
    if (!fgets(reply, sizeof reply, stdin) || !strchr(reply, '\n')) return 3;
    size_t n = strlen(reply);
    for (int i = 0; i < 100; ++i) {
        int fd = accept(listener, NULL, NULL);
        if (fd < 0) return 4;
        size_t seen = 0;
        do {
            ssize_t k = read(fd, buf + seen, sizeof buf - seen);
            if (k <= 0) return 5;
            seen += (size_t) k;
        } while (buf[seen - 1] != '\n');
        if (seen != strlen("{\"cmd\": \"status\"}\n") ||
            memcmp(buf, "{\"cmd\": \"status\"}\n", seen)) return 6;
        for (size_t sent = 0; sent < n;) {
            ssize_t k = send(fd, reply + sent, n - sent, MSG_NOSIGNAL);
            if (k <= 0) return 7;
            sent += (size_t) k;
        }
        close(fd);
    }
    return 0;
}
