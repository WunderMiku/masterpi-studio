"""Unified PC Hub for MasterPi: Control Center + Managed YOLO Worker + Label/Train Studio.

Replaces running live_yolo.py and label_studio.py separately.
Run:
  /home/misuzu/anaconda3/envs/masterpi-yolo/bin/python yolo_pc/pc_hub.py --pi 10.244.105.110
Open: http://localhost:8090
"""

from __future__ import annotations

import argparse
import base64
import http.client
import json
import mimetypes
import re
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, quote, urlparse

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from label_backend import AutoLabeler, CubeTrainer, DatasetStore, MjpegGrabber, fetch_pi_profiles
from label_ui import HTML_PAGE as STUDIO_HTML
from pi_bridge.track_ui import render_track_html

STEM_RE = re.compile(r"^[A-Za-z0-9_\-]+$")
DEFAULT_PROMPTS = ["red wooden cube", "green wooden cube", "blue wooden cube"]


def _label_to_color(name: str) -> Optional[str]:
    low = name.lower()
    for col in ("red", "green", "blue"):
        if col in low:
            return col
    return None


def _iou(a: Dict[str, Any], b: Dict[str, Any]) -> float:
    ix0, iy0 = max(a["x0"], b["x0"]), max(a["y0"], b["y0"])
    ix1, iy1 = min(a["x1"], b["x1"]), min(a["y1"], b["y1"])
    inter = max(0, ix1 - ix0) * max(0, iy1 - iy0)
    if inter <= 0:
        return 0.0
    return inter / float(max(1, a["area"] + b["area"] - inter))


def _dedup_boxes(boxes: List[Dict[str, Any]], iou_thr: float = 0.45) -> List[Dict[str, Any]]:
    ordered = sorted(boxes, key=lambda b: float(b.get("conf", 0.0)), reverse=True)
    kept: List[Dict[str, Any]] = []
    seen = set()
    for b in ordered:
        if b["color"] in seen or any(_iou(b, k) >= iou_thr for k in kept):
            continue
        seen.add(b["color"])
        kept.append(b)
    return kept


