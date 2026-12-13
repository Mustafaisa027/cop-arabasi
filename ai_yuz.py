#!/usr/bin/env python3
"""Live face detection: camera -> hardware ISP (VISS) -> face model on the C7x accelerator.

Run as root with the edge AI environment (see ai.sh).  --no-window: print only.  q/Esc quits.
"""
import argparse, os, signal, subprocess, sys, threading, time, traceback

import cv2
import gi
import numpy as np
import onnxruntime as ort

gi.require_version("Gst", "1.0")
from gi.repository import Gst

import servo
import takip

MODEL = "/opt/model_zoo/ONR-OD-8420-yolox-s-lite-mmdet-widerface-640x640"
W, H = 1280, 720             # preview size; the model gets a half-size copy
PIPELINE = (
    "v4l2src device=/dev/video-imx219-cam0 io-mode=5 ! queue leaky=2 ! "
    "video/x-bayer,width=1920,height=1080,format=rggb ! "
    "tiovxisp sensor-name=SENSOR_SONY_IMX219_RPI dcc-isp-file=/opt/imaging/imx219/linear/dcc_viss.bin "
    "format-msb=7 name=isp ! video/x-raw,format=NV12 ! "
    f"tiovxmultiscaler ! video/x-raw,width={W},height={H} ! "
    "appsink name=out max-buffers=1 drop=true sync=false"
)


def camera():
    subprocess.run(["gem-camera-setup"], check=True, stdout=subprocess.DEVNULL)
    takip.setup_camera()      # sensor-to-DMA formats are lost on every boot
    Gst.init(None)
    pipe = Gst.parse_launch(PIPELINE)
    isp = pipe.get_by_name("isp")
    # auto exposure / white balance needs the 2A file and the sensor subdevice
    Gst.ChildProxy.set_property(isp, "sink_0::dcc-2a-file", "/opt/imaging/imx219/linear/dcc_2a.bin")
    Gst.ChildProxy.set_property(isp, "sink_0::device", "/dev/v4l-imx219-subdev0")
    pipe.set_state(Gst.State.PLAYING)
    return pipe, pipe.get_by_name("out")


def read(sink):
    sample = sink.emit("try-pull-sample", 5 * Gst.SECOND)
    if sample is None:
        raise RuntimeError("no frame from the camera")
    buf = sample.get_buffer()
    data = np.frombuffer(buf.extract_dup(0, buf.get_size()), np.uint8)
    return cv2.cvtColor(data[: W * H * 3 // 2].reshape(H * 3 // 2, W), cv2.COLOR_YUV2BGR_NV12)


HFOV = 39.0          # degrees, IMX219 1080p centre crop (approximate)
DEADBAND = 6.0       # degrees


class Detector(threading.Thread):
    """Runs the model on the newest frame, so the preview keeps the camera's frame rate.

    The camera is fixed, so the face's bearing is the base angle to go to.
    The base only moves with --drive.
    """

    def __init__(self, faces, drive, flip):
        super().__init__(daemon=True)
        self.faces, self.drive, self.flip = faces, drive, flip
        self.img, self.found, self.target, self.ms, self.count = None, [], None, 0.0, 0
        self.error = None
        self.stop = threading.Event()

    def run(self):
        try:
            while not self.stop.is_set():
                img, self.img = self.img, None
                if img is None:
                    time.sleep(0.005)
                    continue
                t = time.monotonic()
                self.found = self.faces(img)
                self.ms, self.count = (time.monotonic() - t) * 1000, self.count + 1
                if not self.found:
                    self.target = None
                    continue
                x1, y1, x2, y2, _ = self.found[0]
                err = ((x1 + x2) / 2 / img.shape[1] - 0.5) * HFOV * (-1 if self.flip else 1)
                self.target = max(-servo.LIMIT, min(servo.LIMIT, err))
                now = servo.angle("taban")
                if self.drive and now is not None and abs(self.target - now) > DEADBAND:
                    servo.go("taban", self.target)
                    time.sleep(0.5)
                    self.img = None
        except BaseException as e:
            self.error = e
            traceback.print_exc()


class Faces:
    def __init__(self):
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        self.net = ort.InferenceSession(
            f"{MODEL}/model/yolox_s_lite_640x640_20220307_model.onnx",
            providers=["TIDLExecutionProvider", "CPUExecutionProvider"],
            provider_options=[{"tidl_tools_path": "null", "artifacts_folder": f"{MODEL}/artifacts",
                               "core_number": 1}, {}],
            sess_options=opts)
        self.input = self.net.get_inputs()[0].name

    def __call__(self, img, threshold=0.5):
        """[(x1, y1, x2, y2, score)] in image pixels, best first."""
        scale = 640 / max(img.shape[:2])
        small = img if scale == 1 else cv2.resize(img, (round(img.shape[1] * scale), round(img.shape[0] * scale)))
        blob = np.full((640, 640, 3), 114, np.uint8)
        blob[: small.shape[0], : small.shape[1]] = small
        out = self.net.run(None, {self.input: blob.transpose(2, 0, 1)[None]})
        dets = out[0].reshape(-1, 5)
        dets = dets[dets[:, 4] > threshold]
        dets = dets[np.argsort(-dets[:, 4])]
        return [(*(d[:4] / scale), d[4]) for d in dets]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-window", action="store_true")
    ap.add_argument("--seconds", type=float, default=1800)
    ap.add_argument("--drive", action="store_true", help="turn the base towards the face")
    ap.add_argument("--flip", action="store_true", help="reverse the base direction")
    args = ap.parse_args()
    # never die in the middle of a run on the C7x: that leaves it unusable until a reboot
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda *a: stop.set())
    faces = Faces()
    pipe, sink = camera()
    if not args.no_window:
        cv2.namedWindow("kamera", cv2.WINDOW_NORMAL)
        cv2.resizeWindow("kamera", 1280, 720)
    detector = Detector(faces, args.drive, args.flip)
    detector.start()
    end, n, mark, fps, models = time.monotonic() + args.seconds, 0, time.monotonic(), 0.0, 0
    try:
        while time.monotonic() < end and detector.error is None and not stop.is_set():
            img = read(sink)
            detector.img = img.copy()
            found, target = detector.found, detector.target
            n += 1
            if n % 30 == 0:
                now = time.monotonic()
                fps, mark = 30 / (now - mark), now
                rate, models = (detector.count - models) / 30 * fps, detector.count
                print(f"fps={fps:.1f} detect={rate:.1f}/s model={detector.ms:.0f}ms faces={len(found)}"
                      f" target={'-' if target is None else round(target)} brightness={img.mean():.0f}", flush=True)
            if args.no_window:
                continue
            for x1, y1, x2, y2, score in found:
                cv2.rectangle(img, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
                cv2.putText(img, f"{score:.2f}", (int(x1), int(y1) - 5), 0, 0.5, (0, 255, 0), 1)
            text = f"{fps:.0f} fps  yuz: {len(found)}"
            if target is not None:
                text += f"  taban hedefi {target:+.0f}"
            cv2.putText(img, text, (8, 22), 0, 0.6, (0, 255, 255), 1)
            cv2.imshow("kamera", img)
            if cv2.waitKey(1) in (27, ord("q")):
                break
    except Exception:
        traceback.print_exc()
    finally:
        # let the model finish and release it before leaving
        detector.stop.set()
        detector.join(timeout=3)
        faces.net = None
        # set_state(NULL) hangs with this pipeline; leave and let the kernel release the devices
        sys.stdout.flush()
        os._exit(0 if detector.error is None and sys.exc_info()[0] is None else 1)


if __name__ == "__main__":
    main()
