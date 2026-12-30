"""Backend helpers for MasterPi YOLO capture + auto-label + fine-tune studio."""

from __future__ import annotations

import json
import random
import shutil
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

COLOR_LIST = ("red", "green", "blue")
COLOR_TO_ID = {"red": 0, "green": 1, "blue": 2}
ID_TO_COLOR = {0: "red", 1: "green", 2: "blue"}

DEFAULT_PROFILES: Dict[str, Dict[str, float]] = {
    "red": {"h_center": 352.0, "h_tol": 12.0, "s_min": 0.70, "v_min": 0.40},
    "green": {"h_center": 144.0, "h_tol": 34.0, "s_min": 0.42, "v_min": 0.10},
    "blue": {"h_center": 223.0, "h_tol": 14.0, "s_min": 0.52, "v_min": 0.50},
}


class MjpegGrabber:
    """Background MJPEG reader keeping only the latest raw JPEG and decoded frame."""

    def __init__(self, url: str) -> None:
        self.url = url
        self._lock = threading.Lock()
        self._jpeg: Optional[bytes] = None
        self._seq = 0
        self._ts = 0.0
        self._stop = False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop:
            try:
                req = urllib.request.Request(self.url, headers={"User-Agent": "MasterPiLabel/1.0"})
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
                        with self._lock:
                            self._jpeg = jpg
                            self._seq += 1
                            self._ts = time.time()
            except Exception:
                time.sleep(0.3)

    def latest_jpeg(self) -> Tuple[Optional[bytes], int, float]:
        with self._lock:
            return self._jpeg, self._seq, self._ts

    def latest_bgr(self) -> Tuple[Optional[np.ndarray], Optional[bytes]]:
        jpg, _, _ = self.latest_jpeg()
        if not jpg:
            return None, None
        img = cv2.imdecode(np.frombuffer(jpg, dtype=np.uint8), cv2.IMREAD_COLOR)
        return img, jpg

    def stop(self) -> None:
        self._stop = True


