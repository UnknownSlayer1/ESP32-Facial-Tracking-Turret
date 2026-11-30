"""USB transport for the bench firmware. The board must identify itself first."""
import time

import serial
from serial.tools import list_ports


def find_port():
    candidates = []
    for port in list_ports.comports():
        if port.vid == 0x303A or 'xiao' in (port.description or '').lower():
            candidates.append(port.device)
    # macOS exposes a dial-in and a call-out name for the same device.
    devices = sorted({p for p in candidates
                      if not (p.startswith('/dev/tty.') and p.replace('/dev/tty.', '/dev/cu.', 1) in candidates)})
    if len(devices) == 1:
        return devices[0]
    options = ', '.join(devices) if devices else 'none detected'
    raise ConnectionError(f'Select the board with --port. Candidate ports: {options}.')


class BenchLink:
    def __init__(self, port=None):
        self.port = serial.Serial(port or find_port(), 500000, timeout=0.2, write_timeout=0.3)
        try:
            self.port.reset_input_buffer()
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                self.port.write(b'HELLO\n')
                reply = self.port.readline().strip()
                if reply == b'BENCH/1':
                    return
                if reply.startswith(b'ERROR '):
                    raise ConnectionError(reply.decode('ascii', errors='replace'))
            raise ConnectionError('No BENCH/1 reply. Check the port and flash CameraWebServer.')
        except BaseException:
            self.port.close()
            raise

    def send(self, zones):
        packet = b'STOP\n' if zones is None else f'M7 {zones}\n'.encode('ascii')
        if self.port.in_waiting:
            reply = self.port.readline().strip()
            if reply.startswith(b'ERROR '):
                raise ConnectionError(reply.decode('ascii', errors='replace'))
        self.port.write(packet)

    def close(self):
        try:
            self.send(None)
        except (serial.SerialException, ConnectionError):
            pass  # A disconnect already stops new observations at the board.
        finally:
            self.port.close()


class MotionSender:
    """Send at up to 50 Hz while a recent video observation remains valid."""
    MaxAgeSeconds = 0.25

    def __init__(self, link):
        import threading
        self.link = link
        self.lock = threading.Lock()
        self.stopping = threading.Event()
        self.zones = None
        self.observed = float('-inf')
        self.error = None
        self.worker = threading.Thread(target=self._run, name='servo-updates', daemon=True)
        self.worker.start()

    def update(self, zones):
        if self.error is not None:
            raise self.error
        with self.lock:
            self.zones, self.observed = zones, time.monotonic()

    def _run(self):
        moving = False
        try:
            while not self.stopping.is_set():
                with self.lock:
                    zones, observed = self.zones, self.observed
                if zones is not None and time.monotonic() - observed < self.MaxAgeSeconds:
                    self.link.send(zones)
                    moving = True
                elif moving:
                    self.link.send(None)
                    moving = False
                self.stopping.wait(0.02)
        except Exception as error:
            self.error = error
        finally:
            self.link.close()

    def close(self):
        self.stopping.set()
        self.worker.join(timeout=2)
        if self.worker.is_alive():
            raise RuntimeError('USB shutdown did not complete.')
        if self.error is not None:
            raise self.error
