"""Robust block detector: desk-model foreground + shape checks + hand/motion gating.

Pure Python + PIL (Python 3.7 / Raspberry Pi 4B safe). Works on a 160x120 thumbnail.

Cues (A: background/shape, B: hand rejection):
  1. Self-calibrating desk model: per-cell median chromaticity of the frame (no empty-desk shot needed).
     A pixel is foreground only if its chromaticity differs from the local desk median.
  2. Color class by hue among foreground, non-skin pixels (profile s/v gates are relaxed here).
  3. Shape filters per connected component: size, aspect ratio, fill ratio, border-touching blobs.
  4. Hand handling: skin-like pixels (hue/saturation band) reject nearby candidates, and a large skin
     area or fast frame-to-frame motion marks the scene as "busy" (callers should hold actions).
"""

from __future__ import annotations

import math
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore

from .missions import _hue_diff_deg, _rgb_to_hsv_deg, ensure_pil_rgb, load_color_profiles

TW, TH = 160, 120
GRID_X, GRID_Y = 5, 4
_THIRD = 1.0 / 3.0


class RobustBlockDetector:
    """Stateful detector (keeps previous frame for motion gating)."""

    def __init__(
        self,
        fg_thr: float = 0.06,
        hand_px: int = 250,
        motion_frac: float = 0.02,
        holdoff_s: float = 0.6,
        min_fill: float = 0.45,
        aspect_min: float = 0.50,
        aspect_max: float = 2.0,
        max_frac: float = 0.08,
        border_area_frac: float = 0.004,
        skin_near_frac: float = 0.30,
    ) -> None:
        self.fg_thr = float(fg_thr)
        self.hand_px = int(hand_px)
        self.motion_frac = float(motion_frac)
        self.holdoff_s = float(holdoff_s)
        self.min_fill = float(min_fill)
        self.aspect_min = float(aspect_min)
        self.aspect_max = float(aspect_max)
        self.max_frac = float(max_frac)
        self.border_area_frac = float(border_area_frac)
        self.skin_near_frac = float(skin_near_frac)
        self._prev_luma: Optional[List[int]] = None
        self._busy_until = 0.0
        self.meta: Dict[str, Any] = {}

    def reset(self) -> None:
        self._prev_luma = None
        self._busy_until = 0.0

    # -- per-pixel features -------------------------------------------------

    @staticmethod
    def _features(px: Any) -> Tuple[List[float], List[float], List[float], List[float], List[float], List[int]]:
        n = TW * TH
        cr = [_THIRD] * n
        cg = [_THIRD] * n
        hh = [0.0] * n
        ss = [0.0] * n
        vv = [0.0] * n
        luma = [0] * n
        for y in range(TH):
            base = y * TW
            for x in range(TW):
                r, g, b = px[x, y][:3]
                i = base + x
                tot = r + g + b
                if tot >= 30:
                    cr[i] = r / float(tot)
                    cg[i] = g / float(tot)
                h, s, v = _rgb_to_hsv_deg(r, g, b)
                hh[i] = h
                ss[i] = s
                vv[i] = v
                luma[i] = (r * 299 + g * 587 + b * 114) // 1000
        return cr, cg, hh, ss, vv, luma

    @staticmethod
    def _desk_medians(cr: List[float], cg: List[float], vv: List[float]) -> List[Tuple[float, float]]:
        cw = TW // GRID_X
        ch = TH // GRID_Y
        out: List[Tuple[float, float]] = []
        for gy in range(GRID_Y):
            y0 = gy * ch
            y1 = TH if gy == GRID_Y - 1 else y0 + ch
            for gx in range(GRID_X):
                x0 = gx * cw
                x1 = TW if gx == GRID_X - 1 else x0 + cw
                lr: List[float] = []
                lg: List[float] = []
                for y in range(y0, y1):
                    base = y * TW
                    for x in range(x0, x1):
                        i = base + x
                        if vv[i] >= 0.15:
                            lr.append(cr[i])
                            lg.append(cg[i])
                if lr:
                    lr.sort()
                    lg.sort()
                    out.append((lr[len(lr) // 2], lg[len(lg) // 2]))
                else:
                    out.append((_THIRD, _THIRD))
        return out

    def _foreground(
        self,
        cr: List[float],
        cg: List[float],
        hh: List[float],
        ss: List[float],
        vv: List[float],
        med: List[Tuple[float, float]],
    ) -> Tuple[bytearray, bytearray, int]:
        n = TW * TH
        fg = bytearray(n)
        skin = bytearray(n)
        skin_px = 0
        cw = TW // GRID_X
        ch = TH // GRID_Y
        for y in range(TH):
            gy = min(GRID_Y - 1, y // ch)
            for x in range(TW):
                i = y * TW + x
                v = vv[i]
                if v < 0.15:
                    continue
                gx = min(GRID_X - 1, x // cw)
                mr, mg = med[gy * GRID_X + gx]
                if math.hypot(cr[i] - mr, cg[i] - mg) > self.fg_thr:
                    fg[i] = 1
                h = hh[i]
                s = ss[i]
                if (h <= 30.0 or h >= 350.0) and 0.30 <= s <= 0.70 and v >= 0.45:
                    skin[i] = 1
                    skin_px += 1
        return fg, skin, skin_px

    # -- connected components ----------------------------------------------

    @staticmethod
    def _components(mask: bytearray) -> List[List[int]]:
        n = TW * TH
        seen = bytearray(n)
        comps: List[List[int]] = []
        for start in range(n):
            if not mask[start] or seen[start]:
                continue
            seen[start] = 1
            queue = [start]
            qi = 0
            while qi < len(queue):
                i = queue[qi]
                qi += 1
                x = i % TW
                if x > 0 and mask[i - 1] and not seen[i - 1]:
                    seen[i - 1] = 1
                    queue.append(i - 1)
                if x < TW - 1 and mask[i + 1] and not seen[i + 1]:
                    seen[i + 1] = 1
                    queue.append(i + 1)
                if i >= TW and mask[i - TW] and not seen[i - TW]:
                    seen[i - TW] = 1
                    queue.append(i - TW)
                if i < n - TW and mask[i + TW] and not seen[i + TW]:
                    seen[i + TW] = 1
                    queue.append(i + TW)
            comps.append(queue)
        return comps

    def _gate_scene(self, luma: List[int], skin_px: int, now: float) -> Dict[str, Any]:
        n = TW * TH
        moving = 0.0
        if self._prev_luma is not None:
            prev = self._prev_luma
            cnt = 0
            for i in range(n):
                if abs(luma[i] - prev[i]) > 25:
                    cnt += 1
            moving = cnt / float(n)
        self._prev_luma = luma
        hand = skin_px >= self.hand_px
        moved = moving > self.motion_frac
        if hand or moved:
            self._busy_until = now + self.holdoff_s
        reason = "hand" if hand else ("motion" if moved else ("holdoff" if now < self._busy_until else ""))
        return {
            "busy": bool(now < self._busy_until),
            "busy_reason": reason,
            "hand": bool(hand),
            "skin_px": int(skin_px),
            "motion_frac": round(moving, 4),
        }

    # -- main entry ---------------------------------------------------------

    def detect(
        self,
        frame: Any,
        colors: Sequence[str] = ("red", "green", "blue"),
        min_pixels: int = 16,
        profiles: Optional[Dict[str, Dict[str, Any]]] = None,
        now: Optional[float] = None,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """Return (blobs, meta). Blob dicts match detect_color_blobs() plus `fill`."""
        t = time.time() if now is None else float(now)
        img = ensure_pil_rgb(frame)
        if Image is None or img is None or not hasattr(img, "size"):
            self.meta = {"busy": False, "busy_reason": "", "rejects": [], "hand": False}
            return [], self.meta
        w, h = img.size
        sx = w / float(TW)
        sy = h / float(TH)
        px = img.resize((TW, TH)).load()

        prof = profiles if profiles is not None else load_color_profiles()
        wanted = [c.lower() for c in colors if c.lower() in prof]

        cr, cg, hh, ss, vv, luma = self._features(px)
        med = self._desk_medians(cr, cg, vv)
        fg, skin, skin_px = self._foreground(cr, cg, hh, ss, vv, med)
        meta = self._gate_scene(luma, skin_px, t)

        gates = []
        for cname in wanted:
            cfg = prof[cname]
            gates.append((
                cname,
                float(cfg["h_center"]),
                max(18.0, float(cfg["h_tol"])),
                max(0.35, 0.7 * float(cfg["s_min"])),
                max(0.12, 0.8 * float(cfg["v_min"])),
            ))

        n = TW * TH
        masks: Dict[str, bytearray] = {g[0]: bytearray(n) for g in gates}
        fg_count = 0
        for i in range(n):
            if not fg[i]:
                continue
            fg_count += 1
            if skin[i]:
                continue
            for cname, hc, ht, sg, vg in gates:
                if ss[i] >= sg and vv[i] >= vg and _hue_diff_deg(hh[i], hc) <= ht:
                    masks[cname][i] = 1
                    break
        meta["fg_frac"] = round(fg_count / float(n), 4)

        blobs: List[Dict[str, Any]] = []
        rejects: List[Dict[str, Any]] = []
        min_thumb = max(8, int(min_pixels))
        min_part = max(6, min_thumb // 2)
        max_px = self.max_frac * n
        for cname, _hc, _ht, _sg, _vg in gates:
            comps = self._components(masks[cname])
            raw_parts: List[List[Any]] = []
            for comp in comps:
                if len(comp) < min_part:
                    continue
                xs = [i % TW for i in comp]
                ys = [i // TW for i in comp]
                raw_parts.append([min(xs), min(ys), max(xs), max(ys), list(comp)])

            # Merge adjacent same-color faces BEFORE shape filtering so split cube halves reunite
            merged_groups: List[List[Any]] = []
            used = [False] * len(raw_parts)
            for idx, part in enumerate(raw_parts):
                if used[idx]:
                    continue
                used[idx] = True
                gx0, gy0, gx1, gy1 = part[0], part[1], part[2], part[3]
                gpts = list(part[4])
                changed = True
                while changed:
                    changed = False
                    for j, o in enumerate(raw_parts):
                        if used[j]:
                            continue
                        if (
                            o[0] <= gx1 + 3
                            and o[2] >= gx0 - 3
                            and o[1] <= gy1 + 3
                            and o[3] >= gy0 - 3
                            and (len(gpts) + len(o[4])) <= max_px
                        ):
                            used[j] = True
                            gx0 = min(gx0, o[0])
                            gy0 = min(gy0, o[1])
                            gx1 = max(gx1, o[2])
                            gy1 = max(gy1, o[3])
                            gpts.extend(o[4])
                            changed = True
                merged_groups.append([gx0, gy0, gx1, gy1, gpts])

            for x0, y0, x1, y1, comp in merged_groups:
                cnt = len(comp)
                if cnt < min_thumb:
                    continue
                xs = [i % TW for i in comp]
                ys = [i // TW for i in comp]
                bw, bh = x1 - x0 + 1, y1 - y0 + 1
                fill = cnt / float(bw * bh)
                aspect = bw / float(bh)
                reason = ""
                if cnt > max_px:
                    reason = "too_big"
                elif not (self.aspect_min <= aspect <= self.aspect_max):
                    reason = "aspect"
                elif fill < self.min_fill:
                    reason = "fill"
                elif (x0 == 0 or y0 == 0 or x1 == TW - 1 or y1 == TH - 1) and cnt > self.border_area_frac * n:
                    reason = "border"
                else:
                    ex0, ex1 = max(0, x0 - 4), min(TW - 1, x1 + 4)
                    ey0, ey1 = max(0, y0 - 4), min(TH - 1, y1 + 4)
                    near = 0
                    for yy in range(ey0, ey1 + 1):
                        base = yy * TW
                        for xx in range(ex0, ex1 + 1):
                            near += skin[base + xx]
                    if near > self.skin_near_frac * bw * bh:
                        reason = "near_hand"
                box = [int(x0 * sx), int(y0 * sy), int((x1 + 1) * sx), int((y1 + 1) * sy)]
                if reason:
                    rejects.append({"color": cname, "reason": reason, "box": box, "area": int(cnt * sx * sy)})
                    continue
                cx = int((sum(xs) / float(cnt)) * sx)
                cy = int((sum(ys) / float(cnt)) * sy)
                blobs.append({
                    "color": cname,
                    "cx": cx,
                    "cy": cy,
                    "x0": box[0],
                    "y0": box[1],
                    "x1": box[2],
                    "y1": box[3],
                    "area": int(cnt * sx * sy),
                    "norm_x": round((cx - w * 0.5) / (w * 0.5), 3),
                    "components": len(merged_groups),
                    "awb_gains": [1.0, 1.0, 1.0],
                    "fill": round(fill, 2),
                    "robust": True,
                })
        blobs.sort(key=lambda b: b["area"], reverse=True)
        meta["rejects"] = rejects
        meta["blobs"] = len(blobs)
        self.meta = meta
        return blobs, meta

    # -- debug overlay ------------------------------------------------------

    @staticmethod
    def draw_debug(img: Any, meta: Dict[str, Any]) -> None:
        """Draw rejected candidates (grey + reason) and a BUSY banner onto a PIL image."""
        if ImageDraw is None or img is None:
            return
        d = ImageDraw.Draw(img)
        for rj in meta.get("rejects", []):
            x0, y0, x1, y1 = rj["box"]
            d.rectangle([x0, y0, x1, y1], outline=(148, 163, 184), width=1)
            d.text((x0 + 2, min(img.size[1] - 12, y1 + 2)), "x %s %s" % (rj["color"], rj["reason"]), fill=(148, 163, 184))
        if meta.get("busy"):
            label = {"hand": "HAND IN VIEW", "motion": "SCENE MOVING"}.get(meta.get("busy_reason", ""), "HOLD")
            d.rectangle([10, 36, 190, 56], fill=(146, 64, 14), outline=(253, 224, 71))
            d.text((18, 41), "BUSY: %s" % label, fill=(254, 249, 195))

# -- Thread-safe external detector mailbox (for PC-side YOLO co-processor) --

_EXT_DET: Dict[str, Any] = {"ts": 0.0, "source": "", "boxes": []}


def set_external_detections(boxes: List[Dict[str, Any]], source: str = "yolo_pc") -> Dict[str, Any]:
    """Store latest external bounding boxes pushed by PC YOLO worker."""
    import time as _t

    clean: List[Dict[str, Any]] = []
    for b in boxes:
        try:
            color = str(b.get("color", "")).lower()
            if color not in ("red", "green", "blue"):
                continue
            x0, y0 = int(b["x0"]), int(b["y0"])
            x1, y1 = int(b["x1"]), int(b["y1"])
            cx = int(b.get("cx", (x0 + x1) // 2))
            cy = int(b.get("cy", (y0 + y1) // 2))
            area = int(b.get("area", max(1, (x1 - x0) * (y1 - y0))))
            clean.append({
                "color": color,
                "x0": x0, "y0": y0, "x1": x1, "y1": y1,
                "cx": cx, "cy": cy, "area": area,
                "norm_x": float(b.get("norm_x", round((cx - 320.0) / 320.0, 3))),
                "conf": round(float(b.get("conf", 1.0)), 3),
                "source": source,
            })
        except Exception:
            continue
    clean.sort(key=lambda item: item["area"], reverse=True)
    now = _t.time()
    _EXT_DET["ts"] = now
    _EXT_DET["source"] = str(source)
    _EXT_DET["boxes"] = clean
    return {"ok": True, "count": len(clean), "ts": round(now, 3), "source": _EXT_DET["source"]}


def get_external_detections(max_age_s: float = 0.8) -> Optional[List[Dict[str, Any]]]:
    """Return latest external YOLO boxes if fresh, else None (triggering local fallback)."""
    import time as _t

    ts = float(_EXT_DET.get("ts", 0.0))
    if ts <= 0.0 or (_t.time() - ts) > float(max_age_s):
        return None
    return list(_EXT_DET.get("boxes") or [])