def fetch_pi_profiles(pi_ip: str) -> Dict[str, Dict[str, float]]:
    url = f"http://{pi_ip}:9040/api/color/profile"
    try:
        with urllib.request.urlopen(url, timeout=2.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        profs = data.get("profiles") or {}
        out: Dict[str, Dict[str, float]] = {}
        for c in COLOR_LIST:
            base = dict(DEFAULT_PROFILES[c])
            if isinstance(profs.get(c), dict):
                for k in ("h_center", "h_tol", "s_min", "v_min"):
                    if k in profs[c]:
                        base[k] = float(profs[c][k])
            out[c] = base
        return out
    except Exception:
        return {k: dict(v) for k, v in DEFAULT_PROFILES.items()}


class AutoLabeler:
    """Fast OpenCV HSV cube auto-labeler seeded from MasterPi color_profile.json."""

    def __init__(self, profiles: Optional[Dict[str, Dict[str, float]]] = None) -> None:
        self.profiles = profiles or {k: dict(v) for k, v in DEFAULT_PROFILES.items()}
        self._kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))

    def detect(self, bgr: np.ndarray, min_area: int = 1200, max_area: int = 24000) -> List[Dict[str, Any]]:
        h_img, w_img = bgr.shape[:2]
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        h_deg = hsv[:, :, 0].astype(np.float32) * 2.0
        s_f = hsv[:, :, 1].astype(np.float32) / 255.0
        v_f = hsv[:, :, 2].astype(np.float32) / 255.0
        # 暗光帧仅在临时预标注掩码上做 gamma 提亮，保存的原图保持原始暗光像素
        med_v = float(np.median(v_f))
        is_dim = med_v < 0.42
        if is_dim:
            v_f = np.power(np.clip(v_f, 0.0, 1.0), 0.58)
        # Skin suppression in red channel so hands don't trigger false red cube boxes
        skin = (h_deg >= 6.0) & (h_deg <= 42.0) & (s_f >= 0.16) & (s_f <= 0.65) & (v_f >= 0.25)

        boxes: List[Dict[str, Any]] = []
        for col in COLOR_LIST:
            pf = self.profiles.get(col, DEFAULT_PROFILES[col])
            hc, tol = pf["h_center"], pf["h_tol"] + (8.0 if col == "red" else 4.0)
            s_min = max(0.24 if is_dim else 0.28, pf["s_min"] - (0.18 if is_dim else 0.12))
            v_min = max(0.08 if is_dim else 0.10, pf["v_min"] - (0.16 if is_dim else 0.08))
            dh = np.abs(h_deg - hc)
            dh = np.minimum(dh, 360.0 - dh)
            mask = (dh <= tol) & (s_f >= s_min) & (v_f >= v_min)
            if col == "red":
                mask = mask & (~skin)
            m_u8 = (mask.astype(np.uint8)) * 255
            m_u8 = cv2.morphologyEx(m_u8, cv2.MORPH_OPEN, self._kernel, iterations=1)
            m_u8 = cv2.morphologyEx(m_u8, cv2.MORPH_CLOSE, self._kernel, iterations=2)
            cnts, _ = cv2.findContours(m_u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for cnt in cnts:
                x, y, bw, bh = cv2.boundingRect(cnt)
                box_area = bw * bh
                if box_area < min_area or box_area > max_area:
                    continue
                aspect = bw / float(max(1, bh))
                if aspect < 0.45 or aspect > 2.2:
                    continue
                c_area = cv2.contourArea(cnt)
                if c_area / float(max(1, box_area)) < 0.42:
                    continue
                # Ignore tiny border-clipped artifacts
                on_border = (x <= 2 or y <= 2 or (x + bw) >= w_img - 2 or (y + bh) >= h_img - 2)
                if on_border and box_area < 2600:
                    continue
                boxes.append({
                    "color": col,
                    "x0": int(x),
                    "y0": int(y),
                    "x1": int(min(w_img - 1, x + bw)),
                    "y1": int(min(h_img - 1, y + bh)),
                })
        boxes.sort(key=lambda b: (b["x1"] - b["x0"]) * (b["y1"] - b["y0"]), reverse=True)
        return boxes


class DatasetStore:
    """Flat YOLO dataset store (images/ + labels/) with stats and split builder."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.img_dir = root / "images"
        self.lbl_dir = root / "labels"
        self.img_dir.mkdir(parents=True, exist_ok=True)
        self.lbl_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _read_boxes(self, stem: str, w: int = 640, h: int = 480) -> List[Dict[str, Any]]:
        lp = self.lbl_dir / f"{stem}.txt"
        if not lp.exists():
            return []
        out: List[Dict[str, Any]] = []
        for line in lp.read_text(encoding="utf-8").splitlines():
            parts = line.strip().split()
            if len(parts) != 5:
                continue
            cid = int(parts[0])
            col = ID_TO_COLOR.get(cid)
            if not col:
                continue
            cx, cy, bw, bh = map(float, parts[1:])
            x0 = max(0, int(round((cx - bw * 0.5) * w)))
            y0 = max(0, int(round((cy - bh * 0.5) * h)))
            x1 = min(w - 1, int(round((cx + bw * 0.5) * w)))
            y1 = min(h - 1, int(round((cy + bh * 0.5) * h)))
            out.append({"color": col, "x0": x0, "y0": y0, "x1": x1, "y1": y1})
        return out

    def _write_boxes(self, stem: str, boxes: List[Dict[str, Any]], w: int = 640, h: int = 480) -> None:
        lines: List[str] = []
        for b in boxes:
            cid = COLOR_TO_ID.get(str(b.get("color", "")))
            if cid is None:
                continue
            x0 = max(0.0, min(float(w - 1), float(b["x0"])))
            y0 = max(0.0, min(float(h - 1), float(b["y0"])))
            x1 = max(0.0, min(float(w - 1), float(b["x1"])))
            y1 = max(0.0, min(float(h - 1), float(b["y1"])))
            if x1 <= x0 + 2 or y1 <= y0 + 2:
                continue
            bw = (x1 - x0) / float(w)
            bh = (y1 - y0) / float(h)
            cx = (x0 + x1) * 0.5 / float(w)
            cy = (y0 + y1) * 0.5 / float(h)
            lines.append(f"{cid} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")
        (self.lbl_dir / f"{stem}.txt").write_text("\n".join(lines), encoding="utf-8")

    def save_new(self, jpg: bytes, boxes: List[Dict[str, Any]], w: int = 640, h: int = 480) -> str:
        with self._lock:
            stem = f"f_{int(time.time() * 1000)}"
            (self.img_dir / f"{stem}.jpg").write_bytes(jpg)
            self._write_boxes(stem, boxes, w, h)
            return stem

    def update(self, stem: str, boxes: List[Dict[str, Any]], w: int = 640, h: int = 480) -> bool:
        with self._lock:
            ip = self.img_dir / f"{stem}.jpg"
            if not ip.exists():
                return False
            img = cv2.imread(str(ip))
            if img is not None:
                h, w = img.shape[:2]
            self._write_boxes(stem, boxes, w, h)
            return True

    def get(self, stem: str) -> Optional[Dict[str, Any]]:
        ip = self.img_dir / f"{stem}.jpg"
        if not ip.exists():
            return None
        img = cv2.imread(str(ip))
        h, w = img.shape[:2] if img is not None else (480, 640)
        return {"stem": stem, "w": w, "h": h, "boxes": self._read_boxes(stem, w, h)}

    def delete(self, stem: str) -> bool:
        with self._lock:
            ok = False
            for p in (self.img_dir / f"{stem}.jpg", self.lbl_dir / f"{stem}.txt"):
                if p.exists():
                    p.unlink()
                    ok = True
            return ok

    def list_page(self, offset: int = 0, limit: int = 50) -> Dict[str, Any]:
        imgs = sorted(self.img_dir.glob("*.jpg"), reverse=True)
        total = len(imgs)
        start = max(0, min(offset, total))
        size = max(1, min(limit, 200))
        page = imgs[start : start + size]
        return {
            "total": total,
            "offset": start,
            "limit": size,
            "has_more": (start + len(page)) < total,
            "recent": [p.stem for p in page],
        }

    def summary(self, limit: int = 50, offset: int = 0) -> Dict[str, Any]:
        imgs = sorted(self.img_dir.glob("*.jpg"), reverse=True)
        counts = {"red": 0, "green": 0, "blue": 0}
        empty = 0
        for ip in imgs:
            lp = self.lbl_dir / f"{ip.stem}.txt"
            if not lp.exists():
                empty += 1
                continue
            lines = [ln for ln in lp.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if not lines:
                empty += 1
            for ln in lines:
                cid = int(ln.split()[0])
                col = ID_TO_COLOR.get(cid)
                if col:
                    counts[col] += 1
        start = max(0, min(offset, len(imgs)))
        page = imgs[start : start + max(1, limit)]
        return {
            "total": len(imgs),
            "offset": start,
            "limit": limit,
            "has_more": (start + len(page)) < len(imgs),
            "empty": empty,
            "counts": counts,
            "recent": [p.stem for p in page],
        }

    def prepare_split(self, val_ratio: float = 0.15) -> Path:
        split_dir = self.root / "split"
        if split_dir.exists():
            shutil.rmtree(split_dir)
        for sub in ("images/train", "images/val", "labels/train", "labels/val"):
            (split_dir / sub).mkdir(parents=True, exist_ok=True)
        imgs = sorted(self.img_dir.glob("*.jpg"))
        random.Random(42).shuffle(imgs)
        n_val = max(1, int(len(imgs) * val_ratio)) if len(imgs) >= 6 else 1
        for i, ip in enumerate(imgs):
            tag = "val" if i < n_val else "train"
            shutil.copy2(ip, split_dir / "images" / tag / ip.name)
            lp = self.lbl_dir / f"{ip.stem}.txt"
            dst_l = split_dir / "labels" / tag / f"{ip.stem}.txt"
            if lp.exists():
                shutil.copy2(lp, dst_l)
            else:
                dst_l.write_text("", encoding="utf-8")
        yaml_path = split_dir / "data.yaml"
        yaml_path.write_text(
            f"path: {split_dir.resolve()}\n"
            "train: images/train\n"
            "val: images/val\n"
            "names:\n"
            "  0: red\n"
            "  1: green\n"
            "  2: blue\n",
            encoding="utf-8",
        )
        return yaml_path


class CubeTrainer:
    """Background Ultralytics fine-tune job on the PC GPU."""

    def __init__(self, store: DatasetStore, runs_dir: Path, base_model: Path) -> None:
        self.store = store
        self.runs_dir = runs_dir
        self.base_model = base_model
        self._lock = threading.Lock()
        self._state: Dict[str, Any] = {
            "running": False,
            "epoch": 0,
            "epochs": 0,
            "map50": None,
            "best_pt": "",
            "message": "待命（建议采集 120～180 张后启动微调）",
            "error": "",
        }

    def status(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._state)

    def start(self, epochs: int = 40, imgsz: int = 640, batch: int = 16) -> bool:
        with self._lock:
            if self._state["running"]:
                return False
            self._state = {
                "running": True,
                "epoch": 0,
                "epochs": int(epochs),
                "map50": None,
                "best_pt": "",
                "message": "正在切分训练集与验证集…",
                "error": "",
            }
        threading.Thread(target=self._run, args=(int(epochs), int(imgsz), int(batch)), daemon=True).start()
        return True

    def _run(self, epochs: int, imgsz: int, batch: int) -> None:
        try:
            summary = self.store.summary(limit=1)
            if summary["total"] < 10:
                raise RuntimeError(f"样本太少（当前 {summary['total']} 张，至少需要 10 张）")
            yaml_path = self.store.prepare_split()
            with self._lock:
                self._state["message"] = f"正在加载 {self.base_model.name} 并开始训练…"
            from ultralytics import YOLO

            model = YOLO(str(self.base_model))

            def _on_epoch_end(trainer: Any) -> None:
                ep = int(getattr(trainer, "epoch", 0)) + 1
                metrics = getattr(trainer, "metrics", None) or {}
                m50 = metrics.get("metrics/mAP50(B)")
                with self._lock:
                    self._state["epoch"] = ep
                    if m50 is not None:
                        self._state["map50"] = round(float(m50), 4)
                    self._state["message"] = f"训练中 {ep}/{epochs} 轮"

            model.add_callback("on_fit_epoch_end", _on_epoch_end)
            model.train(
                data=str(yaml_path),
                epochs=epochs,
                imgsz=imgsz,
                batch=batch,
                device=0,
                workers=2,
                hsv_h=0.02,
                hsv_s=0.65,
                hsv_v=0.65,
                project=str(self.runs_dir.resolve()),
                name="masterpi_cubes",
                exist_ok=True,
                verbose=False,
            )
            best = self.runs_dir / "masterpi_cubes" / "weights" / "best.pt"
            with self._lock:
                self._state["running"] = False
                self._state["best_pt"] = str(best) if best.exists() else ""
                m50 = self._state["map50"]
                self._state["message"] = f"训练完成！mAP50={m50 if m50 is not None else '-'}，权重已保存"
        except Exception as exc:
            with self._lock:
                self._state["running"] = False
                self._state["error"] = str(exc)
                self._state["message"] = f"训练失败：{exc}"