class YoloWorker:
    """Managed GPU inference loop sharing the hub's raw MjpegGrabber."""

    def __init__(self, hub: "HubState", device: str = "0") -> None:
        self.hub = hub
        self.device = device
        self._lock = threading.Lock()
        self._stop_evt = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._model_path = ""
        self._fps = 0.0
        self._det_count = 0
        self._conf = 0.45
        self._err = ""

    def status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "running": self._running,
                "model": self._model_path,
                "fps": round(self._fps, 1),
                "det_count": self._det_count,
                "conf": self._conf,
                "error": self._err,
            }

    def stop(self) -> None:
        self._stop_evt.set()
        th = self._thread
        if th is not None and th.is_alive():
            th.join(timeout=2.0)
        with self._lock:
            self._running = False
            self._fps = 0.0
            self._det_count = 0

    def start(self, model_path: str, conf: Optional[float] = None, fps: float = 25.0) -> None:
        self.stop()
        if not model_path:
            model_path = self.hub.default_model()
        is_world = "world" in Path(model_path).name.lower()
        use_conf = float(conf) if conf is not None else (0.14 if is_world else 0.45)
        self._stop_evt = threading.Event()
        with self._lock:
            self._running = True
            self._model_path = model_path
            self._conf = use_conf
            self._fps = 0.0
            self._err = ""
        self._thread = threading.Thread(
            target=self._run, args=(model_path, use_conf, fps, self._stop_evt), daemon=True
        )
        self._thread.start()

    def _poster_loop(
        self,
        stop_evt: threading.Event,
        post_evt: threading.Event,
        pending: Dict[str, Any],
        pending_lock: threading.Lock,
    ) -> None:
        conn: Optional[http.client.HTTPConnection] = None
        conn_ip = ""
        while not stop_evt.is_set():
            post_evt.wait(0.2)
            if stop_evt.is_set():
                break
            with pending_lock:
                if not pending["dirty"]:
                    post_evt.clear()
                    continue
                pi_ip = str(pending["pi_ip"])
                payload = pending["payload"]
                pending["dirty"] = False
                post_evt.clear()
            try:
                if conn is None or conn_ip != pi_ip:
                    if conn is not None:
                        try:
                            conn.close()
                        except Exception:
                            pass
                    conn = http.client.HTTPConnection(pi_ip, 9040, timeout=0.9)
                    conn_ip = pi_ip
                conn.request(
                    "POST",
                    "/api/vision/detections",
                    body=payload,
                    headers={"Content-Type": "application/json", "Connection": "keep-alive"},
                )
                resp = conn.getresponse()
                resp.read()
            except Exception:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass
                conn = None
                conn_ip = ""

    def _run(self, model_path: str, conf: float, target_fps: float, stop_evt: threading.Event) -> None:
        post_evt = threading.Event()
        pending_lock = threading.Lock()
        pending: Dict[str, Any] = {"dirty": False, "pi_ip": self.hub.pi_ip, "payload": b""}
        poster = threading.Thread(
            target=self._poster_loop, args=(stop_evt, post_evt, pending, pending_lock), daemon=True
        )
        poster.start()
        try:
            from ultralytics import YOLO

            model = YOLO(model_path)
            if "world" in Path(model_path).name.lower():
                model.set_classes(DEFAULT_PROMPTS)
            names = model.names
            min_dt = 1.0 / max(1.0, target_fps)
            ticks = 0
            last_seq = -1
            t_log = time.time()
            while not stop_evt.is_set():
                t0 = time.time()
                jpg, seq, _ = self.hub.grabber.latest_jpeg()
                if not jpg or seq == last_seq:
                    stop_evt.wait(0.005)
                    continue
                last_seq = seq
                frame = cv2.imdecode(np.frombuffer(jpg, dtype=np.uint8), cv2.IMREAD_COLOR)
                if frame is None:
                    continue
                h, w = frame.shape[:2]
                res = model.predict(frame, conf=conf, imgsz=640, device=self.device, verbose=False)[0]
                boxes: List[Dict[str, Any]] = []
                if res.boxes is not None:
                    xyxy = res.boxes.xyxy.cpu().numpy()
                    clss = res.boxes.cls.cpu().numpy().astype(int)
                    confs = res.boxes.conf.cpu().numpy()
                    for (x0, y0, x1, y1), cid, cf in zip(xyxy, clss, confs):
                        cname = names.get(int(cid), str(cid)) if isinstance(names, dict) else names[int(cid)]
                        col = _label_to_color(str(cname))
                        if not col:
                            continue
                        ix0, iy0 = max(0, int(x0)), max(0, int(y0))
                        ix1, iy1 = min(w - 1, int(x1)), min(h - 1, int(y1))
                        cx, cy = (ix0 + ix1) // 2, (iy0 + iy1) // 2
                        boxes.append({
                            "color": col, "x0": ix0, "y0": iy0, "x1": ix1, "y1": iy1,
                            "cx": cx, "cy": cy, "area": max(1, (ix1 - ix0) * (iy1 - iy0)),
                            "norm_x": round((cx - w * 0.5) / (w * 0.5), 3),
                            "conf": round(float(cf), 3),
                        })
                boxes = _dedup_boxes(boxes)
                payload = json.dumps({"source": "yolo_pc", "boxes": boxes}).encode("utf-8")
                with pending_lock:
                    pending["pi_ip"] = self.hub.pi_ip
                    pending["payload"] = payload
                    pending["dirty"] = True
                post_evt.set()
                ticks += 1
                now = time.time()
                if now - t_log >= 1.0:
                    with self._lock:
                        self._fps = ticks / max(0.01, now - t_log)
                        self._det_count = len(boxes)
                    ticks = 0
                    t_log = now
                sleep_s = min_dt - (time.time() - t0)
                if sleep_s > 0:
                    stop_evt.wait(sleep_s)
        except Exception as exc:
            with self._lock:
                self._err = str(exc)
        finally:
            with self._lock:
                self._running = False
                self._fps = 0.0


