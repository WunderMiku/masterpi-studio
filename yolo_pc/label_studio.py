"""One-stop capture + auto-label + fine-tune web studio for MasterPi cubes.

Run with:
  /home/misuzu/anaconda3/envs/masterpi-yolo/bin/python yolo_pc/label_studio.py --pi 10.244.105.110
Open: http://localhost:8090
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict
from urllib.parse import urlparse

from label_backend import (
    AutoLabeler,
    CubeTrainer,
    DatasetStore,
    MjpegGrabber,
    fetch_pi_profiles,
)
from label_ui import HTML_PAGE

HERE = Path(__file__).resolve().parent
STEM_RE = re.compile(r"^[A-Za-z0-9_\-]+$")


def make_handler(grabber: MjpegGrabber, labeler: AutoLabeler, store: DatasetStore, trainer: CubeTrainer, pi_ip: str):
    class StudioHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_json(self, code: int, payload: Dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> Dict[str, Any]:
            ln = int(self.headers.get("Content-Length") or "0")
            if ln <= 0:
                return {}
            return json.loads(self.rfile.read(ln).decode("utf-8"))

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                body = HTML_PAGE.replace("__PI_IP__", pi_ip).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if path == "/api/stream":
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.end_headers()
                last_seq = -1
                try:
                    while True:
                        jpg, seq, _ = grabber.latest_jpeg()
                        if jpg and seq != last_seq:
                            last_seq = seq
                            self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n")
                            self.wfile.write(f"Content-Length: {len(jpg)}\r\n\r\n".encode("ascii"))
                            self.wfile.write(jpg)
                            self.wfile.write(b"\r\n")
                        else:
                            time.sleep(0.03)
                except (BrokenPipeError, ConnectionResetError):
                    return

            if path == "/api/frame.jpg":
                jpg, _, _ = grabber.latest_jpeg()
                if not jpg:
                    self._send_json(503, {"error": "等待树莓派原始画面…"})
                    return
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(jpg)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(jpg)
                return

            if path == "/api/autolabel":
                img, jpg = grabber.latest_bgr()
                if img is None or jpg is None:
                    self._send_json(503, {"error": "尚未收到摄像头画面"})
                    return
                h, w = img.shape[:2]
                boxes = labeler.detect(img)
                b64 = base64.b64encode(jpg).decode("ascii")
                self._send_json(200, {"w": w, "h": h, "boxes": boxes, "jpg_b64": b64})
                return

            if path == "/api/samples":
                data = store.summary(limit=48)
                data["train"] = trainer.status()
                self._send_json(200, data)
                return

            if path == "/api/train/status":
                self._send_json(200, trainer.status())
                return

            if path.startswith("/api/samples/") and path.endswith(".jpg"):
                stem = path[len("/api/samples/") : -4]
                if not STEM_RE.match(stem):
                    self._send_json(400, {"error": "invalid stem"})
                    return
                fp = store.img_dir / f"{stem}.jpg"
                if not fp.exists():
                    self._send_json(404, {"error": "not found"})
                    return
                raw = fp.read_bytes()
                ctype = mimetypes.guess_type(str(fp))[0] or "image/jpeg"
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            if path.startswith("/api/samples/"):
                stem = path[len("/api/samples/") :]
                if not STEM_RE.match(stem):
                    self._send_json(400, {"error": "invalid stem"})
                    return
                item = store.get(stem)
                if not item:
                    self._send_json(404, {"error": "not found"})
                    return
                self._send_json(200, item)
                return

            self._send_json(404, {"error": "not found"})

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if path == "/api/capture":
                payload = self._read_json()
                b64 = payload.get("jpg_b64")
                if b64:
                    jpg = base64.b64decode(b64)
                    import cv2, numpy as np
                    img = cv2.imdecode(np.frombuffer(jpg, dtype=np.uint8), cv2.IMREAD_COLOR)
                else:
                    img, jpg = grabber.latest_bgr()
                if img is None or jpg is None:
                    self._send_json(503, {"error": "没有可用画面"})
                    return
                h, w = img.shape[:2]
                boxes = payload.get("boxes")
                if boxes is None:
                    boxes = labeler.detect(img)
                stem = store.save_new(jpg, boxes, w=w, h=h)
                self._send_json(200, {"ok": True, "stem": stem, "boxes": boxes, "summary": store.summary(limit=48)})
                return

            if path == "/api/train":
                payload = self._read_json()
                epochs = max(5, min(150, int(payload.get("epochs", 40))))
                ok = trainer.start(epochs=epochs)
                self._send_json(200 if ok else 409, {"ok": ok, "train": trainer.status()})
                return

            if path == "/api/reload_profile":
                labeler.profiles = fetch_pi_profiles(pi_ip)
                self._send_json(200, {"ok": True, "profiles": labeler.profiles})
                return

            self._send_json(404, {"error": "not found"})

        def do_PUT(self) -> None:
            path = urlparse(self.path).path
            if path.startswith("/api/samples/"):
                stem = path[len("/api/samples/") :]
                if not STEM_RE.match(stem):
                    self._send_json(400, {"error": "invalid stem"})
                    return
                payload = self._read_json()
                ok = store.update(stem, payload.get("boxes") or [])
                self._send_json(200 if ok else 404, {"ok": ok, "summary": store.summary(limit=48)})
                return
            self._send_json(404, {"error": "not found"})

        def do_DELETE(self) -> None:
            path = urlparse(self.path).path
            if path.startswith("/api/samples/"):
                stem = path[len("/api/samples/") :]
                if not STEM_RE.match(stem):
                    self._send_json(400, {"error": "invalid stem"})
                    return
                ok = store.delete(stem)
                self._send_json(200 if ok else 404, {"ok": ok, "summary": store.summary(limit=48)})
                return
            self._send_json(404, {"error": "not found"})

    return StudioHandler


def main() -> None:
    ap = argparse.ArgumentParser(description="MasterPi Cube Capture + Auto-Label Studio")
    ap.add_argument("--pi", default="10.244.105.110")
    ap.add_argument("--raw-port", type=int, default=8080)
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--dataset", default=str(HERE / "dataset"))
    ap.add_argument("--base-model", default=str(HERE / "yolo11n.pt"))
    args = ap.parse_args()

    profiles = fetch_pi_profiles(args.pi)
    print(f"[LabelStudio] Loaded Pi HSV profiles: {profiles}", flush=True)
    grabber = MjpegGrabber(f"http://{args.pi}:{args.raw_port}/?action=stream")
    labeler = AutoLabeler(profiles)
    store = DatasetStore(Path(args.dataset))
    trainer = CubeTrainer(store, HERE / "runs", Path(args.base_model))

    srv = ThreadingHTTPServer(("0.0.0.0", args.port), make_handler(grabber, labeler, store, trainer, args.pi))
    print(f"[LabelStudio] Ready -> http://localhost:{args.port}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        grabber.stop()


if __name__ == "__main__":
    main()
