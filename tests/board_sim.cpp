// POSIX test fixture: the real firmware parser and controller on a virtual USB port.
#include "../CameraWebServer/bench_control.h"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <unistd.h>
#include <poll.h>

int main(int argc, char **argv) {
  if (argc != 2) return 1;
  const int fd = std::atoi(argv[1]);
  pollfd port{fd, POLLIN, 0};
  const auto start = std::chrono::steady_clock::now();
  bench::Controller control;
  while (true) {
    const int ready = poll(&port, 1, 2);
    if (ready < 0 || (port.revents & (POLLHUP | POLLERR))) return 0;
    const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now() - start).count();
    if (ready > 0) {
      char data[128];
      const ssize_t n = read(fd, data, sizeof(data));
      if (n <= 0) return 0;
      for (ssize_t i = 0; i < n; ++i) {
        if (control.read(data[i], static_cast<uint32_t>(ms))) {
          if (write(fd, "BENCH/1\n", 8) != 8) return 1;
        }
      }
    }
    if (control.update(static_cast<uint32_t>(ms), 1, 1)) {
      std::printf("%d %d\n", control.pan, control.tilt);
      std::fflush(stdout);
    }
  }
}
