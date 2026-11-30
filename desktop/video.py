"""Network capture and face detection for the ESP32 camera."""
from pathlib import Path
import time
import threading
import cv2


def open_stream(url):
    params = [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 3000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 1500]
    for attempt in range(3):
        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG, params)
        if cap.isOpened():
            return LatestFrames(cap)
        cap.release()
        if attempt < 2:
            time.sleep(0.4)
    raise ConnectionError(f'Cannot open {url}. Connect to the camera WiFi and check its stream address.')


class LatestFrames:
    """Drain the network stream continuously; keep only the newest frame."""
    def __init__(self, capture):
        self.capture = capture
        self.condition = threading.Condition()
        self.frame = None
        self.sequence = self.consumed = 0
        self.stopped = False
        self.worker = threading.Thread(target=self._read, name='camera-reader', daemon=True)
        self.worker.start()

    def _read(self):
        try:
            while not self.stopped:
                ok, frame = self.capture.read()
                with self.condition:
                    if not ok:
                        break
                    self.frame = frame
                    self.sequence += 1
                    self.condition.notify_all()
        finally:
            with self.condition:
                self.stopped = True
                self.condition.notify_all()

    def read(self):
        with self.condition:
            ready = self.condition.wait_for(
                lambda: self.stopped or self.sequence != self.consumed, timeout=1.7)
            if not ready or self.sequence == self.consumed:
                return False, None
            self.consumed = self.sequence
            return True, self.frame

    def release(self):
        with self.condition:
            self.stopped = True
            self.condition.notify_all()
        self.worker.join(timeout=2)
        if self.worker.is_alive():
            raise RuntimeError('Camera reader did not stop within its read timeout.')
        self.capture.release()


class FacePreview:
    # Follow a current visual tracker briefly during a head turn, never an old box.
    TrackGraceSeconds = 0.6

    def __init__(self):
        path = Path(__file__).with_name('face_detection_yunet_2023mar.onnx')
        if not path.is_file():
            raise RuntimeError('The YuNet face model is missing from desktop/.')
        self.detector = cv2.FaceDetectorYN.create(str(path), '', (320, 240), 0.65, 0.3, 100)
        self.center = None
        self.zones = None
        self.tracker = None
        self.last_detection = float('-inf')

    def _detect(self, frame):
        height, width = frame.shape[:2]
        self.detector.setInputSize((width, height))
        _, rows = self.detector.detect(frame)
        return [] if rows is None else [tuple(map(float, row[:4])) for row in rows]

    def annotate(self, frame):
        height, width = frame.shape[:2]
        now = time.monotonic()
        faces = self._detect(frame)
        tracked = False
        if faces:
            box = max(faces, key=lambda b: b[2] * b[3])
            self.last_detection = now
            x, y, w, h = box
            left, top = max(0, int(x)), max(0, int(y))
            right, bottom = min(width, int(x + w)), min(height, int(y + h))
            self.tracker = None
            if right - left > 4 and bottom - top > 4:
                self.tracker = cv2.TrackerCSRT_create()
                self.tracker.init(frame, (left, top, right - left, bottom - top))
        elif self.tracker is not None and now - self.last_detection < self.TrackGraceSeconds:
            ok, box = self.tracker.update(frame)
            tracked = bool(ok)
            if not ok:
                box = None
        else:
            box = None
        if box is None:
            self.tracker = None
            self.center = None
            self.zones = None
            return 'Face lost | holding'

        x, y, w, h = box
        detected = (min(1., max(0., (x + w / 2) / width)),
                    min(1., max(0., (y + h / 2) / height)))
        if self.center is None:
            self.center = detected
        else:
            self.center = tuple(old + 0.8 * (new - old) for old, new in zip(self.center, detected))
        # Ten percent center zone; marker mode keeps its original wider zone.
        horizontal = 'L' if self.center[0] < .45 else 'R' if self.center[0] > .55 else 'C'
        vertical = 'U' if self.center[1] < .45 else 'D' if self.center[1] > .55 else 'C'
        self.zones = horizontal + vertical
        color = (0, 180, 240) if tracked else (60, 200, 60)
        cv2.rectangle(frame, (int(x), int(y)), (int(x + w), int(y + h)), color, 2)
        cv2.rectangle(frame, (int(.45 * width), int(.45 * height)),
                      (int(.55 * width), int(.55 * height)), (130, 130, 130), 1)
        cv2.circle(frame, (round(self.center[0] * width), round(self.center[1] * height)), 5, color, -1)
        return 'Visual tracking' if tracked else f'Faces: {len(faces)}'
