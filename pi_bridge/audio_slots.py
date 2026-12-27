"""Shared server-side audio slot storage for MasterPi Studio jukebox (slots 1..7).

Allows any device (PC, phone, tablet) connected to the bridge to upload once
and stream the exact same MP3/WAV/OGG/M4A files for cube-state playback.
Python 3.7+ compatible (no multipart dependency).
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

MAX_SLOT_BYTES = 64 * 1024 * 1024  # 64 MB per slot (supports lossless WAV/FLAC & long orchestral MP3)

EXT_MIME: Dict[str, str] = {
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".wave": "audio/wav",
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".aac": "audio/aac",
    ".flac": "audio/flac",
    ".webm": "audio/webm",
}

MIME_EXT: Dict[str, str] = {
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/wave": ".wav",
    "audio/ogg": ".ogg",
    "audio/mp4": ".m4a",
    "audio/x-m4a": ".m4a",
    "audio/aac": ".aac",
    "audio/flac": ".flac",
    "audio/webm": ".webm",
}


def _default_slots_dir() -> Path:
    env = os.environ.get("MASTERPI_AUDIO_SLOTS_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parent.parent / "audio_slots"


def _clean_display_name(raw_name: str, fallback: str) -> str:
    base = Path(raw_name or fallback).name
    stem = re.sub(r"\.[^.]+$", "", base).strip()
    stem = re.sub(r"[\r\n\t\"'<>\\/:|?*]+", " ", stem).strip()
    return (stem[:16] if stem else fallback)


def _pick_ext(raw_name: str, content_type: str) -> Optional[str]:
    ext = Path(raw_name or "").suffix.lower()
    if ext in EXT_MIME:
        return ext
    ct = (content_type or "").split(";", 1)[0].strip().lower()
    return MIME_EXT.get(ct)


def parse_byte_range(range_header: str, file_size: int) -> Optional[Tuple[int, int]]:
    """Parse single HTTP Range header ('bytes=start-end') into inclusive (start, end)."""
    if not range_header or file_size <= 0:
        return None
    m = re.match(r"^\s*bytes=(\d*)-(\d*)\s*$", range_header, re.IGNORECASE)
    if not m:
        return None
    s_raw, e_raw = m.group(1), m.group(2)
    if not s_raw and not e_raw:
        return None
    if not s_raw:
        suffix = int(e_raw)
        if suffix <= 0:
            return None
        return max(0, file_size - suffix), file_size - 1
    start = int(s_raw)
    if start >= file_size:
        return None
    end = int(e_raw) if e_raw else file_size - 1
    end = min(end, file_size - 1)
    if end < start:
        return None
    return start, end


class AudioSlotStore:
    """Thread-safe persistent store for jukebox audio slots 1..7."""

    def __init__(self, root: Optional[Path] = None) -> None:
        self.root = Path(root) if root is not None else _default_slots_dir()
        self._meta_path = self.root / "slots.json"
        self._lock = threading.Lock()
        self.root.mkdir(parents=True, exist_ok=True)

    def _read_meta(self) -> Dict[str, Dict[str, Any]]:
        if not self._meta_path.exists():
            return {}
        try:
            data = json.loads(self._meta_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _write_meta(self, meta: Dict[str, Dict[str, Any]]) -> None:
        tmp = self._meta_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(str(tmp), str(self._meta_path))

    def list_slots(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            meta = self._read_meta()
            out: Dict[str, Dict[str, Any]] = {}
            dirty = False
            for k, info in meta.items():
                if not isinstance(info, dict):
                    dirty = True
                    continue
                fname = str(info.get("filename", ""))
                fpath = self.root / fname
                if not fname or not fpath.is_file():
                    dirty = True
                    continue
                out[str(k)] = {
                    "mask": int(k),
                    "name": str(info.get("name", f"slot_{k}")),
                    "ext": str(info.get("ext", "")),
                    "mime": str(info.get("mime", "application/octet-stream")),
                    "size": int(info.get("size", fpath.stat().st_size)),
                    "ts": int(info.get("ts", 0)),
                    "url": f"/api/audio_slots/{k}?v={int(info.get('ts', 0))}",
                }
            if dirty:
                clean_meta = {k: meta[k] for k in out.keys() if k in meta}
                self._write_meta(clean_meta)
            return out

    def save_slot(
        self,
        mask: int,
        data: bytes,
        raw_name: str = "",
        content_type: str = "",
    ) -> Dict[str, Any]:
        if mask < 1 or mask > 7:
            raise ValueError("Slot mask must be between 1 and 7")
        if not data:
            raise ValueError("Empty audio file")
        if len(data) > MAX_SLOT_BYTES:
            mb = len(data) / (1024.0 * 1024.0)
            raise OverflowError(f"音频超过 64 MB 上限（当前 {mb:.1f} MB）")
        ext = _pick_ext(raw_name, content_type)
        if not ext:
            raise ValueError("Unsupported audio format (use mp3/wav/ogg/m4a/aac/flac/webm)")
        mime = EXT_MIME[ext]
        display = _clean_display_name(raw_name, f"slot_{mask}")
        fname = f"slot_{mask}{ext}"
        fpath = self.root / fname
        tmp = self.root / f".slot_{mask}.tmp"
        ts = int(time.time() * 1000)

        with self._lock:
            self.root.mkdir(parents=True, exist_ok=True)
            meta = self._read_meta()
            old = meta.get(str(mask))
            tmp.write_bytes(data)
            os.replace(str(tmp), str(fpath))
            if isinstance(old, dict):
                old_name = str(old.get("filename", ""))
                if old_name and old_name != fname:
                    old_path = self.root / old_name
                    if old_path.is_file():
                        try:
                            old_path.unlink()
                        except Exception:
                            pass
            info = {
                "filename": fname,
                "name": display,
                "ext": ext,
                "mime": mime,
                "size": len(data),
                "ts": ts,
            }
            meta[str(mask)] = info
            self._write_meta(meta)
        return {
            "mask": mask,
            "name": display,
            "ext": ext,
            "mime": mime,
            "size": len(data),
            "ts": ts,
            "url": f"/api/audio_slots/{mask}?v={ts}",
        }

    def get_slot_file(self, mask: int) -> Optional[Tuple[Path, str, str]]:
        if mask < 1 or mask > 7:
            return None
        with self._lock:
            meta = self._read_meta()
            info = meta.get(str(mask))
            if not isinstance(info, dict):
                return None
            fname = str(info.get("filename", ""))
            fpath = self.root / fname
            if not fname or not fpath.is_file():
                return None
            return fpath, str(info.get("mime", "application/octet-stream")), str(info.get("name", f"slot_{mask}"))

    def delete_slot(self, mask: int) -> bool:
        with self._lock:
            meta = self._read_meta()
            old = meta.pop(str(mask), None)
            if old is None:
                return False
            if isinstance(old, dict):
                fname = str(old.get("filename", ""))
                fpath = self.root / fname
                if fname and fpath.is_file():
                    try:
                        fpath.unlink()
                    except Exception:
                        pass
            self._write_meta(meta)
            return True

    def clear_all(self) -> int:
        with self._lock:
            meta = self._read_meta()
            count = 0
            for info in meta.values():
                if isinstance(info, dict):
                    fname = str(info.get("filename", ""))
                    fpath = self.root / fname
                    if fname and fpath.is_file():
                        try:
                            fpath.unlink()
                            count += 1
                        except Exception:
                            pass
            self._write_meta({})
            return count