class HubState:
    def __init__(self, pi_ip: str, raw_port: int, dataset_dir: Path, device: str) -> None:
        self.pi_ip = pi_ip
        self.raw_port = raw_port
        self.grabber = MjpegGrabber(f"http://{pi_ip}:{raw_port}/?action=stream")
        self.labeler = AutoLabeler(fetch_pi_profiles(pi_ip))
        self.store = DatasetStore(dataset_dir)
        self.trainer = CubeTrainer(self.store, HERE / "runs", HERE / "yolo11n.pt")
        self.worker = YoloWorker(self, device=device)

    def available_models(self) -> List[Dict[str, str]]:
        out: List[Dict[str, str]] = []
        best = HERE / "runs" / "masterpi_cubes" / "weights" / "best.pt"
        if best.exists():
            out.append({"path": str(best), "label": "微调专属模型 (best.pt)"})
        world = HERE / "yolov8s-worldv2.pt"
        if world.exists():
            out.append({"path": str(world), "label": "零样本 YOLO-World"})
        base = HERE / "yolo11n.pt"
        if base.exists() and not out:
            out.append({"path": str(base), "label": "YOLO11n 基础权重"})
        return out

    def default_model(self) -> str:
        ms = self.available_models()
        return ms[0]["path"] if ms else str(HERE / "yolov8s-worldv2.pt")

    def set_pi(self, new_ip: str) -> None:
        new_ip = new_ip.strip()
        if not new_ip or new_ip == self.pi_ip:
            return
        self.pi_ip = new_ip
        old = self.grabber
        self.grabber = MjpegGrabber(f"http://{new_ip}:{self.raw_port}/?action=stream")
        old.stop()
        self.labeler.profiles = fetch_pi_profiles(new_ip)


