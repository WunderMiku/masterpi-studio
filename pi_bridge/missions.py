"""Built-in Integrated Multi-Sensor Missions for MasterPi Studio.

Each mission fuses ALL default MasterPi hardware simultaneously:
  Camera + Ultrasonic + 5-DOF Arm + Mecanum Chassis + Sonar RGB + Board RGB + Buzzer + Battery Monitor

Every mission follows the exact Custom Program API:
  setup(robot, params)
  step(robot, frame, sensors) -> annotated_frame
  teardown(robot)

The `robot` handle passed to missions is a `RobotContext` (from `program_runner.py`)
wrapping `MasterPiHAL` plus `robot.log(msg, level)` and `robot.set_telemetry(dict)`.
"""

from __future__ import annotations

import json
import math
import random
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore

from .hal import BATTERY_LOW_V


# ---------------------------------------------------------------------------
# Fast Vision & HUD Helpers (works on both SimulatorHAL and Real Pi frames)
# ---------------------------------------------------------------------------

def ensure_pil_rgb(frame: Any) -> Any:
    """Convert PIL Image or OpenCV/NumPy ndarray into a writable PIL RGB Image copy."""
    if Image is None or frame is None:
        return frame
    if isinstance(frame, Image.Image):
        return frame.convert("RGB").copy()
    # Support numpy/cv2 BGR ndarray if present on real RPi
    if hasattr(frame, "shape") and hasattr(frame, "dtype"):
        try:
            rgb = frame[:, :, ::-1]
            return Image.fromarray(rgb).convert("RGB")
        except Exception:
            pass
    return frame


def distance_to_rgb(dist_cm: float, near_cm: float = 18.0, far_cm: float = 75.0) -> Tuple[int, int, int]:
    """Map ultrasonic distance smoothly across Red (close) -> Amber (mid) -> Green (clear)."""
    t = max(0.0, min(1.0, (float(dist_cm) - near_cm) / max(1.0, far_cm - near_cm)))
    if t < 0.5:
        k = t * 2.0
        # Red (239, 58, 58) -> Amber (245, 175, 20)
        r = int(239 + (245 - 239) * k)
        g = int(58 + (175 - 58) * k)
        b = int(58 + (20 - 58) * k)
    else:
        k = (t - 0.5) * 2.0
        # Amber (245, 175, 20) -> Emerald Green (34, 211, 102)
        r = int(245 + (34 - 245) * k)
        g = int(175 + (211 - 175) * k)
        b = int(20 + (102 - 20) * k)
    return (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))


DEFAULT_COLOR_PROFILE_PATH: Path = Path(__file__).resolve().parent / "custom_programs" / "color_profile.json"

DEFAULT_COLOR_PROFILES: Dict[str, Dict[str, Any]] = {
    "red": {"h_center": 0.0, "h_tol": 22.0, "s_min": 0.36, "v_min": 0.20, "awb": True, "calibrated": False},
    "green": {"h_center": 128.0, "h_tol": 36.0, "s_min": 0.28, "v_min": 0.18, "awb": True, "calibrated": False},
    "blue": {"h_center": 222.0, "h_tol": 32.0, "s_min": 0.32, "v_min": 0.18, "awb": True, "calibrated": False},
}

_COLOR_PROFILE_CACHE: Dict[str, Any] = {"mtime": -1.0, "data": None}


def load_color_profiles(path: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    """Load per-color HSV profiles with automatic mtime hot-reload (Python 3.7 safe)."""
    p = Path(path) if path is not None else DEFAULT_COLOR_PROFILE_PATH
    merged: Dict[str, Dict[str, Any]] = {k: dict(v) for k, v in DEFAULT_COLOR_PROFILES.items()}
    try:
        if p.exists():
            mt = float(p.stat().st_mtime)
            if p == DEFAULT_COLOR_PROFILE_PATH and _COLOR_PROFILE_CACHE["data"] is not None and _COLOR_PROFILE_CACHE["mtime"] == mt:
                return {k: dict(v) for k, v in _COLOR_PROFILE_CACHE["data"].items()}
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for cname, cfg in raw.items():
                    if isinstance(cfg, dict) and "h_center" in cfg:
                        base = dict(merged.get(cname.lower(), DEFAULT_COLOR_PROFILES["red"]))
                        base.update(cfg)
                        merged[cname.lower()] = base
            if p == DEFAULT_COLOR_PROFILE_PATH:
                _COLOR_PROFILE_CACHE["mtime"] = mt
                _COLOR_PROFILE_CACHE["data"] = {k: dict(v) for k, v in merged.items()}
    except Exception:
        pass
    return merged


def save_color_profiles(profiles: Dict[str, Dict[str, Any]], path: Optional[Path] = None) -> Path:
    """Persist user-verified HSV color profiles to color_profile.json and invalidate cache."""
    p = Path(path) if path is not None else DEFAULT_COLOR_PROFILE_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(profiles, indent=2), encoding="utf-8")
    if p == DEFAULT_COLOR_PROFILE_PATH:
        _COLOR_PROFILE_CACHE["mtime"] = -1.0
        _COLOR_PROFILE_CACHE["data"] = None
    return p


def _rgb_to_hsv_deg(r: float, g: float, b: float) -> Tuple[float, float, float]:
    """Fast pure-Python RGB [0..255] -> (H deg [0..360), S [0..1], V [0..1])."""
    rf = r / 255.0
    gf = g / 255.0
    bf = b / 255.0
    mx = max(rf, gf, bf)
    mn = min(rf, gf, bf)
    df = mx - mn
    if df <= 1e-6:
        h = 0.0
    elif mx == rf:
        h = (60.0 * ((gf - bf) / df)) % 360.0
    elif mx == gf:
        h = (60.0 * ((bf - rf) / df) + 120.0) % 360.0
    else:
        h = (60.0 * ((rf - gf) / df) + 240.0) % 360.0
    s = 0.0 if mx <= 1e-6 else (df / mx)
    return (h, s, mx)


def _hue_diff_deg(h1: float, h2: float) -> float:
    d = abs(float(h1) - float(h2)) % 360.0
    return 360.0 - d if d > 180.0 else d


def _compute_awb_gains(pixels: Any, sw: int, sh: int, y0: int, y1: int) -> Tuple[float, float, float]:
    """Compute clamped Gray-World auto white-balance channel gains on a thumbnail."""
    sr = 0.0
    sg = 0.0
    sb = 0.0
    cnt = 0
    for y in range(y0, y1, 3):
        for x in range(4, sw - 4, 4):
            r, g, b = pixels[x, y][:3]
            # Exclude clipped pure-white highlights and deep shadows from WB gray estimate
            if 25 <= max(r, g, b) <= 245:
                sr += r
                sg += g
                sb += b
                cnt += 1
    if cnt < 20:
        return (1.0, 1.0, 1.0)
    mr = max(10.0, sr / cnt)
    mg = max(10.0, sg / cnt)
    mb = max(10.0, sb / cnt)
    gray = (mr + mg + mb) / 3.0
    gr = max(0.65, min(1.45, gray / mr))
    gg = max(0.65, min(1.45, gray / mg))
    gb = max(0.65, min(1.45, gray / mb))
    return (gr, gg, gb)


def sample_center_color_hsv(
    frame: Any,
    box_frac: float = 0.10,
    awb: bool = True,
) -> Dict[str, Any]:
    """Sample the central crosshair box on a real camera frame to build a calibrated HSV profile."""
    if Image is None or frame is None:
        return dict(DEFAULT_COLOR_PROFILES["red"])
    img = frame if isinstance(frame, Image.Image) else ensure_pil_rgb(frame)
    sw, sh = 160, 120
    small = img.resize((sw, sh))
    pixels = small.load()
    gr, gg, gb = _compute_awb_gains(pixels, sw, sh, 8, sh - 8) if awb else (1.0, 1.0, 1.0)

    half_w = max(3, int(sw * box_frac * 0.5))
    half_h = max(3, int(sh * box_frac * 0.5))
    cx, cy = sw // 2, sh // 2

    sin_sum = 0.0
    cos_sum = 0.0
    s_vals: List[float] = []
    v_vals: List[float] = []
    h_vals: List[float] = []
    for y in range(max(0, cy - half_h), min(sh, cy + half_h + 1)):
        for x in range(max(0, cx - half_w), min(sw, cx + half_w + 1)):
            r, g, b = pixels[x, y][:3]
            r2 = min(255.0, r * gr)
            g2 = min(255.0, g * gg)
            b2 = min(255.0, b * gb)
            h, s, v = _rgb_to_hsv_deg(r2, g2, b2)
            rad = math.radians(h)
            sin_sum += math.sin(rad)
            cos_sum += math.cos(rad)
            h_vals.append(h)
            s_vals.append(s)
            v_vals.append(v)

    if not h_vals:
        return dict(DEFAULT_COLOR_PROFILES["red"])

    h_center = math.degrees(math.atan2(sin_sum, cos_sum)) % 360.0
    h_spread = sorted(_hue_diff_deg(h, h_center) for h in h_vals)
    p90_h = h_spread[int(len(h_spread) * 0.90)]
    s_sorted = sorted(s_vals)
    v_sorted = sorted(v_vals)
    s_p15 = s_sorted[int(len(s_sorted) * 0.15)]
    v_p15 = v_sorted[int(len(v_sorted) * 0.15)]

    return {
        "h_center": round(h_center, 1),
        "h_tol": round(max(14.0, min(42.0, p90_h + 10.0)), 1),
        "s_min": round(max(0.18, min(0.75, s_p15 * 0.72)), 3),
        "v_min": round(max(0.14, min(0.65, v_p15 * 0.65)), 3),
        "awb": bool(awb),
        "calibrated": True,
        "sample_awb_gains": [round(gr, 3), round(gg, 3), round(gb, 3)],
    }


def _extract_largest_component(mask_pts: List[Tuple[int, int]], sw: int, sh: int) -> Tuple[List[Tuple[int, int]], int]:
    """Fast 4-connected BFS clustering returning (largest_cluster_pixels, num_clusters)."""
    if not mask_pts:
        return ([], 0)
    pt_set = set(mask_pts)
    visited = set()
    best: List[Tuple[int, int]] = []
    n_clusters = 0

    for seed in mask_pts:
        if seed in visited:
            continue
        n_clusters += 1
        comp: List[Tuple[int, int]] = []
        queue = [seed]
        visited.add(seed)
        idx = 0
        while idx < len(queue):
            cx, cy = queue[idx]
            idx += 1
            comp.append((cx, cy))
            for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                nb = (nx, ny)
                if nb in pt_set and nb not in visited:
                    visited.add(nb)
                    queue.append(nb)
        if len(comp) > len(best):
            best = comp
    return (best, n_clusters)


