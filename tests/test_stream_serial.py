"""Exercise real MJPEG decoding and serial I/O with a synthetic camera and board."""
import http.server
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import cv2
import numpy as np
import serial
from desktop.marker import DICTIONARY
import turret_vision


@unittest.skipUnless(os.name == 'posix' and shutil.which('c++'), 'needs a POSIX PTY and C++')
class DesktopToBoard(unittest.TestCase):
    def test_firmware_regressions(self):
        source = Path(__file__).with_name('controller_test.cpp')
        with tempfile.TemporaryDirectory() as temp:
            binary = Path(temp) / 'controller_test'
            subprocess.run(['c++', '-std=c++11', '-Wall', '-Wextra', '-Werror',
                            str(source), '-o', str(binary)], check=True)
            subprocess.run([binary], check=True)

    def test_two_axes_through_mjpeg_and_serial(self):
        self.exercise_two_axes('marker')

    def test_face_two_axes_through_mjpeg_and_serial(self):
        self.exercise_two_axes('faces')

    def exercise_two_axes(self, mode):
        import pty
        image = np.full((240, 320), 255, np.uint8)
        image[24:96, 24:96] = cv2.aruco.generateImageMarker(DICTIONARY, 7, 72)
        ok, buf = cv2.imencode('.jpg', image)
        self.assertTrue(ok)
        jpeg = buf.tobytes()
        header = f'--frame\r\nContent-Type: image/jpeg\r\nContent-Length: {len(jpeg)}\r\n\r\n'.encode()

        class Camera(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=frame')
                self.end_headers()
                try:
                    for _ in range(300):
                        self.wfile.write(header + jpeg + b'\r\n')
                        self.wfile.flush()
                        time.sleep(0.045)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def log_message(self, *args):
                pass

        source = Path(__file__).with_name('board_sim.cpp')
        with tempfile.TemporaryDirectory() as temp:
            sim = Path(temp) / 'board_sim'
            subprocess.run(['c++', '-std=c++11', str(source), '-o', str(sim)], check=True)
            master, slave = pty.openpty()
            try:
                self.addCleanup(os.close, master)
                self.addCleanup(os.close, slave)
                board = subprocess.Popen([sim, str(master)], pass_fds=(master,), stdout=subprocess.PIPE, text=True)
                server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Camera)
                threading.Thread(target=server.serve_forever, daemon=True).start()
                url = f'http://127.0.0.1:{server.server_port}/stream'
                keys = [0] * 14 + [ord('q')]

                real_serial = serial.Serial

                def open_virtual_serial(port, baudrate, **kwargs):
                    self.assertEqual(port, os.ttyname(slave))
                    self.assertEqual(baudrate, 500000)
                    # macOS PTYs reject the IOSSIOSPEED ioctl used for custom
                    # USB baud rates. A PTY has no physical transmission speed;
                    # retain real pySerial I/O at a supported termios setting.
                    virtual_baudrate = 115200 if sys.platform == 'darwin' else baudrate
                    return real_serial(port, virtual_baudrate, **kwargs)

                with patch.object(cv2, 'imshow'), patch.object(cv2, 'waitKey', side_effect=keys), \
                     patch.object(cv2, 'destroyAllWindows'), patch.object(cv2, 'getWindowProperty', return_value=1), \
                     patch('desktop.serial_link.serial.Serial', side_effect=open_virtual_serial), \
                     patch('desktop.video.FacePreview._detect', return_value=[(24, 24, 72, 72)]):
                    result = turret_vision.main(['--mode', mode, '--move', '--stream', url, '--port', os.ttyname(slave)])
                self.assertEqual(result, 0)
            finally:
                if 'server' in locals():
                    server.shutdown()
                    server.server_close()
                if 'board' in locals():
                    board.terminate()
                    output = board.communicate(timeout=5)[0]
            positions = [tuple(map(int, line.split())) for line in output.splitlines()]
            self.assertGreaterEqual(len(positions), 2)
            self.assertGreater(positions[-1][0], 90)
            self.assertGreater(positions[-1][1], 90)
            self.assertLessEqual(max(max(position) for position in positions), 110)
