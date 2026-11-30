#pragma once
#include <stdint.h>
#include <string.h>

namespace bench {
constexpr uint32_t UpdateMs = 20;
constexpr uint32_t MaxAgeMs = 250;
constexpr int PanHome = 90;
constexpr int TiltHome = 90;
constexpr int Travel = 20;
constexpr int StepDegrees = 4;

// One accepted observation can cause at most one small move on each axis.
class Controller {
 public:
  int pan = PanHome;
  int tilt = TiltHome;

  // A true return requests a version reply. Other commands have no serial echo.
  bool read(char ch, uint32_t now) {
    if (ch != '\n') {
      if (ch == '\0' || length == sizeof(line) - 1) {
        invalid = true;
        pending = false;
      }
      if (!invalid) line[length++] = ch;
      return false;
    }

    if (length && line[length - 1] == '\r') --length;
    line[length] = '\0';
    bool hello = !invalid && strcmp(line, "HELLO") == 0;
    if (!invalid && length == 5 && strncmp(line, "M7 ", 3) == 0 &&
        strchr("LCR", line[3]) && strchr("UCD", line[4])) {
      horizontal = line[3];
      vertical = line[4];
      received = now;
      pending = true;
    } else {
      // STOP, a new desktop session, and malformed records cancel queued motion.
      pending = false;
    }
    length = 0;
    invalid = false;
    return hello;
  }

  bool update(uint32_t now, int panDirection, int tiltDirection) {
    if (!pending) return false;
    if (now - received >= MaxAgeMs) {
      pending = false;
      return false;
    }
    if (now - lastUpdate < UpdateMs) return false;
    pending = false;
    lastUpdate = now;
    pan = bounded(pan + StepDegrees * panDirection * ((horizontal == 'L') - (horizontal == 'R')),
                  PanHome);
    tilt = bounded(tilt + StepDegrees * tiltDirection * ((vertical == 'U') - (vertical == 'D')),
                   TiltHome);
    return true;
  }

 private:
  static int bounded(int angle, int home) {
    if (angle < home - Travel) return home - Travel;
    if (angle > home + Travel) return home + Travel;
    return angle;
  }
  char line[16] = {};
  uint8_t length = 0;
  bool invalid = false;
  bool pending = false;
  char horizontal = 'C', vertical = 'C';
  uint32_t received = 0, lastUpdate = 0;
};
}  // namespace bench