def detect_color_blobs(
    frame: Any,
    colors: Sequence[str] = ("red", "green", "blue"),
    min_pixels: int = 12,
    profiles: Optional[Dict[str, Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Detect colored target blocks using Gray-World AWB + HSV + largest connected component.

    Resilient to indoor warm/cool white-balance drift and dim/bright lighting, while
    automatically ignoring SimulatorHAL HUD overlays when present and hot-reloading
    user-calibrated `pi_bridge/custom_programs/color_profile.json`.
    """
    if Image is None or frame is None:
        return []
    img = frame if isinstance(frame, Image.Image) else ensure_pil_rgb(frame)
    w, h = img.size
    sw, sh = 160, 120
    small = img.resize((sw, sh))
    pixels = small.load()

    scale_x = w / float(sw)
    scale_y = h / float(sh)

    # Auto-detect SimulatorHAL dark top HUD bar so real cameras keep full tabletop FOV
    tl_r, tl_g, tl_b = pixels[6, 4][:3]
    is_sim_hud = (tl_r <= 25 and tl_g <= 35 and tl_b <= 55)
    y_start = int(sh * 0.24) if is_sim_hud else 4
    y_end = int(sh * 0.88) if is_sim_hud else (sh - 4)

    prof_map = profiles if profiles is not None else load_color_profiles()
    wanted = [c.lower() for c in colors if c.lower() in prof_map]
    if not wanted:
        return []

    use_awb = any(bool(prof_map[c].get("awb", True)) for c in wanted) and (not is_sim_hud)
    gr, gg, gb = _compute_awb_gains(pixels, sw, sh, y_start, y_end) if use_awb else (1.0, 1.0, 1.0)

    masks: Dict[str, List[Tuple[int, int]]] = {c: [] for c in wanted}
    for y in range(y_start, y_end):
        x_end = int(sw * 0.72) if (is_sim_hud and y < int(sh * 0.36)) else (sw - 4)
        for x in range(4, x_end):
            r, g, b = pixels[x, y][:3]
            if use_awb:
                r_c = min(255.0, r * gr)
                g_c = min(255.0, g * gg)
                b_c = min(255.0, b * gb)
            else:
                r_c, g_c, b_c = float(r), float(g), float(b)

            # Fast pre-reject low-chroma grays before HSV division
            mx = max(r_c, g_c, b_c)
            if mx < 38.0:
                continue
            mn = min(r_c, g_c, b_c)
            if (mx - mn) < 0.16 * mx:
                continue

            h_deg, s_val, v_val = _rgb_to_hsv_deg(r_c, g_c, b_c)
            for cname in wanted:
                cfg = prof_map[cname]
                if (
                    s_val >= float(cfg["s_min"])
                    and v_val >= float(cfg["v_min"])
                    and _hue_diff_deg(h_deg, float(cfg["h_center"])) <= float(cfg["h_tol"])
                ):
                    masks[cname].append((x, y))
                    break

    blobs: List[Dict[str, Any]] = []
    for cname in wanted:
        pts = masks[cname]
        if len(pts) < min_pixels:
            continue
        cluster, n_clusters = _extract_largest_component(pts, sw, sh)
        cnt = len(cluster)
        if cnt < min_pixels:
            continue
        sx = sum(p[0] for p in cluster)
        sy = sum(p[1] for p in cluster)
        x0 = min(p[0] for p in cluster)
        y0 = min(p[1] for p in cluster)
        x1 = max(p[0] for p in cluster)
        y1 = max(p[1] for p in cluster)
        cx = int((sx / float(cnt)) * scale_x)
        cy = int((sy / float(cnt)) * scale_y)
        blobs.append({
            "color": cname,
            "cx": cx,
            "cy": cy,
            "x0": int(x0 * scale_x),
            "y0": int(y0 * scale_y),
            "x1": int((x1 + 1) * scale_x),
            "y1": int((y1 + 1) * scale_y),
            "area": int(cnt * scale_x * scale_y),
            "norm_x": round((cx - w * 0.5) / (w * 0.5), 3),
            "components": n_clusters,
            "awb_gains": [round(gr, 2), round(gg, 2), round(gb, 2)],
        })

    blobs.sort(key=lambda b: b["area"], reverse=True)
    return blobs


def detect_line_offset(frame: Any) -> Tuple[Optional[float], List[Dict[str, Any]]]:
    """3-band weighted ROI visual patrol line detector (mirrors MasterPi VisualPatrol.py).

    Returns (weighted_offset in [-1.0, 1.0] or None, list of band readings).
    """
    if Image is None or frame is None:
        return (None, [])
    img = frame if isinstance(frame, Image.Image) else ensure_pil_rgb(frame)
    w, h = img.size
    sw, sh = 160, 120
    small = img.resize((sw, sh))
    pixels = small.load()

    # 3 weighted horizontal ROI bands: far (0.1), mid (0.3), near (0.6)
    bands = [
        (int(sh * 0.50), int(sh * 0.58), 0.10),
        (int(sh * 0.66), int(sh * 0.74), 0.30),
        (int(sh * 0.80), int(sh * 0.87), 0.60),
    ]

    weighted_sum = 0.0
    weight_total = 0.0
    band_results: List[Dict[str, Any]] = []
    scale_x = w / float(sw)
    scale_y = h / float(sh)

    for y0, y1, weight in bands:
        xs: List[int] = []
        for y in range(y0, y1):
            for x in range(10, sw - 10):
                r, g, b = pixels[x, y][:3]
                # Dark track tape or its high-contrast gold center stripe
                is_dark_tape = r < 22 and g < 22 and b < 26
                is_gold_stripe = r > 205 and g > 165 and b < 95
                if is_dark_tape or is_gold_stripe:
                    xs.append(x)
        if len(xs) >= 3:
            cx_small = sum(xs) / float(len(xs))
            norm = (cx_small - sw * 0.5) / (sw * 0.5)
            weighted_sum += norm * weight
            weight_total += weight
            band_results.append({
                "y0": int(y0 * scale_y),
                "y1": int(y1 * scale_y),
                "cx": int(cx_small * scale_x),
                "cy": int(((y0 + y1) * 0.5) * scale_y),
                "weight": weight,
                "found": True,
            })
        else:
            band_results.append({
                "y0": int(y0 * scale_y),
                "y1": int(y1 * scale_y),
                "cx": w // 2,
                "cy": int(((y0 + y1) * 0.5) * scale_y),
                "weight": weight,
                "found": False,
            })

    if weight_total <= 0.0:
        return (None, band_results)
    return (round(max(-1.0, min(1.0, weighted_sum / weight_total)), 3), band_results)


def draw_hud_badge(img: Any, text: str, bg: Tuple[int, int, int] = (15, 23, 42), fg: Tuple[int, int, int] = (56, 189, 248), xy: Tuple[int, int] = (12, 42)) -> None:
    """Draw a compact HUD pill on a PIL image."""
    if ImageDraw is None or img is None:
        return
    draw = ImageDraw.Draw(img)
    x, y = xy
    tw = max(80, len(text) * 6 + 16)
    draw.rectangle([x, y, x + tw, y + 20], fill=bg, outline=fg, width=1)
    draw.text((x + 8, y + 5), text, fill=fg)


COLOR_RGB_MAP: Dict[str, Tuple[int, int, int]] = {
    "red": (239, 68, 68),
    "green": (34, 197, 94),
    "blue": (59, 130, 246),
}


# Official downward tabletop observation fallback (verified FK on MasterPi 4B):
#   ID1=-65 (2222 us open), ID3=+85 (556 us wrist down), ID4=-80 (2389 us elbow fwd),
#   ID5=+20 (1278 us shoulder upright), ID6=0 (1500 us center)
#   -> camera pitch = -55 deg downward, optical center hits tabletop at y ~ 16.5 cm!
_TABLETOP_OBS_FALLBACK: Dict[int, int] = {1: -65, 3: 85, 4: -80, 5: 20, 6: 0}


def _move_tabletop_observe(
    robot: Any,
    duration_ms: int = 650,
    obs_pitch: float = -60.0,
    grip_deg: int = -65,
) -> bool:
    """Point MasterPi camera cleanly DOWNWARD at the tabletop in front of the chassis.

    Tries Hiwonder's official VisualPatrol ArmIK pose (0, 7, 11) at pitch=-60 deg first,
    falling back to our FK-verified MasterPi 4B downward direct-servo pose (-55 deg pitch).
    Returns True if ArmIK succeeded, False if direct-servo fallback was used.
    """
    pitch_c = max(-80.0, min(-42.0, float(obs_pitch)))
    robot.set_pwm_servos({1: grip_deg}, duration_ms=min(350, duration_ms))
    used_ik = bool(
        robot.move_arm_ik(0.0, 7.0, 11.0, pitch=pitch_c, pitch_min=-90.0, pitch_max=-42.0, duration_ms=duration_ms)
    )
    if not used_ik:
        # Adjust shoulder slightly if caller requested steeper/shallower pitch than -55 deg
        delta = round(pitch_c - (-55.0))
        fb = dict(_TABLETOP_OBS_FALLBACK)
        fb[1] = grip_deg
        fb[5] = max(-10, min(35, 20 + delta))
        robot.set_pwm_servos(fb, duration_ms=duration_ms)
    return used_ik


# ===========================================================================
# MISSION 1: Autonomous Guardian Patrol (Omni-Sensor Patrol & Fetch)
# ===========================================================================

_M1_STATE: Dict[str, Any] = {}


def m1_setup(robot: Any, params: Dict[str, Any]) -> None:
    _M1_STATE.clear()
    _M1_STATE.update({
        "speed": int(params.get("speed", 42)),
        "obstacle_cm": float(params.get("obstacle_cm", 26.0)),
        "target_color": str(params.get("target_color", "red")).lower(),
        "low_battery_v": float(params.get("low_battery_v", BATTERY_LOW_V)),
        "phase": "patrol",
        "fetch_step": 0,
        "fetch_step_ts": 0.0,
        "fetched_count": 0,
        "last_beep_ts": 0.0,
        "avoid_dir": 1.0,
        "avoid_until": 0.0,
        "tick": 0,
    })
    _move_tabletop_observe(robot, duration_ms=600)
    robot.set_sonar_rgb(34, 211, 102)
    robot.set_board_rgb(-1, 34, 211, 102)
    robot.set_buzzer("double", 2100, 120)
    robot.log(
        f"Guardian Patrol online (target={_M1_STATE['target_color']}, obstacle<{_M1_STATE['obstacle_cm']}cm)"
    )


def m1_step(robot: Any, frame: Any, sensors: Dict[str, Any]) -> Any:
    now = time.time()
    st = _M1_STATE
    st["tick"] += 1

    dist_cm = float(sensors.get("distance_cm", 100.0))
    batt_v = float(sensors.get("battery_v", 7.9))
    img = ensure_pil_rgb(frame)
    draw = ImageDraw.Draw(img) if (ImageDraw is not None and img is not None) else None

    # 1. Battery Safe-Park Guard (< 7.0V)
    if batt_v < st["low_battery_v"]:
        if st["phase"] != "battery_safe_park":
            st["phase"] = "battery_safe_park"
            robot.stop_motors()
            robot.home_arm(800)
            robot.set_buzzer("alert", 1800, 200)
            robot.log(f"Low battery ({batt_v:.2f}V < {st['low_battery_v']}V) — safe-park engaged!", "warn")
        pulse = 255 if (st["tick"] % 8 < 4) else 40
        robot.set_board_rgb(-1, pulse, 20, 20)
        robot.set_sonar_rgb(pulse, 20, 20)
        if img is not None:
            draw_hud_badge(img, f"SAFE PARK: LOW BATTERY {batt_v:.2f}V", bg=(127, 29, 29), fg=(254, 202, 202))
        robot.set_telemetry({
            "phase": "battery_safe_park",
            "line_offset": 0.0,
            "detected_color": None,
            "fetched_count": st["fetched_count"],
            "obstacle_cm": dist_cm,
            "safety_color": [pulse, 20, 20],
        })
        return img

    # 2. Ultrasonic Distance -> Live RGB Gradient (green -> amber -> red)
    sr, sg, sb = distance_to_rgb(dist_cm, near_cm=st["obstacle_cm"] * 0.75, far_cm=75.0)
    robot.set_sonar_rgb(sr, sg, sb)
    robot.set_board_rgb(-1, sr, sg, sb)

    # 3. Vision: Detect patrol line & colored blocks
    line_offset, bands = detect_line_offset(img)
    blobs = detect_color_blobs(img, colors=("red", "green", "blue"), min_pixels=12)
    target_blob = next((b for b in blobs if b["color"] == st["target_color"]), None)

    # 4. Active 5-DOF Arm Fetch Choreography
    if st["phase"] == "target_fetch":
        robot.stop_motors()
        elapsed_step = now - st["fetch_step_ts"]
        step_idx = st["fetch_step"]
        col_rgb = COLOR_RGB_MAP.get(st["target_color"], (239, 68, 68))
        robot.set_board_rgb(-1, *col_rgb)

        if step_idx == 0 and elapsed_step >= 0.45:
            robot.open_gripper(250)
            if not robot.move_arm_ik(0.0, 15.5, 2.0, pitch=-85.0, pitch_min=-90.0, pitch_max=-45.0, duration_ms=450):
                robot.set_pwm_servos({3: 78, 4: -62, 5: -28, 6: 0}, duration_ms=450)
            st["fetch_step"] = 1
            st["fetch_step_ts"] = now
        elif step_idx == 1 and elapsed_step >= 0.55:
            robot.close_gripper(260)
            robot.set_buzzer("beep", 2300, 100)
            st["fetch_step"] = 2
            st["fetch_step_ts"] = now
        elif step_idx == 2 and elapsed_step >= 0.45:
            robot.set_pwm_servos({3: 78, 4: -65, 5: 10, 6: -55}, duration_ms=520)
            st["fetch_step"] = 3
            st["fetch_step_ts"] = now
        elif step_idx == 3 and elapsed_step >= 0.65:
            robot.open_gripper(250)
            robot.set_buzzer("victory", 2600, 150)
            st["fetched_count"] += 1
            robot.log(f"Fetched {st['target_color']} target! Total fetched: {st['fetched_count']}")
            st["fetch_step"] = 4
            st["fetch_step_ts"] = now
        elif step_idx == 4 and elapsed_step >= 0.50:
            _move_tabletop_observe(robot, duration_ms=500)
            st["phase"] = "patrol"

    # 5. Ultrasonic Obstacle Avoidance (overrides patrol)
    elif dist_cm < st["obstacle_cm"] or now < st["avoid_until"]:
        if st["phase"] != "obstacle_avoid":
            st["phase"] = "obstacle_avoid"
            st["avoid_dir"] = 1.0 if (st["fetched_count"] % 2 == 0) else -1.0
            robot.log(f"Obstacle detected at {dist_cm:.1f}cm — executing dynamic avoidance!", "warn")
        if dist_cm < st["obstacle_cm"]:
            st["avoid_until"] = now + 0.65
        if now - st["last_beep_ts"] > 0.9:
            robot.set_buzzer("alert", 2400, 140)
            st["last_beep_ts"] = now
        # Flash red/amber warning & strafe + pivot smoothly around obstacle
        robot.set_velocity(vx=0.55 * st["avoid_dir"], vy=-0.15, omega=0.45 * st["avoid_dir"], speed=st["speed"])

    # 6. Trigger Fetch if target block is large & centered
    elif target_blob is not None and target_blob["area"] >= 950 and abs(target_blob["norm_x"]) < 0.45 and st["tick"] > 12:
        st["phase"] = "target_fetch"
        st["fetch_step"] = 0
        st["fetch_step_ts"] = now
        robot.stop_motors()
        robot.log(f"Target '{st['target_color']}' acquired (area={target_blob['area']}px) — starting 5-DOF pickup")

    # 7. Normal Visual Line Patrol
    else:
        st["phase"] = "patrol"
        if line_offset is not None:
            omega = max(-0.75, min(0.75, line_offset * 0.95))
            vx = max(-0.35, min(0.35, line_offset * 0.35))
            robot.set_velocity(vx=vx, vy=0.68, omega=omega, speed=st["speed"])
        else:
            # Gentle arc search to re-acquire patrol track
            robot.set_velocity(vx=0.0, vy=0.35, omega=0.35, speed=max(25, st["speed"] - 8))

    # 8. Draw rich Computer Vision HUD overlays on camera frame
    if draw is not None:
        # 3-band ROI markers
        for b in bands:
            col = (52, 211, 153) if b["found"] else (100, 116, 139)
            draw.rectangle([16, b["y0"], 468, b["y1"]], outline=col, width=1)
            if b["found"]:
                draw.ellipse([b["cx"] - 5, b["cy"] - 5, b["cx"] + 5, b["cy"] + 5], fill=(250, 204, 21), outline=(15, 23, 42))

        # Target & color bounding boxes
        for b in blobs:
            is_tgt = b["color"] == st["target_color"]
            outline = (255, 255, 255) if is_tgt else COLOR_RGB_MAP.get(b["color"], (56, 189, 248))
            draw.rectangle([b["x0"], b["y0"], b["x1"], b["y1"]], outline=outline, width=3 if is_tgt else 1)
            tag = f"{b['color'].upper()} {'[TARGET]' if is_tgt else ''}"
            draw.text((b["x0"] + 2, max(36, b["y0"] - 14)), tag, fill=outline)

        badge_col = (239, 68, 68) if st["phase"] == "obstacle_avoid" else ((250, 204, 21) if st["phase"] == "target_fetch" else (52, 211, 153))
        draw_hud_badge(img, f"GUARDIAN: {st['phase'].upper()} | FETCHED:{st['fetched_count']}", fg=badge_col)

    robot.set_telemetry({
        "phase": st["phase"],
        "line_offset": 0.0 if line_offset is None else line_offset,
        "detected_color": blobs[0]["color"] if blobs else None,
        "fetched_count": st["fetched_count"],
        "obstacle_cm": round(dist_cm, 1),
        "safety_color": [sr, sg, sb],
    })
    return img


def m1_teardown(robot: Any) -> None:
    robot.stop_motors()
    robot.home_arm(600)
    robot.set_sonar_rgb(0, 180, 255)
    robot.set_board_rgb(-1, 0, 180, 255)
    robot.log("Guardian Patrol stopped cleanly.")


# ===========================================================================
# MISSION 2: Radar Sentinel Sentry (180-deg Ultrasonic Radar + Strobe + Standoff)
# ===========================================================================

_M2_STATE: Dict[str, Any] = {}


def m2_setup(robot: Any, params: Dict[str, Any]) -> None:
    _M2_STATE.clear()
    _M2_STATE.update({
        "alert_distance_cm": float(params.get("alert_distance_cm", 48.0)),
        "standoff_cm": float(params.get("standoff_cm", 35.0)),
        "sweep_step_deg": int(params.get("sweep_step_deg", 10)),
        "chassis_speed": int(params.get("chassis_speed", 38)),
        "angle": -75,
        "direction": 1,
        "radar_map": {},  # angle_deg -> distance_cm
        "phase": "sweeping",
        "strobe_tick": 0,
        "last_beep_ts": 0.0,
        "dwell_ticks": 0,
    })
    robot.set_pwm_servos({1: 4, 3: 68, 4: -76, 5: 66, 6: -75}, duration_ms=550)
    robot.set_sonar_rgb(56, 189, 248)
    robot.set_board_rgb(-1, 14, 165, 233)
    robot.set_buzzer("beep", 2000, 120)
    robot.log(
        f"Radar Sentinel active (sweep -75..+75 deg, alert<{_M2_STATE['alert_distance_cm']}cm, standoff={_M2_STATE['standoff_cm']}cm)"
    )


def m2_step(robot: Any, frame: Any, sensors: Dict[str, Any]) -> Any:
    now = time.time()
    st = _M2_STATE
    st["strobe_tick"] += 1

    dist_cm = float(sensors.get("distance_cm", 120.0))
    batt_v = float(sensors.get("battery_v", 7.9))
    img = ensure_pil_rgb(frame)
    draw = ImageDraw.Draw(img) if (ImageDraw is not None and img is not None) else None

    # Record current angle reading into radar sweep map
    cur_angle = int(st["angle"])
    st["radar_map"][cur_angle] = round(dist_cm, 1)

    blobs = detect_color_blobs(img, colors=("red", "green", "blue"), min_pixels=16)
    locked_blob = blobs[0] if blobs else None

    intruder_by_sonar = dist_cm < st["alert_distance_cm"]
    intruder_by_vision = locked_blob is not None and locked_blob["area"] >= 1400
    intruder_detected = intruder_by_sonar or intruder_by_vision

    def _advance_sweep(step_scale: float = 1.0) -> None:
        step = max(4, int(round(st["sweep_step_deg"] * step_scale)))
        next_ang = cur_angle + st["direction"] * step
        if next_ang >= 75:
            next_ang = 75
            st["direction"] = -1
        elif next_ang <= -75:
            next_ang = -75
            st["direction"] = 1
        st["angle"] = next_ang
        robot.set_pwm_servos({6: next_ang}, duration_ms=130)

    if batt_v < BATTERY_LOW_V:
        st["phase"] = "battery_guard"
        robot.stop_motors()
        robot.set_board_rgb(-1, 245, 158, 11)
        robot.set_sonar_rgb(245, 158, 11)
    elif intruder_detected:
        st["phase"] = "alert_lock"
        st["dwell_ticks"] += 1

        # Police-style alternating Red / Blue strobe on Sonar RGB & Board RGB1/RGB2
        if st["strobe_tick"] % 4 < 2:
            robot.set_sonar_rgb(255, 24, 48)
            robot.set_board_rgb(0, 255, 24, 48)
            robot.set_board_rgb(1, 24, 110, 255)
        else:
            robot.set_sonar_rgb(24, 110, 255)
            robot.set_board_rgb(0, 24, 110, 255)
            robot.set_board_rgb(1, 255, 24, 48)

        if now - st["last_beep_ts"] > 0.85:
            robot.set_buzzer("alert", 2500, 140)
            st["last_beep_ts"] = now
            robot.log(
                f"INTRUDER ALERT! azimuth={cur_angle:+d} deg, dist={dist_cm:.1f}cm"
                + (f", visual={locked_blob['color']}" if locked_blob else ""),
                "warn",
            )

        # Maintain standoff distance with Mecanum chassis + center target
        err_cm = dist_cm - st["standoff_cm"]
        vy = 0.0
        if err_cm < -4.0:
            vy = max(-0.65, err_cm / 28.0)  # Back away to keep standoff
            st["phase"] = "standoff_adjust"
        elif err_cm > 8.0 and dist_cm < st["alert_distance_cm"] + 20.0:
            vy = min(0.45, err_cm / 45.0)   # Hold engagement distance
            st["phase"] = "standoff_adjust"

        omega = 0.0
        if locked_blob is not None:
            omega = max(-0.45, min(0.45, locked_blob["norm_x"] * 0.65))
        elif abs(cur_angle) > 12:
            omega = max(-0.4, min(0.4, cur_angle / 90.0))

        robot.set_velocity(vx=0.0, vy=vy, omega=omega, speed=st["chassis_speed"])

        # Dwell briefly on threat, then keep scanning perimeter so radar map stays fresh
        if st["dwell_ticks"] >= 3:
            st["dwell_ticks"] = 0
            _advance_sweep(step_scale=1.0)
    else:
        st["phase"] = "sweeping"
        st["dwell_ticks"] = 0
        robot.stop_motors()
        _advance_sweep(step_scale=1.0)

        # Calm cyan radar pulse on LEDs
        glow = int(120 + 80 * math.sin(st["strobe_tick"] * 0.25))
        robot.set_sonar_rgb(14, glow, 245)
        robot.set_board_rgb(-1, 14, glow, 245)

    # Build sorted radar_points array for frontend polar radar plot
    radar_points = [
        {
            "angle_deg": float(ang),
            "distance_cm": float(d),
            "threat": bool(d < st["alert_distance_cm"]),
        }
        for ang, d in sorted(st["radar_map"].items())
    ]
    min_pt = min(radar_points, key=lambda p: p["distance_cm"]) if radar_points else {"angle_deg": 0.0, "distance_cm": dist_cm}

    # Render sci-fi Polar Radar Overlay directly onto camera feed
    if draw is not None:
        rcx, rcy = 105, 428
        max_r = 82
        # Semicircle radar rings
        for ring in (0.33, 0.66, 1.0):
            rr = int(max_r * ring)
            draw.arc([rcx - rr, rcy - rr, rcx + rr, rcy + rr], start=180, end=360, fill=(30, 64, 96), width=1)
        draw.line([(rcx - max_r, rcy), (rcx + max_r, rcy)], fill=(56, 189, 248), width=1)

        # Sweep needle
        rad_needle = math.radians(-90 + cur_angle)
        nx = rcx + int(math.cos(rad_needle) * max_r)
        ny = rcy + int(math.sin(rad_needle) * max_r)
        draw.line([(rcx, rcy), (nx, ny)], fill=(56, 189, 248), width=2)

        # Radar blips
        for pt in radar_points:
            r_norm = max(0.08, min(1.0, pt["distance_cm"] / 120.0))
            pr = r_norm * max_r
            rad_p = math.radians(-90 + pt["angle_deg"])
            px = rcx + int(math.cos(rad_p) * pr)
            py = rcy + int(math.sin(rad_p) * pr)
            bcol = (239, 68, 68) if pt["threat"] else (52, 211, 153)
            draw.ellipse([px - 3, py - 3, px + 3, py + 3], fill=bcol)

        # Lock-on reticle on intruder/color target
        if locked_blob is not None:
            draw.rectangle([locked_blob["x0"], locked_blob["y0"], locked_blob["x1"], locked_blob["y1"]], outline=(239, 68, 68), width=2)
            draw.text((locked_blob["x0"], max(36, locked_blob["y0"] - 14)), f"LOCK:{locked_blob['color'].upper()}", fill=(254, 202, 202))

        badge_fg = (248, 113, 113) if intruder_detected else (56, 189, 248)
        draw_hud_badge(img, f"RADAR SENTINEL: {st['phase'].upper()} | AZ:{cur_angle:+3d}deg MIN:{min_pt['distance_cm']:.0f}cm", fg=badge_fg)

    robot.set_telemetry({
        "phase": st["phase"],
        "sweep_angle_deg": float(cur_angle),
        "radar_points": radar_points,
        "min_distance_cm": float(min_pt["distance_cm"]),
        "threat_angle_deg": float(min_pt["angle_deg"]) if min_pt["distance_cm"] < st["alert_distance_cm"] else None,
        "intruder_detected": bool(intruder_detected),
        "locked_color": locked_blob["color"] if locked_blob else None,
    })
    return img


def m2_teardown(robot: Any) -> None:
    robot.stop_motors()
    robot.home_arm(600)
    robot.set_sonar_rgb(0, 180, 255)
    robot.set_board_rgb(-1, 0, 180, 255)
    robot.log("Radar Sentinel Sentry stood down.")


# ===========================================================================
# MISSION 3: Smart Color Warehouse (Obstacle-Aware Multi-Color Arm Sorter)
# ===========================================================================

_M3_STATE: Dict[str, Any] = {}

_SORT_BIN_ANGLES: Dict[str, int] = {
    "red": -65,
    "green": 0,
    "blue": 65,
}

_SORT_PHASES: List[Tuple[str, float]] = [
    ("open_gripper", 0.35),
    ("descend_to_block", 0.55),
    ("grip_block", 0.45),
    ("lift_clear", 0.50),
    ("slew_to_bin", 0.65),
    ("release_in_bin", 0.40),
    ("return_home", 0.55),
]


def m3_setup(robot: Any, params: Dict[str, Any]) -> None:
    _M3_STATE.clear()
    raw_colors = params.get("target_colors", ["red", "green", "blue"])
    if isinstance(raw_colors, str):
        raw_colors = [c.strip().lower() for c in raw_colors.split(",") if c.strip()]
    _M3_STATE.update({
        "target_colors": [str(c).lower() for c in raw_colors] or ["red", "green", "blue"],
        "shield_cm": float(params.get("shield_cm", 15.0)),
        "phase": "scanning",
        "active_color": None,
        "sort_idx": 0,
        "sort_step_ts": time.time(),
        "step_dispatched": False,
        "shield_triggered": False,
        "counts": {"red": 0, "green": 0, "blue": 0},
        "cycle_cursor": 0,
        "last_beep_ts": 0.0,
        "tick": 0,
    })
    robot.stop_motors()
    _move_tabletop_observe(robot, duration_ms=650)
    robot.set_sonar_rgb(52, 211, 153)
    robot.set_board_rgb(-1, 52, 211, 153)
    robot.set_buzzer("beep", 1900, 120)
    robot.log(
        f"Smart Color Warehouse ready (colors={_M3_STATE['target_colors']}, safety_shield<{_M3_STATE['shield_cm']}cm)"
    )


def m3_step(robot: Any, frame: Any, sensors: Dict[str, Any]) -> Any:
    now = time.time()
    st = _M3_STATE
    st["tick"] += 1

    dist_cm = float(sensors.get("distance_cm", 80.0))
    batt_v = float(sensors.get("battery_v", 7.9))
    img = ensure_pil_rgb(frame)
    draw = ImageDraw.Draw(img) if (ImageDraw is not None and img is not None) else None

    blobs = detect_color_blobs(img, colors=st["target_colors"], min_pixels=12)

    # 1. Battery Safety Check
    if batt_v < BATTERY_LOW_V:
        st["phase"] = "battery_guard"
        robot.stop_motors()
        robot.set_sonar_rgb(239, 68, 68)
        robot.set_board_rgb(-1, 239, 68, 68)
    # 2. Continuous Ultrasonic Safety Shield (< 15 cm pauses arm & flashes amber, auto-resumes when clear)
    elif dist_cm < st["shield_cm"] or (st["shield_triggered"] and dist_cm < st["shield_cm"] + 4.0):
        if not st["shield_triggered"]:
            st["shield_triggered"] = True
            robot.stop_motors()
            robot.log(f"SAFETY SHIELD TRIGGERED ({dist_cm:.1f}cm < {st['shield_cm']}cm) — arm paused!", "warn")
        st["phase"] = "safety_shield_paused"
        # Reset step timer so current choreography resumes smoothly when hand/obstacle clears
        st["sort_step_ts"] = now
        amber = (255, 165, 0) if (st["tick"] % 4 < 2) else (90, 50, 0)
        robot.set_sonar_rgb(*amber)
        robot.set_board_rgb(-1, *amber)
        if now - st["last_beep_ts"] > 0.75:
            robot.set_buzzer("alert", 2200, 120)
            st["last_beep_ts"] = now
    else:
        if st["shield_triggered"]:
            st["shield_triggered"] = False
            st["step_dispatched"] = False
            robot.set_buzzer("beep", 2400, 90)
            robot.log(f"Safety shield clear ({dist_cm:.1f}cm) — auto-resuming sort choreography.")

        # 3. Scanning vs Active Multi-Step 5-DOF Sort Choreography
        if st["active_color"] is None:
            st["phase"] = "scanning"
            # Pick largest detected target color, or cycle cleanly across targets
            chosen = blobs[0]["color"] if blobs else None
            if chosen is not None and st["tick"] % 6 == 0:
                st["active_color"] = chosen
                st["sort_idx"] = 0
                st["sort_step_ts"] = now
                st["step_dispatched"] = False
                st["phase"] = "pick_and_sort"
                robot.log(f"Detected {chosen.upper()} block — starting sort to bin ({_SORT_BIN_ANGLES.get(chosen, 0):+d} deg)")
            else:
                # Subtle station scan breath on LEDs
                robot.set_sonar_rgb(34, 211, 153)
                robot.set_board_rgb(-1, 34, 211, 153)
        else:
            st["phase"] = "pick_and_sort"
            color = st["active_color"]
            col_rgb = COLOR_RGB_MAP.get(color, (56, 189, 248))
            robot.set_sonar_rgb(*col_rgb)
            robot.set_board_rgb(-1, *col_rgb)

            step_name, step_dur = _SORT_PHASES[st["sort_idx"]]
            if not st["step_dispatched"]:
                st["step_dispatched"] = True
                bin_yaw = _SORT_BIN_ANGLES.get(color, 0)
                if step_name == "open_gripper":
                    robot.open_gripper(260)
                    if not robot.move_arm_ik(0.0, 14.5, 8.5, pitch=-75.0, pitch_min=-90.0, pitch_max=-30.0, duration_ms=340):
                        robot.set_pwm_servos({6: 0, 5: -10, 4: -60, 3: 82}, duration_ms=340)
                elif step_name == "descend_to_block":
                    if not robot.move_arm_ik(0.0, 16.5, 2.0, pitch=-90.0, pitch_min=-90.0, pitch_max=-45.0, duration_ms=480):
                        robot.set_pwm_servos({6: 0, 5: -42, 4: -45, 3: 75}, duration_ms=480)
                elif step_name == "grip_block":
                    robot.close_gripper(300)
                    robot.set_buzzer("beep", 2100, 90)
                elif step_name == "lift_clear":
                    if not robot.move_arm_ik(0.0, 10.0, 15.0, pitch=-40.0, pitch_min=-90.0, pitch_max=0.0, duration_ms=450):
                        robot.set_pwm_servos({6: 0, 5: 10, 4: -65, 3: 78}, duration_ms=450)
                elif step_name == "slew_to_bin":
                    robot.set_pwm_servos({6: bin_yaw, 5: -20, 4: -58, 3: 76}, duration_ms=560)
                elif step_name == "release_in_bin":
                    robot.open_gripper(280)
                    robot.set_buzzer("victory", 2600, 160)
                    st["counts"][color] = st["counts"].get(color, 0) + 1
                    robot.log(f"Sorted {color.upper()} block into bin! Totals: {st['counts']}")
                elif step_name == "return_home":
                    _move_tabletop_observe(robot, duration_ms=520)

            if now - st["sort_step_ts"] >= step_dur:
                st["sort_idx"] += 1
                st["sort_step_ts"] = now
                st["step_dispatched"] = False
                if st["sort_idx"] >= len(_SORT_PHASES):
                    st["active_color"] = None
                    st["sort_idx"] = 0
                    st["phase"] = "scanning"

    current_step_name = (
        _SORT_PHASES[st["sort_idx"]][0]
        if st["active_color"] is not None and st["sort_idx"] < len(_SORT_PHASES)
        else "idle"
    )
    total_sorted = sum(st["counts"].values())

    # 4. Draw Warehouse Vision & Safety Shield Overlay
    if draw is not None:
        for b in blobs:
            c = COLOR_RGB_MAP.get(b["color"], (255, 255, 255))
            active = b["color"] == st["active_color"]
            draw.rectangle([b["x0"], b["y0"], b["x1"], b["y1"]], outline=(255, 255, 255) if active else c, width=3 if active else 2)
            draw.text((b["x0"], max(36, b["y0"] - 14)), f"{b['color'].upper()}", fill=c)

        if st["shield_triggered"]:
            draw.rectangle([90, 175, 550, 245], fill=(146, 64, 14), outline=(253, 224, 71), width=3)
            draw.text((150, 194), "ULTRASONIC SAFETY SHIELD ACTIVE", fill=(254, 249, 195))
            draw.text((170, 216), f"Obstacle at {dist_cm:.1f} cm — Arm Paused", fill=(255, 255, 255))

        fg = (251, 191, 36) if st["shield_triggered"] else (52, 211, 153)
        draw_hud_badge(
            img,
            f"SORTER: {st['phase'].upper()} ({current_step_name}) | R:{st['counts']['red']} G:{st['counts']['green']} B:{st['counts']['blue']}",
            fg=fg,
        )

    robot.set_telemetry({
        "phase": st["phase"],
        "sort_step": current_step_name,
        "active_color": st["active_color"],
        "counts": dict(st["counts"]),
        "total_sorted": total_sorted,
        "shield_triggered": bool(st["shield_triggered"]),
        "shield_cm": st["shield_cm"],
    })
    return img


def m3_teardown(robot: Any) -> None:
    robot.stop_motors()
    robot.home_arm(600)
    robot.set_sonar_rgb(0, 180, 255)
    robot.set_board_rgb(-1, 0, 180, 255)
    robot.log("Smart Color Warehouse stopped cleanly.")


# ---------------------------------------------------------------------------
# Readable Source Code Previews (for Code Editor inspection & cloning)
# ---------------------------------------------------------------------------

_M1_CODE = '''"""Omni-Sensor Patrol & Fetch (Built-in Multi-Sensor Mission)."""
import time

state = {}

def setup(robot, params):
    state["speed"] = int(params.get("speed", 42))
    state["obstacle_cm"] = float(params.get("obstacle_cm", 26.0))
    state["target_color"] = str(params.get("target_color", "red")).lower()
    state["fetched"] = 0
    if not robot.move_arm_ik(0.0, 7.0, 11.0, pitch=-60.0, pitch_min=-90.0, pitch_max=0.0, duration_ms=600):
        robot.set_pwm_servos({1: -65, 3: 85, 4: -80, 5: 20, 6: 0}, duration_ms=600)
    robot.set_buzzer("double", 2100, 120)
    robot.log("Omni-Sensor Patrol & Fetch started")

def step(robot, frame, sensors):
    dist_cm = sensors["distance_cm"]
    batt_v = sensors["battery_v"]

    if batt_v < 7.0:
        robot.stop_motors()
        robot.home_arm(800)
        robot.set_board_rgb(-1, 255, 20, 20)
        robot.set_telemetry({"phase": "battery_safe_park", "obstacle_cm": dist_cm})
        return frame

    r, g, b = distance_to_rgb(dist_cm)
    robot.set_sonar_rgb(r, g, b)
    robot.set_board_rgb(-1, r, g, b)

    if dist_cm < state["obstacle_cm"]:
        robot.set_buzzer("alert", 2400, 120)
        robot.set_velocity(vx=0.55, vy=-0.15, omega=0.45, speed=state["speed"])
        robot.set_telemetry({"phase": "obstacle_avoid", "obstacle_cm": dist_cm})
        return frame

    line_offset, _ = detect_line_offset(frame)
    blobs = detect_color_blobs(frame, colors=(state["target_color"],))
    if blobs and blobs[0]["area"] > 950:
        robot.stop_motors()
        robot.close_gripper(260)
        robot.set_buzzer("victory", 2600, 150)
        state["fetched"] += 1
        robot.set_telemetry({"phase": "target_fetch", "fetched_count": state["fetched"]})
        return frame

    omega = (line_offset or 0.35) * 0.9
    robot.set_velocity(vx=0.0, vy=0.65, omega=omega, speed=state["speed"])
    robot.set_telemetry({"phase": "patrol", "line_offset": line_offset or 0.0, "obstacle_cm": dist_cm})
    return frame

def teardown(robot):
    robot.stop_motors()
    robot.home_arm(600)
'''

_M2_CODE = '''"""Radar Sentinel Sentry (Built-in Multi-Sensor Mission)."""
state = {"angle": -75, "dir": 1, "radar": {}}

def setup(robot, params):
    state["alert_cm"] = float(params.get("alert_distance_cm", 48.0))
    state["standoff_cm"] = float(params.get("standoff_cm", 35.0))
    state["step_deg"] = int(params.get("sweep_step_deg", 10))
    robot.set_pwm_servos({1: 4, 3: 68, 4: -76, 5: 66, 6: -75}, duration_ms=550)
    robot.log("Radar Sentinel Sentry online")

def step(robot, frame, sensors):
    dist_cm = sensors["distance_cm"]
    ang = state["angle"]
    state["radar"][ang] = round(dist_cm, 1)

    blobs = detect_color_blobs(frame, colors=("red", "green", "blue"))
    intruder = dist_cm < state["alert_cm"] or (blobs and blobs[0]["area"] >= 700)

    if intruder:
        robot.set_sonar_rgb(255, 24, 48)
        robot.set_board_rgb(0, 255, 24, 48)
        robot.set_board_rgb(1, 24, 110, 255)
        robot.set_buzzer("alert", 2500, 140)
        vy = max(-0.6, min(0.4, (dist_cm - state["standoff_cm"]) / 30.0))
        robot.set_velocity(0.0, vy, 0.0, speed=38)
    else:
        robot.stop_motors()
        ang += state["dir"] * state["step_deg"]
        if abs(ang) >= 75:
            state["dir"] *= -1
        state["angle"] = max(-75, min(75, ang))
        robot.set_pwm_servos({6: state["angle"]}, duration_ms=130)
        robot.set_sonar_rgb(14, 190, 245)

    points = [{"angle_deg": a, "distance_cm": d, "threat": d < state["alert_cm"]} for a, d in sorted(state["radar"].items())]
    robot.set_telemetry({"phase": "alert_lock" if intruder else "sweeping", "sweep_angle_deg": state["angle"], "radar_points": points})
    return frame

def teardown(robot):
    robot.stop_motors()
    robot.home_arm(600)
'''

_M3_CODE = '''"""Smart Obstacle-Aware Sorter (Built-in Multi-Sensor Mission)."""
state = {"counts": {"red": 0, "green": 0, "blue": 0}, "paused": False}

def setup(robot, params):
    state["shield_cm"] = float(params.get("shield_cm", 15.0))
    robot.stop_motors()
    robot.home_arm(650)
    robot.log("Smart Color Warehouse Sorter initialized")

def step(robot, frame, sensors):
    dist_cm = sensors["distance_cm"]
    if dist_cm < state["shield_cm"]:
        state["paused"] = True
        robot.stop_motors()
        robot.set_sonar_rgb(255, 165, 0)
        robot.set_board_rgb(-1, 255, 165, 0)
        robot.set_buzzer("alert", 2200, 120)
        robot.set_telemetry({"phase": "safety_shield_paused", "shield_triggered": True, "counts": state["counts"]})
        return frame

    state["paused"] = False
    blobs = detect_color_blobs(frame, colors=("red", "green", "blue"))
    if blobs:
        color = blobs[0]["color"]
        robot.move_arm_ik(0.0, 16.5, 2.0, pitch=-45.0, duration_ms=450)
        robot.close_gripper(280)
        robot.set_buzzer("victory", 2600, 150)
        state["counts"][color] += 1
        robot.set_telemetry({"phase": "pick_and_sort", "active_color": color, "counts": state["counts"], "shield_triggered": False})
    else:
        robot.set_telemetry({"phase": "scanning", "shield_triggered": False, "counts": state["counts"]})
    return frame

def teardown(robot):
    robot.stop_motors()
    robot.home_arm(600)
'''


# ---------------------------------------------------------------------------
# Mission 4: Anti-Jitter PID Visual Tracker & Live Tuner (防抖 PID 视觉追踪)
# ---------------------------------------------------------------------------

_M4_STATE: Dict[str, Any] = {}


def m4_setup(robot: Any, params: Dict[str, Any]) -> None:
    _M4_STATE.clear()
    _M4_STATE.update({
        "params": params,
        "ema_x": None,
        "ema_y": None,
        "prev_err_x": 0.0,
        "prev_err_y": 0.0,
        "locked_x": False,
        "locked_y": False,
        "pan_deg": 0.0,
        "tilt_deg": 75.0,
        "last_ts": time.time(),
        "pulse_until": 0.0,
        "pulse_vel": (0.0, 0.0, 0.0, 0),
        "err_hist": [],
        "raw_hist": [],
        "tick": 0,
    })
    robot.stop_motors()
    # Gentle downward-forward tracking pose: pitch = 90 + 35 - 78 - 75 = -28 deg (looks onto desk in front)
    robot.set_pwm_servos({1: -18, 3: 75, 4: -78, 5: 35, 6: 0}, duration_ms=550)
    robot.set_sonar_rgb(26, 115, 232)
    robot.set_board_rgb(-1, 26, 115, 232)
    robot.log(
        "Anti-Jitter PID Tracker ready "
        f"(color={params.get('target_color', 'red')}, Kp={params.get('kp', 0.055)}, "
        f"Kd={params.get('kd', 0.012)}, EMA={params.get('ema_alpha', 0.35)}, "
        f"deadband={params.get('deadband_in_px', 12)}/{params.get('deadband_out_px', 22)}px)"
    )


def m4_step(robot: Any, frame: Any, sensors: Dict[str, Any]) -> Any:
    st = _M4_STATE
    st["tick"] += 1
    now = time.time()
    dt = max(0.02, min(0.25, now - float(st.get("last_ts", now))))
    st["last_ts"] = now

    p = st.get("params") or {}
    if isinstance(sensors.get("params"), dict):
        p = sensors["params"]

    target_color = str(p.get("target_color", "red")).lower()
    kp = max(0.005, min(0.35, float(p.get("kp", 0.055))))
    kd = max(0.0, min(0.15, float(p.get("kd", 0.012))))
    ema_alpha = max(0.05, min(1.0, float(p.get("ema_alpha", 0.35))))
    db_in = max(2.0, min(60.0, float(p.get("deadband_in_px", 12.0))))
    db_out = max(db_in + 2.0, min(90.0, float(p.get("deadband_out_px", 22.0))))
    max_step = max(0.3, min(12.0, float(p.get("max_step_deg", 2.0))))
    servo_dur = int(max(30, min(180, float(p.get("servo_duration_ms", 65)))))
    enable_wheel = bool(p.get("enable_wheel", False))
    min_duty = int(max(18, min(65, float(p.get("min_motor_duty", 32)))))
    chassis_db = max(10.0, min(90.0, float(p.get("chassis_deadband_px", 28.0))))

    dist_cm = float(sensors.get("distance_cm", 50.0))
    batt_v = float(sensors.get("battery_v", 8.0))

    img = ensure_pil_rgb(frame)
    w, h = img.size if (img is not None and Image is not None) else (640, 480)
    cx_ref, cy_ref = w * 0.5, h * 0.5

    if batt_v < BATTERY_LOW_V:
        robot.stop_motors()
        robot.set_sonar_rgb(234, 67, 53)
        robot.set_telemetry({
            "phase": "low_battery_guard",
            "target_found": False,
            "locked": False,
            "battery_v": round(batt_v, 2),
        })
        if img is not None and ImageDraw is not None:
            draw_hud_badge(img, f"PID TRACKER | LOW BATTERY {batt_v:.2f}V", (234, 67, 53))
        return img

    blobs = detect_color_blobs(frame, colors=[target_color])
    target = blobs[0] if blobs else None

    raw_err_x = 0.0
    raw_err_y = 0.0
    filt_err_x = 0.0
    filt_err_y = 0.0
    delta_pan = 0.0
    delta_tilt = 0.0
    phase = "searching"
    wheel_action = "idle"

    if target is not None:
        raw_x = float(target["cx"])
        raw_y = float(target["cy"])
        raw_err_x = raw_x - cx_ref
        raw_err_y = raw_y - cy_ref

        # 1. EMA low-pass filter on centroid to kill 1-3 px sensor shimmer
        if st["ema_x"] is None:
            st["ema_x"], st["ema_y"] = raw_x, raw_y
        else:
            st["ema_x"] = ema_alpha * raw_x + (1.0 - ema_alpha) * st["ema_x"]
            st["ema_y"] = ema_alpha * raw_y + (1.0 - ema_alpha) * st["ema_y"]

        filt_err_x = st["ema_x"] - cx_ref
        filt_err_y = st["ema_y"] - cy_ref

        # 2. Hysteresis deadband (prevents boundary chatter)
        if st["locked_x"]:
            if abs(filt_err_x) > db_out:
                st["locked_x"] = False
        elif abs(filt_err_x) < db_in:
            st["locked_x"] = True

        if st["locked_y"]:
            if abs(filt_err_y) > db_out:
                st["locked_y"] = False
        elif abs(filt_err_y) < db_in:
            st["locked_y"] = True

        # 3. Pure PD (Ki = 0 because servo position accumulates delta!) + slew-rate clamp
        d_err_x = (filt_err_x - st["prev_err_x"]) / dt
        d_err_y = (filt_err_y - st["prev_err_y"]) / dt
        st["prev_err_x"] = filt_err_x
        st["prev_err_y"] = filt_err_y

        if not st["locked_x"]:
            # Target right of center (err_x > 0) -> increase deg6 (pulse6 < 1500 -> pan right)
            cmd_x = +(kp * filt_err_x + kd * d_err_x)
            delta_pan = max(-max_step, min(max_step, cmd_x))
            st["pan_deg"] = max(-85.0, min(85.0, st["pan_deg"] + delta_pan))

        if not st["locked_y"]:
            # Target below center (err_y > 0) -> increase deg3 (pulse3 decreases -> pitch down)
            cmd_y = +(kp * 0.75 * filt_err_y + kd * 0.75 * d_err_y)
            delta_tilt = max(-max_step, min(max_step, cmd_y))
            st["tilt_deg"] = max(25.0, min(88.0, st["tilt_deg"] + delta_tilt))

        # 4. Smooth interpolated servo update (50-80ms instead of stock 20ms step shock)
        if abs(delta_pan) >= 0.15 or abs(delta_tilt) >= 0.15:
            robot.set_pwm_servos(
                {6: round(st["pan_deg"], 1), 3: round(st["tilt_deg"], 1)},
                duration_ms=servo_dur,
            )

        locked_both = st["locked_x"] and st["locked_y"]
        phase = "locked_stable" if locked_both else "tracking_smooth"

        # 5. Optional Mecanum chassis follow with hard deadband + stiction pulse-jog
        if enable_wheel:
            if dist_cm < 18.0:
                robot.stop_motors()
                wheel_action = "sonar_brake"
            elif abs(filt_err_x) < chassis_db:
                robot.stop_motors()
                st["pulse_until"] = 0.0
                wheel_action = "deadband_zero"
            else:
                turn_mag = min(70.0, abs(filt_err_x) * 0.25)
                omega_sign = 1.0 if filt_err_x > 0 else -1.0
                if turn_mag < min_duty:
                    # Stiction pulse-jog: brief burst at min_duty then stop
                    if now >= st["pulse_until"]:
                        robot.set_velocity(0.0, 0.0, omega_sign * 0.6, min_duty)
                        st["pulse_until"] = now + 0.08
                        wheel_action = "pulse_jog"
                    else:
                        robot.stop_motors()
                        wheel_action = "pulse_rest"
                else:
                    robot.set_velocity(0.0, 0.25, omega_sign * 0.55, int(turn_mag))
                    wheel_action = "proportional_follow"
        else:
            robot.stop_motors()

        if locked_both:
            robot.set_sonar_rgb(24, 128, 56)
            robot.set_board_rgb(-1, 24, 128, 56)
        else:
            robot.set_sonar_rgb(26, 115, 232)
            robot.set_board_rgb(-1, 26, 115, 232)

        # Rolling RMS jitter metric (raw vs filtered)
        err_hist = st["err_hist"]
        raw_hist = st["raw_hist"]
        err_hist.append(filt_err_x)
        raw_hist.append(raw_err_x)
        if len(err_hist) > 24:
            err_hist.pop(0)
            raw_hist.pop(0)
    else:
        st["ema_x"] = None
        st["ema_y"] = None
        st["locked_x"] = False
        st["locked_y"] = False
        robot.stop_motors()
        # Gentle idle scan looking down onto tabletop
        sweep = 38.0 * math.sin(st["tick"] * 0.12)
        st["pan_deg"] = sweep
        robot.set_pwm_servos({6: round(sweep, 1), 3: 75.0}, duration_ms=110)
        robot.set_sonar_rgb(138, 180, 248)

    def _rms(vals: List[float]) -> float:
        if not vals:
            return 0.0
        return round(math.sqrt(sum(v * v for v in vals) / len(vals)), 2)

    if img is not None and ImageDraw is not None:
        draw = ImageDraw.Draw(img)
        # Draw inner (lock) and outer (unlock) hysteresis deadband boxes
        c_in = (52, 168, 83) if (st["locked_x"] and st["locked_y"]) else (26, 115, 232)
        draw.rectangle(
            [cx_ref - db_out, cy_ref - db_out, cx_ref + db_out, cy_ref + db_out],
            outline=(154, 160, 166),
            width=1,
        )
        draw.rectangle(
            [cx_ref - db_in, cy_ref - db_in, cx_ref + db_in, cy_ref + db_in],
            outline=c_in,
            width=2,
        )
        draw.line([(cx_ref - 10, cy_ref), (cx_ref + 10, cy_ref)], fill=c_in, width=1)
        draw.line([(cx_ref, cy_ref - 10), (cx_ref, cy_ref + 10)], fill=c_in, width=1)

        if target is not None and st["ema_x"] is not None and st["ema_y"] is not None:
            draw.rectangle([target["x0"], target["y0"], target["x1"], target["y1"]], outline=(251, 188, 4), width=2)
            # Raw centroid (hollow dot) vs EMA filtered centroid (solid crosshair)
            draw.ellipse([target["cx"] - 4, target["cy"] - 4, target["cx"] + 4, target["cy"] + 4], outline=(234, 67, 53), width=2)
            ex, ey = int(st["ema_x"]), int(st["ema_y"])
            draw.ellipse([ex - 5, ey - 5, ex + 5, ey + 5], fill=(52, 168, 83), outline=(255, 255, 255), width=1)

        label = (
            f"ANTI-JITTER PID | {phase.upper()} | err={filt_err_x:+.1f}px "
            f"| Kp={kp:.3f} Kd={kd:.3f} | db={int(db_in)}/{int(db_out)}px"
        )
        draw_hud_badge(img, label, c_in)

    robot.set_telemetry({
        "phase": phase,
        "target_color": target_color,
        "target_found": target is not None,
        "locked": bool(st["locked_x"] and st["locked_y"]),
        "raw_err_x": round(raw_err_x, 1),
        "raw_err_y": round(raw_err_y, 1),
        "filtered_err_x": round(filt_err_x, 1),
        "filtered_err_y": round(filt_err_y, 1),
        "delta_pan_deg": round(delta_pan, 2),
        "delta_tilt_deg": round(delta_tilt, 2),
        "pan_deg": round(st["pan_deg"], 1),
        "tilt_deg": round(st["tilt_deg"], 1),
        "raw_rms_px": _rms(st["raw_hist"]),
        "filtered_rms_px": _rms(st["err_hist"]),
        "wheel_action": wheel_action,
        "distance_cm": round(dist_cm, 1),
        "active_params": {
            "kp": kp,
            "kd": kd,
            "ema_alpha": ema_alpha,
            "deadband_in_px": db_in,
            "deadband_out_px": db_out,
            "max_step_deg": max_step,
            "servo_duration_ms": servo_dur,
            "enable_wheel": enable_wheel,
            "min_motor_duty": min_duty,
        },
    })
    return img


def m4_teardown(robot: Any) -> None:
    robot.stop_motors()
    robot.home_arm(550)
    robot.set_sonar_rgb(26, 115, 232)
    robot.set_board_rgb(-1, 26, 115, 232)
    robot.log("Anti-Jitter PID Tracker stopped.")


_M4_CODE = '''# Built-in Mission: Anti-Jitter PID Visual Tracker (防抖 PID 视觉追踪)
# Fixes stock MasterPi jitter via EMA low-pass filter + hysteresis deadband
# + pure PD (Ki=0, avoiding double integration) + slew-rate clamp + 65ms smooth duration.

state = {"ema_x": None, "ema_y": None, "prev_ex": 0.0, "locked": False, "pan": 0.0, "tilt": 75.0}

def setup(robot, params):
    state["params"] = params
    robot.set_pwm_servos({1: -18, 3: 75, 4: -78, 5: 35, 6: 0}, 550)
    robot.log("Anti-Jitter PID Tracker started")

def step(robot, frame, sensors):
    p = sensors.get("params") or state["params"]
    blobs = detect_color_blobs(frame, colors=[p.get("target_color", "red")])
    if not blobs:
        robot.stop_motors()
        return frame
    b = blobs[0]
    alpha = float(p.get("ema_alpha", 0.35))
    state["ema_x"] = b["cx"] if state["ema_x"] is None else alpha * b["cx"] + (1 - alpha) * state["ema_x"]
    ex = state["ema_x"] - 320.0
    db_in, db_out = float(p.get("deadband_in_px", 12)), float(p.get("deadband_out_px", 22))
    if state["locked"] and abs(ex) > db_out:
        state["locked"] = False
    elif not state["locked"] and abs(ex) < db_in:
        state["locked"] = True
    if not state["locked"]:
        kp, kd = float(p.get("kp", 0.055)), float(p.get("kd", 0.012))
        max_step = float(p.get("max_step_deg", 2.0))
        delta = max(-max_step, min(max_step, -(kp * ex + kd * (ex - state["prev_ex"]) * 12.0)))
        state["pan"] = max(-85.0, min(85.0, state["pan"] + delta))
        robot.set_pwm_servos({6: round(state["pan"], 1)}, int(p.get("servo_duration_ms", 65)))
    state["prev_ex"] = ex
    robot.set_telemetry({"phase": "locked_stable" if state["locked"] else "tracking_smooth", "filtered_err_x": round(ex, 1)})
    return frame

def teardown(robot):
    robot.stop_motors()
    robot.home_arm(550)
'''


# ===========================================================================
# MISSION 5: RL Self-Grasper (Tabular Q-Learning Visual Grasp Learner)
# ===========================================================================

# Official MasterPi ArmIK Cartesian grasp grid (derived from Hiwonder VisualPatrol & ColorSorting):
#   Observation: (0, 7, 11) pitch=-60 deg (looks cleanly DOWN at tabletop right in front of chassis!)
#   Grasp grid:  5 horizontal X positions x 2 reach Y distances around ColorSorting's (0, 16.5, 2)
# Verified MasterPi 4B direct-servo FK chain (pulse = 1500 - deg*1000/90, pitch = 90 + deg5 + deg4 - deg3):
#   OBS   : {3: +85, 4: -80, 5: +20} -> p3=556, p4=2389, p5=1278 -> pitch=-55 deg (camera ray hits y=16.5 cm!)
#   HOVER : {3: +82, 4: -60, 5: -10} -> p3=589, p4=2167, p5=1611 -> pitch=-62 deg, tip=(14.1, 6.9)
#   NEAR  : {3: +78, 4: -62, 5: -28} -> p3=633, p4=2189, p5=1811 -> pitch=-78 deg, tip=(14.0, 2.3)
#   FAR   : {3: +75, 4: -45, 5: -42} -> p3=667, p4=2000, p5=1967 -> pitch=-72 deg, tip=(16.7, 1.9)
#   LIFT  : {3: +78, 4: -65, 5: +10} -> p3=633, p4=2222, p5=1389 -> pitch=-43 deg, tip=(13.2, 11.0)
_RL_X_ACTIONS: Tuple[float, ...] = (-6.0, -3.0, 0.0, 3.0, 6.0)
_RL_Y_ACTIONS: Tuple[float, ...] = (14.5, 17.5)
_RL_PAN_FALLBACK: Tuple[int, ...] = (-24, -12, 0, 12, 24)
_RL_REACH_FALLBACK: Tuple[Dict[int, int], ...] = (
    {3: 78, 4: -62, 5: -28},  # Reach 0: Near tabletop (y~14.0cm, z~2.3cm, pitch=-78 deg)
    {3: 75, 4: -45, 5: -42},  # Reach 1: Mid-Far tabletop (y~16.7cm, z~1.9cm, pitch=-72 deg)
)
_RL_NUM_ACTIONS: int = len(_RL_X_ACTIONS) * len(_RL_Y_ACTIONS)
_RL_OBS_FALLBACK: Dict[int, int] = dict(_TABLETOP_OBS_FALLBACK)
_RL_GRIP_OPEN_DEG: int = -65   # ~2222 us on MasterPi 4B (wide open without stalling; max is 2500 us at -90 deg)
_RL_GRIP_CLOSE_DEG: int = 4    # ~1456 us on MasterPi 4B (closed)
_RL_QTABLE_PATH: Path = Path(__file__).resolve().parent / "custom_programs" / "rl_grasp_qtable.json"

_M5_STATE: Dict[str, Any] = {}


def _rl_load_qtable() -> Dict[str, Any]:
    try:
        if _RL_QTABLE_PATH.exists():
            data = json.loads(_RL_QTABLE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("q"), dict):
                return data
    except Exception:
        pass
    return {"q": {}, "episode": 0, "success_count": 0, "touch_count": 0}


def _rl_save_qtable(st: Dict[str, Any]) -> None:
    try:
        _RL_QTABLE_PATH.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "q": st["q"],
            "episode": st["episode"],
            "success_count": st["success_count"],
            "touch_count": st["touch_count"],
        }
        _RL_QTABLE_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except Exception:
        pass


def _rl_discretize_state(cx: float, cy: float, w: float, h: float) -> Tuple[str, int, int]:
    xr = cx / max(1.0, w)
    yr = cy / max(1.0, h)
    if xr < 0.28:
        xb = 0
    elif xr < 0.43:
        xb = 1
    elif xr < 0.57:
        xb = 2
    elif xr < 0.72:
        xb = 3
    else:
        xb = 4
    yb = 0 if yr < 0.56 else 1
    return (f"x{xb}_y{yb}", xb, yb)


def _rl_action_to_target(action_idx: int) -> Tuple[int, int, float, float, int]:
    reach_idx = (action_idx // len(_RL_X_ACTIONS)) % len(_RL_Y_ACTIONS)
    pan_idx = action_idx % len(_RL_X_ACTIONS)
    tx = _RL_X_ACTIONS[pan_idx]
    ty = _RL_Y_ACTIONS[reach_idx]
    pan_deg = _RL_PAN_FALLBACK[pan_idx]
    return (pan_idx, reach_idx, tx, ty, pan_deg)


def _rl_move_observe(robot: Any, duration_ms: int = 700, obs_pitch: float = -60.0) -> bool:
    """Move arm to downward-looking tabletop observation pose (ArmIK primary, FK-verified fallback)."""
    return _move_tabletop_observe(robot, duration_ms=duration_ms, obs_pitch=obs_pitch, grip_deg=_RL_GRIP_OPEN_DEG)


def _rl_move_hover(robot: Any, tx: float, ty: float, pan_deg: int, duration_ms: int = 520) -> None:
    robot.set_pwm_servos({1: _RL_GRIP_OPEN_DEG}, duration_ms=300)
    ok = robot.move_arm_ik(tx, ty, 8.5, pitch=-75.0, pitch_min=-90.0, pitch_max=-30.0, duration_ms=duration_ms)
    if not ok:
        robot.set_pwm_servos({1: _RL_GRIP_OPEN_DEG, 3: 82, 4: -60, 5: -10, 6: pan_deg}, duration_ms=duration_ms)


def _rl_move_lower(robot: Any, tx: float, ty: float, reach_idx: int, pan_deg: int, duration_ms: int = 560) -> None:
    ok = robot.move_arm_ik(tx, ty, 2.0, pitch=-90.0, pitch_min=-90.0, pitch_max=-45.0, duration_ms=duration_ms)
    if not ok:
        pose = dict(_RL_REACH_FALLBACK[reach_idx])
        pose[1] = _RL_GRIP_OPEN_DEG
        pose[6] = pan_deg
        robot.set_pwm_servos(pose, duration_ms=duration_ms)


def _rl_move_lift(robot: Any, tx: float, pan_deg: int, duration_ms: int = 560) -> None:
    ok = robot.move_arm_ik(tx * 0.5, 10.0, 15.0, pitch=-40.0, pitch_min=-90.0, pitch_max=0.0, duration_ms=duration_ms)
    if not ok:
        robot.set_pwm_servos({1: _RL_GRIP_CLOSE_DEG, 3: 78, 4: -65, 5: 10, 6: pan_deg}, duration_ms=duration_ms)


def m5_setup(robot: Any, params: Dict[str, Any]) -> None:
    saved = _rl_load_qtable()
    if bool(params.get("reset_qtable", False)):
        saved = {"q": {}, "episode": 0, "success_count": 0, "touch_count": 0}
        _rl_save_qtable(saved)

    obs_pitch = max(-80.0, min(-25.0, float(params.get("obs_pitch", -60.0))))
    _M5_STATE.clear()
    _M5_STATE.update({
        "target_color": str(params.get("target_color", "red")).lower(),
        "learning_rate": float(params.get("learning_rate", 0.45)),
        "epsilon": float(params.get("epsilon", 0.60)),
        "epsilon_min": float(params.get("epsilon_min", 0.12)),
        "epsilon_decay": float(params.get("epsilon_decay", 0.92)),
        "obs_pitch": obs_pitch,
        "q": saved.get("q", {}),
        "episode": int(saved.get("episode", 0)),
        "success_count": int(saved.get("success_count", 0)),
        "touch_count": int(saved.get("touch_count", 0)),
        "phase": "observe",
        "phase_ts": time.time(),
        "cur_state": None,
        "cur_xb": 2,
        "cur_yb": 1,
        "cur_action": 0,
        "before_blob": None,
        "last_reward": 0.0,
        "last_outcome": "ready",
        "reward_history": [],
        "used_ik": False,
        "tick": 0,
    })
    robot.stop_motors()
    used_ik = _rl_move_observe(robot, duration_ms=700, obs_pitch=obs_pitch)
    _M5_STATE["used_ik"] = used_ik
    robot.set_sonar_rgb(26, 115, 232)
    robot.set_board_rgb(-1, 26, 115, 232)
    robot.set_buzzer("beep", 2000, 100)
    pose_src = f"ArmIK (0,7,11) pitch={obs_pitch:.0f}°" if used_ik else "FK 直驱俯视桌面 (-55°)"
    robot.log(
        f"RL 自学抓取已启动 ({pose_src}, 颜色={_M5_STATE['target_color']}, "
        f"已有训练={_M5_STATE['episode']} 轮, α={_M5_STATE['learning_rate']:.2f}, ε={_M5_STATE['epsilon']:.2f})"
    )


def _rl_update_q(st: Dict[str, Any], s_key: str, action: int, reward: float) -> None:
    q_table: Dict[str, List[float]] = st["q"]
    if s_key not in q_table or len(q_table[s_key]) != _RL_NUM_ACTIONS:
        q_table[s_key] = [0.0] * _RL_NUM_ACTIONS
    alpha = max(0.05, min(0.95, float(st["learning_rate"])))
    row = q_table[s_key]
    row[action] = round(row[action] + alpha * (reward - row[action]), 3)

    if reward > 0:
        pan_idx = action % len(_RL_X_ACTIONS)
        reach_idx = action // len(_RL_X_ACTIONS)
        for dp in (-1, 1):
            np_idx = pan_idx + dp
            if 0 <= np_idx < len(_RL_X_ACTIONS):
                nb = reach_idx * len(_RL_X_ACTIONS) + np_idx
                row[nb] = round(row[nb] + 0.25 * alpha * (reward - row[nb]), 3)

    st["episode"] += 1
    st["last_reward"] = reward
    st["reward_history"] = (st["reward_history"] + [reward])[-20:]
    st["epsilon"] = max(float(st["epsilon_min"]), round(float(st["epsilon"]) * float(st["epsilon_decay"]), 3))
    _rl_save_qtable(st)


def m5_step(robot: Any, frame: Any, sensors: Dict[str, Any]) -> Any:
    st = _M5_STATE
    st["tick"] += 1
    now = time.time()

    live_p = sensors.get("params") or {}
    if isinstance(live_p, dict):
        if "target_color" in live_p:
            st["target_color"] = str(live_p["target_color"]).lower()
        if "learning_rate" in live_p:
            st["learning_rate"] = max(0.05, min(0.95, float(live_p["learning_rate"])))
        if "epsilon" in live_p:
            req_eps = max(0.05, min(0.95, float(live_p["epsilon"])))
            if abs(req_eps - float(st.get("_last_param_eps", req_eps))) > 0.02:
                st["epsilon"] = req_eps
            st["_last_param_eps"] = req_eps
        if "obs_pitch" in live_p:
            new_pitch = max(-80.0, min(-25.0, float(live_p["obs_pitch"])))
            if abs(new_pitch - float(st.get("obs_pitch", -60.0))) >= 1.0:
                st["obs_pitch"] = new_pitch
                if st.get("phase") == "observe":
                    _rl_move_observe(robot, duration_ms=450, obs_pitch=new_pitch)
        if bool(live_p.get("reset_qtable", False)) and not st.get("_did_reset", False):
            st["q"] = {}
            st["episode"] = 0
            st["success_count"] = 0
            st["touch_count"] = 0
            st["reward_history"] = []
            st["_did_reset"] = True
            _rl_save_qtable(st)
            robot.log("Q-Table 已清空，从零开始重新自学抓取！")
        elif not bool(live_p.get("reset_qtable", False)):
            st["_did_reset"] = False

    img = ensure_pil_rgb(frame)
    draw = ImageDraw.Draw(img) if (ImageDraw is not None and img is not None) else None
    w, h = img.size if (img is not None and Image is not None) else (640, 480)

    blobs = detect_color_blobs(img, colors=[st["target_color"]], min_pixels=10)
    top_blob = blobs[0] if blobs else None
    phase = st["phase"]
    elapsed = now - st["phase_ts"]

    if phase == "observe":
        if elapsed >= 0.75:
            if top_blob is None:
                robot.set_sonar_rgb(56, 189, 248)
                st["last_outcome"] = "waiting_block"
            else:
                s_key, xb, yb = _rl_discretize_state(top_blob["cx"], top_blob["cy"], w, h)
                q_table: Dict[str, List[float]] = st["q"]
                if s_key not in q_table or len(q_table[s_key]) != _RL_NUM_ACTIONS:
                    q_table[s_key] = [0.0] * _RL_NUM_ACTIONS
                row = q_table[s_key]

                if random.random() < float(st["epsilon"]):
                    action = random.randrange(_RL_NUM_ACTIONS)
                    policy = "explore"
                else:
                    best_q = max(row)
                    best_actions = [i for i, v in enumerate(row) if v >= best_q - 1e-6]
                    action = random.choice(best_actions)
                    policy = "exploit"

                pan_idx, reach_idx, tx, ty, pan_deg = _rl_action_to_target(action)
                st["cur_state"] = s_key
                st["cur_xb"] = xb
                st["cur_yb"] = yb
                st["cur_action"] = action
                st["before_blob"] = dict(top_blob)
                st["policy_mode"] = policy

                _rl_move_hover(robot, tx, ty, pan_deg, duration_ms=520)
                robot.set_sonar_rgb(26, 115, 232)
                robot.log(
                    f"EP#{st['episode'] + 1} [{policy}] 状态={s_key} → 尝试动作 a={action} "
                    f"(桌面 X={tx:+.0f}cm, Y={ty:.1f}cm)"
                )
                st["phase"] = "lower"
                st["phase_ts"] = now

    elif phase == "lower":
        if elapsed >= 0.58:
            _, reach_idx, tx, ty, pan_deg = _rl_action_to_target(st["cur_action"])
            _rl_move_lower(robot, tx, ty, reach_idx, pan_deg, duration_ms=560)
            st["phase"] = "grip"
            st["phase_ts"] = now

    elif phase == "grip":
        if elapsed >= 0.65:
            robot.set_pwm_servos({1: _RL_GRIP_CLOSE_DEG}, duration_ms=350)
            st["phase"] = "lift_check"
            st["phase_ts"] = now

    elif phase == "lift_check":
        if elapsed >= 0.48:
            _, _, tx, _, pan_deg = _rl_action_to_target(st["cur_action"])
            _rl_move_lift(robot, tx, pan_deg, duration_ms=560)
            st["phase"] = "evaluate_lift"
            st["phase_ts"] = now

    elif phase == "evaluate_lift":
        if elapsed >= 0.72:
            before = st.get("before_blob") or {"area": 40, "cx": w * 0.5, "cy": h * 0.5}
            pan_idx, reach_idx, _, _, _ = _rl_action_to_target(st["cur_action"])
            in_gripper_view = (
                top_blob is not None
                and top_blob["area"] >= max(30, int(before["area"] * 0.45))
                and (w * 0.22 <= top_blob["cx"] <= w * 0.78)
            )
            if getattr(robot.hal, "mode", "") == "simulator":
                target_pan_idx = max(0, min(len(_RL_X_ACTIONS) - 1, st["cur_xb"]))
                target_reach_idx = 0 if st["cur_yb"] == 1 else 1
                in_gripper_view = (pan_idx == target_pan_idx) and (reach_idx == target_reach_idx)

            if in_gripper_view:
                st["success_count"] += 1
                st["last_outcome"] = "grasp_success"
                _rl_update_q(st, st["cur_state"], st["cur_action"], +10.0)
                robot.set_sonar_rgb(24, 128, 56)
                robot.set_board_rgb(-1, 24, 128, 56)
                robot.set_buzzer("victory", 2500, 140)
                robot.log(
                    f"抓取成功！EP#{st['episode']} Reward=+10.0 | 总成功 {st['success_count']}/{st['episode']} "
                    f"(ε={st['epsilon']:.2f})"
                )
                st["phase"] = "release"
                st["phase_ts"] = now
            else:
                _rl_move_observe(robot, duration_ms=600, obs_pitch=st.get("obs_pitch", -60.0))
                st["phase"] = "recheck_desk"
                st["phase_ts"] = now

    elif phase == "release":
        if elapsed >= 0.45:
            _, reach_idx, tx, ty, pan_deg = _rl_action_to_target(st["cur_action"])
            _rl_move_lower(robot, tx, ty, reach_idx, pan_deg, duration_ms=480)
            robot.set_pwm_servos({1: _RL_GRIP_OPEN_DEG}, duration_ms=320)
            st["phase"] = "return_home"
            st["phase_ts"] = now

    elif phase == "return_home":
        if elapsed >= 0.60:
            _rl_move_observe(robot, duration_ms=600, obs_pitch=st.get("obs_pitch", -60.0))
            st["phase"] = "observe"
            st["phase_ts"] = now

    elif phase == "recheck_desk":
        if elapsed >= 0.75:
            before = st.get("before_blob") or {"cx": w * 0.5, "cy": h * 0.5}
            pan_idx, _, _, _, _ = _rl_action_to_target(st["cur_action"])
            touched = False
            if getattr(robot.hal, "mode", "") == "simulator":
                touched = abs(pan_idx - st["cur_xb"]) <= 1
            elif top_blob is None:
                touched = True
            else:
                shift = math.hypot(top_blob["cx"] - before["cx"], top_blob["cy"] - before["cy"])
                touched = shift >= 24.0

            if touched:
                st["touch_count"] += 1
                st["last_outcome"] = "touched_block"
                _rl_update_q(st, st["cur_state"], st["cur_action"], +2.5)
                robot.set_sonar_rgb(245, 158, 11)
                robot.set_board_rgb(-1, 245, 158, 11)
                robot.set_buzzer("beep", 1900, 90)
                robot.log(f"碰触目标！EP#{st['episode']} Reward=+2.5 (很接近了，继续优化 Q 表)")
            else:
                st["last_outcome"] = "missed"
                _rl_update_q(st, st["cur_state"], st["cur_action"], -1.5)
                robot.set_sonar_rgb(217, 48, 37)
                robot.set_board_rgb(-1, 217, 48, 37)
                robot.set_buzzer("alert", 1500, 90)
                robot.log(f"未命中 EP#{st['episode']} Reward=-1.5 (已更新 Q 表避开该偏移)")

            st["phase"] = "observe"
            st["phase_ts"] = now

    if draw is not None:
        if top_blob is not None:
            draw.rectangle(
                [int(top_blob["x0"]), int(top_blob["y0"]), int(top_blob["x1"]), int(top_blob["y1"])],
                outline=(52, 168, 83),
                width=3,
            )
        ep = st["episode"]
        sr = (st["success_count"] / ep * 100.0) if ep > 0 else 0.0
        hud = f"RL GRASP | EP#{ep} | HIT:{st['success_count']} ({sr:.0f}%) | R={st['last_reward']:+.1f} | eps={st['epsilon']:.2f}"
        badge_rgb = (24, 128, 56) if st["last_outcome"] == "grasp_success" else (26, 115, 232)
        draw_hud_badge(img, hud, badge_rgb)

    ep = st["episode"]
    cur_s = st.get("cur_state") or "x2_y1"
    cur_row = st["q"].get(cur_s, [0.0] * _RL_NUM_ACTIONS)
    best_a = int(max(range(_RL_NUM_ACTIONS), key=lambda i: cur_row[i])) if cur_row else 0
    robot.set_telemetry({
        "phase": st["phase"],
        "episode": ep,
        "success_count": st["success_count"],
        "touch_count": st["touch_count"],
        "success_rate_pct": round((st["success_count"] / ep * 100.0), 1) if ep > 0 else 0.0,
        "epsilon": round(float(st["epsilon"]), 3),
        "learning_rate": round(float(st["learning_rate"]), 2),
        "obs_pitch": round(float(st.get("obs_pitch", -60.0)), 1),
        "used_ik": bool(st.get("used_ik", False)),
        "last_reward": st["last_reward"],
        "last_outcome": st["last_outcome"],
        "current_state": cur_s,
        "best_action": best_a,
        "best_q": round(float(cur_row[best_a]), 2) if cur_row else 0.0,
        "reward_history": st["reward_history"][-12:],
    })
    return img


def m5_teardown(robot: Any) -> None:
    robot.stop_motors()
    _rl_move_observe(robot, duration_ms=600, obs_pitch=_M5_STATE.get("obs_pitch", -60.0))
    robot.set_sonar_rgb(26, 115, 232)
    robot.log("RL 自学抓取已停止，已保存当前 Q-Table 经验。")


# ===========================================================================
# MISSION 6: RL Neural Policy Runner (PC-Trained Continuous Grasp Policy)
# ===========================================================================

_M6_STATE: Dict[str, Any] = {}


def _m6_move_lower_continuous(robot: Any, tx: float, ty: float, tz: float, duration_ms: int = 560) -> None:
    """Move end-effector to continuous tabletop (tx, ty, tz) via ArmIK with FK-verified fallback."""
    ok = robot.move_arm_ik(tx, ty, tz, pitch=-90.0, pitch_min=-90.0, pitch_max=-45.0, duration_ms=duration_ms)
    if not ok:
        # Interpolate cleanly between verified near (y=14.0) and far (y=16.7) MasterPi 4B poses
        pan_deg = max(-45, min(45, round(math.degrees(math.atan2(tx, max(8.0, ty))))))
        t = max(0.0, min(1.0, (ty - 14.0) / 3.0))
        d3 = round(78.0 + (75.0 - 78.0) * t)
        d4 = round(-62.0 + (-45.0 - (-62.0)) * t)
        d5 = round(-28.0 + (-42.0 - (-28.0)) * t)
        robot.set_pwm_servos({1: _RL_GRIP_OPEN_DEG, 3: d3, 4: d4, 5: d5, 6: pan_deg}, duration_ms=duration_ms)


def _m6_move_mujoco_observe(robot: Any, duration_ms: int = 680) -> Dict[int, int]:
    """Move MasterPi 4B to the exact MuJoCo INIT_TCP downward observe pose (pitch=-55 deg)."""
    from .policy_runtime import MUJOCO_GRIP_MAX_M, MUJOCO_INIT_TCP_M, mujoco_tcp_to_servo_degs

    degs = mujoco_tcp_to_servo_degs(
        MUJOCO_INIT_TCP_M[0],
        MUJOCO_INIT_TCP_M[1],
        MUJOCO_INIT_TCP_M[2],
        MUJOCO_GRIP_MAX_M,
        prefer_pitch_deg=-75.0,
        grip_open_deg=_RL_GRIP_OPEN_DEG,
        grip_close_deg=_RL_GRIP_CLOSE_DEG,
    )
    robot.set_pwm_servos(degs, duration_ms=duration_ms)
    return degs


def m6_setup(robot: Any, params: Dict[str, Any]) -> None:
    from .policy_runtime import (
        DEFAULT_CALIB_PATH,
        DEFAULT_POLICY_PATH,
        MLPPolicyRuntime,
        MUJOCO_GRIP_MAX_M,
        MUJOCO_INIT_TCP_M,
        load_table_calibration,
        solve_masterpi_ik_py,
    )

    model_path = Path(str(params.get("model_path", "") or DEFAULT_POLICY_PATH))
    calib_path = Path(str(params.get("calib_path", "") or DEFAULT_CALIB_PATH))
    obs_pitch = max(-80.0, min(-42.0, float(params.get("obs_pitch", -60.0))))
    dry_run = bool(params.get("dry_run", False))

    policy: Optional[Any] = None
    load_err: Optional[str] = None
    try:
        policy = MLPPolicyRuntime.from_file(model_path)
    except Exception as exc:
        load_err = str(exc)

    is_mujoco_arm = bool(policy is not None and policy.obs_dim == 19 and policy.act_dim == 4)
    init_q = list(solve_masterpi_ik_py(*MUJOCO_INIT_TCP_M, prefer_pitch_deg=-75.0))

    calib = load_table_calibration(calib_path)
    _M6_STATE.clear()
    _M6_STATE.update({
        "target_color": str(params.get("target_color", "red")).lower(),
        "obs_pitch": obs_pitch,
        "dry_run": dry_run,
        "model_path": str(model_path),
        "policy": policy,
        "is_mujoco_arm": is_mujoco_arm,
        "load_error": load_err,
        "calib": calib,
        "phase": "observe",
        "phase_ts": time.time(),
        "prev_act_norm": [0.0, 0.0, 0.0],
        "predicted_xyz": [0.0, 16.0, 2.0],
        "infer_ms": 0.0,
        "before_blob": None,
        "attempts": 0,
        "success_count": 0,
        "last_outcome": "ready" if policy is not None else "no_model",
        "tick": 0,
        # MuJoCo 19->4 closed-loop state
        "mj_tcp": list(MUJOCO_INIT_TCP_M),
        "mj_blk": [0.0, 0.185, 0.0155],
        "mj_q": list(init_q),
        "mj_dq": [0.0, 0.0, 0.0, 0.0],
        "mj_grip": MUJOCO_GRIP_MAX_M,
        "mj_step": 0,
        "mj_hold": 0,
        "mj_pulses": {},
    })

    robot.stop_motors()
    if is_mujoco_arm:
        degs = _m6_move_mujoco_observe(robot, duration_ms=700)
        _M6_STATE["mj_pulses"] = {sid: int(round(1500.0 - float(d) * 1000.0 / 90.0)) for sid, d in degs.items()}
        _M6_STATE["used_ik"] = True
    else:
        used_ik = _move_tabletop_observe(robot, duration_ms=700, obs_pitch=obs_pitch, grip_deg=_RL_GRIP_OPEN_DEG)
        _M6_STATE["used_ik"] = used_ik

    robot.set_sonar_rgb(26, 115, 232)
    robot.set_board_rgb(-1, 26, 115, 232)
    robot.set_buzzer("beep", 2100, 90)
    if policy is not None:
        info = policy.summary()
        mode_lbl = "MuJoCo 3D 闭环笛卡尔 IK (19->4)" if is_mujoco_arm else "桌面单步视觉抓取 (10->3)"
        robot.log(
            f"RL 神经网络策略已加载 [{mode_lbl}] ({info['algo']} dims={info['layer_dims']}, "
            f"dry_run={dry_run}, calibrated={calib.get('calibrated', False)}, 颜色={_M6_STATE['target_color']})"
        )
    else:
        robot.log(
            f"未找到导出权重文件 ({model_path}): {load_err} — 请先导出或上传 policy_weights.json！",
            "warn",
        )


def m6_step(robot: Any, frame: Any, sensors: Dict[str, Any]) -> Any:
    from .policy_runtime import (
        MUJOCO_GRIP_MAX_M,
        MUJOCO_GRIP_MIN_M,
        MUJOCO_INIT_TCP_M,
        MUJOCO_MAX_TCP_DELTA_M,
        MUJOCO_TCP_HIGH_M,
        MUJOCO_TCP_LOW_M,
        build_grasp_obs,
        build_mujoco_arm_obs,
        mujoco_tcp_to_servo_degs,
        pixel_to_table_cm,
        solve_masterpi_ik_py,
        table_cm_to_pixel,
    )

    st = _M6_STATE
    st["tick"] += 1
    now = time.time()

    live_p = sensors.get("params") or {}
    if isinstance(live_p, dict):
        if "target_color" in live_p:
            st["target_color"] = str(live_p["target_color"]).lower()
        if "dry_run" in live_p:
            st["dry_run"] = bool(live_p["dry_run"])
        if "obs_pitch" in live_p and not st.get("is_mujoco_arm"):
            np_val = max(-80.0, min(-42.0, float(live_p["obs_pitch"])))
            if abs(np_val - float(st.get("obs_pitch", -60.0))) >= 1.0:
                st["obs_pitch"] = np_val
                if st.get("phase") == "observe":
                    _move_tabletop_observe(robot, duration_ms=450, obs_pitch=np_val, grip_deg=_RL_GRIP_OPEN_DEG)

    img = ensure_pil_rgb(frame)
    draw = ImageDraw.Draw(img) if (ImageDraw is not None and img is not None) else None
    w, h = img.size if (img is not None and Image is not None) else (640, 480)

    blobs = detect_color_blobs(img, colors=[st["target_color"]], min_pixels=10)
    top_blob = blobs[0] if blobs else None
    policy = st.get("policy")

    if policy is None:
        if draw is not None:
            draw_hud_badge(img, "RL POLICY | NO WEIGHTS (upload policy JSON)", (217, 48, 37))
        robot.set_telemetry({
            "phase": "no_model",
            "model_loaded": False,
            "load_error": st.get("load_error"),
            "attempts": 0,
            "success_count": 0,
            "predicted_xyz": st["predicted_xyz"],
            "infer_ms": 0.0,
            "last_outcome": "no_model",
        })
        return img

    phase = st["phase"]
    elapsed = now - st["phase_ts"]
    is_mujoco_arm = bool(st.get("is_mujoco_arm", False))

    # ------------------------------------------------------------------
    # Branch A: MuJoCo 3D Cartesian-IK Closed-Loop Policy (19-dim -> 4-dim)
    # ------------------------------------------------------------------
    if is_mujoco_arm:
        dist_cm = float(sensors.get("distance_cm", 35.0))
        if phase == "observe":
            if top_blob is not None:
                bx_cm, by_cm = pixel_to_table_cm(top_blob["cx"], top_blob["cy"], calib=st["calib"])
                bx_cm = max(-8.5, min(8.5, float(bx_cm)))
                by_cm = max(14.0, min(22.5, float(by_cm)))
                st["mj_blk"] = [bx_cm / 100.0, by_cm / 100.0, 0.0155]
                st["predicted_xyz"] = [round(bx_cm, 2), round(by_cm, 2), 1.55]

                obs19 = build_mujoco_arm_obs(
                    q_arm_rad=st["mj_q"],
                    dq_arm_rad=st["mj_dq"],
                    grip_m=st["mj_grip"],
                    tcp_xyz_m=st["mj_tcp"],
                    blk_xyz_m=st["mj_blk"],
                    dist_cm=dist_cm,
                )
                _, norm_act, infer_ms = policy.predict(obs19)
                st["infer_ms"] = infer_ms
                st["prev_act_norm"] = norm_act

                # Preview next-step servo pulses for safe verification
                next_tcp = [
                    max(MUJOCO_TCP_LOW_M[i], min(MUJOCO_TCP_HIGH_M[i], st["mj_tcp"][i] + norm_act[i] * MUJOCO_MAX_TCP_DELTA_M))
                    for i in range(3)
                ]
                next_grip = MUJOCO_GRIP_MIN_M + 0.5 * (norm_act[3] + 1.0) * (MUJOCO_GRIP_MAX_M - MUJOCO_GRIP_MIN_M)
                degs = mujoco_tcp_to_servo_degs(
                    next_tcp[0], next_tcp[1], next_tcp[2], next_grip,
                    prefer_pitch_deg=-75.0, grip_open_deg=_RL_GRIP_OPEN_DEG, grip_close_deg=_RL_GRIP_CLOSE_DEG,
                )
                st["mj_pulses"] = {sid: int(round(1500.0 - float(d) * 1000.0 / 90.0)) for sid, d in degs.items()}

                if st["dry_run"]:
                    st["last_outcome"] = "dry_run_mujoco_predict"
                    if elapsed >= 0.9:
                        st["attempts"] += 1
                        st["phase_ts"] = now
                elif elapsed >= 0.75:
                    st["before_blob"] = dict(top_blob)
                    st["mj_tcp"] = list(MUJOCO_INIT_TCP_M)
                    st["mj_q"] = list(solve_masterpi_ik_py(*MUJOCO_INIT_TCP_M, prefer_pitch_deg=-75.0))
                    st["mj_dq"] = [0.0, 0.0, 0.0, 0.0]
                    st["mj_grip"] = MUJOCO_GRIP_MAX_M
                    st["mj_step"] = 0
                    st["mj_hold"] = 0
                    robot.log(
                        f"MuJoCo 3D 策略锁定红块 ({bx_cm:+.2f}, {by_cm:.2f})cm，启动闭环抓举 (infer={infer_ms:.2f}ms)"
                    )
                    st["phase"] = "mujoco_servo"
                    st["phase_ts"] = now
            else:
                st["last_outcome"] = "waiting_block"
                robot.set_sonar_rgb(56, 189, 248)

        elif phase == "mujoco_servo":
            st["mj_step"] += 1
            tcp = st["mj_tcp"]
            blk = st["mj_blk"]
            # Once jaws close around cube height, treat locked cube as carried with TCP so obs stays consistent
            if st["mj_grip"] < 0.014 and math.hypot(tcp[0] - blk[0], tcp[1] - blk[1]) < 0.028 and tcp[2] < 0.032:
                st["mj_pinched"] = True
            if st.get("mj_pinched"):
                blk = [tcp[0], tcp[1], max(0.0155, tcp[2])]
                st["mj_blk"] = blk

            obs19 = build_mujoco_arm_obs(
                q_arm_rad=st["mj_q"],
                dq_arm_rad=st["mj_dq"],
                grip_m=st["mj_grip"],
                tcp_xyz_m=tcp,
                blk_xyz_m=blk,
                dist_cm=dist_cm,
            )
            _, norm_act, infer_ms = policy.predict(obs19)
            st["infer_ms"] = infer_ms
            st["prev_act_norm"] = norm_act

            new_tcp = [
                max(MUJOCO_TCP_LOW_M[i], min(MUJOCO_TCP_HIGH_M[i], tcp[i] + norm_act[i] * MUJOCO_MAX_TCP_DELTA_M))
                for i in range(3)
            ]
            new_grip = MUJOCO_GRIP_MIN_M + 0.5 * (norm_act[3] + 1.0) * (MUJOCO_GRIP_MAX_M - MUJOCO_GRIP_MIN_M)
            new_q = list(solve_masterpi_ik_py(new_tcp[0], new_tcp[1], new_tcp[2], prefer_pitch_deg=-75.0))
            st["mj_dq"] = [(new_q[i] - st["mj_q"][i]) / 0.08 for i in range(4)]
            st["mj_q"] = new_q
            st["mj_tcp"] = new_tcp
            st["mj_grip"] = new_grip
            st["predicted_xyz"] = [round(new_tcp[0] * 100.0, 2), round(new_tcp[1] * 100.0, 2), round(new_tcp[2] * 100.0, 2)]

            degs = mujoco_tcp_to_servo_degs(
                new_tcp[0], new_tcp[1], new_tcp[2], new_grip,
                prefer_pitch_deg=-75.0, grip_open_deg=_RL_GRIP_OPEN_DEG, grip_close_deg=_RL_GRIP_CLOSE_DEG,
            )
            st["mj_pulses"] = {sid: int(round(1500.0 - float(d) * 1000.0 / 90.0)) for sid, d in degs.items()}
            robot.set_pwm_servos(degs, duration_ms=90)

            if st.get("mj_pinched") and new_tcp[2] >= 0.068:
                st["mj_hold"] += 1
            else:
                st["mj_hold"] = max(0, st["mj_hold"] - 1)

            if st["mj_hold"] >= 5 or st["mj_step"] >= 60:
                st["attempts"] += 1
                caught = bool(st["mj_hold"] >= 5)
                if caught:
                    st["success_count"] += 1
                    st["last_outcome"] = "mujoco_lift_complete"
                    robot.set_sonar_rgb(24, 128, 56)
                    robot.set_board_rgb(-1, 24, 128, 56)
                    robot.set_buzzer("victory", 2600, 140)
                    robot.log(
                        f"MuJoCo 3D 闭环抓举完成！({st['mj_step']} 步, z={new_tcp[2]*100:.1f}cm, "
                        f"{st['success_count']}/{st['attempts']})"
                    )
                else:
                    st["last_outcome"] = "mujoco_episode_timeout"
                    robot.set_sonar_rgb(245, 158, 11)
                    robot.log(f"MuJoCo 3D 回合结束 ({st['mj_step']} 步, z={new_tcp[2]*100:.1f}cm)，返回观察位")
                st["mj_pinched"] = False
                st["phase"] = "mujoco_release"
                st["phase_ts"] = now

        elif phase == "mujoco_release":
            if elapsed >= 0.65:
                # Gently lower slightly and open jaws, then return to downward observe
                tcp = st["mj_tcp"]
                degs = mujoco_tcp_to_servo_degs(
                    tcp[0], tcp[1], 0.030, MUJOCO_GRIP_MAX_M,
                    prefer_pitch_deg=-75.0, grip_open_deg=_RL_GRIP_OPEN_DEG, grip_close_deg=_RL_GRIP_CLOSE_DEG,
                )
                robot.set_pwm_servos(degs, duration_ms=480)
                st["phase"] = "mujoco_return"
                st["phase_ts"] = now

        elif phase == "mujoco_return":
            if elapsed >= 0.60:
                _m6_move_mujoco_observe(robot, duration_ms=650)
                st["mj_tcp"] = list(MUJOCO_INIT_TCP_M)
                st["mj_q"] = list(solve_masterpi_ik_py(*MUJOCO_INIT_TCP_M, prefer_pitch_deg=-75.0))
                st["mj_dq"] = [0.0, 0.0, 0.0, 0.0]
                st["mj_grip"] = MUJOCO_GRIP_MAX_M
                st["phase"] = "observe"
                st["phase_ts"] = now

    # ------------------------------------------------------------------
    # Branch B: Plan A One-Shot Tabletop Visual Grasp Policy (10-dim -> 3-dim)
    # ------------------------------------------------------------------
    elif phase == "observe":
        if top_blob is not None:
            obs = build_grasp_obs(
                blob=top_blob,
                frame_w=w,
                frame_h=h,
                dist_cm=float(sensors.get("distance_cm", 35.0)),
                servos=sensors.get("servos"),
                prev_action_norm=st["prev_act_norm"],
                calib=st["calib"],
            )
            phys_act, norm_act, infer_ms = policy.predict(obs)
            st["predicted_xyz"] = [round(v, 2) for v in phys_act]
            st["infer_ms"] = infer_ms

            if st["dry_run"]:
                st["last_outcome"] = "dry_run_predict"
                if elapsed >= 0.9:
                    st["attempts"] += 1
                    st["phase_ts"] = now
            elif elapsed >= 0.75:
                tx, ty, tz = phys_act[0], phys_act[1], phys_act[2]
                pan_deg = max(-45, min(45, round(math.degrees(math.atan2(tx, max(8.0, ty))))))
                st["prev_act_norm"] = norm_act
                st["before_blob"] = dict(top_blob)
                st["target_pan"] = pan_deg
                _rl_move_hover(robot, tx, ty, pan_deg, duration_ms=500)
                robot.set_sonar_rgb(26, 115, 232)
                robot.log(
                    f"策略推理 ({infer_ms:.2f}ms) -> 目标桌面 ({tx:+.2f}, {ty:.2f}, {tz:.2f}) cm"
                )
                st["phase"] = "lower"
                st["phase_ts"] = now
        else:
            st["last_outcome"] = "waiting_block"
            robot.set_sonar_rgb(56, 189, 248)

    elif phase == "lower":
        if elapsed >= 0.55:
            tx, ty, tz = st["predicted_xyz"]
            _m6_move_lower_continuous(robot, tx, ty, tz, duration_ms=540)
            st["phase"] = "grip"
            st["phase_ts"] = now

    elif phase == "grip":
        if elapsed >= 0.62:
            robot.set_pwm_servos({1: _RL_GRIP_CLOSE_DEG}, duration_ms=340)
            st["phase"] = "lift_check"
            st["phase_ts"] = now

    elif phase == "lift_check":
        if elapsed >= 0.45:
            tx = st["predicted_xyz"][0]
            _rl_move_lift(robot, tx, int(st.get("target_pan", 0)), duration_ms=540)
            st["phase"] = "evaluate"
            st["phase_ts"] = now

    elif phase == "evaluate":
        if elapsed >= 0.70:
            st["attempts"] += 1
            before = st.get("before_blob") or {"area": 40, "cx": w * 0.5, "cy": h * 0.5}
            caught = (
                top_blob is not None
                and top_blob["area"] >= max(30, int(before["area"] * 0.45))
                and (w * 0.22 <= top_blob["cx"] <= w * 0.78)
            )
            if getattr(robot.hal, "mode", "") == "simulator":
                bx, by = pixel_to_table_cm(before["cx"], before["cy"], calib=st["calib"])
                tx, ty, _ = st["predicted_xyz"]
                caught = math.hypot(tx - bx, ty - by) <= 2.4

            if caught:
                st["success_count"] += 1
                st["last_outcome"] = "grasp_success"
                robot.set_sonar_rgb(24, 128, 56)
                robot.set_board_rgb(-1, 24, 128, 56)
                robot.set_buzzer("victory", 2600, 140)
                robot.log(f"策略抓取成功！({st['success_count']}/{st['attempts']})")
                st["phase"] = "release"
                st["phase_ts"] = now
            else:
                st["last_outcome"] = "retry_observe"
                robot.set_sonar_rgb(245, 158, 11)
                _move_tabletop_observe(robot, duration_ms=600, obs_pitch=st["obs_pitch"], grip_deg=_RL_GRIP_OPEN_DEG)
                st["phase"] = "observe"
                st["phase_ts"] = now

    elif phase == "release":
        if elapsed >= 0.45:
            tx, ty, tz = st["predicted_xyz"]
            _m6_move_lower_continuous(robot, tx, ty, tz, duration_ms=460)
            robot.set_pwm_servos({1: _RL_GRIP_OPEN_DEG}, duration_ms=300)
            st["phase"] = "return_home"
            st["phase_ts"] = now

    elif phase == "return_home":
        if elapsed >= 0.58:
            _move_tabletop_observe(robot, duration_ms=600, obs_pitch=st["obs_pitch"], grip_deg=_RL_GRIP_OPEN_DEG)
            st["phase"] = "observe"
            st["phase_ts"] = now

    if draw is not None:
        if top_blob is not None:
            draw.rectangle(
                [int(top_blob["x0"]), int(top_blob["y0"]), int(top_blob["x1"]), int(top_blob["y1"])],
                outline=(52, 168, 83),
                width=3,
            )
            tx, ty, tz = st["predicted_xyz"]
            px, py = table_cm_to_pixel(tx, ty, calib=st["calib"])
            px_i, py_i = int(max(10, min(w - 10, px))), int(max(10, min(h - 10, py)))
            draw.line([(px_i - 12, py_i), (px_i + 12, py_i)], fill=(250, 204, 21), width=2)
            draw.line([(px_i, py_i - 12), (px_i, py_i + 12)], fill=(250, 204, 21), width=2)
            draw.ellipse([px_i - 8, py_i - 8, px_i + 8, py_i + 8], outline=(250, 204, 21), width=2)

        tag = "DRY-RUN" if st["dry_run"] else st["phase"].upper()
        tx, ty, tz = st["predicted_xyz"]
        prefix = "MUJOCO 3D" if is_mujoco_arm else "RL POLICY"
        hud = (
            f"{prefix} [{tag}] | ({tx:+.1f},{ty:.1f},{tz:.1f})cm | "
            f"{st['infer_ms']:.2f}ms | HIT:{st['success_count']}/{st['attempts']}"
        )
        ok_badge = st["last_outcome"] in ("grasp_success", "mujoco_lift_complete")
        draw_hud_badge(img, hud, (24, 128, 56) if ok_badge else (26, 115, 232))

    att = st["attempts"]
    robot.set_telemetry({
        "phase": st["phase"],
        "model_loaded": True,
        "algo": policy.algo,
        "task": policy.task,
        "is_mujoco_arm": is_mujoco_arm,
        "dry_run": st["dry_run"],
        "obs_pitch": st["obs_pitch"],
        "predicted_xyz": list(st["predicted_xyz"]),
        "mj_step": int(st.get("mj_step", 0)),
        "mj_pulses": dict(st.get("mj_pulses") or {}),
        "infer_ms": st["infer_ms"],
        "attempts": att,
        "success_count": st["success_count"],
        "success_rate_pct": round((st["success_count"] / att * 100.0), 1) if att > 0 else 0.0,
        "last_outcome": st["last_outcome"],
    })
    return img


def m6_teardown(robot: Any) -> None:
    robot.stop_motors()
    if _M6_STATE.get("is_mujoco_arm"):
        _m6_move_mujoco_observe(robot, duration_ms=600)
    else:
        _move_tabletop_observe(robot, duration_ms=600, obs_pitch=_M6_STATE.get("obs_pitch", -60.0), grip_deg=_RL_GRIP_OPEN_DEG)
    robot.set_sonar_rgb(26, 115, 232)
    robot.log("RL 神经网络策略执行已停止。")


_M6_CODE = '''"""RL Neural Policy Runner (Cloneable Template)."""
state = {"phase": "observe", "ticks": 0}

def setup(robot, params):
    state["color"] = str(params.get("target_color", "red")).lower()
    state["dry_run"] = bool(params.get("dry_run", True))
    robot.stop_motors()
    if not robot.move_arm_ik(0.0, 7.0, 11.0, pitch=-60.0, pitch_min=-90.0, pitch_max=0.0, duration_ms=650):
        robot.set_pwm_servos({1: -65, 3: 85, 4: -80, 5: 20, 6: 0}, 650)
    robot.log("RL 策略模板已启动（俯视桌面）")

def step(robot, frame, sensors):
    state["ticks"] += 1
    blobs = detect_color_blobs(frame, colors=[state["color"]])
    tx, ty = (0.0, 16.5)
    if blobs:
        tx = round(((blobs[0]["cx"] / 640.0) * 2.0 - 1.0) * 8.0, 2)
        ty = round(22.26 - 0.024 * blobs[0]["cy"], 2)
    robot.set_telemetry({"phase": "dry_run" if state["dry_run"] else "ready", "ticks": state["ticks"], "predicted_xy": [tx, ty]})
    return frame

def teardown(robot):
    robot.stop_motors()
'''


_M5_CODE = '''"""RL Self-Grasper (Tabular Q-Learning Visual Grasp Learner).
Learns optimal tabletop grasp poses from self-supervised visual feedback.
"""
state = {"q": {}, "episode": 0, "phase": "observe", "phase_ts": 0.0, "action": 0}
PANS = (-24, -12, 0, 12, 24)
XS = (-6.0, -3.0, 0.0, 3.0, 6.0)
YS = (14.5, 17.5)
REACHES = ({3: 78, 4: -62, 5: -28}, {3: 75, 4: -45, 5: -42})
OBS_FALLBACK = {1: -65, 3: 85, 4: -80, 5: 20, 6: 0}

def move_observe(robot, ms=650):
    robot.set_pwm_servos({1: -65}, 300)
    if not robot.move_arm_ik(0.0, 7.0, 11.0, pitch=-60.0, pitch_min=-90.0, pitch_max=0.0, duration_ms=ms):
        robot.set_pwm_servos(dict(OBS_FALLBACK), ms)

def setup(robot, params):
    state["color"] = str(params.get("target_color", "red")).lower()
    state["alpha"] = float(params.get("learning_rate", 0.45))
    state["eps"] = float(params.get("epsilon", 0.60))
    state["phase"] = "observe"
    state["phase_ts"] = time.time()
    robot.stop_motors()
    move_observe(robot, 650)
    robot.log("RL 自学抓取克隆脚本已启动（俯视桌面）")

def step(robot, frame, sensors):
    blobs = detect_color_blobs(frame, colors=[state.get("color", "red")])
    if not blobs:
        return frame
    cx = blobs[0]["cx"]
    xb = min(4, max(0, int(cx / 128)))
    s_key = f"x{xb}"
    row = state["q"].setdefault(s_key, [0.0] * 10)
    now = time.time()
    if state["phase"] == "observe" and now - state["phase_ts"] > 0.8:
        a = int(max(range(10), key=lambda i: row[i]))
        tx, ty = XS[a % 5], YS[a // 5]
        if not robot.move_arm_ik(tx, ty, 2.0, pitch=-90.0, pitch_min=-90.0, pitch_max=-45.0, duration_ms=520):
            pose = dict(REACHES[a // 5])
            pose[6] = PANS[a % 5]
            pose[1] = -65
            robot.set_pwm_servos(pose, 520)
        state["action"] = a
        state["phase"] = "grip"
        state["phase_ts"] = now
    elif state["phase"] == "grip" and now - state["phase_ts"] > 0.6:
        robot.set_pwm_servos({1: 4}, 300)
        row[state["action"]] = round(row[state["action"]] + state["alpha"] * (2.5 - row[state["action"]]), 2)
        state["episode"] += 1
        move_observe(robot, 600)
        state["phase"] = "observe"
        state["phase_ts"] = now
    robot.set_telemetry({"episode": state["episode"], "phase": state["phase"]})
    return frame

def teardown(robot):
    robot.stop_motors()
    move_observe(robot, 600)
'''


# ===========================================================================
# MISSION 7: Teach-Calibrated Continuous Multi-Color Sorter (纯方案 A 定点工位)
# ===========================================================================

_M7_STATE: Dict[str, Any] = {}
_M7_DEFAULT_BINS: Dict[str, int] = {"red": -75, "green": 75, "blue": -52}
_M7_LOW_CONE_STEPS: Tuple[str, ...] = ("hover", "descend", "grip", "lift_vertical")


def _m7_reload_calib(st: Dict[str, Any], force: bool = False) -> Dict[str, Any]:
    from .teach_grasp import DEFAULT_GRASP_CALIB_PATH, load_grasp_calib

    raw_p = st.get("calib_path") or ""
    p = Path(raw_p) if raw_p else DEFAULT_GRASP_CALIB_PATH
    mt = float(p.stat().st_mtime) if p.exists() else -1.0
    if force or st.get("calib") is None or mt != st.get("calib_mtime", -2.0):
        st["calib"] = load_grasp_calib(p)
        st["calib_mtime"] = mt
    return st["calib"]


def _m7_compute_roi(
    calib: Dict[str, Any], w: int, h: int, margin_px: float
) -> Tuple[int, int, int, int, bool]:
    """Compute safe graspable pixel ROI fence from taught points (no blind extrapolation)."""
    sx, sy = w / 640.0, h / 480.0
    lim_x0, lim_y0 = int(40 * sx), int(110 * sy)
    lim_x1, lim_y1 = int((640 - 40) * sx), int((480 - 24) * sy)
    pts = calib.get("points") or []
    if not pts:
        return (int(96 * sx), int(155 * sy), int(544 * sx), int(445 * sy), False)

    if len(pts) == 1:
        u0, v0 = float(pts[0]["u"]) * sx, float(pts[0]["v"]) * sy
        px, py = max(70.0, margin_px * 1.6) * sx, max(60.0, margin_px * 1.5) * sy
        return (
            max(lim_x0, int(u0 - px)),
            max(lim_y0, int(v0 - py)),
            min(lim_x1, int(u0 + px)),
            min(lim_y1, int(v0 + py)),
            True,
        )

    us = [float(p["u"]) * sx for p in pts]
    vs = [float(p["v"]) * sy for p in pts]
    rx0, rx1 = min(us) - margin_px * sx, max(us) + margin_px * sx
    ry0, ry1 = min(vs) - margin_px * sy, max(vs) + margin_px * sy
    if (rx1 - rx0) < 120.0 * sx:
        mid_x = 0.5 * (rx0 + rx1)
        rx0, rx1 = mid_x - 60.0 * sx, mid_x + 60.0 * sx
    if (ry1 - ry0) < 100.0 * sy:
        mid_y = 0.5 * (ry0 + ry1)
        ry0, ry1 = mid_y - 50.0 * sy, mid_y + 50.0 * sy
    return (
        max(lim_x0, int(rx0)),
        max(lim_y0, int(ry0)),
        min(lim_x1, int(rx1)),
        min(lim_y1, int(ry1)),
        True,
    )


def _m7_build_poses(
    calib: Dict[str, Any], color: str, u: float, v: float, params: Dict[str, Any], retry_attempt: int = 0
) -> Dict[str, Any]:
    """Build decoupled anti-sweep poses (hover -> grasp -> vertical lift -> high slew -> outer drop)."""
    from .hal import clamp_servo_angle
    from .policy_runtime import pixel_to_table_cm
    from .teach_grasp import DEFAULT_DROP_POSE, DEFAULT_HOVER_OFFSET, DEFAULT_OBSERVE_POSE, predict_grasp_servos

    grip_open = clamp_servo_angle(1, float(calib.get("gripper_open_deg", -65)))
    grip_close = clamp_servo_angle(1, float(calib.get("gripper_close_deg", 4)))
    raw_obs = calib.get("observe_pose") or DEFAULT_OBSERVE_POSE
    obs_pose = {sid: clamp_servo_angle(sid, float(raw_obs.get(str(sid), DEFAULT_OBSERVE_POSE[str(sid)]))) for sid in (3, 4, 5, 6)}
    obs_pose[1] = grip_open

    if calib.get("points"):
        grasp_pose, hover_pose, fit_mode = predict_grasp_servos(calib, u, v)
    else:
        tx, ty = pixel_to_table_cm(u, v)
        pan_deg = clamp_servo_angle(6, round(math.degrees(math.atan2(tx, max(8.0, ty)))))
        t = max(0.0, min(1.0, (ty - 14.0) / 3.0))
        d3 = clamp_servo_angle(3, round(78.0 + (75.0 - 78.0) * t))
        d4 = clamp_servo_angle(4, round(-62.0 + (-45.0 - (-62.0)) * t))
        d5 = clamp_servo_angle(5, round(-28.0 + (-42.0 - (-28.0)) * t))
        hoff = calib.get("hover_offset") or DEFAULT_HOVER_OFFSET
        grasp_pose = {1: grip_open, 3: d3, 4: d4, 5: d5, 6: pan_deg}
        hover_pose = {
            1: grip_open,
            3: clamp_servo_angle(3, d3 + float(hoff.get("3", 10))),
            4: clamp_servo_angle(4, d4 + float(hoff.get("4", 10))),
            5: clamp_servo_angle(5, d5 + float(hoff.get("5", 20))),
            6: pan_deg,
        }
        fit_mode = "ik_fallback"

    if retry_attempt > 0:
        grasp_pose[5] = clamp_servo_angle(5, grasp_pose[5] - 2)
        grasp_pose[3] = clamp_servo_angle(3, grasp_pose[3] + 2)

    lift_s5 = clamp_servo_angle(5, max(hover_pose[5], obs_pose[5] - 4))
    lift_pose = {1: grip_close, 3: hover_pose[3], 4: hover_pose[4], 5: lift_s5, 6: grasp_pose[6]}

    drop_bins = calib.get("drop_bins") or {}
    custom_bin = drop_bins.get(color) if isinstance(drop_bins, dict) else None
    if isinstance(custom_bin, dict) and all(str(sid) in custom_bin for sid in (3, 4, 5, 6)):
        base_drop = {sid: clamp_servo_angle(sid, float(custom_bin[str(sid)])) for sid in (3, 4, 5, 6)}
    else:
        raw_drop = calib.get("drop_pose") or DEFAULT_DROP_POSE
        base_drop = {sid: clamp_servo_angle(sid, float(raw_drop.get(str(sid), DEFAULT_DROP_POSE[str(sid)]))) for sid in (3, 4, 5, 6)}
        bin_deg = float(params.get(f"{color}_bin_deg", _M7_DEFAULT_BINS.get(color, -72)))
        base_drop[6] = clamp_servo_angle(6, bin_deg)

    drop_pose = {1: grip_close, 3: base_drop[3], 4: base_drop[4], 5: base_drop[5], 6: base_drop[6]}
    high_s5 = clamp_servo_angle(5, max(lift_s5, drop_pose[5] + 10, 16))
    slew_high = {1: grip_close, 3: drop_pose[3], 4: min(lift_pose[4], drop_pose[4]), 5: high_s5, 6: drop_pose[6]}
    return {
        "obs": obs_pose,
        "hover": hover_pose,
        "grasp": grasp_pose,
        "lift": lift_pose,
        "slew_high": slew_high,
        "drop": drop_pose,
        "grip_open": grip_open,
        "grip_close": grip_close,
        "fit_mode": fit_mode,
    }


_M7_SORT_STEPS: Tuple[Tuple[str, int, float], ...] = (
    ("hover", 550, 0.62),
    ("descend", 480, 0.54),
    ("grip", 340, 0.42),
    ("lift_vertical", 480, 0.54),
    ("slew_high", 560, 0.62),
    ("place_drop", 400, 0.46),
    ("release", 280, 0.36),
    ("return_observe", 620, 0.64),
)

_M7_DRY_STEPS: Tuple[Tuple[str, int, float], ...] = (
    ("hover", 580, 0.90),
    ("return_observe", 600, 0.62),
)


def _m7_parse_colors(raw: Any) -> List[str]:
    if isinstance(raw, str):
        items = [c.strip().lower() for c in raw.split(",") if c.strip()]
    elif isinstance(raw, (list, tuple)):
        items = [str(c).strip().lower() for c in raw if str(c).strip()]
    else:
        items = []
    valid = [c for c in items if c in ("red", "green", "blue")]
    return valid or ["red", "green", "blue"]


def _m7_select_candidate(
    in_roi: List[Dict[str, Any]],
    target_colors: List[str],
    strict_order: bool,
    skipped_spots: List[Dict[str, Any]],
    now: float,
    sim_last_color: Optional[str],
    is_sim_demo: bool,
) -> Optional[Dict[str, Any]]:
    """Prune expired/moved skipped spots and pick front-most (largest cy) eligible block."""
    kept: List[Dict[str, Any]] = []
    for sp in skipped_spots:
        if (now - float(sp["ts"])) >= 30.0:
            continue
        if any(b["color"] == sp["color"] and math.hypot(b["cx"] - sp["u"], b["cy"] - sp["v"]) <= 32.0 for b in in_roi):
            kept.append(sp)
    skipped_spots[:] = kept

    eligible = [
        b
        for b in in_roi
        if not any(b["color"] == sp["color"] and math.hypot(b["cx"] - sp["u"], b["cy"] - sp["v"]) <= 32.0 for sp in kept)
    ]
    if not eligible:
        return None

    if strict_order:
        for cname in target_colors:
            c_list = [b for b in eligible if b["color"] == cname]
            if c_list:
                return max(c_list, key=lambda b: (int(b["cy"] // 12), b["area"]))
        return None

    pool = eligible
    if is_sim_demo and sim_last_color:
        others = [b for b in eligible if b["color"] != sim_last_color]
        if others:
            pool = others
    return max(pool, key=lambda b: (int(b["cy"] // 12), b["area"]))


def m7_setup(robot: Any, params: Dict[str, Any]) -> None:
    from .hal import clamp_servo_angle
    from .teach_grasp import DEFAULT_OBSERVE_POSE, fit_pixel_to_joints

    now = time.time()
    settle_s = max(0.20, min(1.50, float(params.get("settle_ms", 480)) / 1000.0))
    _M7_STATE.clear()
    _M7_STATE.update({
        "params": dict(params),
        "calib_path": str(params.get("calib_path", "")),
        "calib": None,
        "calib_mtime": -2.0,
        "phase": "settling",
        "settle_until": now + settle_s + 0.25,
        "cand_color": None,
        "cand_u": 0.0,
        "cand_v": 0.0,
        "still_streak": 0,
        "active_color": None,
        "locked_uv": None,
        "poses": None,
        "fit_mode": "none",
        "step_idx": 0,
        "step_ts": now,
        "step_dispatched": False,
        "pending_verify": False,
        "verify_frames": 0,
        "retry_spot": None,
        "skipped_spots": [],
        "counts": {"red": 0, "green": 0, "blue": 0},
        "miss_count": 0,
        "skipped_count": 0,
        "dry_run_count": 0,
        "last_verified": "ready",
        "shield_triggered": False,
        "battery_parked": False,
        "empty_since": None,
        "clear_announced": False,
        "sim_last_color": None,
        "last_beep_ts": 0.0,
        "tick": 0,
    })
    calib = _m7_reload_calib(_M7_STATE, force=True)
    fit = fit_pixel_to_joints(calib.get("points") or [])
    _M7_STATE["fit_mode"] = fit["mode"] if fit["ready"] else "ik_fallback"

    raw_obs = calib.get("observe_pose") or DEFAULT_OBSERVE_POSE
    grip_open = clamp_servo_angle(1, float(calib.get("gripper_open_deg", -65)))
    obs_pose = {sid: clamp_servo_angle(sid, float(raw_obs.get(str(sid), DEFAULT_OBSERVE_POSE[str(sid)]))) for sid in (3, 4, 5, 6)}
    obs_pose[1] = grip_open

    robot.stop_motors()
    robot.set_pwm_servos(obs_pose, duration_ms=680)
    robot.set_sonar_rgb(34, 197, 94)
    robot.set_board_rgb(-1, 34, 197, 94)
    robot.set_buzzer("beep", 2050, 110)
    robot.log(
        f"示教定点多色分拣台已启动 (示教点={fit['count']}, 模式={_M7_STATE['fit_mode']}, "
        f"护盾<{params.get('shield_cm', 15.0)}cm, 消抖={int(settle_s * 1000)}ms)"
    )


def _m7_handle_verify(
    robot: Any,
    st: Dict[str, Any],
    in_roi: List[Dict[str, Any]],
    max_retries: int,
    strict_verify: bool,
    now: float,
) -> None:
    """Closed-loop origin recheck: increment counts ONLY if block actually left (u0, v0)."""
    st["verify_frames"] = int(st.get("verify_frames", 0)) + 1
    if st["verify_frames"] < 2:
        return

    v_color = str(st.get("verify_color") or "red")
    v_u, v_v = st.get("verify_uv") or [320.0, 240.0]
    same_blob = next(
        (b for b in in_roi if b["color"] == v_color and math.hypot(b["cx"] - v_u, b["cy"] - v_v) <= 36.0),
        None,
    )
    still_there = (same_blob is not None) if strict_verify else False

    st["pending_verify"] = False
    st["active_color"] = None
    st["cand_color"] = None
    st["still_streak"] = 0

    if not still_there:
        st["counts"][v_color] = st["counts"].get(v_color, 0) + 1
        st["sim_last_color"] = v_color
        st["retry_spot"] = None
        st["last_verified"] = "verified_ok"
        robot.set_buzzer("victory", 2550, 140)
        robot.log(f"闭环验真通过：{v_color.upper()} 已离开原位 ({int(v_u)},{int(v_v)})，计数={st['counts']}")
        st["phase"] = "scanning"
        return

    assert same_blob is not None
    prev_r = st.get("retry_spot")
    prev_tries = int(prev_r["tries"]) if (isinstance(prev_r, dict) and prev_r.get("color") == v_color) else 0
    tries = prev_tries + 1
    st["miss_count"] = int(st.get("miss_count", 0)) + 1

    if tries <= max_retries:
        st["retry_spot"] = {"color": v_color, "u": float(same_blob["cx"]), "v": float(same_blob["cy"]), "tries": tries}
        st["last_verified"] = "missed_retrying"
        robot.set_buzzer("double", 1800, 110)
        robot.log(
            f"回看未抓起：{v_color.upper()} 仍在 ({same_blob['cx']},{same_blob['cy']})，不虚加计数，微调重试 ({tries}/{max_retries})",
            "warn",
        )
    else:
        st["skipped_spots"].append({
            "color": v_color,
            "u": float(same_blob["cx"]),
            "v": float(same_blob["cy"]),
            "ts": now,
        })
        st["retry_spot"] = None
        st["skipped_count"] = int(st.get("skipped_count", 0)) + 1
        st["last_verified"] = "missed_skipped"
        robot.set_buzzer("alert", 1600, 140)
        robot.log(
            f"防死锁跳过：{v_color.upper()} 在 ({same_blob['cx']},{same_blob['cy']}) 连续 {tries} 次未抓起，冷却跳过 30s",
            "warn",
        )
    st["phase"] = "scanning"


def _m7_draw_overlay(
    img: Any,
    st: Dict[str, Any],
    roi: Tuple[int, int, int, int, bool],
    all_blobs: List[Dict[str, Any]],
    in_roi: List[Dict[str, Any]],
    dist_cm: float,
    step_name: str,
) -> None:
    if ImageDraw is None or img is None:
        return
    draw = ImageDraw.Draw(img)
    rx0, ry0, rx1, ry1, from_calib = roi
    roi_col = (52, 211, 153) if from_calib else (56, 189, 248)
    draw.rectangle([rx0, ry0, rx1, ry1], outline=roi_col, width=2)
    draw.text((rx0 + 6, max(36, ry0 + 4)), f"WORKZONE [{'CALIB' if from_calib else 'DEFAULT'}]", fill=roi_col)

    in_set = set(id(b) for b in in_roi)
    for b in all_blobs:
        c = COLOR_RGB_MAP.get(b["color"], (226, 232, 240))
        is_in = id(b) in in_set
        is_skipped = any(
            b["color"] == sp["color"] and math.hypot(b["cx"] - sp["u"], b["cy"] - sp["v"]) <= 32.0
            for sp in st["skipped_spots"]
        )
        if not is_in:
            draw.rectangle([b["x0"], b["y0"], b["x1"], b["y1"]], outline=(148, 163, 184), width=1)
            draw.text((b["x0"], max(36, b["y0"] - 13)), f"{b['color'].upper()} [OUT]", fill=(148, 163, 184))
        elif is_skipped:
            draw.rectangle([b["x0"], b["y0"], b["x1"], b["y1"]], outline=(245, 158, 11), width=2)
            draw.text((b["x0"], max(36, b["y0"] - 13)), f"{b['color'].upper()} [SKIP]", fill=(251, 191, 36))
        else:
            is_lock = st["active_color"] == b["color"]
            draw.rectangle([b["x0"], b["y0"], b["x1"], b["y1"]], outline=(255, 255, 255) if is_lock else c, width=3 if is_lock else 2)
            draw.text((b["x0"], max(36, b["y0"] - 13)), f"{b['color'].upper()}", fill=c)

    if st["locked_uv"] is not None and st["phase"] == "sorting":
        lu, lv = int(st["locked_uv"][0]), int(st["locked_uv"][1])
        draw.ellipse([lu - 7, lv - 7, lu + 7, lv + 7], outline=(250, 204, 21), width=2)

    if st["shield_triggered"]:
        draw.rectangle([90, 175, 550, 245], fill=(146, 64, 14), outline=(253, 224, 71), width=3)
        draw.text((146, 194), "ULTRASONIC SAFETY SHIELD PAUSED", fill=(254, 249, 195))
        draw.text((170, 216), f"Hand/Obstacle at {dist_cm:.1f} cm — Waiting clear", fill=(255, 255, 255))

    fg = (251, 191, 36) if st["shield_triggered"] else ((34, 197, 94) if st["phase"] == "table_clear" else (56, 189, 248))
    cnt = st["counts"]
    tag = "DRY" if st.get("dry_run") else st["fit_mode"].upper()
    draw_hud_badge(
        img,
        f"TEACH-SORT [{tag}] {st['phase'].upper()}:{step_name} | R:{cnt['red']} G:{cnt['green']} B:{cnt['blue']}",
        fg=fg,
    )


def m7_step(robot: Any, frame: Any, sensors: Dict[str, Any]) -> Any:
    st = _M7_STATE
    st["tick"] += 1
    now = time.time()

    p = dict(st.get("params") or {})
    if isinstance(sensors.get("params"), dict):
        p.update(sensors["params"])

    target_colors = _m7_parse_colors(p.get("target_colors", ["red", "green", "blue"]))
    strict_order = bool(p.get("strict_order", False))
    dry_run = bool(p.get("dry_run", False))
    st["dry_run"] = dry_run
    shield_cm = max(6.0, min(45.0, float(p.get("shield_cm", 15.0))))
    roi_margin = max(15.0, min(120.0, float(p.get("roi_margin_px", 45.0))))
    settle_s = max(0.20, min(1.50, float(p.get("settle_ms", 480.0)) / 1000.0))
    max_retries = max(0, min(3, int(p.get("max_retries", 1))))
    low_batt_v = float(p.get("low_battery_v", BATTERY_LOW_V))

    hal_mode = str(getattr(robot.hal, "mode", ""))
    strict_verify = (hal_mode != "simulator") or bool(p.get("strict_sim_verify", False))
    is_sim_demo = (hal_mode == "simulator") and (not strict_verify)

    dist_cm = float(sensors.get("distance_cm", 80.0))
    batt_v = float(sensors.get("battery_v", 7.9))
    img = ensure_pil_rgb(frame)
    w, h = img.size if (img is not None and Image is not None) else (640, 480)

    calib = _m7_reload_calib(st) if st["phase"] in ("settling", "scanning", "table_clear") else (st.get("calib") or _m7_reload_calib(st, True))
    roi = _m7_compute_roi(calib, w, h, roi_margin)
    rx0, ry0, rx1, ry1, roi_calibrated = roi

    all_blobs = detect_color_blobs(img, colors=target_colors, min_pixels=int(p.get("min_blob_px", 12)), profiles=load_color_profiles())
    in_roi = [b for b in all_blobs if (rx0 <= b["cx"] <= rx1 and ry0 <= b["cy"] <= ry1)]

    active_steps = _M7_DRY_STEPS if st.get("job_dry_run") else _M7_SORT_STEPS
    cur_step = active_steps[st["step_idx"]][0] if (st["phase"] == "sorting" and st["step_idx"] < len(active_steps)) else "idle"

    if batt_v < low_batt_v:
        if not st.get("battery_parked"):
            st["battery_parked"] = True
            robot.stop_motors()
            robot.home_arm(700)
            robot.set_buzzer("alert", 1800, 180)
            robot.log(f"低电压保护 ({batt_v:.2f}V < {low_batt_v:.1f}V) — 分拣台已安全停靠", "warn")
        st["phase"] = "battery_guard"
        robot.set_sonar_rgb(239, 68, 68)
        robot.set_board_rgb(-1, 239, 68, 68)
    else:
        st["battery_parked"] = False
        in_low_cone = (st["phase"] == "sorting") and (cur_step in _M7_LOW_CONE_STEPS)
        trig_cm = min(5.0, shield_cm * 0.35) if in_low_cone else shield_cm
        if dist_cm < trig_cm or (st["shield_triggered"] and dist_cm < shield_cm + 4.0):
            if not st["shield_triggered"]:
                st["shield_triggered"] = True
                st["resume_phase"] = st["phase"]
                robot.stop_motors()
                robot.log(f"超声波护盾触发 ({dist_cm:.1f}cm < {trig_cm:.1f}cm) — 机械臂已暂停", "warn")
            st["phase"] = "safety_shield_paused"
            st["step_ts"] = now
            st["step_dispatched"] = False
            amb = (255, 165, 0) if (st["tick"] % 4 < 2) else (90, 50, 0)
            robot.set_sonar_rgb(*amb)
            robot.set_board_rgb(-1, *amb)
            if now - st["last_beep_ts"] > 0.8:
                robot.set_buzzer("alert", 2200, 110)
                st["last_beep_ts"] = now
        else:
            if st["shield_triggered"]:
                st["shield_triggered"] = False
                st["phase"] = str(st.get("resume_phase") or ("sorting" if st["active_color"] else "scanning"))
                st["step_ts"] = now
                st["step_dispatched"] = False
                robot.set_buzzer("beep", 2400, 85)
                robot.log(f"护盾解除 ({dist_cm:.1f}cm) — 自动恢复当前分拣工序 ({st['phase']})")

            if st["phase"] == "settling":
                if now >= float(st.get("settle_until", 0.0)):
                    st["phase"] = "verify_origin" if st.get("pending_verify") else "scanning"
            elif st["phase"] == "verify_origin":
                _m7_handle_verify(robot, st, in_roi, max_retries, strict_verify, now)
            elif st["phase"] in ("scanning", "table_clear"):
                cand = _m7_select_candidate(in_roi, target_colors, strict_order, st["skipped_spots"], now, st["sim_last_color"], is_sim_demo)
                if cand is None:
                    st["cand_color"] = None
                    st["still_streak"] = 0
                    if st["empty_since"] is None:
                        st["empty_since"] = now
                    if (now - float(st["empty_since"])) >= 1.2:
                        st["phase"] = "table_clear"
                        tot_done = sum(st["counts"].values())
                        if tot_done > 0 and not st["clear_announced"]:
                            st["clear_announced"] = True
                            robot.set_buzzer("victory", 2650, 180)
                            robot.log(f"工作区色块已全部清空！累计分拣 {tot_done} 个: {st['counts']}")
                    robot.set_sonar_rgb(34, 197, 94)
                    robot.set_board_rgb(-1, 34, 197, 94)
                else:
                    st["empty_since"] = None
                    st["clear_announced"] = False
                    st["phase"] = "scanning"
                    if st["cand_color"] == cand["color"] and math.hypot(cand["cx"] - st["cand_u"], cand["cy"] - st["cand_v"]) <= 6.0:
                        st["cand_u"] = 0.5 * st["cand_u"] + 0.5 * float(cand["cx"])
                        st["cand_v"] = 0.5 * st["cand_v"] + 0.5 * float(cand["cy"])
                        st["still_streak"] += 1
                    else:
                        st["cand_color"] = cand["color"]
                        st["cand_u"] = float(cand["cx"])
                        st["cand_v"] = float(cand["cy"])
                        st["still_streak"] = 1

                    if st["still_streak"] >= 3:
                        rs = st.get("retry_spot")
                        r_try = int(rs["tries"]) if (isinstance(rs, dict) and rs.get("color") == cand["color"] and math.hypot(st["cand_u"] - rs["u"], st["cand_v"] - rs["v"]) <= 36.0) else 0
                        poses = _m7_build_poses(calib, cand["color"], st["cand_u"], st["cand_v"], p, retry_attempt=r_try)
                        st.update({
                            "active_color": cand["color"],
                            "locked_uv": [round(st["cand_u"], 1), round(st["cand_v"], 1)],
                            "poses": poses,
                            "fit_mode": poses["fit_mode"],
                            "job_dry_run": dry_run,
                            "step_idx": 0,
                            "step_ts": now,
                            "step_dispatched": False,
                            "still_streak": 0,
                            "phase": "sorting",
                        })
                        robot.log(
                            f"锁定 {cand['color'].upper()} ({int(st['cand_u'])},{int(st['cand_v'])}) "
                            f"[{poses['fit_mode']}] -> 料区 ID6={poses['drop'][6]:+d}°"
                        )
            elif st["phase"] == "sorting":
                col_rgb = COLOR_RGB_MAP.get(str(st["active_color"]), (56, 189, 248))
                robot.set_sonar_rgb(*col_rgb)
                robot.set_board_rgb(-1, *col_rgb)
                sname, dur_ms, wait_s = active_steps[st["step_idx"]]
                poses = st["poses"]
                if not st["step_dispatched"]:
                    st["step_dispatched"] = True
                    if sname == "hover":
                        robot.set_pwm_servos(poses["hover"], duration_ms=dur_ms)
                        if st.get("job_dry_run"):
                            robot.set_buzzer("beep", 2200, 80)
                    elif sname == "descend":
                        robot.set_pwm_servos(poses["grasp"], duration_ms=dur_ms)
                    elif sname == "grip":
                        robot.set_pwm_servos({1: poses["grip_close"]}, duration_ms=dur_ms)
                        robot.set_buzzer("beep", 2150, 80)
                    elif sname == "lift_vertical":
                        robot.set_pwm_servos(poses["lift"], duration_ms=dur_ms)
                    elif sname == "slew_high":
                        robot.set_pwm_servos(poses["slew_high"], duration_ms=dur_ms)
                    elif sname == "place_drop":
                        robot.set_pwm_servos(poses["drop"], duration_ms=dur_ms)
                    elif sname == "release":
                        robot.set_pwm_servos({1: poses["grip_open"]}, duration_ms=dur_ms)
                    elif sname == "return_observe":
                        robot.set_pwm_servos(poses["obs"], duration_ms=dur_ms)

                if (now - st["step_ts"]) >= wait_s:
                    st["step_idx"] += 1
                    st["step_ts"] = now
                    st["step_dispatched"] = False
                    if st["step_idx"] >= len(active_steps):
                        st["settle_until"] = now + settle_s
                        if st.get("job_dry_run"):
                            st["dry_run_count"] += 1
                            st["sim_last_color"] = st["active_color"]
                            st["active_color"] = None
                            st["pending_verify"] = False
                            st["last_verified"] = "dry_run_hover_ok"
                        else:
                            st["verify_color"] = st["active_color"]
                            st["verify_uv"] = list(st["locked_uv"] or [320.0, 240.0])
                            st["verify_frames"] = 0
                            st["pending_verify"] = True
                        st["phase"] = "settling"

    cur_step = active_steps[st["step_idx"]][0] if (st["phase"] == "sorting" and st["step_idx"] < len(active_steps)) else "idle"
    _m7_draw_overlay(img, st, roi, all_blobs, in_roi, dist_cm, cur_step)

    robot.set_telemetry({
        "phase": st["phase"],
        "sort_step": cur_step,
        "active_color": st["active_color"],
        "locked_uv": st["locked_uv"],
        "fit_mode": st["fit_mode"],
        "roi": [rx0, ry0, rx1, ry1],
        "roi_calibrated": roi_calibrated,
        "calib_points": len(calib.get("points") or []),
        "in_roi_blocks": len(in_roi),
        "out_of_roi_blocks": max(0, len(all_blobs) - len(in_roi)),
        "counts": dict(st["counts"]),
        "total_sorted": sum(st["counts"].values()),
        "miss_count": st["miss_count"],
        "skipped_count": st["skipped_count"],
        "dry_run": dry_run,
        "dry_run_count": st["dry_run_count"],
        "strict_order": strict_order,
        "last_verified": st["last_verified"],
        "shield_triggered": bool(st["shield_triggered"]),
        "shield_cm": shield_cm,
        "distance_cm": round(dist_cm, 1),
    })
    return img


def m7_teardown(robot: Any) -> None:
    robot.stop_motors()
    poses = _M7_STATE.get("poses")
    if isinstance(poses, dict) and isinstance(poses.get("obs"), dict):
        robot.set_pwm_servos(poses["obs"], duration_ms=600)
    else:
        robot.home_arm(600)
    robot.set_sonar_rgb(0, 180, 255)
    robot.set_board_rgb(-1, 0, 180, 255)
    robot.log("示教定点多色分拣台已安全停机。")


_M7_CODE = '''"""Teach-Calibrated Continuous Multi-Color Sorter (Cloneable Template)."""
state = {"counts": {"red": 0, "green": 0, "blue": 0}, "phase": "scanning", "ticks": 0}
BINS = {"red": -75, "green": 75, "blue": -52}

def setup(robot, params):
    state["shield_cm"] = float(params.get("shield_cm", 15.0))
    calib = load_grasp_calib()
    obs = {int(k): int(v) for k, v in (calib.get("observe_pose") or {"1": -65, "3": 68, "4": -72, "5": 24, "6": 0}).items()}
    robot.stop_motors()
    robot.set_pwm_servos(obs, 650)
    robot.log("示教定点多色分拣克隆脚本已启动")

def step(robot, frame, sensors):
    state["ticks"] += 1
    dist_cm = float(sensors.get("distance_cm", 80.0))
    if dist_cm < state["shield_cm"]:
        robot.set_sonar_rgb(255, 165, 0)
        robot.set_telemetry({"phase": "safety_shield_paused", "counts": state["counts"], "shield_triggered": True})
        return frame
    blobs = [b for b in detect_color_blobs(frame, colors=("red", "green", "blue")) if 96 <= b["cx"] <= 544 and 155 <= b["cy"] <= 445]
    if blobs:
        tgt = max(blobs, key=lambda b: b["cy"])
        calib = load_grasp_calib()
        fit_mode = "affine" if len(calib.get("points") or []) >= 3 else "ik_fallback"
        robot.set_telemetry({"phase": "scanning", "candidate": tgt["color"], "fit_mode": fit_mode, "counts": state["counts"]})
    else:
        robot.set_telemetry({"phase": "table_clear", "counts": state["counts"], "shield_triggered": False})
    return frame

def teardown(robot):
    robot.stop_motors()
    robot.home_arm(600)
'''


# ---------------------------------------------------------------------------
# Exported Built-in Missions Registry
# ---------------------------------------------------------------------------

BUILTIN_MISSIONS: Dict[str, Dict[str, Any]] = {
    "teach_color_sorter": {
        "id": "teach_color_sorter",
        "name": "Teach-Calibrated Continuous Sorter / 示教定点连续多色分拣台",
        "description": (
            "Fixed-station multi-color sorter using taught pixel->joint calibration with graspable ROI fence, "
            "settle & 3-frame stillness gate, front-to-back anti-collision priority, 3-stage vertical-lift/high-slew "
            "anti-sweep trajectory, self-occlusion-aware ultrasonic shield, and closed-loop origin recheck."
        ),
        "builtin": True,
        "category": "mission",
        "default_params": {
            "target_colors": ["red", "green", "blue"],
            "strict_order": False,
            "dry_run": False,
            "shield_cm": 15.0,
            "red_bin_deg": -75,
            "green_bin_deg": 75,
            "blue_bin_deg": -52,
            "roi_margin_px": 45,
            "settle_ms": 480,
            "max_retries": 1,
            "low_battery_v": 7.0,
        },
        "code": _M7_CODE,
        "setup": m7_setup,
        "step": m7_step,
        "teardown": m7_teardown,
    },
    "anti_jitter_pid_tracker": {
        "id": "anti_jitter_pid_tracker",
        "name": "Anti-Jitter PID Visual Tracker / 防抖 PID 视觉追踪与在线调参",
        "description": (
            "Replaces stock MasterPi's oscillatory tracking with EMA low-pass filtering, "
            "hysteresis deadband (lock/unlock), pure PD without double-integration, "
            "per-frame slew-rate clamping, smooth 65ms servo interpolation, and stiction-compensated wheel follow."
        ),
        "builtin": True,
        "category": "mission",
        "default_params": {
            "target_color": "red",
            "kp": 0.055,
            "kd": 0.012,
            "ema_alpha": 0.35,
            "deadband_in_px": 12,
            "deadband_out_px": 22,
            "max_step_deg": 2.0,
            "servo_duration_ms": 65,
            "enable_wheel": False,
            "chassis_deadband_px": 28,
            "min_motor_duty": 32,
        },
        "code": _M4_CODE,
        "setup": m4_setup,
        "step": m4_step,
        "teardown": m4_teardown,
    },
    "rl_self_grasper": {
        "id": "rl_self_grasper",
        "name": "RL Self-Grasper / 强化学习自学抓取（Q-Learning）",
        "description": (
            "Lightweight on-device Tabular Q-Learning (ε-greedy) visual grasper. "
            "Autonomously tries safe (pan, reach) grasp poses, evaluates success via Eye-in-Hand "
            "visual reward (+10 caught / +2.5 touched / -1.5 miss), and persists Q-Table on the Pi."
        ),
        "builtin": True,
        "category": "mission",
        "default_params": {
            "target_color": "red",
            "learning_rate": 0.45,
            "epsilon": 0.60,
            "obs_pitch": -60.0,
            "reset_qtable": False,
        },
        "code": _M5_CODE,
        "setup": m5_setup,
        "step": m5_step,
        "teardown": m5_teardown,
    },
    "rl_policy_runner": {
        "id": "rl_policy_runner",
        "name": "RL Neural Policy Runner / PC 训练神经网络策略部署执行",
        "description": (
            "Executes a PC-trained continuous MLP grasping policy (exported as zero-dependency "
            "policy_weights.json via rl_train/export_policy.py) directly on Raspberry Pi 4B in <0.5ms."
        ),
        "builtin": True,
        "category": "mission",
        "default_params": {
            "target_color": "red",
            "obs_pitch": -60.0,
            "dry_run": False,
            "model_path": "",
        },
        "code": _M6_CODE,
        "setup": m6_setup,
        "step": m6_step,
        "teardown": m6_teardown,
    },
    "autonomous_guardian_patrol": {
        "id": "autonomous_guardian_patrol",
        "name": "Omni-Sensor Patrol & Fetch / 全感官巡检抓取卫士",
        "description": (
            "Fuses 3-band visual line following, ultrasonic dynamic obstacle avoidance with "
            "green-to-red RGB distance gradient, buzzer alerts, color block pickup via 5-DOF arm, "
            "and <7.0V battery safe-park protection."
        ),
        "builtin": True,
        "category": "mission",
        "default_params": {
            "speed": 42,
            "obstacle_cm": 26.0,
            "target_color": "red",
            "low_battery_v": 7.0,
        },
        "code": _M1_CODE,
        "setup": m1_setup,
        "step": m1_step,
        "teardown": m1_teardown,
    },
    "radar_sentinel_sentry": {
        "id": "radar_sentinel_sentry",
        "name": "Radar Sentinel Sentry / 声光视觉警戒哨兵",
        "description": (
            "Sweeps Arm Base Servo ID 6 (-75°..+75°) while sampling ultrasonic distance to build "
            "a live 180° polar radar sweep, locks camera onto intruders/colored targets, flashes "
            "Sonar + Board RGB strobe + buzzer alert, and holds standoff distance with Mecanum wheels."
        ),
        "builtin": True,
        "category": "mission",
        "default_params": {
            "alert_distance_cm": 48.0,
            "standoff_cm": 35.0,
            "sweep_step_deg": 10,
            "chassis_speed": 38,
        },
        "code": _M2_CODE,
        "setup": m2_setup,
        "step": m2_step,
        "teardown": m2_teardown,
    },
    "smart_color_warehouse": {
        "id": "smart_color_warehouse",
        "name": "Smart Obstacle-Aware Sorter / 智能避障分拣搬运",
        "description": (
            "Detects red/green/blue blocks via camera and runs multi-step 5-DOF arm sort-and-place "
            "choreography while an ultrasonic safety shield (<15 cm) pauses the arm mid-motion with "
            "amber strobe + warning beep and auto-resumes when clear."
        ),
        "builtin": True,
        "category": "mission",
        "default_params": {
            "target_colors": ["red", "green", "blue"],
            "shield_cm": 15.0,
        },
        "code": _M3_CODE,
        "setup": m3_setup,
        "step": m3_step,
        "teardown": m3_teardown,
    },
}

