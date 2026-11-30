import threading
import unittest
from unittest.mock import Mock, patch
import cv2
import numpy as np
from desktop.video import FacePreview, LatestFrames
from desktop.serial_link import MotionSender


class TrackingResponseTests(unittest.TestCase):
    def test_head_turn_uses_current_visual_tracking_then_expires(self):
        face = FacePreview()
        frame = np.zeros((240, 320, 3), np.uint8)
        tracker = Mock()
        tracker.update.return_value = (True, (200, 150, 50, 50))
        with patch.object(face, '_detect', side_effect=[[(20, 20, 50, 50)], [], []]), \
             patch.object(cv2, 'TrackerCSRT_create', return_value=tracker), \
             patch('desktop.video.time.monotonic', side_effect=[0., .2, .7]):
            face.annotate(frame.copy())
            self.assertEqual(face.zones, 'LU')
            self.assertEqual(face.annotate(frame.copy()), 'Visual tracking')
            self.assertEqual(face.zones, 'RD')
            self.assertEqual(face.annotate(frame.copy()), 'Face lost | holding')
            self.assertIsNone(face.zones)
            self.assertIsNone(face.center)
            tracker.update.assert_called_once()

    def test_responsive_center_zone(self):
        face = FacePreview()
        frame = np.zeros((240, 320, 3), np.uint8)
        with patch.object(face, '_detect', return_value=[(109, 100, 50, 40)]):
            face.annotate(frame)
        self.assertEqual(face.zones, 'LC')

    def test_usb_updates_continue_between_frames_but_stop_on_stale_video(self):
        events = []
        stopped = threading.Event()
        link = Mock()
        def send(zones):
            events.append(zones)
            if zones is None:
                stopped.set()
        link.send.side_effect = send
        sender = MotionSender(link)
        try:
            sender.update('LU')
            self.assertTrue(stopped.wait(1.5), 'Stale video must stop motor observations')
        finally:
            sender.close()
        self.assertGreaterEqual(events.count('LU'), 2)
        self.assertEqual(events[-1], None)
        link.close.assert_called_once()

    def test_usb_failure_reaches_main_loop_and_closes_port(self):
        closed = threading.Event()
        link = Mock()
        link.send.side_effect = OSError('USB disconnected')
        link.close.side_effect = closed.set
        sender = MotionSender(link)
        sender.update('LU')
        self.assertTrue(closed.wait(1.5))
        with self.assertRaisesRegex(OSError, 'USB disconnected'):
            sender.update('RD')
        with self.assertRaises(OSError):
            sender.close()

    def test_video_queue_returns_newest_frame_and_never_repeats_old_frames(self):
        capture = Mock()
        capture.read.side_effect = [(True, np.full((2, 2, 3), n, np.uint8)) for n in range(5)] + [(False, None)]
        reader = LatestFrames(capture)
        reader.worker.join(timeout=1)
        try:
            ok, image = reader.read()
            self.assertTrue(ok)
            self.assertTrue(np.all(image == 4))
            self.assertEqual(reader.read(), (False, None))
        finally:
            reader.release()
        capture.release.assert_called_once()
