"""PC-side YOLO-World / fine-tuned YOLO co-processor for MasterPi (Architecture A).

Pulls live frames from MasterPi's MJPEG stream (:8080) or snapshot (:9040),
runs YOLO inference on the PC GPU (RTX 4060 -> <5ms/frame), and pushes clean
`red / green / blue` boxes back to `POST /api/vision/detections`.

Optionally saves raw frames + YOLO auto-labels for fast dataset collection.
"""

from __future__ import annotations

import argparse
import json
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import numpy as np
from ultralytics import YOLO

COLOR_MAP = {
    "red": 0,
    "green": 1,
    "blue": 2,
}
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
    ua = a["area"] + b["area"] - inter
    return inter / float(max(1, ua))


def _dedup_boxes(boxes: List[Dict[str, Any]], iou_thr: float = 0.45) -> List[Dict[str, Any]]:
    """Keep highest-conf box per overlapping cube and at most one top box per color."""
    ordered = sorted(boxes, key=lambda b: float(b.get("conf", 0.0)), reverse=True)
    kept: List[Dict[str, Any]] = []
    seen_colors = set()
    for b in ordered:
        if b["color"] in seen_colors:
            continue
        if any(_iou(b, k) >= iou_thr for k in kept):
            continue
        seen_colors.add(b["color"])
        kept.append(b)
    return kept


class _MjpegReader:
    """Background MJPEG reader keeping only the latest frame for minimal latency."""

    def __init__(self, url: str) -> None:
        self.url = url
        self._lock = threading.Lock()
        self._frame: Optional[np.ndarray] = None
        self._ts = 0.0
        self._stop = False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop:
            try:
                req = urllib.request.Request(self.url, headers={"User-Agent": "MasterPiYOLO/1.0"})
                with urllib.request.urlopen(req, timeout=5.0) as resp:
                    buf = bytearray()
                    while not self._stop:
                        chunk = resp.read(16384)
                        if not chunk:
                            break
                        buf.extend(chunk)
                        end = buf.rfind(b"\xff\xd9")
                        if end == -1:
                            continue
                        start = buf.rfind(b"\xff\xd8", 0, end)
                        if start == -1:
                            continue
                        jpg = bytes(buf[start : end + 2])
                        del buf[: end + 2]
                        if len(buf) > 512000:
                            buf.clear()
                        arr = np.frombuffer(jpg, dtype=np.uint8)
                        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                        if img is not None:
                            with self._lock:
                                self._frame = img
                                self._ts = time.time()
            except Exception:
                time.sleep(0.3)

    def latest(self, max_age_s: float = 1.0) -> Optional[np.ndarray]:
        with self._lock:
            if self._frame is not None and (time.time() - self._ts) <= max_age_s:
                return self._frame
        return None


def _grab_snapshot(url: str, timeout: float = 1.5) -> Optional[np.ndarray]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "MasterPiYOLO/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
        arr = np.frombuffer(raw, dtype=np.uint8)
        return cv2.imdecode(arr, cv2.IMREAD_COLOR)
    except Exception:
        return None


def _post_detections(url: str, boxes: List[Dict[str, Any]], source: str) -> None:
    data = json.dumps({"source": source, "boxes": boxes}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=1.0) as resp:
        resp.read()


