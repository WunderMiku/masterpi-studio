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
    return (stem[:80] if stem else fallback)


def _synchsafe(b: bytes) -> int:
    return ((b[0] & 0x7F) << 21) | ((b[1] & 0x7F) << 14) | ((b[2] & 0x7F) << 7) | (b[3] & 0x7F)


def read_audio_tags(fpath: Path) -> Dict[str, str]:
    """Read title/artist metadata from ID3v2 (MP3) or FLAC Vorbis comments (stdlib only)."""
    import struct

    out: Dict[str, str] = {}
    try:
        with open(str(fpath), "rb") as f:
            hdr = f.read(10)
            if hdr[:3] == b"ID3" and len(hdr) >= 10:
                ver = hdr[3]
                tsz = min(_synchsafe(hdr[6:10]), 4 * 1024 * 1024)
                data = f.read(tsz)
                pos = 0
                while pos + 10 < len(data):
                    fid = data[pos : pos + 4]
                    if not fid.isalnum():
                        break
                    sz = _synchsafe(data[pos + 4 : pos + 8]) if ver == 4 else struct.unpack(">I", data[pos + 4 : pos + 8])[0]
                    if sz <= 0 or pos + 10 + sz > len(data):
                        break
                    if fid in (b"TIT2", b"TPE1"):
                        body = data[pos + 10 : pos + 10 + sz]
                        enc = body[0]
                        raw_t = body[1:]
                        codec = "utf-16" if enc == 1 else ("utf-8" if enc == 3 else "latin1")
                        txt = raw_t.decode(codec, "ignore").strip("\x00 ")
                        if txt:
                            out["title" if fid == b"TIT2" else "artist"] = txt[:120]
                    pos += 10 + sz
            elif hdr[:4] == b"fLaC":
                f.seek(4)
                while True:
                    bh = f.read(4)
                    if len(bh) < 4:
                        break
                    last = (bh[0] & 0x80) != 0
                    btype = bh[0] & 0x7F
                    blen = int.from_bytes(bh[1:4], "big")
                    if btype == 4 and blen <= 1024 * 1024:
                        bdata = f.read(blen)
                        if len(bdata) >= 8:
                            vlen = struct.unpack("<I", bdata[0:4])[0]
                            p = 4 + vlen
                            if p + 4 <= len(bdata):
                                cnt = struct.unpack("<I", bdata[p : p + 4])[0]
                                p += 4
                                for _ in range(min(cnt, 128)):
                                    if p + 4 > len(bdata):
                                        break
                                    cl = struct.unpack("<I", bdata[p : p + 4])[0]
                                    p += 4
                                    c = bdata[p : p + cl].decode("utf-8", "ignore")
                                    p += cl
                                    if "=" in c:
                                        ek, ev = c.split("=", 1)
                                        ek_u = ek.upper()
                                        if ek_u in ("TITLE", "ARTIST") and ev.strip():
                                            out["title" if ek_u == "TITLE" else "artist"] = ev.strip()[:120]
                    else:
                        f.seek(blen, 1)
                    if last:
                        break
    except Exception:
        pass
    return out


_LRC_TS_RE = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")


