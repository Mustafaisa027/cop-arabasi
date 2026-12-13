#!/usr/bin/env python3
"""Face tracking with the base servo.  takip.py [--drive] [--fixed] [--flip] [--seconds N]

Without --drive no servo signal is sent, the planned moves are only printed.
--fixed : camera does not rotate with the base (default: camera mounted on the base)
--flip  : reverse the base direction
"""
import argparse, subprocess, threading, time

import cv2
import numpy as np

import servo

W, H = 1920, 1080
HFOV = 39.0          # degrees, IMX219 1080p centre crop (approximate)
DEADBAND = 6.0       # degrees: ignore smaller errors
MAX_STEP = 6.0       # degrees per correction
GAIN = 0.6
SETTLE = 0.6         # seconds to wait after a move before trusting the image
SENSOR = "/dev/v4l-subdev2"
VIDEO = "/dev/video0"


def run(*cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)


def setup_camera():
    for pad in (0, 1):
        run("media-ctl", "-d", "/dev/media0", "-V",
            f'"30102000.ticsi2rx":{pad}/0 [fmt:SRGGB8_1X8/{W}x{H} field:none]')
    run("v4l2-ctl", "-d", VIDEO, f"--set-fmt-video=width={W},height={H},pixelformat=RGGB")


class Camera(threading.Thread):
    """Keeps only the newest frame."""

    def __init__(self):
        super().__init__(daemon=True)
        self.proc = subprocess.Popen(
            ["v4l2-ctl", "-d", VIDEO, "--stream-mmap", "--stream-to=-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.raw, self.frame, self.stamp = None, None, 0.0
        self.start()

    def run(self):
        while True:
            data = self.proc.stdout.read(W * H)
            if len(data) < W * H:
                return
            raw = np.frombuffer(data, np.uint8).reshape(H, W)
            self.raw, self.frame, self.stamp = raw, raw[0::2, 1::2].copy(), time.monotonic()  # green pixels

    def close(self):
        self.proc.terminate()


def expose(level, gain):
    """Very small auto exposure on the sensor's analogue gain."""
    new = min(232, gain + 16) if level < 50 else max(0, gain - 16) if level > 130 else gain
    if new != gain:
        run("v4l2-ctl", "-d", SENSOR, "-c", f"analogue_gain={new}")
    return new


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--drive", action="store_true")
    ap.add_argument("--fixed", action="store_true")
    ap.add_argument("--flip", action="store_true")
    ap.add_argument("--seconds", type=float, default=30)
    args = ap.parse_args()
    if args.drive and servo.angle("taban") is None:
        raise SystemExit("run first: servo.py zero taban")

    setup_camera()
    faces = cv2.CascadeClassifier("/usr/share/opencv4/haarcascades/haarcascade_frontalface_default.xml")
    gain = 160
    run("v4l2-ctl", "-d", SENSOR, "-c", f"exposure=1600,digital_gain=512,analogue_gain={gain}")
    cam = Camera()
    end = time.monotonic() + args.seconds
    ignore_until, last, frames, hits = 0.0, 0.0, 0, 0
    try:
        while time.monotonic() < end:
            img, stamp = cam.frame, cam.stamp
            if img is None or stamp == last or stamp < ignore_until:
                time.sleep(0.01)
                continue
            last, frames = stamp, frames + 1
            small = cv2.resize(img, (480, 270))
            if frames % 5 == 0:
                gain = expose(small.mean(), gain)
            found = faces.detectMultiScale(cv2.equalizeHist(small), 1.15, 5, minSize=(30, 30))
            if len(found) == 0:
                continue
            hits += 1
            x, y, w, h = max(found, key=lambda f: f[2] * f[3])
            err = ((x + w / 2) / small.shape[1] - 0.5) * HFOV * (-1 if args.flip else 1)
            now = servo.angle("taban") or 0.0
            if args.fixed:
                target = err
            else:
                target = now + max(-MAX_STEP, min(MAX_STEP, err * GAIN)) if abs(err) > DEADBAND else now
            target = max(-servo.LIMIT, min(servo.LIMIT, target))
            move = abs(target - now) > (DEADBAND if args.fixed else 1.0)
            print(f"face x={err:+.1f} deg  base={now:+.1f}  ->  {target:+.1f}" + ("" if move else "  (stay)"), flush=True)
            if move and args.drive:
                servo.go("taban", target)
                ignore_until = time.monotonic() + SETTLE
    finally:
        cam.close()
        print(f"frames={frames} with_face={hits} brightness={0 if cam.frame is None else cam.frame.mean():.0f}")


if __name__ == "__main__":
    main()
