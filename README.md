# ESP32 face tracker video link -> https://youtube.com/shorts/uHe7k8Cz9LQ?feature=share

Open this folder as the project root.

This is the complete project. The ESP32 camera streams video over WiFi; your Mac detects your face and sends pan and tilt commands over USB. Both WiFi and USB are needed for tracking.

## Run it

1. Plug the XIAO ESP32S3 Sense into USB and power the servos using your existing supply. Pan signal is **D3 (GPIO4)**; tilt signal is **D1 (GPIO2)**. The servo supply and ESP32 must share ground.
2. Join the camera's WiFi network on your Mac. Its SSID and password are set locally in `CameraWebServer/secrets.h`. A “no internet” warning on this network is expected.
3. Close Arduino Serial Monitor and other camera streams.
4. Double-click **Start Tracking.command** in this folder. It selects this folder's Python environment and automatically finds a single connected ESP32. You do not need to activate Python manually.
5. The preview should show **Motors ON**. Press **Q** or **Esc**, or close the preview, to stop.

Face tracking and motor control are enabled by default, both from the launcher and when running the Python file directly. The largest visible face is selected; both axes use a smoothed face center. Inside the middle 10 percent of the picture, the mount holds position. YuNet detects faces; a current CSRT visual tracker can bridge a head turn for up to 0.6 seconds (amber box). A green box means a fresh face detection. Tracking loss or quitting sends STOP. STOP holds the last position; it does not disconnect servo power. Use `--preview-only` to view the camera without connecting to or moving the servos.

## Terminal commands, if needed

From this folder:

```sh
# Follow your face; automatically find the board
.venv/bin/python turret_vision.py

# Preview without moving
.venv/bin/python turret_vision.py --preview-only

# Check installed software without opening the camera or USB
.venv/bin/python turret_vision.py --check

# Choose a port only if automatic selection reports ambiguity
.venv/bin/python turret_vision.py --port /dev/cu.usbmodem101
```

Use the actual connected port if it differs. A USB port number is not hardcoded into the launcher. The stream defaults to `http://192.168.4.1:81/stream`; `--stream URL` overrides it.

## Firmware

### Local Wi-Fi credentials

The firmware includes `CameraWebServer/secrets.h`, which is intentionally excluded from Git. Before compiling a fresh checkout, copy `CameraWebServer/secrets.example.h` to `CameraWebServer/secrets.h` and set your camera access-point SSID and a unique password there. Do not commit `secrets.h`.

**The only tracking firmware is `CameraWebServer/CameraWebServer.ino`.** You do not upload it every time you run Python. The desktop app checks for the `BENCH/1` firmware reply before enabling movement. If there is no reply, first check the USB port and close Serial Monitor; if necessary, upload this sketch.

The final sketch was compiled on this Mac using the **already installed esp32 by Espressif Systems 4.0.0** package. No extra Arduino libraries are needed. The old 2.0.17 installation instructions have been removed.

Verified Arduino settings:

| Setting | Value |
| --- | --- |
| Board | XIAO_ESP32S3 |
| PSRAM | OPI PSRAM |
| USB Mode | Hardware CDC and JTAG |
| USB CDC On Boot | Enabled |
| Partition Scheme | Default 8 MB |

The matching build identifier is:

```text
esp32:esp32:XIAO_ESP32S3:PSRAM=opi,USBMode=hwcdc,CDCOnBoot=default,PartitionScheme=default_8MB
```

For this installed package, `CDCOnBoot=default` means Enabled.

Your updated **4 degree movement step** was preserved as `StepDegrees = 4` in `CameraWebServer/bench_control.h`. A separate USB worker sends observations every 20 ms while video observations remain recent. It stops after 250 ms without a fresh video observation. A background camera reader discards queued old frames. Thus a slower video feed no longer limits movement to one step per decoded frame. Existing 70 to 110 degree limits on each axis were retained. Reaching these limits stops further movement in that direction. The updated firmware remembers the last position after it has been stable for one second and restores it after an ESP32 restart. With no saved position, it uses `PanHome` and `TiltHome` (both 90 by default) in `bench_control.h`. Changing those home settings and uploading resets the remembered position to the new home. It does not perform a startup sweep.

A positional servo moves to the currently commanded angle when its power returns. If you move the bracket by hand while the servo is unpowered, software cannot read that new physical angle: it can still return to the stored command when powered. Restoring the last command avoids an unconditional reset to 90; it does not provide physical position feedback. The position-memory change requires uploading the updated firmware once.

If an axis turns away from your face, stop the app, reverse only that axis's `PanDirection` or `TiltDirection` in `CameraWebServer/bench_servos.h`, and upload again. Physical direction and smoothness must be checked on the assembled mount.

## If it does not start

| Message or symptom | Action |
| --- | --- |
| No board detected | Connect a USB data cable; check the port appears in Arduino. |
| Port busy / permission error | Close Arduino Serial Monitor and any other running tracker. |
| No BENCH/1 reply | Verify the port and tracking firmware above. The old numeric-protocol firmware is incompatible. |
| Cannot open stream | Join Turret_Robot WiFi and close browser camera streams. |
| Box appears, mount stays still | Check that `--preview-only` was not selected; then check power, D3 pan, D1 tilt, common ground, and travel limits. |
| Cannot import cv2 / serial | Use `.venv/bin/python` from this folder, not a global Python. |

If the environment ever needs rebuilding, use Python 3.12 and the supplied requirements:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Do not install both `opencv-python` and `opencv-contrib-python` in the same environment. The environment supplied here contains only the latter.

## Folder contents

| Item | Purpose |
| --- | --- |
| `Start Tracking.command` | Main launcher |
| `turret_vision.py` and `desktop/` | Face detection, video preview and USB commands |
| `CameraWebServer/` | The one firmware sketch for this project |
| `.venv/` | The reused Python 3.12 environment |
| `requirements.txt` | Exact desktop package versions |
| `tests/` | Desktop, firmware controller and simulated camera/USB checks |
| `marker7.png` | Optional diagnostic target; not needed for face tracking |

Marker diagnostics remain available with `--mode marker`. They are optional and are not part of the normal face tracking workflow.

## Verification and older versions

Run `.venv/bin/python -m unittest discover -s tests -v` to exercise the desktop code, firmware controller and synthetic MJPEG/serial transport. These checks simulate the board and do not move your servos. The face transport test supplies face boxes; it is not a live face detector accuracy test.

Older project versions and alternate firmware are preserved separately. Use the files in this repository for the current project.

On November 30, the motor-only test was confirmed to move both axes. The upgraded desktop passes 20 tests. The new detector was checked on a normal, dimmer and tilted OpenCV sample image; this is not a live head-turn accuracy measurement on your camera. Verify tracking direction, physical response and the remembered position on the assembled mount.

The face model is the 232,589-byte [official OpenCV YuNet model](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet). Its license and verified download SHA256 are in desktop/. No new Python packages are required.
