"""Preview the camera or move its mount to follow a face or printed marker."""
import argparse
from contextlib import ExitStack
from importlib import metadata
from pathlib import Path
import sys
import time

from desktop.marker import BenchMarker
from desktop.video import FacePreview, open_stream
import cv2


def run(args):
    # Close USB and send STOP before releasing a possibly stalled camera stream.
    with ExitStack() as cleanup, ExitStack() as serial_cleanup:
        link = None
        if args.move:
            from desktop.serial_link import BenchLink, MotionSender
            link = BenchLink(args.port)
            try:
                sender = MotionSender(link)
            except BaseException:
                link.close()
                raise
            serial_cleanup.callback(sender.close)

        cap = open_stream(args.stream)
        cleanup.callback(cap.release)
        cleanup.callback(cv2.destroyAllWindows)
        faces = FacePreview() if args.mode == 'faces' else None
        marker = None if faces else BenchMarker()
        last_log = float('-inf')

        while True:
            ok, frame = cap.read()
            if not ok:
                raise ConnectionError('Camera stream interrupted.')
            if faces:
                label = faces.annotate(frame)
                zones = faces.zones
                if zones:
                    label += f' | Face position: {zones}'
            else:
                zones = marker.observe(frame)
                label = f'Marker 7: {zones}' if zones else 'Show one copy of marker 7'
            if link:
                sender.update(zones)
                now = time.monotonic()
                if now - last_log >= 1:
                    state = 'STOP: no current face' if zones is None else ('HOLD: centered' if zones == 'CC' else 'FOLLOW ' + zones)
                    print(state, flush=True)
                    last_log = now
            label += ' | Motors ON' if link else ' | Preview'
            cv2.putText(frame, label, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 180, 240), 2)
            window = 'Camera preview'
            cv2.imshow(window, frame)
            if cv2.waitKey(1) & 0xff in (ord('q'), 27):
                break
            if cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) < 1:
                break


def check_setup():
    """Check this installation without connecting to a camera or moving servos."""
    from serial.tools import list_ports
    root = Path(__file__).resolve().parent
    print(f'Project: {root}')
    print(f'Python: {sys.executable} ({sys.version.split()[0]})')
    for package in ('numpy', 'opencv-contrib-python', 'pyserial'):
        print(f'{package}: {metadata.version(package)}')
    overlapping = []
    for package in ('opencv-python', 'opencv-python-headless', 'opencv-contrib-python-headless'):
        try:
            metadata.version(package)
        except metadata.PackageNotFoundError:
            continue
        overlapping.append(package)
    if overlapping:
        raise RuntimeError('Conflicting OpenCV packages: ' + ', '.join(overlapping)
                           + '. Use this folder\'s .venv Python.')
    FacePreview()
    BenchMarker()
    if not cv2.videoio_registry.hasBackend(cv2.CAP_FFMPEG):
        raise RuntimeError('OpenCV has no FFmpeg backend for the camera stream.')
    if cv2.imread(str(root / 'marker7.png')) is None:
        raise RuntimeError('The optional marker test image is missing.')
    if not (root / 'CameraWebServer' / 'CameraWebServer.ino').is_file():
        raise RuntimeError('CameraWebServer firmware is missing from this folder.')
    ports = [p.device for p in list_ports.comports()
             if p.vid == 0x303A or 'xiao' in (p.description or '').lower()]
    print('ESP32 USB ports: ' + (', '.join(ports) if ports else 'none connected'))
    print('Software checks passed. Camera connection and physical movement require the board.')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stream', default='http://192.168.4.1:81/stream')
    parser.add_argument('--mode', choices=('faces', 'marker'), default='faces')
    movement = parser.add_mutually_exclusive_group()
    movement.add_argument('--move', dest='move', action='store_true',
                          help='enable pan and tilt (default)')
    movement.add_argument('--preview-only', dest='move', action='store_false',
                          help='show the camera without connecting to or moving the servos')
    parser.set_defaults(move=True)
    parser.add_argument('--port', help='explicit board port, for example COM4')
    parser.add_argument('--check', action='store_true', help='check software without opening the camera or USB')
    args = parser.parse_args(argv)
    if args.port and not args.move:
        parser.error('--port cannot be used with --preview-only')
    try:
        if args.check:
            check_setup()
        else:
            run(args)
    except KeyboardInterrupt:
        return 0
    except (OSError, RuntimeError, cv2.error) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
