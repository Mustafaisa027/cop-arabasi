#!/usr/bin/env python3
"""Live camera preview with fps and focus score. q or Esc quits."""
import time

import cv2
import numpy as np

import takip


def tables(bgr):
    """Black level, grey-world white balance and gamma as one lookup table per channel."""
    mean = np.clip(bgr[::4, ::4].reshape(-1, 3).astype(np.float32) - 16, 0, None).mean(0) + 1e-3
    x = np.clip(np.arange(256, dtype=np.float32) - 16, 0, None)
    return [(255 * (np.clip(x * mean[1] / m, 0, 239) / 239) ** (1 / 1.8)).astype(np.uint8) for m in mean]


takip.setup_camera()
gain = 120
takip.run("v4l2-ctl", "-d", takip.SENSOR, "-c", f"exposure=1600,digital_gain=512,analogue_gain={gain}")
cam = takip.Camera()
cv2.namedWindow("kamera", cv2.WINDOW_NORMAL)
cv2.resizeWindow("kamera", 960, 540)
last, n, lut, fps, sharp, mark = 0.0, 0, None, 0.0, 0.0, time.monotonic()
try:
    while True:
        raw, stamp = cam.raw, cam.stamp
        if raw is None or stamp == last:
            if not cam.is_alive() or cv2.waitKey(2) in (27, ord("q")):
                break
            continue
        last, n = stamp, n + 1
        # one RGGB cell out of every 2x2 cells: 480x270
        bgr = cv2.merge([raw[1::4, 1::4], raw[0::4, 1::4], raw[0::4, 0::4]])
        if n % 15 == 1:
            gain = takip.expose(bgr[:, :, 1].mean(), gain)
            lut = tables(bgr)
            sharp = cv2.Laplacian(bgr[68:202, 120:360, 1], cv2.CV_64F).var()
            now = time.monotonic()
            fps, mark = (15 / (now - mark) if n > 1 else 0.0), now
            print(f"fps={fps:.1f}", flush=True)
        view = cv2.merge([cv2.LUT(c, t) for c, t in zip(cv2.split(bgr), lut)])
        cv2.putText(view, f"{fps:.0f} fps  netlik {sharp:.0f}", (10, 22), 0, 0.6, (0, 255, 255), 1)
        cv2.imshow("kamera", view)
        if cv2.waitKey(1) in (27, ord("q")):
            break
finally:
    cam.close()
