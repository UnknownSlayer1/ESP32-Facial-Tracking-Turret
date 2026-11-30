#include <Arduino.h>
#include <WiFi.h>
#include <Preferences.h>
#include "secrets.h"
#include "bench_control.h"
#include "bench_servos.h"

bool initializeCamera();
bool startCameraServer();
bench::Controller control;
BenchServos servos;
Preferences positionStore;
bool positionStoreReady = false;
int observedPan = bench::PanHome, observedTilt = bench::TiltHome;
uint16_t savedPosition = (bench::PanHome << 8) | bench::TiltHome;
uint32_t positionChangedAt = 0;

void rememberPosition() {
  const uint32_t now = millis();
  if (control.pan != observedPan || control.tilt != observedTilt) {
    observedPan = control.pan;
    observedTilt = control.tilt;
    positionChangedAt = now;
  }
  const uint16_t position = (control.pan << 8) | control.tilt;
  // Save only after settling, rather than writing flash on each servo step.
  if (positionStoreReady && position != savedPosition && now - positionChangedAt >= 1000) {
    if (positionStore.putUShort("position", position) == sizeof(uint16_t)) savedPosition = position;
  }
}
const char *fault = "ERROR starting";

void setup() {
  Serial.begin(500000);
  Serial.setDebugOutput(false);
  positionStoreReady = positionStore.begin("face-mount", false);
  if (positionStoreReady) {
    const uint16_t home = (bench::PanHome << 8) | bench::TiltHome;
    if (positionStore.getUShort("home", 0xffff) != home) {
      positionStore.putUShort("position", home);
      positionStore.putUShort("home", home);
    }
    const uint16_t position = positionStore.getUShort("position", savedPosition);
    const int pan = position >> 8;
    const int tilt = position & 255;
    if (pan >= bench::PanHome - bench::Travel && pan <= bench::PanHome + bench::Travel &&
        tilt >= bench::TiltHome - bench::Travel && tilt <= bench::TiltHome + bench::Travel) {
      control.pan = observedPan = pan;
      control.tilt = observedTilt = tilt;
      savedPosition = position;
    }
  }
  if (!initializeCamera()) {
    fault = "ERROR camera initialization";
  } else if (!WiFi.softAP(WifiSsid, WifiPassword)) {
    fault = "ERROR WiFi access point";
  } else if (!startCameraServer()) {
    fault = "ERROR camera server";
  } else {
    WiFi.setSleep(false);
    fault = nullptr;
    Serial.print("CAM_IP:");
    Serial.println(WiFi.softAPIP());
    return;
  }
  Serial.println(fault);
}

void loop() {
  while (Serial.available() > 0) {
    if (control.read(static_cast<char>(Serial.read()), millis())) {
      Serial.println(fault ? fault : "BENCH/1");
    }
  }
  if (!fault && control.update(millis(), PanDirection, TiltDirection)) {
    if (!servos.write(control.pan, control.tilt)) {
      fault = "ERROR servo output";
      Serial.println(fault);
    }
  }
  if (!fault) rememberPosition();
  delay(1);
}
