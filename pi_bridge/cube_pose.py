"""Monocular 3D cube pose estimator for MasterPi (Python 3.7 pure math).

Estimates distance, azimuth bearing, and planar (forward, lateral) coordinates
directly from a 2D bounding box + camera intrinsics + arm joint angles, avoiding
the height-mismatch blind spot of the front ultrasonic sensor.

Calibrated defaults for MasterPi RPi 4B (640x480 USB webcam + 3.0 cm wooden cube):
  - f_px = 580.0 px (measured closed-loop gain ~10.1 px/deg -> ~58 deg HFOV)
  - cube_side_cm = 3.0 cm (oblique bbox sqrt(area) factor ~1.16 -> S_eff ~3.48 cm)
  - pitch_deg = 90 + deg5 + deg4 - deg3 + pitch_offset_deg
"""

from __future__ import annotations

import math
from typing import Any, Dict, Optional

DEFAULT_FX_PX = 580.0
DEFAULT_FY_PX = 580.0
DEFAULT_CUBE_CM = 3.0
DEFAULT_OBLIQUE_FACTOR = 1.16
# Nominal vertical height of USB camera lens above the desk plane at overhead pose
DEFAULT_CAM_HEIGHT_CM = 14.5
# Empirical alignment offset so camera horizon matches real servo angles
DEFAULT_PITCH_OFFSET_DEG = -18.0


def camera_pitch_deg(
    servos: Optional[Dict[str, Any]],
    pitch_offset_deg: float = DEFAULT_PITCH_OFFSET_DEG,
) -> float:
    """Compute camera pitch relative to horizon (+up / -down) from servos ID 3/4/5."""
    sv = servos or {}
    d3 = float(sv.get("3", sv.get(3, 74.0)))
    d4 = float(sv.get("4", sv.get(4, -80.0)))
    d5 = float(sv.get("5", sv.get(5, 66.0)))
    return 90.0 + d5 + d4 - d3 + pitch_offset_deg


def estimate_cube_pose(
    box: Dict[str, Any],
    img_w: int = 640,
    img_h: int = 480,
    servos: Optional[Dict[str, Any]] = None,
    fx_px: float = DEFAULT_FX_PX,
    fy_px: float = DEFAULT_FY_PX,
    cube_cm: float = DEFAULT_CUBE_CM,
    oblique_factor: float = DEFAULT_OBLIQUE_FACTOR,
    cam_height_cm: float = DEFAULT_CAM_HEIGHT_CM,
    pitch_offset_deg: float = DEFAULT_PITCH_OFFSET_DEG,
) -> Dict[str, Any]:
    """Estimate target 3D pose from one 2D detection box.

    Returns dict with:
      dist_cm       - fused straight-line/horizontal estimate (cm)
      dist_size_cm  - pinhole apparent-size estimate (works even when lifted)
      dist_ray_cm   - ground-plane ray-projection estimate (None if near horizon)
      az_deg        - horizontal bearing (+right / -left, deg)
      el_deg        - vertical ray angle (+up / -down, deg)
      cam_pitch_deg - camera optical-axis pitch (+up / -down, deg)
      forward_cm    - forward distance along car heading (+ahead, cm)
      lateral_cm    - lateral offset (+right / -left, cm)
      method        - 'fused' | 'size'
    """
    cx = float(box["cx"])
    cy = float(box["cy"])
    x0 = float(box.get("x0", cx - 40.0))
    y0 = float(box.get("y0", cy - 40.0))
    x1 = float(box.get("x1", cx + 40.0))
    y1 = float(box.get("y1", cy + 40.0))
    bw = max(8.0, x1 - x0)
    bh = max(8.0, y1 - y0)
    area = max(64.0, float(box.get("area", bw * bh)))

    # 1. Bearing angles (height-independent)
    cx0 = img_w * 0.5
    cy0 = img_h * 0.5
    dx = cx - cx0
    dy = cy - cy0
    az_deg = math.degrees(math.atan2(dx, fx_px))
    cam_p = camera_pitch_deg(servos, pitch_offset_deg=pitch_offset_deg)
    el_deg = cam_p - math.degrees(math.atan2(dy, fy_px))

    # 2. Size-based pinhole distance (robust even when target is lifted off the desk)
    # Use sqrt(area) for rotation stability, softly guarded against extreme aspect ratios
    eff_px = math.sqrt(area)
    if max(bw, bh) / min(bw, bh) > 1.45:
        eff_px = 0.5 * eff_px + 0.5 * min(bw, bh) * 1.15
    dist_size_cm = (fx_px * cube_cm * oblique_factor) / max(8.0, eff_px)
    dist_size_cm = max(6.0, min(140.0, dist_size_cm))

    # 3. Ground-plane ray projection from cube's bottom edge (y1)
    # Only valid when ray points clearly below horizon (depression >= 10 deg)
    bottom_el = cam_p - math.degrees(math.atan2(y1 - cy0, fy_px))
    dist_ray_cm: Optional[float] = None
    if bottom_el <= -10.0 and cam_height_cm > 1.0:
        dep_rad = math.radians(-bottom_el)
        raw_ray = cam_height_cm / max(0.12, math.tan(dep_rad))
        if 6.0 <= raw_ray <= 120.0:
            dist_ray_cm = raw_ray

    # 4. Fuse (size dominates when lifted/near-horizon; blend gently when grounded & consistent)
    method = "size"
    dist_cm = dist_size_cm
    if dist_ray_cm is not None:
        ratio = dist_ray_cm / max(1.0, dist_size_cm)
        if 0.60 <= ratio <= 1.65:
            dist_cm = 0.62 * dist_size_cm + 0.38 * dist_ray_cm
            method = "fused"

    az_rad = math.radians(az_deg)
    el_rad = math.radians(el_deg)
    horiz_cm = dist_cm * max(0.35, math.cos(el_rad))
    forward_cm = horiz_cm * math.cos(az_rad)
    lateral_cm = horiz_cm * math.sin(az_rad)

    return {
        "dist_cm": round(dist_cm, 1),
        "dist_size_cm": round(dist_size_cm, 1),
        "dist_ray_cm": round(dist_ray_cm, 1) if dist_ray_cm is not None else None,
        "az_deg": round(az_deg, 1),
        "el_deg": round(el_deg, 1),
        "cam_pitch_deg": round(cam_p, 1),
        "forward_cm": round(forward_cm, 1),
        "lateral_cm": round(lateral_cm, 1),
        "method": method,
    }
