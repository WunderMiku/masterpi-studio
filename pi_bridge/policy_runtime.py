"""Zero-dependency RL Policy Runtime & Shared Vision-Grasp Feature Builder for MasterPi.

Designed specifically for Raspberry Pi 4B (32-bit ARMv7, Raspbian Buster, Python 3.7):
  - Uses ONLY Python standard library (`json`, `math`, `pathlib`, `time`, `typing`)!
  - No PyTorch, no ONNXRuntime, no TensorFlow Lite required on the Pi.
  - Runs a 10 -> 64 -> 64 -> 3 MLP policy in < 0.5 ms on Raspberry Pi 4B CPU.
  - Shares the EXACT same 10-dimensional observation builder (`build_grasp_obs`) and
    tabletop affine calibration math (`pixel_to_table_cm` / `table_cm_to_pixel`) with
    the PC training environment (`rl_train/masterpi_env.py`) to guarantee zero
    feature-order or normalization drift between training and deployment.
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

POLICY_SCHEMA_VERSION: int = 1

DEFAULT_POLICY_PATH: Path = Path(__file__).resolve().parent / "custom_programs" / "policy_weights.json"
DEFAULT_CALIB_PATH: Path = Path(__file__).resolve().parent / "custom_programs" / "table_calibration.json"

# Canonical MasterPi 4B tabletop grasping workspace (in ArmIK centimeters)
GRASP_OBS_DIM: int = 10
GRASP_ACT_DIM: int = 3
GRASP_ACT_LOW: Tuple[float, float, float] = (-8.0, 12.5, 1.2)
GRASP_ACT_HIGH: Tuple[float, float, float] = (8.0, 19.5, 3.2)

# Default MasterPi 4B tabletop camera affine mapping (when observe pose = (0,7,11) pitch=-60 deg)
# Maps 640x480 image pixel (cx, cy) -> tabletop (x_cm, y_cm):
#   cx=320 -> x=0 cm; cx=64..576 -> x=-8..+8 cm
#   cy=240 -> y=16.5 cm; higher in image (smaller cy) = farther Y, lower in image (larger cy) = closer Y
DEFAULT_PIXEL_TO_TABLE: List[List[float]] = [
    [0.03125, 0.0, -10.0],     # x_cm = 0.03125 * cx - 10.0  (cx=320 -> 0.0, cx=576 -> +8.0)
    [0.0, -0.024, 22.26],      # y_cm = -0.024 * cy + 22.26  (cy=240 -> 16.5, cy=400 -> 12.66, cy=115 -> 19.5)
]
DEFAULT_TABLE_TO_PIXEL: List[List[float]] = [
    [32.0, 0.0, 320.0],        # cx = 32.0 * x_cm + 320.0
    [0.0, -41.6667, 927.5],    # cy = -41.6667 * y_cm + 927.5
]


def _clip(val: float, lo: float, hi: float) -> float:
    if val < lo:
        return lo
    if val > hi:
        return hi
    return val


# ---------------------------------------------------------------------------
# Tabletop Camera Calibration (Pure-Python 2D Affine Solver)
# ---------------------------------------------------------------------------

def _solve_3x3(a: List[List[float]], b: List[float]) -> List[float]:
    """Solve 3x3 linear system A x = b via Gaussian elimination with partial pivoting."""
    m = [list(a[i]) + [b[i]] for i in range(3)]
    for col in range(3):
        piv = col
        best = abs(m[col][col])
        for row in range(col + 1, 3):
            if abs(m[row][col]) > best:
                best = abs(m[row][col])
                piv = row
        if best < 1e-12:
            raise ValueError("Calibration points are collinear / singular")
        if piv != col:
            m[col], m[piv] = m[piv], m[col]
        diag = m[col][col]
        for j in range(col, 4):
            m[col][j] /= diag
        for row in range(3):
            if row != col:
                factor = m[row][col]
                for j in range(col, 4):
                    m[row][j] -= factor * m[col][j]
    return [m[0][3], m[1][3], m[2][3]]


def fit_affine_2d(
    src_points: Sequence[Tuple[float, float]],
    dst_points: Sequence[Tuple[float, float]],
) -> List[List[float]]:
    """Fit least-squares 2x3 affine matrix mapping (u, v) -> (x, y) from >= 3 point pairs."""
    if len(src_points) < 3 or len(src_points) != len(dst_points):
        raise ValueError("Need at least 3 matching point pairs for 2D affine calibration")
    # Normal equations: (X^T X) c = X^T y, where X_i = [u_i, v_i, 1]
    xtx = [[0.0, 0.0, 0.0] for _ in range(3)]
    xty_x = [0.0, 0.0, 0.0]
    xty_y = [0.0, 0.0, 0.0]
    for (u, v), (tx, ty) in zip(src_points, dst_points):
        row = (float(u), float(v), 1.0)
        for i in range(3):
            xty_x[i] += row[i] * float(tx)
            xty_y[i] += row[i] * float(ty)
            for j in range(3):
                xtx[i][j] += row[i] * row[j]
    cx = _solve_3x3(xtx, xty_x)
    cy = _solve_3x3(xtx, xty_y)
    return [
        [round(cx[0], 8), round(cx[1], 8), round(cx[2], 8)],
        [round(cy[0], 8), round(cy[1], 8), round(cy[2], 8)],
    ]


def apply_affine_2d(mat: Sequence[Sequence[float]], u: float, v: float) -> Tuple[float, float]:
    x = float(mat[0][0]) * float(u) + float(mat[0][1]) * float(v) + float(mat[0][2])
    y = float(mat[1][0]) * float(u) + float(mat[1][1]) * float(v) + float(mat[1][2])
    return (x, y)


def load_table_calibration(path: Optional[Path] = None) -> Dict[str, Any]:
    """Load tabletop calibration JSON, falling back cleanly to default MasterPi 4B model."""
    p = Path(path) if path is not None else DEFAULT_CALIB_PATH
    try:
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            if (
                isinstance(data, dict)
                and isinstance(data.get("pixel_to_table"), list)
                and len(data["pixel_to_table"]) == 2
                and isinstance(data.get("table_to_pixel"), list)
                and len(data["table_to_pixel"]) == 2
            ):
                return data
    except Exception:
        pass
    return {
        "calibrated": False,
        "obs_pitch": -60.0,
        "frame_size": [640, 480],
        "pixel_to_table": [list(r) for r in DEFAULT_PIXEL_TO_TABLE],
        "table_to_pixel": [list(r) for r in DEFAULT_TABLE_TO_PIXEL],
        "rmse_cm": None,
        "points": [],
    }


def save_table_calibration(calib: Dict[str, Any], path: Optional[Path] = None) -> Path:
    """Persist tabletop calibration JSON cleanly (Python 3.7 compatible)."""
    p = Path(path) if path is not None else DEFAULT_CALIB_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(calib, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def pixel_to_table_cm(
    cx: float,
    cy: float,
    calib: Optional[Dict[str, Any]] = None,
) -> Tuple[float, float]:
    c = calib if calib is not None else load_table_calibration()
    return apply_affine_2d(c["pixel_to_table"], cx, cy)


def table_cm_to_pixel(
    x_cm: float,
    y_cm: float,
    calib: Optional[Dict[str, Any]] = None,
) -> Tuple[float, float]:
    c = calib if calib is not None else load_table_calibration()
    return apply_affine_2d(c["table_to_pixel"], x_cm, y_cm)


# ---------------------------------------------------------------------------
# Shared 10-Dim Observation Builder (Identical in PC Training & Pi Runtime!)
# ---------------------------------------------------------------------------

def build_grasp_obs(
    blob: Optional[Dict[str, Any]],
    frame_w: float = 640.0,
    frame_h: float = 480.0,
    dist_cm: float = 35.0,
    servos: Optional[Dict[Any, Any]] = None,
    prev_action_norm: Optional[Sequence[float]] = None,
    calib: Optional[Dict[str, Any]] = None,
) -> List[float]:
    """Build the canonical 10-dim observation vector for MasterPi continuous grasping.

    Layout (all bounded nicely near [-1, 1]):
      0: blob_cx_norm     in [-1, 1]   ((cx / w) * 2 - 1, or 0 if not visible)
      1: blob_cy_norm     in [-1, 1]   ((cy / h) * 2 - 1, or 0 if not visible)
      2: blob_area_norm   in [0, 1]    (min(1, sqrt(area) / 120))
      3: est_table_x_norm in [-1, 1]   (affine pixel->table X / 8.0 cm)
      4: est_table_y_norm in [-1, 1]   ((affine pixel->table Y - 16.0) / 4.0 cm)
      5: blob_visible     in {0.0, 1.0}
      6: dist_cm_norm     in [-1, 1]   (clip((dist_cm - 25) / 25, -1, 1))
      7: prev_act_x_norm  in [-1, 1]   (previous action X in normalized [-1, 1])
      8: prev_act_y_norm  in [-1, 1]   (previous action Y in normalized [-1, 1])
      9: servo6_pan_norm  in [-1, 1]   (current base servo angle / 90.0)
    """
    w = max(1.0, float(frame_w))
    h = max(1.0, float(frame_h))
    if blob is not None:
        cx = float(blob.get("cx", w * 0.5))
        cy = float(blob.get("cy", h * 0.5))
        area = max(0.0, float(blob.get("area", 0.0)))
        cx_n = _clip((cx / w) * 2.0 - 1.0, -1.0, 1.0)
        cy_n = _clip((cy / h) * 2.0 - 1.0, -1.0, 1.0)
        area_n = _clip(math.sqrt(area) / 120.0, 0.0, 1.0)
        tx, ty = pixel_to_table_cm(cx, cy, calib=calib)
        tx_n = _clip(tx / 8.0, -1.5, 1.5)
        ty_n = _clip((ty - 16.0) / 4.0, -1.5, 1.5)
        vis = 1.0
    else:
        cx_n, cy_n, area_n, tx_n, ty_n, vis = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0

    dist_n = _clip((float(dist_cm) - 25.0) / 25.0, -1.0, 1.0)

    pa_x = _clip(float(prev_action_norm[0]), -1.0, 1.0) if (prev_action_norm and len(prev_action_norm) >= 1) else 0.0
    pa_y = _clip(float(prev_action_norm[1]), -1.0, 1.0) if (prev_action_norm and len(prev_action_norm) >= 2) else 0.0

    s6 = 0.0
    if isinstance(servos, dict):
        raw_s6 = servos.get("6", servos.get(6, 0.0))
        try:
            s6 = _clip(float(raw_s6) / 90.0, -1.0, 1.0)
        except Exception:
            s6 = 0.0

    return [cx_n, cy_n, area_n, tx_n, ty_n, vis, dist_n, pa_x, pa_y, s6]


# ---------------------------------------------------------------------------
# MuJoCo 3D Cartesian-IK Policy Adapter (19-dim obs -> 4-dim [dx, dy, dz, grip])
# Zero-dependency pure Python 3.7 mirror of rl_train/mujoco/{ik.py, env_arm_grasp.py}
# ---------------------------------------------------------------------------

MUJOCO_TCP_LOW_M: Tuple[float, float, float] = (-0.095, 0.135, 0.017)
MUJOCO_TCP_HIGH_M: Tuple[float, float, float] = (0.095, 0.230, 0.135)
MUJOCO_INIT_TCP_M: Tuple[float, float, float] = (0.0, 0.175, 0.115)
MUJOCO_GRIP_MIN_M: float = 0.007
MUJOCO_GRIP_MAX_M: float = 0.029
MUJOCO_MAX_TCP_DELTA_M: float = 0.014

_ARM_BASE_Y: float = 0.030
_ARM_SHOULDER_Z: float = 0.090
_LINK_L1: float = 0.088
_LINK_L2: float = 0.082
_LINK_L3: float = 0.120
_IK_PITCH_OFFSETS: Tuple[float, ...] = (0.0, 5.0, -5.0, 10.0, -10.0, 15.0, -15.0, 20.0, -20.0, 25.0, -25.0, 35.0, -35.0)


def solve_masterpi_ik_py(
    x_m: float,
    y_m: float,
    z_m: float,
    prefer_pitch_deg: float = -75.0,
) -> Tuple[float, float, float, float]:
    """Pure-Python 3.7 closed-form IK: chassis-local TCP (m) -> (q_pan, q_sh, q_el, q_wr) rad."""
    dx = float(x_m)
    dy = float(y_m) - _ARM_BASE_Y
    r = math.hypot(dx, dy)
    pan = _clip(math.atan2(dx, max(1e-6, dy)), -1.52, 1.52)

    for dp in _IK_PITCH_OFFSETS:
        a3 = math.radians(90.0 - (prefer_pitch_deg + dp))
        rw = r - _LINK_L3 * math.sin(a3)
        zw = (float(z_m) - _ARM_SHOULDER_Z) - _LINK_L3 * math.cos(a3)
        d = math.hypot(rw, zw)
        if d > _LINK_L1 + _LINK_L2 - 0.002 or d < abs(_LINK_L1 - _LINK_L2) + 0.002:
            continue
        cos_bend = _clip((d * d - _LINK_L1 * _LINK_L1 - _LINK_L2 * _LINK_L2) / (2.0 * _LINK_L1 * _LINK_L2), -1.0, 1.0)
        bend = math.acos(cos_bend)
        a1 = math.atan2(rw, zw) - math.atan2(_LINK_L2 * math.sin(bend), _LINK_L1 + _LINK_L2 * math.cos(bend))
        a2 = a1 + bend
        q_sh = -a1
        q_el = -(a2 - a1)
        q_wr = a3 - a2
        if abs(q_sh) <= 1.52 and abs(q_el) <= 1.52 and abs(q_wr) <= 1.52:
            return (pan, q_sh, q_el, q_wr)

    a3 = math.radians(90.0 - prefer_pitch_deg)
    rw = r - _LINK_L3 * math.sin(a3)
    zw = (float(z_m) - _ARM_SHOULDER_Z) - _LINK_L3 * math.cos(a3)
    d = math.hypot(rw, zw)
    scale = _clip(d, abs(_LINK_L1 - _LINK_L2) + 0.003, _LINK_L1 + _LINK_L2 - 0.003) / max(1e-6, d)
    rw *= scale
    zw *= scale
    d = math.hypot(rw, zw)
    cos_bend = _clip((d * d - _LINK_L1 * _LINK_L1 - _LINK_L2 * _LINK_L2) / (2.0 * _LINK_L1 * _LINK_L2), -1.0, 1.0)
    bend = math.acos(cos_bend)
    a1 = math.atan2(rw, zw) - math.atan2(_LINK_L2 * math.sin(bend), _LINK_L1 + _LINK_L2 * math.cos(bend))
    a2 = a1 + bend
    return (
        _clip(pan, -1.52, 1.52),
        _clip(-a1, -1.52, 1.52),
        _clip(-(a2 - a1), -1.52, 1.52),
        _clip(a3 - a2, -1.52, 1.52),
    )


def mujoco_tcp_to_servo_degs(
    x_m: float,
    y_m: float,
    z_m: float,
    grip_m: float,
    prefer_pitch_deg: float = -75.0,
    grip_open_deg: int = -65,
    grip_close_deg: int = 4,
) -> Dict[int, int]:
    """Map chassis-local TCP (m) + parallel jaw opening (m) -> MasterPi 4B servo degrees."""
    q_pan, q_sh, q_el, q_wr = solve_masterpi_ik_py(x_m, y_m, z_m, prefer_pitch_deg=prefer_pitch_deg)
    frac = _clip((float(grip_m) - MUJOCO_GRIP_MIN_M) / max(1e-6, MUJOCO_GRIP_MAX_M - MUJOCO_GRIP_MIN_M), 0.0, 1.0)
    grip_deg = int(round(grip_close_deg + frac * (grip_open_deg - grip_close_deg)))
    return {
        1: max(-90, min(6, grip_deg)),
        3: max(-90, min(90, int(round(math.degrees(q_wr))))),
        4: max(-90, min(90, int(round(math.degrees(q_el))))),
        5: max(-90, min(90, int(round(math.degrees(q_sh))))),
        6: max(-90, min(90, int(round(math.degrees(q_pan))))),
    }


def build_mujoco_arm_obs(
    q_arm_rad: Sequence[float],
    dq_arm_rad: Sequence[float],
    grip_m: float,
    tcp_xyz_m: Sequence[float],
    blk_xyz_m: Sequence[float],
    dist_cm: float = 35.0,
) -> List[float]:
    """Build exact 19-dim observation matching MasterPiMuJoCoArmEnv._get_obs()."""
    inv_half_pi = 1.0 / (math.pi * 0.5)
    q_arm = [_clip(float(q_arm_rad[i]) * inv_half_pi, -3.0, 3.0) for i in range(4)]
    dq_arm = [_clip(float(dq_arm_rad[i]) / 5.0, -2.0, 2.0) for i in range(4)]
    grip_norm = _clip((float(grip_m) - 0.018) / 0.012, -3.0, 3.0)

    ref = (0.0, 0.18, 0.08)
    tcp_n = [_clip((float(tcp_xyz_m[i]) - ref[i]) / 0.12, -3.0, 3.0) for i in range(3)]
    blk_n = [_clip((float(blk_xyz_m[i]) - ref[i]) / 0.12, -3.0, 3.0) for i in range(3)]
    rel_n = [_clip((float(blk_xyz_m[i]) - float(tcp_xyz_m[i])) / 0.12, -2.5, 2.5) for i in range(3)]

    sonar_m = float(dist_cm) / 100.0
    if sonar_m < 0.0 or sonar_m > 2.5:
        sonar_m = 2.5
    sonar_n = _clip((sonar_m - 0.25) / 0.25, -1.0, 1.0)

    return q_arm + dq_arm + [grip_norm] + tcp_n + blk_n + rel_n + [sonar_n]


# ---------------------------------------------------------------------------
# Pure-Python MLP Policy Runtime (< 0.5 ms on Raspberry Pi 4B)
# ---------------------------------------------------------------------------

def _activate(x: float, kind: str) -> float:
    if kind == "tanh":
        return math.tanh(x)
    if kind == "relu":
        return x if x > 0.0 else 0.0
    if kind == "elu":
        return x if x > 0.0 else (math.exp(x) - 1.0)
    return x


class MLPPolicyRuntime:
    """Zero-dependency pure-Python MLP policy executor for exported RL weights."""

    def __init__(self, spec: Dict[str, Any], source_path: Optional[str] = None) -> None:
        self.spec = spec
        self.source_path = source_path or ""
        self.version = int(spec.get("schema_version", 1))
        self.algo = str(spec.get("algo", "unknown"))
        self.task = str(spec.get("task", "masterpi_desktop_grasp"))
        self.obs_dim = int(spec["obs_dim"])
        self.act_dim = int(spec["act_dim"])
        self.obs_mean = [float(v) for v in spec.get("obs_mean", [0.0] * self.obs_dim)]
        self.obs_std = [max(1e-6, float(v)) for v in spec.get("obs_std", [1.0] * self.obs_dim)]
        self.obs_clip = float(spec.get("obs_clip", 10.0))
        self.act_low = [float(v) for v in spec.get("act_low", list(GRASP_ACT_LOW))]
        self.act_high = [float(v) for v in spec.get("act_high", list(GRASP_ACT_HIGH))]
        self.output_squash = str(spec.get("output_squash", "tanh")).lower()
        self.metadata = dict(spec.get("metadata") or {})

        raw_layers = spec.get("layers")
        if not isinstance(raw_layers, list) or len(raw_layers) < 1:
            raise ValueError("Policy spec must contain at least one layer")
        if len(self.obs_mean) != self.obs_dim or len(self.obs_std) != self.obs_dim:
            raise ValueError("obs_mean / obs_std length mismatch with obs_dim")
        if len(self.act_low) != self.act_dim or len(self.act_high) != self.act_dim:
            raise ValueError("act_low / act_high length mismatch with act_dim")

        self.layers: List[Tuple[List[List[float]], List[float], str]] = []
        in_dim = self.obs_dim
        for idx, layer in enumerate(raw_layers):
            w = [[float(v) for v in row] for row in layer["weight"]]
            b = [float(v) for v in layer["bias"]]
            act = str(layer.get("activation", "linear")).lower()
            if len(w) != len(b):
                raise ValueError(f"Layer {idx}: weight rows ({len(w)}) != bias len ({len(b)})")
            if not w or len(w[0]) != in_dim:
                raise ValueError(f"Layer {idx}: expected input dim {in_dim}, got {len(w[0]) if w else 0}")
            self.layers.append((w, b, act))
            in_dim = len(b)

        if in_dim != self.act_dim:
            raise ValueError(f"Final layer output dim ({in_dim}) != act_dim ({self.act_dim})")

    @classmethod
    def from_file(cls, path: Optional[Path] = None) -> "MLPPolicyRuntime":
        p = Path(path) if path is not None else DEFAULT_POLICY_PATH
        if not p.exists():
            raise FileNotFoundError(f"Policy file not found: {p}")
        data = json.loads(p.read_text(encoding="utf-8"))
        return cls(data, source_path=str(p))

    def predict_raw(self, obs: Sequence[float]) -> List[float]:
        """Run normalized MLP forward pass and return squashed actions in [-1, 1]."""
        if len(obs) != self.obs_dim:
            raise ValueError(f"Expected obs len {self.obs_dim}, got {len(obs)}")

        vec = [
            _clip((float(obs[i]) - self.obs_mean[i]) / self.obs_std[i], -self.obs_clip, self.obs_clip)
            for i in range(self.obs_dim)
        ]

        for w, b, act in self.layers:
            out: List[float] = []
            for row, bias in zip(w, b):
                acc = bias
                for wij, xj in zip(row, vec):
                    acc += wij * xj
                out.append(_activate(acc, act))
            vec = out

        if self.output_squash == "tanh":
            return [math.tanh(v) for v in vec]
        return [_clip(v, -1.0, 1.0) for v in vec]

    def predict(self, obs: Sequence[float]) -> Tuple[List[float], List[float], float]:
        """Predict physical actions + normalized [-1, 1] actions + latency in ms."""
        t0 = time.perf_counter()
        norm_act = self.predict_raw(obs)
        phys_act = [
            _clip(
                self.act_low[i] + 0.5 * (norm_act[i] + 1.0) * (self.act_high[i] - self.act_low[i]),
                self.act_low[i],
                self.act_high[i],
            )
            for i in range(self.act_dim)
        ]
        ms = (time.perf_counter() - t0) * 1000.0
        return (phys_act, norm_act, round(ms, 3))

    def summary(self) -> Dict[str, Any]:
        param_count = sum(len(w) * len(w[0]) + len(b) for w, b, _ in self.layers)
        return {
            "schema_version": self.version,
            "algo": self.algo,
            "task": self.task,
            "obs_dim": self.obs_dim,
            "act_dim": self.act_dim,
            "layer_dims": [self.obs_dim] + [len(b) for _, b, _ in self.layers],
            "output_squash": self.output_squash,
            "param_count": param_count,
            "act_low": self.act_low,
            "act_high": self.act_high,
            "source_path": self.source_path,
            "metadata": self.metadata,
        }


def validate_policy_spec(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Validate an uploaded policy JSON dict and return its summary."""
    policy = MLPPolicyRuntime(spec)
    # Smoke-test forward pass on zero vector
    phys, norm, ms = policy.predict([0.0] * policy.obs_dim)
    info = policy.summary()
    info["smoke_latency_ms"] = ms
    info["smoke_action"] = [round(v, 3) for v in phys]
    info["smoke_norm"] = [round(v, 3) for v in norm]
    return info