def _save_labeled_sample(
    save_dir: Path, img: np.ndarray, boxes: List[Dict[str, Any]], idx: int
) -> None:
    img_dir = save_dir / "images"
    lbl_dir = save_dir / "labels"
    img_dir.mkdir(parents=True, exist_ok=True)
    lbl_dir.mkdir(parents=True, exist_ok=True)
    stem = f"frame_{int(time.time() * 1000)}_{idx:04d}"
    cv2.imwrite(str(img_dir / f"{stem}.jpg"), img)
    h, w = img.shape[:2]
    lines: List[str] = []
    for b in boxes:
        cid = COLOR_MAP.get(b["color"])
        if cid is None:
            continue
        bw = (b["x1"] - b["x0"]) / float(w)
        bh = (b["y1"] - b["y0"]) / float(h)
        cx = ((b["x0"] + b["x1"]) * 0.5) / float(w)
        cy = ((b["y0"] + b["y1"]) * 0.5) / float(h)
        lines.append(f"{cid} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")
    (lbl_dir / f"{stem}.txt").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="PC YOLO Co-processor for MasterPi")
    ap.add_argument("--pi", default="10.244.105.110", help="MasterPi IP address")
    ap.add_argument("--raw-port", type=int, default=8080, help="Raw mjpg-streamer port (default 8080, no HUD)")
    ap.add_argument("--use-bridge-snapshot", action="store_true", help="Read :9040/snapshot instead of raw :8080")
    ap.add_argument("--model", default="yolov8s-worldv2.pt", help="YOLO-World or fine-tuned .pt path")
    ap.add_argument("--conf", type=float, default=0.18, help="Confidence threshold")
    ap.add_argument("--imgsz", type=int, default=640, help="Inference image size")
    ap.add_argument("--fps", type=float, default=15.0, help="Target push rate (Hz)")
    ap.add_argument("--save-dir", default="", help="Optional dir to save raw frames + auto-labels")
    ap.add_argument("--save-every", type=float, default=0.5, help="Seconds between saved dataset frames")
    ap.add_argument("--max-saves", type=int, default=200, help="Max dataset frames to save")
    ap.add_argument("--device", default="0", help="CUDA device ('0') or 'cpu'")
    args = ap.parse_args()

    snap_url = (
        f"http://{args.pi}:9040/snapshot"
        if args.use_bridge_snapshot
        else f"http://{args.pi}:{args.raw_port}/?action=snapshot"
    )
    post_url = f"http://{args.pi}:9040/api/vision/detections"
    save_dir = Path(args.save_dir) if args.save_dir else None

    print(f"[YOLO-PC] Loading {args.model} on device={args.device}...", flush=True)
    model = YOLO(args.model)
    if "world" in Path(args.model).name.lower():
        model.set_classes(DEFAULT_PROMPTS)
        print(f"[YOLO-PC] Open-vocab classes set: {DEFAULT_PROMPTS}", flush=True)

    names = model.names
    min_dt = 1.0 / max(1.0, args.fps)
    saved = 0
    last_save_ts = 0.0
    ticks = 0
    t_log = time.time()

    stream_url = f"http://{args.pi}:{args.raw_port}/?action=stream"
    reader = None if args.use_bridge_snapshot else _MjpegReader(stream_url)
    src_desc = snap_url if args.use_bridge_snapshot else stream_url
    print(f"[YOLO-PC] Streaming from {src_desc} -> pushing to {post_url}", flush=True)
    try:
        while True:
            t0 = time.time()
            frame = _grab_snapshot(snap_url) if args.use_bridge_snapshot else reader.latest()
            if frame is None:
                time.sleep(0.05)
                continue

            h, w = frame.shape[:2]
            res = model.predict(
                frame, conf=args.conf, imgsz=args.imgsz, device=args.device, verbose=False
            )[0]

            boxes: List[Dict[str, Any]] = []
            if res.boxes is not None:
                xyxy = res.boxes.xyxy.cpu().numpy()
                clss = res.boxes.cls.cpu().numpy().astype(int)
                confs = res.boxes.conf.cpu().numpy()
                for (x0, y0, x1, y1), cid, cf in zip(xyxy, clss, confs):
                    cname = names.get(int(cid), str(cid)) if isinstance(names, dict) else names[int(cid)]
                    color = _label_to_color(str(cname))
                    if color is None:
                        continue
                    ix0, iy0 = max(0, int(x0)), max(0, int(y0))
                    ix1, iy1 = min(w - 1, int(x1)), min(h - 1, int(y1))
                    cx, cy = (ix0 + ix1) // 2, (iy0 + iy1) // 2
                    boxes.append({
                        "color": color,
                        "x0": ix0, "y0": iy0, "x1": ix1, "y1": iy1,
                        "cx": cx, "cy": cy,
                        "area": max(1, (ix1 - ix0) * (iy1 - iy0)),
                        "norm_x": round((cx - w * 0.5) / (w * 0.5), 3),
                        "conf": round(float(cf), 3),
                    })
            boxes = _dedup_boxes(boxes)

            try:
                _post_detections(post_url, boxes, source="yolo_pc")
            except Exception as exc:
                print(f"[YOLO-PC] push err: {exc}", flush=True)

            if save_dir is not None and saved < args.max_saves and (time.time() - last_save_ts) >= args.save_every:
                _save_labeled_sample(save_dir, frame, boxes, saved)
                saved += 1
                last_save_ts = time.time()

            ticks += 1
            if time.time() - t_log >= 2.0:
                fps_real = ticks / max(0.01, time.time() - t_log)
                summary = [(b["color"], b["conf"]) for b in boxes]
                extra = f" | saved={saved}" if save_dir else ""
                print(f"[YOLO-PC] {fps_real:.1f} FPS | det={summary}{extra}", flush=True)
                ticks = 0
                t_log = time.time()

            sleep_s = min_dt - (time.time() - t0)
            if sleep_s > 0:
                time.sleep(sleep_s)
    except KeyboardInterrupt:
        print("[YOLO-PC] Stopped.", flush=True)


if __name__ == "__main__":
    main()
