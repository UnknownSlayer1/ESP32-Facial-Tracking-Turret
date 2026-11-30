"""Detect the printed marker supplied with the bench project."""
import cv2

MARKER_ID = 7
DICTIONARY = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)


def zone(value, extent, low, high):
    if value < 0.4 * extent:
        return low
    if value > 0.6 * extent:
        return high
    return 'C'


class BenchMarker:
    def __init__(self):
        self.detector = cv2.aruco.ArucoDetector(DICTIONARY)

    def observe(self, frame):
        corners, ids, _ = self.detector.detectMarkers(frame)
        if ids is None:
            return None

        matches = [i for i, value in enumerate(ids.ravel()) if value == MARKER_ID]
        if len(matches) != 1:
            return None

        index = matches[0]
        center_x, center_y = corners[index][0].mean(axis=0)
        cv2.aruco.drawDetectedMarkers(frame, [corners[index]], ids[index:index + 1])
        height, width = frame.shape[:2]
        # A broad middle zone gives a printed card room to move without jitter.
        horizontal = zone(center_x, width, 'L', 'R')
        vertical = zone(center_y, height, 'U', 'D')
        return horizontal + vertical
