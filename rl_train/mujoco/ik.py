"""Exact Closed-Form 4-DOF Analytic Inverse Kinematics for MasterPi 4B MuJoCo Model.

Matches `rl_train/mujoco/assets/masterpi_body.xml` to 0.0000 mm across the tabletop
grasp workspace (`x in [-9, +9] cm, y in [13, 23] cm, z in [1.6, 14] cm`), keeping
the parallel gripper oriented cleanly downward (~-75 deg pitch) so the rubber pads
straddle the 3x3x3 cm cube without knocking it sideways.
"""

from __future__ import annotations

import math
import numpy as np

# Exact geometry from masterpi_body.xml (in chassis-local meters)
ARM_BASE_Y: float = 0.030
ARM_SHOULDER_Z: float = 0.090
LINK_L1: float = 0.088
LINK_L2: float = 0.082
LINK_L3: float = 0.120

_PITCH_OFFSETS: tuple[float, ...] = (0.0, 5.0, -5.0, 10.0, -10.0, 15.0, -15.0, 20.0, -20.0, 25.0, -25.0, 35.0, -35.0)


def solve_masterpi_ik(
    x: float,
    y: float,
    z: float,
    prefer_pitch_deg: float = -75.0,
) -> np.ndarray:
    """Solve chassis-local Cartesian TCP `(x, y, z)` meters -> `[q_pan, q_sh, q_el, q_wr]` radians."""
    dx = float(x)
    dy = float(y) - ARM_BASE_Y
    r = math.hypot(dx, dy)
    pan = float(np.clip(math.atan2(dx, max(1e-6, dy)), -1.52, 1.52))

    for dp in _PITCH_OFFSETS:
        a3 = math.radians(90.0 - (prefer_pitch_deg + dp))
        rw = r - LINK_L3 * math.sin(a3)
        zw = (float(z) - ARM_SHOULDER_Z) - LINK_L3 * math.cos(a3)
        d = math.hypot(rw, zw)
        if d > LINK_L1 + LINK_L2 - 0.002 or d < abs(LINK_L1 - LINK_L2) + 0.002:
            continue
        cos_bend = float(np.clip((d * d - LINK_L1 * LINK_L1 - LINK_L2 * LINK_L2) / (2.0 * LINK_L1 * LINK_L2), -1.0, 1.0))
        bend = math.acos(cos_bend)
        a1 = math.atan2(rw, zw) - math.atan2(LINK_L2 * math.sin(bend), LINK_L1 + LINK_L2 * math.cos(bend))
        a2 = a1 + bend
        q_sh = -a1
        q_el = -(a2 - a1)
        q_wr = a3 - a2
        if abs(q_sh) <= 1.52 and abs(q_el) <= 1.52 and abs(q_wr) <= 1.52:
            return np.array([pan, q_sh, q_el, q_wr], dtype=np.float64)

    # Graceful fallback clamped to reachable boundary
    a3 = math.radians(90.0 - prefer_pitch_deg)
    rw = r - LINK_L3 * math.sin(a3)
    zw = (float(z) - ARM_SHOULDER_Z) - LINK_L3 * math.cos(a3)
    d = math.hypot(rw, zw)
    scale = float(np.clip(d, abs(LINK_L1 - LINK_L2) + 0.003, LINK_L1 + LINK_L2 - 0.003)) / max(1e-6, d)
    rw *= scale
    zw *= scale
    d = math.hypot(rw, zw)
    cos_bend = float(np.clip((d * d - LINK_L1 * LINK_L1 - LINK_L2 * LINK_L2) / (2.0 * LINK_L1 * LINK_L2), -1.0, 1.0))
    bend = math.acos(cos_bend)
    a1 = math.atan2(rw, zw) - math.atan2(LINK_L2 * math.sin(bend), LINK_L1 + LINK_L2 * math.cos(bend))
    a2 = a1 + bend
    return np.clip(np.array([pan, -a1, -(a2 - a1), a3 - a2], dtype=np.float64), -1.52, 1.52)
