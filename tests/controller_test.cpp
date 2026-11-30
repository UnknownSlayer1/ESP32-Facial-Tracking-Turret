#include "../CameraWebServer/bench_control.h"
#include <cassert>
#include <cstdint>

bool send(bench::Controller &c, const char *data, uint32_t now) {
  bool hello = false;
  while (*data) hello |= c.read(*data++, now);
  return hello;
}

int main() {
  bench::Controller c;
  assert(!c.update(0, 1, 1));
  assert(send(c, "HELLO\r\n", 0));
  send(c, "M7 L", 5);
  assert(!c.update(19, 1, 1));
  send(c, "U\n", 11);
  assert(c.update(20, 1, 1) && c.pan == 94 && c.tilt == 94);
  assert(!c.update(40, 1, 1));  // same observation cannot move again
  send(c, "M7 LU\nM7 RD\n", 45);
  assert(c.update(45, 1, 1) && c.pan == 90 && c.tilt == 90);
  send(c, "M7 LU\nSTOP\n", 65);
  assert(!c.update(70, 1, 1));
  const char *bad[] = {"M7 AA\n", "M2 LU\n", "42\n", "M7 LUU\n",
                        "01234567890123456789M7 LU\n", "\n", "M7 \rLU\n", "HELLO\n"};
  for (const char *line : bad) {
    send(c, "M7 LU\n", 200);
    send(c, line, 200);
    assert(!c.update(210, 1, 1));
  }
  send(c, "M7 LU", 200);
  c.read('\0', 200);
  c.read('\n', 200);
  assert(!c.update(212, 1, 1));
  send(c, "M7 LD\n", 300);
  assert(!c.update(550, 1, 1));  // expired observation
  for (unsigned i = 600; i < 3600; i += 50) {
    send(c, "M7 LD\n", i);
    assert(c.update(i, 1, 1));
  }
  assert(c.pan == 110 && c.tilt == 70);
  for (unsigned i = 3600; i < 6600; i += 50) {
    send(c, "M7 LD\n", i);
    assert(c.update(i, -1, -1));
  }
  assert(c.pan == 70 && c.tilt == 110);
  bench::Controller wrap;
  send(wrap, "M7 LU\n", UINT32_MAX - 25);
  assert(wrap.update(UINT32_MAX - 5, 1, 1));
  assert(wrap.pan == 94 && wrap.tilt == 94);
  send(wrap, "M7 RD\n", UINT32_MAX - 4);
  assert(!wrap.update(10, 1, 1));
  assert(wrap.update(15, 1, 1));
  assert(wrap.pan == 90 && wrap.tilt == 90);
  send(wrap, "M7 CC\n", 80);
  assert(wrap.update(80, 1, 1) && wrap.pan == 90 && wrap.tilt == 90);
}
