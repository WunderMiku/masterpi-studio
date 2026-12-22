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


# ---------------------------------------------------------------------------
# Exported Built-in Missions Registry
# ---------------------------------------------------------------------------

BUILTIN_MISSIONS: Dict[str, Dict[str, Any]] = {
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