def make_handler(hub: HubState):
    class HubHandler(BaseHTTPRequestHandler):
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

        def _read_body(self) -> bytes:
            ln = int(self.headers.get("Content-Length") or "0")
            return self.rfile.read(ln) if ln > 0 else b""

        def _proxy_pi(self, method: str) -> None:
            sub = self.path[len("/pi") :] or "/"
            if sub.startswith("/raw_stream"):
                # Serve straight from shared raw :8080 MjpegGrabber (no Pi PIL re-encode, no duplicate Wi-Fi stream!)
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.end_headers()
                last_seq = -1
                try:
                    while True:
                        jpg, seq, _ = hub.grabber.latest_jpeg()
                        if jpg and seq != last_seq:
                            last_seq = seq
                            hdr = (
                                b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                + str(len(jpg)).encode("ascii") + b"\r\n\r\n"
                            )
                            self.wfile.write(hdr + jpg + b"\r\n")
                            self.wfile.flush()
                        else:
                            time.sleep(0.006)
                except Exception:
                    return
                return
            url = f"http://{hub.pi_ip}:9040{sub}"
            if method == "GET" and re.match(r"^/api/audio_slots/\d+(\?|$)", sub):
                # Stream audio slots with HTTP Range (206 Partial Content) instead of buffering 38 MB in RAM
                fwd = {}
                rng = self.headers.get("Range")
                if rng:
                    fwd["Range"] = rng
                try:
                    req = urllib.request.Request(url, method="GET", headers=fwd)
                    with urllib.request.urlopen(req, timeout=10.0) as resp:
                        self.send_response(resp.status)
                        for h in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges", "Cache-Control"):
                            val = resp.headers.get(h)
                            if val:
                                self.send_header(h, val)
                        self.end_headers()
                        while True:
                            chunk = resp.read(65536)
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                except Exception:
                    return
                return
            if sub.startswith("/stream"):
                try:
                    with urllib.request.urlopen(url, timeout=6.0) as resp:
                        self.send_response(resp.status)
                        self.send_header("Content-Type", resp.headers.get("Content-Type", "multipart/x-mixed-replace; boundary=frame"))
                        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                        self.end_headers()
                        while True:
                            chunk = resp.read(16384)
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                except Exception:
                    return
                return
            body = self._read_body() if method in ("POST", "PUT", "DELETE") else None
            headers = {}
            if body:
                headers["Content-Type"] = self.headers.get("Content-Type") or "application/json"
            try:
                req = urllib.request.Request(url, data=body, method=method, headers=headers)
                with urllib.request.urlopen(req, timeout=5.0) as resp:
                    raw = resp.read()
                    self.send_response(resp.status)
                    self.send_header("Content-Type", resp.headers.get("Content-Type", "application/json"))
                    self.send_header("Content-Length", str(len(raw)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(raw)
            except Exception as exc:
                self._send_json(502, {"error": f"树莓派未连通: {exc}"})

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            if path.startswith("/pi/"):
                self._proxy_pi("GET")
                return
            if path in ("/", "/index.html"):
                q_theme = (parse_qs(parsed.query).get("theme") or [""])[0]
                if q_theme in ("hud", "hud_blur", "workbench"):
                    theme = q_theme
                else:
                    raw_ck = self.headers.get("Cookie") or ""
                    m_ck = re.search(r"(?:^|;\s*)masterpi_ui_theme=(hud_blur|workbench|hud)\b", raw_ck)
                    theme = m_ck.group(1) if m_ck else "hud"
                body = render_track_html(pc_hub=True, pi_ip=hub.pi_ip, theme=theme).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if path == "/studio":
                from pi_bridge.standby_asset import STANDBY_BLUR_DATA_URI
                body = (
                    STUDIO_HTML.replace("__PI_IP__", hub.pi_ip)
                    .replace("__STANDBY_BLUR_BG__", 'url("' + STANDBY_BLUR_DATA_URI + '")')
                    .encode("utf-8")
                )
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if path == "/pc/status":
                self._send_json(200, {
                    "pi_ip": hub.pi_ip,
                    "yolo": hub.worker.status(),
                    "models": hub.available_models(),
                    "train": hub.trainer.status(),
                })
                return
            if path == "/api/stream":
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.end_headers()
                last_seq = -1
                try:
                    while True:
                        jpg, seq, _ = hub.grabber.latest_jpeg()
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
            if path == "/api/autolabel":
                img, jpg = hub.grabber.latest_bgr()
                if img is None or jpg is None:
                    self._send_json(503, {"error": "尚未收到摄像头画面"})
                    return
                h, w = img.shape[:2]
                self._send_json(200, {"w": w, "h": h, "boxes": hub.labeler.detect(img), "jpg_b64": base64.b64encode(jpg).decode("ascii")})
                return
            if path == "/api/meta/search":
                from scripts.search_music_meta import search_itunes, search_lrclib

                qs = parse_qs(parsed.query)
                q = (qs.get("q") or [""])[0].strip()
                country = ((qs.get("country") or ["JP"])[0].strip().upper() or "JP")[:2]
                if not q:
                    self._send_json(400, {"ok": False, "error": "请输入歌名或歌手"})
                    return
                q_enc = quote(q)
                links = {
                    "netease": f"https://music.163.com/#/search/m/?s={q_enc}",
                    "musicbrainz": f"https://musicbrainz.org/search?query={q_enc}&type=recording",
                    "lrclib": f"https://lrclib.net/search/{q_enc}",
                }
                it_rows: List[Dict[str, Any]] = []
                lrc_rows: List[Dict[str, Any]] = []
                errs: List[str] = []
                try:
                    it_rows = search_itunes(q, country=country, limit=6)
                except Exception as exc:
                    errs.append(f"iTunes: {exc}")
                try:
                    lrc_rows = search_lrclib(q, limit=6)
                except Exception as exc:
                    errs.append(f"LRCLIB: {exc}")
                self._send_json(200, {
                    "ok": True, "query": q, "country": country,
                    "links": links, "itunes": it_rows, "lrclib": lrc_rows,
                    "errors": errs,
                })
                return
            if path == "/api/samples":
                qs = parse_qs(parsed.query)
                try:
                    offset = max(0, int((qs.get("offset") or ["0"])[0]))
                    limit = max(1, min(200, int((qs.get("limit") or ["50"])[0])))
                except ValueError:
                    offset, limit = 0, 50
                if offset > 0:
                    data = hub.store.list_page(offset=offset, limit=limit)
                    data["ok"] = True
                else:
                    data = hub.store.summary(limit=limit)
                    data["train"] = hub.trainer.status()
                self._send_json(200, data)
                return
            if path == "/api/train/status":
                self._send_json(200, hub.trainer.status())
                return
            if path.startswith("/api/samples/") and path.endswith(".jpg"):
                stem = path[len("/api/samples/") : -4]
                if not STEM_RE.match(stem):
                    self._send_json(400, {"error": "invalid stem"})
                    return
                fp = hub.store.img_dir / f"{stem}.jpg"
                if not fp.exists():
                    self._send_json(404, {"error": "not found"})
                    return
                raw = fp.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", mimetypes.guess_type(str(fp))[0] or "image/jpeg")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if path.startswith("/api/samples/"):
                stem = path[len("/api/samples/") :]
                item = hub.store.get(stem) if STEM_RE.match(stem) else None
                self._send_json(200 if item else 404, item or {"error": "not found"})
                return
            self._send_json(404, {"error": "not found"})

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if path.startswith("/pi/"):
                self._proxy_pi("POST")
                return
            raw = self._read_body()
            payload = json.loads(raw.decode("utf-8")) if raw else {}
            if path == "/pc/yolo/start":
                hub.worker.start(str(payload.get("model") or hub.default_model()))
                self._send_json(200, {"ok": True, "yolo": hub.worker.status()})
                return
            if path == "/pc/yolo/stop":
                hub.worker.stop()
                self._send_json(200, {"ok": True, "yolo": hub.worker.status()})
                return
            if path == "/pc/config":
                hub.set_pi(str(payload.get("pi") or ""))
                self._send_json(200, {"ok": True, "pi_ip": hub.pi_ip})
                return
            if path == "/pc/discover":
                found = discover_pi_ip(timeout=1.6)
                if found:
                    hub.set_pi(found)
                    self._send_json(200, {"ok": True, "found": True, "pi_ip": hub.pi_ip})
                else:
                    self._send_json(200, {"ok": False, "found": False, "pi_ip": hub.pi_ip})
                return
            if path == "/api/meta/apply_to_pi":
                mask = int(payload.get("mask") or 0)
                if mask < 1 or mask > 7:
                    self._send_json(400, {"ok": False, "error": "槽位必须在 1..7 之间"})
                    return
                results: Dict[str, Any] = {}
                errs: List[str] = []
                pi_base = f"http://{hub.pi_ip}:9040"
                # 1. Optional metadata (title/artist)
                title = str(payload.get("title") or "").strip()
                artist = str(payload.get("artist") or "").strip()
                if title or artist:
                    try:
                        mb = json.dumps({"title": title, "artist": artist}, ensure_ascii=False).encode("utf-8")
                        req = urllib.request.Request(
                            f"{pi_base}/api/audio_slots/{mask}/meta", data=mb, method="POST",
                            headers={"Content-Type": "application/json"},
                        )
                        with urllib.request.urlopen(req, timeout=6.0) as resp:
                            results["meta"] = json.loads(resp.read().decode("utf-8"))
                    except Exception as exc:
                        errs.append(f"标题/作者: {exc}")
                # 2. Optional synced .lrc lyrics
                lrc = str(payload.get("lrc") or "")
                if lrc.strip():
                    try:
                        req = urllib.request.Request(
                            f"{pi_base}/api/audio_slots/{mask}/lyrics",
                            data=lrc.encode("utf-8"), method="POST",
                            headers={"Content-Type": "text/plain; charset=utf-8"},
                        )
                        with urllib.request.urlopen(req, timeout=8.0) as resp:
                            results["lyrics"] = json.loads(resp.read().decode("utf-8"))
                    except Exception as exc:
                        errs.append(f"歌词: {exc}")
                # 3. Optional album cover from official Apple mzstatic CDN
                cover_url = str(payload.get("cover_url") or "").strip()
                if cover_url:
                    cu = urlparse(cover_url)
                    if cu.scheme != "https" or not (cu.hostname or "").endswith(".mzstatic.com"):
                        errs.append("封面来源域名不受支持")
                    else:
                        try:
                            creq = urllib.request.Request(cover_url, headers={"User-Agent": "MasterPiStudio/1.0"})
                            with urllib.request.urlopen(creq, timeout=12.0) as cr:
                                cdata = cr.read(5 * 1024 * 1024 + 1)
                                ct = cr.headers.get("Content-Type") or "image/jpeg"
                            if len(cdata) > 5 * 1024 * 1024:
                                raise ValueError("封面图超过 5MB")
                            up_req = urllib.request.Request(
                                f"{pi_base}/api/audio_slots/{mask}/cover",
                                data=cdata, method="POST",
                                headers={"Content-Type": ct},
                            )
                            with urllib.request.urlopen(up_req, timeout=10.0) as ur:
                                results["cover"] = json.loads(ur.read().decode("utf-8"))
                        except Exception as exc:
                            errs.append(f"封面: {exc}")
                if not results and not errs:
                    self._send_json(400, {"ok": False, "error": "未选择任何可应用项"})
                    return
                self._send_json(200 if not errs else 207, {"ok": not errs, "mask": mask, "results": results, "errors": errs})
                return
            if path == "/api/capture":
                b64 = payload.get("jpg_b64")
                if b64:
                    jpg = base64.b64decode(b64)
                    img = cv2.imdecode(np.frombuffer(jpg, dtype=np.uint8), cv2.IMREAD_COLOR)
                else:
                    img, jpg = hub.grabber.latest_bgr()
                if img is None or jpg is None:
                    self._send_json(503, {"error": "无可用画面"})
                    return
                h, w = img.shape[:2]
                boxes = payload.get("boxes")
                if boxes is None:
                    boxes = hub.labeler.detect(img)
                stem = hub.store.save_new(jpg, boxes, w=w, h=h)
                self._send_json(200, {"ok": True, "stem": stem, "boxes": boxes, "summary": hub.store.summary(limit=50)})
                return
            if path == "/api/train":
                hub.worker.stop()  # 释放显存
                epochs = max(5, min(150, int(payload.get("epochs", 40))))
                ok = hub.trainer.start(epochs=epochs)
                self._send_json(200 if ok else 409, {"ok": ok, "train": hub.trainer.status()})
                return
            self._send_json(404, {"error": "not found"})

        def do_PUT(self) -> None:
            path = urlparse(self.path).path
            if path.startswith("/api/samples/"):
                stem = path[len("/api/samples/") :]
                raw = self._read_body()
                payload = json.loads(raw.decode("utf-8")) if raw else {}
                ok = hub.store.update(stem, payload.get("boxes") or []) if STEM_RE.match(stem) else False
                self._send_json(200 if ok else 404, {"ok": ok, "summary": hub.store.summary(limit=50)})
                return
            self._send_json(404, {"error": "not found"})

        def do_DELETE(self) -> None:
            path = urlparse(self.path).path
            if path.startswith("/api/samples/"):
                stem = path[len("/api/samples/") :]
                ok = hub.store.delete(stem) if STEM_RE.match(stem) else False
                self._send_json(200 if ok else 404, {"ok": ok, "summary": hub.store.summary(limit=50)})
                return
            self._send_json(404, {"error": "not found"})

    return HubHandler


def discover_pi_ip(timeout: float = 1.6) -> Optional[str]:
    """Broadcast WonderPi UDP :9027 LOBOT_NET_DISCOVER on local IPv4 subnets."""
    import socket
    import subprocess

    targets: List[tuple] = []
    try:
        out = subprocess.check_output(["ip", "-4", "-o", "addr", "show", "up"], timeout=1.5).decode("utf-8", "ignore")
        for ln in out.splitlines():
            m_ip = re.search(r"inet (\d+\.\d+\.\d+\.\d+)/\d+", ln)
            m_brd = re.search(r"brd (\d+\.\d+\.\d+\.\d+)", ln)
            if m_ip and m_brd and not m_ip.group(1).startswith("127."):
                targets.append((m_ip.group(1), m_brd.group(1)))
    except Exception:
        pass
    if not targets:
        targets.append(("0.0.0.0", "255.255.255.255"))

    socks: List[socket.socket] = []
    try:
        for local_ip, bcast in targets:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                s.setblocking(False)
                s.bind((local_ip, 0))
                s.sendto(b"LOBOT_NET_DISCOVER", (bcast, 9027))
                socks.append(s)
            except Exception:
                continue
        deadline = time.time() + timeout
        while socks and time.time() < deadline:
            for s in socks:
                try:
                    data, addr = s.recvfrom(1024)
                    if b"MasterPi" in data or b"LOBOT" in data:
                        return str(addr[0])
                except BlockingIOError:
                    pass
                except Exception:
                    pass
            time.sleep(0.05)
    finally:
        for s in socks:
            try:
                s.close()
            except Exception:
                pass
    # Fallback probe for direct AP mode
    try:
        cs = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        cs.settimeout(0.35)
        if cs.connect_ex(("192.168.149.1", 9040)) == 0:
            cs.close()
            return "192.168.149.1"
        cs.close()
    except Exception:
        pass
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description="MasterPi Unified PC Hub")
    ap.add_argument("--pi", default="auto", help="MasterPi IP or 'auto' for UDP :9027 discovery")
    ap.add_argument("--raw-port", type=int, default=8080)
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--dataset", default=str(HERE / "dataset"))
    ap.add_argument("--device", default="0")
    ap.add_argument("--no-autostart", action="store_true", help="Do not auto-start YOLO inference on boot")
    args = ap.parse_args()

    pi_ip = args.pi.strip()
    if not pi_ip or pi_ip.lower() == "auto":
        found = discover_pi_ip(timeout=1.8)
        if found:
            pi_ip = found
            print(f"[PC-Hub] Auto-discovered MasterPi -> {pi_ip}", flush=True)
        else:
            pi_ip = "10.187.218.110"
            print(f"[PC-Hub] Discovery missed; falling back to {pi_ip} (can re-scan in UI)", flush=True)

    hub = HubState(pi_ip, args.raw_port, Path(args.dataset), args.device)
    if not args.no_autostart:
        hub.worker.start(hub.default_model())
        print(f"[PC-Hub] Auto-started YOLO worker: {hub.default_model()}", flush=True)
    srv = ThreadingHTTPServer(("0.0.0.0", args.port), make_handler(hub))
    print(f"[PC-Hub] Unified Console Ready -> http://localhost:{args.port} (Pi={pi_ip})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        hub.worker.stop()
        hub.grabber.stop()


if __name__ == "__main__":
    main()
