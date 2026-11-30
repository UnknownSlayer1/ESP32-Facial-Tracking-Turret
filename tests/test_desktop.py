from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np
from desktop.marker import BenchMarker, DICTIONARY
from desktop.serial_link import find_port
from desktop.video import FacePreview
import turret_vision


ROOT = Path(__file__).resolve().parents[1]


def card(frame, marker_id, x, y, size=60):
    image = cv2.aruco.generateImageMarker(DICTIONARY, marker_id, size)
    frame[y:y + size, x:x + size] = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)


class MarkerTests(unittest.TestCase):
    def test_printable_file(self):
        self.assertEqual(BenchMarker().observe(cv2.imread(str(ROOT / 'marker7.png'))), 'CC')

    def test_zones_at_two_resolutions(self):
        detector = BenchMarker()
        for w, h in [(320, 240), (640, 480)]:
            for xf, yf, expected in [(0.2, 0.2, 'LU'), (0.8, 0.8, 'RD'), (0.5, 0.5, 'CC')]:
                with self.subTest(size=(w, h), expected=expected):
                    frame = np.full((h, w, 3), 255, np.uint8)
                    card(frame, 7, int(w * xf) - 30, int(h * yf) - 30)
                    self.assertEqual(detector.observe(frame), expected)

    def test_reject_ambiguous_or_missing(self):
        detector = BenchMarker()
        frame = np.full((240, 320, 3), 255, np.uint8)
        self.assertIsNone(detector.observe(frame))
        card(frame, 2, 15, 20)
        self.assertIsNone(detector.observe(frame))
        card(frame, 7, 120, 20)
        card(frame, 7, 220, 140)
        self.assertIsNone(detector.observe(frame))

    def test_face_tracking_is_enabled_by_default(self):
        with patch.object(turret_vision, 'run') as run:
            self.assertEqual(turret_vision.main([]), 0)
            self.assertEqual(run.call_args.args[0].mode, 'faces')
            self.assertTrue(run.call_args.args[0].move)
        self.assertEqual(FacePreview().annotate(np.zeros((240, 320, 3), np.uint8)), 'Face lost | holding')

    def test_preview_only_disables_motor_tracking(self):
        with patch.object(turret_vision, 'run') as run:
            self.assertEqual(turret_vision.main(['--preview-only']), 0)
            self.assertFalse(run.call_args.args[0].move)

    def test_face_movement_can_be_enabled(self):
        with patch.object(turret_vision, 'run') as run:
            self.assertEqual(turret_vision.main(['--move', '--port', 'test']), 0)
            self.assertEqual(run.call_args.args[0].mode, 'faces')
            self.assertTrue(run.call_args.args[0].move)

    def test_face_zones_and_loss_at_two_resolutions(self):
        for width, height in [(320, 240), (640, 480)]:
            detector = FacePreview()
            detector._detect = Mock()
            for xf, yf, expected in [(0.2, 0.2, 'LU'), (0.8, 0.8, 'RD'), (0.5, 0.5, 'CC')]:
                with self.subTest(size=(width, height), position=expected):
                    # Clear the previous observation, as happens when a face disappears.
                    detector.tracker = None
                    detector._detect.return_value = []
                    detector.annotate(np.zeros((height, width, 3), np.uint8))
                    self.assertIsNone(detector.zones)
                    self.assertIsNone(detector.center)
                    detector._detect.return_value = [
                        (int(xf * width) - 20, int(yf * height) - 20, 40, 40)]
                    detector.annotate(np.zeros((height, width, 3), np.uint8))
                    self.assertEqual(detector.zones, expected)

    def test_largest_face_is_selected(self):
        detector = FacePreview()
        detector._detect = Mock()
        detector._detect.return_value = [(20, 20, 20, 20), (200, 150, 60, 60)]
        label = detector.annotate(np.zeros((240, 320, 3), np.uint8))
        self.assertEqual(label, 'Faces: 2')
        self.assertEqual(detector.zones, 'RD')

    def test_face_loss_sends_stop_and_closes_usb(self):
        detector = Mock()
        detector.annotate.return_value = 'Faces: 1'
        type(detector).zones = property(Mock(side_effect=['LU', None]))
        cap = Mock()
        cap.read.return_value = (True, np.zeros((240, 320, 3), np.uint8))
        with patch.object(turret_vision, 'FacePreview', return_value=detector), \
             patch.object(turret_vision, 'open_stream', return_value=cap), \
             patch('desktop.serial_link.BenchLink') as link, \
             patch('desktop.serial_link.MotionSender') as sender, \
             patch.object(cv2, 'imshow'), patch.object(cv2, 'destroyAllWindows'), \
             patch.object(cv2, 'getWindowProperty', return_value=1), \
             patch.object(cv2, 'waitKey', side_effect=[0, ord('q')]):
            turret_vision.run(Namespace(mode='faces', move=True, port='test', stream='example'))
            self.assertEqual([call.args[0] for call in sender.return_value.update.call_args_list], ['LU', None])
            sender.return_value.close.assert_called_once()
            cap.release.assert_called_once()

    def test_read_failure_closes_resources(self):
        cap = Mock()
        cap.read.return_value = (False, None)
        with patch.object(turret_vision, 'open_stream', return_value=cap), \
             patch('desktop.serial_link.BenchLink') as link, \
             patch('desktop.serial_link.MotionSender') as sender, \
             patch.object(cv2, 'destroyAllWindows'):
            with self.assertRaises(ConnectionError):
                turret_vision.run(Namespace(mode='marker', move=True, port='test', stream='example'))
            cap.release.assert_called_once()
            sender.return_value.close.assert_called_once()

    def test_shutdown_stops_usb_before_video_cleanup_even_if_release_fails(self):
        for release_fails in (False, True):
            with self.subTest(release_fails=release_fails):
                events = []
                cap = Mock()
                cap.read.return_value = (False, None)

                def release():
                    events.append('release')
                    if release_fails:
                        raise RuntimeError('Video cleanup failed')

                cap.release.side_effect = release
                with patch.object(turret_vision, 'open_stream', return_value=cap), \
                     patch('desktop.serial_link.BenchLink') as link, \
             patch('desktop.serial_link.MotionSender') as sender, \
                     patch.object(cv2, 'destroyAllWindows', side_effect=lambda: events.append('windows')):
                    sender.return_value.close.side_effect = lambda: events.append('stop_usb')
                    expected = RuntimeError if release_fails else ConnectionError
                    with self.assertRaises(expected):
                        turret_vision.run(Namespace(mode='marker', move=True, port='test', stream='example'))
                    sender.return_value.close.assert_called_once()
                    cap.release.assert_called_once()
                self.assertLess(events.index('stop_usb'), events.index('release'))
                self.assertLess(events.index('stop_usb'), events.index('windows'))

    def test_require_explicit_port_when_ambiguous(self):
        ports = [SimpleNamespace(vid=0x303a, description='ESP32', device=f'COM{i}') for i in (1, 2)]
        with patch('desktop.serial_link.list_ports.comports', return_value=ports):
            with self.assertRaises(ConnectionError):
                find_port()
        ports.pop()
        with patch('desktop.serial_link.list_ports.comports', return_value=ports):
            self.assertEqual(find_port(), 'COM1')