def parse_lrc(text: str) -> list:
    """Parse LRC text into sorted [{t, text, trans?}] entries (supports bilingual same-ts lines)."""
    offset_s = 0.0
    raw_entries = []
    for raw_ln in (text or "").splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        m_off = re.match(r"^\[offset:\s*([+-]?\d+)\s*\]$", ln, re.IGNORECASE)
        if m_off:
            offset_s = int(m_off.group(1)) / 1000.0
            continue
        stamps = list(_LRC_TS_RE.finditer(ln))
        if not stamps:
            continue
        lyric = _LRC_TS_RE.sub("", ln).strip()
        for m in stamps:
            mins = int(m.group(1))
            secs = int(m.group(2))
            frac_s = m.group(3) or "0"
            frac = int(frac_s) / (10.0 ** len(frac_s))
            t = max(0.0, mins * 60.0 + secs + frac + offset_s)
            raw_entries.append((round(t, 3), lyric))
    raw_entries.sort(key=lambda x: x[0])
    merged = []
    for t, txt in raw_entries:
        if not txt:
            continue
        if merged and abs(merged[-1]["t"] - t) <= 0.05 and not merged[-1].get("trans"):
            merged[-1]["trans"] = txt
        else:
            merged.append({"t": t, "text": txt, "trans": ""})
    return merged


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
                title = str(info.get("title", "")).strip()
                artist = str(info.get("artist", "")).strip()
                if not title:
                    tags = read_audio_tags(fpath)
                    if tags.get("title"):
                        title = tags["title"]
                        artist = tags.get("artist", artist)
                        info["title"] = title
                        if artist:
                            info["artist"] = artist
                        dirty = True
                lrc_path = self.root / f"slot_{int(k)}.lrc"
                has_lrc = lrc_path.is_file() and lrc_path.stat().st_size > 0
                cover_path = self._find_cover(int(k))
                has_cover = cover_path is not None
                cover_ts = int(cover_path.stat().st_mtime * 1000) if cover_path else 0
                out[str(k)] = {
                    "mask": int(k),
                    "name": str(info.get("name", f"slot_{k}")),
                    "title": title,
                    "artist": artist,
                    "ext": str(info.get("ext", "")),
                    "mime": str(info.get("mime", "application/octet-stream")),
                    "size": int(info.get("size", fpath.stat().st_size)),
                    "ts": int(info.get("ts", 0)),
                    "url": f"/api/audio_slots/{k}?v={int(info.get('ts', 0))}",
                    "has_lyrics": has_lrc,
                    "lyrics_url": f"/api/audio_slots/{k}/lyrics",
                    "has_cover": has_cover,
                    "cover_url": (f"/api/audio_slots/{k}/cover?v={cover_ts}" if has_cover else ""),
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
            tags = read_audio_tags(fpath)
            if tags.get("title"):
                info["title"] = tags["title"]
            if tags.get("artist"):
                info["artist"] = tags["artist"]
            meta[str(mask)] = info
            self._write_meta(meta)
        return {
            "mask": mask,
            "name": display,
            "title": info.get("title", ""),
            "artist": info.get("artist", ""),
            "ext": ext,
            "mime": mime,
            "size": len(data),
            "ts": ts,
            "url": f"/api/audio_slots/{mask}?v={ts}",
            "has_lyrics": (self.root / f"slot_{mask}.lrc").is_file(),
            "lyrics_url": f"/api/audio_slots/{mask}/lyrics",
            "has_cover": self._find_cover(mask) is not None,
            "cover_url": (f"/api/audio_slots/{mask}/cover?v={ts}" if self._find_cover(mask) else ""),
        }

    def _find_cover(self, mask: int) -> Optional[Path]:
        for ext in (".jpg", ".png", ".webp"):
            p = self.root / f"slot_{mask}{ext}"
            if p.is_file() and p.stat().st_size > 0:
                return p
        return None

    def save_cover(self, mask: int, data: bytes, content_type: str = "") -> Dict[str, Any]:
        if mask < 1 or mask > 7:
            raise ValueError("Slot mask must be between 1 and 7")
        if not data:
            raise ValueError("Empty cover image")
        if len(data) > 5 * 1024 * 1024:
            raise OverflowError("封面图超过 5 MB 上限")
        ct = (content_type or "").lower()
        ext = ".png" if ("png" in ct or data[:8] == b"\x89PNG\r\n\x1a\n") else (".webp" if ("webp" in ct or data[:4] == b"RIFF") else ".jpg")
        with self._lock:
            self.root.mkdir(parents=True, exist_ok=True)
            for old_ext in (".jpg", ".png", ".webp"):
                old_p = self.root / f"slot_{mask}{old_ext}"
                if old_ext != ext and old_p.is_file():
                    try:
                        old_p.unlink()
                    except Exception:
                        pass
            dest = self.root / f"slot_{mask}{ext}"
            tmp = self.root / f".slot_{mask}.cover.tmp"
            tmp.write_bytes(data)
            os.replace(str(tmp), str(dest))
            ts = int(time.time() * 1000)
        return {"mask": mask, "has_cover": True, "cover_url": f"/api/audio_slots/{mask}/cover?v={ts}", "size": len(data)}

    def get_cover_file(self, mask: int) -> Optional[Tuple[Path, str]]:
        if mask < 1 or mask > 7:
            return None
        p = self._find_cover(mask)
        if not p:
            return None
        mime = "image/png" if p.suffix == ".png" else ("image/webp" if p.suffix == ".webp" else "image/jpeg")
        return p, mime

    def update_meta(self, mask: int, title: str = "", artist: str = "") -> Dict[str, Any]:
        if mask < 1 or mask > 7:
            raise ValueError("Slot mask must be between 1 and 7")
        t = re.sub(r"[\r\n\t]+", " ", (title or "").strip())[:120]
        a = re.sub(r"[\r\n\t]+", " ", (artist or "").strip())[:120]
        if not t and not a:
            raise ValueError("Empty title and artist")
        with self._lock:
            meta = self._read_meta()
            info = meta.get(str(mask))
            if not isinstance(info, dict):
                raise ValueError("Audio slot is empty")
            if t:
                info["title"] = t
            if a:
                info["artist"] = a
            if info.get("title") or info.get("artist"):
                info["name"] = f"{info.get('artist', '')} - {info.get('title', '')}".strip(" -")
            meta[str(mask)] = info
            self._write_meta(meta)
        return {"mask": mask, "title": info.get("title", ""), "artist": info.get("artist", ""), "name": info.get("name", "")}

    def save_lyrics(self, mask: int, text: str) -> Dict[str, Any]:
        if mask < 1 or mask > 7:
            raise ValueError("Slot mask must be between 1 and 7")
        raw = (text or "").strip()
        if not raw:
            raise ValueError("Empty LRC file")
        if len(raw.encode("utf-8")) > 512 * 1024:
            raise OverflowError("歌词文件超过 512 KB 上限")
        lines = parse_lrc(raw)
        lrc_path = self.root / f"slot_{mask}.lrc"
        tmp = self.root / f".slot_{mask}.lrc.tmp"
        with self._lock:
            self.root.mkdir(parents=True, exist_ok=True)
            tmp.write_text(raw, encoding="utf-8")
            os.replace(str(tmp), str(lrc_path))
        return {"mask": mask, "has_lyrics": True, "line_count": len(lines), "lines": lines}

    def get_lyrics(self, mask: int) -> Dict[str, Any]:
        if mask < 1 or mask > 7:
            raise ValueError("Slot mask must be between 1 and 7")
        lrc_path = self.root / f"slot_{mask}.lrc"
        if not lrc_path.is_file():
            return {"mask": mask, "has_lyrics": False, "lrc": "", "lines": []}
        try:
            raw = lrc_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raw = lrc_path.read_text(encoding="gbk", errors="ignore")
        return {"mask": mask, "has_lyrics": True, "lrc": raw, "lines": parse_lrc(raw)}

    def delete_lyrics(self, mask: int) -> bool:
        if mask < 1 or mask > 7:
            return False
        lrc_path = self.root / f"slot_{mask}.lrc"
        if lrc_path.is_file():
            lrc_path.unlink()
            return True
        return False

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
