"""Mobile-First Teach-by-Showing Calibration & Deterministic Pick-and-Lift Tool.

Served directly by `pi_bridge` at `http://<Pi-IP>:9040/calib` (zero external CDNs,
portrait phone friendly, 100% Python 3.7 compatible, works in Simulator & on real Pi).

Why this bypasses simulation & IK errors completely:
- Instead of guessing link lengths, servo horn zero offsets, camera tilt, or weak-servo
  gravity sag, the user places a block at 1-4 spots, taps its pixel (u, v) on the phone
  (or uses auto-detection), nudges the claw with thumb buttons until the real jaws
  straddle the block, and saves the REAL verified joint angles `{3, 4, 5, 6}`.
- Given any new block pixel (u, v), we map `(u, v) -> {3, 4, 5, 6}` directly in
  verified joint space (constant for 1 pt, segment blend for 2 pts, 2D affine least
  squares for >=3 pts), cancelling out camera extrinsics, horn offsets, and sag.
- Also auto-dumps installed Hiwonder `ArmIK` link parameters and lets the user export
  a single JSON (`grasp_calibration.json`) to calibrate PC simulations/IK offline.
"""

from __future__ import annotations

import copy
import json
import math
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .hal import HOME_POSE, PULSE_MAX, PULSE_MIN, SERVO_LIMITS, clamp_servo_angle

DEFAULT_GRASP_CALIB_PATH: Path = (
    Path(__file__).resolve().parent / "custom_programs" / "grasp_calibration.json"
)

# Default downward tabletop observation pose (camera sees front desk clearly)
DEFAULT_OBSERVE_POSE: Dict[str, int] = {
    "1": -65,
    "3": 68,
    "4": -72,
    "5": 24,
    "6": 0,
}

# Verified safe side drop pose
DEFAULT_DROP_POSE: Dict[str, int] = {
    "1": -65,
    "3": 55,
    "4": -60,
    "5": 20,
    "6": -72,
}

# Verified lifting offset across near/far MasterPi 4B workspace (raises TCP ~5-6 cm)
DEFAULT_HOVER_OFFSET: Dict[str, int] = {
    "3": 10,
    "4": 10,
    "5": 20,
    "6": 0,
}


def deg_to_pulse_for_mode(deg: float, hal_mode: str = "rpi4b") -> int:
    """Convert signed angle (-90..90) to PWM pulse matching the active HAL polarity."""
    if str(hal_mode).lower() == "rpi4b":
        pulse = round(1500.0 - (float(deg) / 90.0) * 1000.0)
    else:
        pulse = round(1500.0 + (float(deg) / 90.0) * 1000.0)
    return max(PULSE_MIN, min(PULSE_MAX, int(pulse)))


def default_grasp_calib() -> Dict[str, Any]:
    return {
        "version": 1,
        "updated_at": 0.0,
        "color": "red",
        "observe_pose": dict(DEFAULT_OBSERVE_POSE),
        "drop_pose": dict(DEFAULT_DROP_POSE),
        "drop_bins": {},
        "hover_offset": dict(DEFAULT_HOVER_OFFSET),
        "gripper_open_deg": -65,
        "gripper_close_deg": 4,
        "zero_pose_deg": None,
        "zero_pose_pulse": None,
        "arm_ik_dump": None,
        "points": [],
    }


def load_grasp_calib(path: Optional[Path] = None) -> Dict[str, Any]:
    p = Path(path) if path is not None else DEFAULT_GRASP_CALIB_PATH
    base = default_grasp_calib()
    if not p.exists():
        return base
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            for k, v in raw.items():
                base[k] = v
    except Exception:
        pass
    return base


def save_grasp_calib(calib: Dict[str, Any], path: Optional[Path] = None) -> Path:
    p = Path(path) if path is not None else DEFAULT_GRASP_CALIB_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    out = copy.deepcopy(calib)
    out["updated_at"] = round(time.time(), 2)
    p.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# Auto-Dump Official Hiwonder ArmIK Parameters (No Ruler Needed)
# ---------------------------------------------------------------------------

def dump_arm_ik_params(hal: Any) -> Dict[str, Any]:
    """Inspect installed Hiwonder ArmIK / kinematics modules for real link lengths."""
    info: Dict[str, Any] = {
        "available": False,
        "hal_mode": getattr(hal, "mode", "unknown"),
        "modules": {},
    }
    candidates = (
        ("ArmIK.InverseKinematics", "IK"),
        ("ArmIK.Transform", None),
        ("ArmIK.ArmMoveIK", "ArmIK"),
        ("kinematics.inverse_kinematics", "IK"),
        ("kinematics.transform", None),
        ("kinematics.arm_move_ik", "ArmIK"),
    )
    numeric_keys = (
        "l1", "l2", "l3", "l4", "r", "length", "base_height",
        "offset", "servo3", "servo4", "servo5", "servo6",
    )
    found_any = False
    for mod_name, cls_name in candidates:
        try:
            mod = __import__(mod_name, fromlist=["*"])
        except Exception as exc:
            info["modules"][mod_name] = {"error": str(exc)}
            continue

        entry: Dict[str, Any] = {"file": getattr(mod, "__file__", "")}
        for attr in dir(mod):
            low = attr.lower()
            if attr.startswith("_"):
                continue
            if any(k in low for k in numeric_keys):
                val = getattr(mod, attr, None)
                if isinstance(val, (int, float, str)):
                    entry[attr] = val
                elif isinstance(val, dict) and len(val) <= 12:
                    entry[attr] = {str(k): v for k, v in val.items() if isinstance(v, (int, float, str))}

        if cls_name is not None and hasattr(mod, cls_name):
            try:
                inst = getattr(mod, cls_name)()
                inst_attrs: Dict[str, Any] = {}
                for attr in dir(inst):
                    if attr.startswith("_"):
                        continue
                    val = getattr(inst, attr, None)
                    if isinstance(val, (int, float)):
                        inst_attrs[attr] = round(float(val), 4)
                    elif isinstance(val, dict) and len(val) <= 12:
                        inst_attrs[attr] = {
                            str(k): v for k, v in val.items() if isinstance(v, (int, float, str))
                        }
                if inst_attrs:
                    entry[cls_name + "_instance"] = inst_attrs
            except Exception as exc:
                entry[cls_name + "_init_error"] = str(exc)

        info["modules"][mod_name] = entry
        found_any = True

    info["available"] = found_any
    return info


# ---------------------------------------------------------------------------
# Direct Pixel (u, v) -> Verified Joint Angles {3, 4, 5, 6} Fitting
# ---------------------------------------------------------------------------

def _solve_3x3_safe(a: List[List[float]], b: List[float]) -> Optional[List[float]]:
    """Gaussian elimination with partial pivoting (returns None if singular)."""
    m = [list(a[i]) + [b[i]] for i in range(3)]
    for col in range(3):
        piv = max(range(col, 3), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-9:
            return None
        m[col], m[piv] = m[piv], m[col]
        div = m[col][col]
        for j in range(col, 4):
            m[col][j] /= div
        for r in range(3):
            if r == col:
                continue
            fac = m[r][col]
            for j in range(col, 4):
                m[r][j] -= fac * m[col][j]
    return [m[0][3], m[1][3], m[2][3]]


def _fit_affine_scalar(
    pts: Sequence[Tuple[float, float]], ys: Sequence[float]
) -> Optional[List[float]]:
    """Fit y = c0 * u + c1 * v + c2 via ridge-regularized normal equations."""
    n = len(pts)
    if n < 3:
        return None
    # Normalize pixels to ~[-1, 1] for numerical stability on 640x480
    ata = [[1e-4, 0.0, 0.0], [0.0, 1e-4, 0.0], [0.0, 0.0, 0.0]]
    aty = [0.0, 0.0, 0.0]
    for (u, v), y in zip(pts, ys):
        row = [(u - 320.0) / 320.0, (v - 240.0) / 240.0, 1.0]
        for i in range(3):
            aty[i] += row[i] * y
            for j in range(3):
                ata[i][j] += row[i] * row[j]
    return _solve_3x3_safe(ata, aty)


def _eval_affine_scalar(coef: Sequence[float], u: float, v: float) -> float:
    return coef[0] * ((u - 320.0) / 320.0) + coef[1] * ((v - 240.0) / 240.0) + coef[2]


def fit_pixel_to_joints(points: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute fit model & per-joint RMSE (deg) from taught calibration points."""
    n = len(points)
    if n == 0:
        return {"ready": False, "mode": "none", "count": 0, "rmse_deg": {}}

    uvs = [(float(p["u"]), float(p["v"])) for p in points]
    if n == 1:
        return {"ready": True, "mode": "constant", "count": 1, "rmse_deg": {"3": 0.0, "4": 0.0, "5": 0.0, "6": 0.0}}
    if n == 2:
        return {"ready": True, "mode": "segment", "count": 2, "rmse_deg": {"3": 0.0, "4": 0.0, "5": 0.0, "6": 0.0}}

    coeffs: Dict[str, List[float]] = {}
    rmse_deg: Dict[str, float] = {}
    for sid_str in ("3", "4", "5", "6"):
        ys = [float(p["servos"][sid_str]) for p in points]
        c = _fit_affine_scalar(uvs, ys)
        if c is None:
            return {"ready": True, "mode": "idw", "count": n, "rmse_deg": {}}
        coeffs[sid_str] = [round(x, 4) for x in c]
        errs = [(_eval_affine_scalar(c, u, v) - y) ** 2 for (u, v), y in zip(uvs, ys)]
        rmse_deg[sid_str] = round(math.sqrt(sum(errs) / float(n)), 2)

    return {
        "ready": True,
        "mode": "affine",
        "count": n,
        "coeffs": coeffs,
        "rmse_deg": rmse_deg,
    }


def predict_grasp_servos(
    calib: Dict[str, Any], u: float, v: float
) -> Tuple[Dict[int, int], Dict[int, int], str]:
    """Predict clamped (grasp_servos, hover_servos, mode) directly for pixel (u, v)."""
    points: List[Dict[str, Any]] = calib.get("points") or []
    if not points:
        raise ValueError("还没有任何示教标定点，请先在步骤 3 记录至少 1 个抓取点")

    fit = fit_pixel_to_joints(points)
    mode = fit["mode"]
    raw_deg: Dict[int, float] = {}

    if mode == "constant":
        p0 = points[0]["servos"]
        for sid in (3, 4, 5, 6):
            raw_deg[sid] = float(p0[str(sid)])
    elif mode == "segment":
        p0, p1 = points[0], points[1]
        dx = float(p1["u"]) - float(p0["u"])
        dy = float(p1["v"]) - float(p0["v"])
        denom = dx * dx + dy * dy
        t = 0.0 if denom < 1e-6 else ((u - float(p0["u"])) * dx + (v - float(p0["v"])) * dy) / denom
        t = max(-0.25, min(1.25, t))
        for sid in (3, 4, 5, 6):
            a = float(p0["servos"][str(sid)])
            b = float(p1["servos"][str(sid)])
            raw_deg[sid] = a + t * (b - a)
    elif mode == "affine":
        coeffs = fit["coeffs"]
        for sid in (3, 4, 5, 6):
            raw_deg[sid] = _eval_affine_scalar(coeffs[str(sid)], u, v)
    else:
        # Inverse distance weighting fallback (collinear points)
        weights: List[float] = []
        for p in points:
            d2 = (u - float(p["u"])) ** 2 + (v - float(p["v"])) ** 2
            weights.append(1.0 / max(1.0, d2))
        wsum = sum(weights)
        for sid in (3, 4, 5, 6):
            raw_deg[sid] = sum(w * float(p["servos"][str(sid)]) for w, p in zip(weights, points)) / wsum

    grip_open = clamp_servo_angle(1, float(calib.get("gripper_open_deg", -65)))
    hover_off = calib.get("hover_offset") or DEFAULT_HOVER_OFFSET

    grasp: Dict[int, int] = {1: grip_open}
    hover: Dict[int, int] = {1: grip_open}
    for sid in (3, 4, 5, 6):
        g_val = clamp_servo_angle(sid, raw_deg[sid])
        grasp[sid] = g_val
        h_val = clamp_servo_angle(sid, g_val + float(hover_off.get(str(sid), 0)))
        hover[sid] = h_val

    return grasp, hover, mode


# ---------------------------------------------------------------------------
# Deterministic Pick-and-Lift Runner (Safe, Thread-Controlled, E-Stop Aware)
# ---------------------------------------------------------------------------

class TeachGraspController:
    """Runs deterministic observe -> hover -> descend -> grip -> lift (-> drop) sequences."""

    def __init__(
        self,
        hal: Any,
        runner: Any = None,
        handover_cb: Optional[Callable[[], None]] = None,
    ) -> None:
        self._hal = hal
        self._runner = runner
        self._handover_cb = handover_cb
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._stop_evt = threading.Event()
        self._state: Dict[str, Any] = {
            "status": "idle",
            "phase": "idle",
            "message": "就绪",
            "last_uv": None,
            "last_grasp_servos": None,
            "last_hover_servos": None,
            "last_fit_mode": None,
            "updated_at": time.time(),
        }

    def get_state(self) -> Dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._state)

    def _set_state(self, **kwargs: Any) -> None:
        with self._lock:
            self._state.update(kwargs)
            self._state["updated_at"] = round(time.time(), 2)

    def stop(self, reason: str = "用户已停止") -> None:
        self._stop_evt.set()
        with self._lock:
            t = self._thread
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=0.4)
        self._set_state(status="stopped", phase="idle", message=reason)

    def handle_estop(self) -> None:
        self._stop_evt.set()
        self._set_state(status="stopped", phase="estop", message="已触发急停 E-STOP")

    def _sleep(self, sec: float) -> bool:
        """Sleep returning False immediately if stopped or E-Stop active."""
        deadline = time.time() + max(0.0, sec)
        while time.time() < deadline:
            if self._stop_evt.is_set() or self._hal.estop:
                return False
            time.sleep(min(0.05, max(0.0, deadline - time.time())))
        return not (self._stop_evt.is_set() or self._hal.estop)

    def _move(self, servos: Dict[int, int], duration_ms: int, settle_s: float = 0.25) -> bool:
        if self._stop_evt.is_set() or self._hal.estop:
            return False
        ok = self._hal.set_pwm_servos(servos, duration_ms=duration_ms)
        if not ok:
            return False
        return self._sleep(duration_ms / 1000.0 + settle_s)

    def start(
        self,
        color: Optional[str] = None,
        hover_only: bool = False,
        do_drop: bool = False,
        manual_uv: Optional[Tuple[float, float]] = None,
    ) -> Dict[str, Any]:
        if self._hal.estop:
            raise RuntimeError("急停状态中，请先解除急停")

        if self._runner is not None:
            try:
                self._runner.stop_program(reason="calib_pick")
            except Exception:
                pass
        if self._handover_cb is not None:
            self._handover_cb()

        calib = load_grasp_calib()
        target_color = str(color or calib.get("color", "red")).lower()
        if not calib.get("points"):
            raise ValueError("还没有标定点，请先在步骤 3 保存至少 1 个抓取点")

        self.stop("重新启动...")
        self._stop_evt = threading.Event()
        self._hal.stop_motors()

        def _worker() -> None:
            from .missions import detect_color_blobs, load_color_profiles

            try:
                obs_pose = {int(k): int(v) for k, v in (calib.get("observe_pose") or DEFAULT_OBSERVE_POSE).items()}
                drop_pose = {int(k): int(v) for k, v in (calib.get("drop_pose") or DEFAULT_DROP_POSE).items()}
                grip_open = clamp_servo_angle(1, float(calib.get("gripper_open_deg", -65)))
                grip_close = clamp_servo_angle(1, float(calib.get("gripper_close_deg", 4)))
                obs_pose[1] = grip_open

                # Step 1: Acquire target pixel (either manual tap or live detection from observe pose)
                if manual_uv is not None:
                    u, v = float(manual_uv[0]), float(manual_uv[1])
                    self._set_state(status="running", phase="target", message=f"使用手动点位 ({int(u)}, {int(v)})")
                else:
                    self._set_state(status="running", phase="observe", message="前往俯视观察位...")
                    if not self._move(obs_pose, duration_ms=700, settle_s=0.35):
                        return
                    profs = load_color_profiles()
                    blob = None
                    for _ in range(4):
                        frame = self._hal.get_frame()
                        blobs = detect_color_blobs(frame, colors=[target_color], min_pixels=10, profiles=profs)
                        if blobs:
                            blob = blobs[0]
                            break
                        if not self._sleep(0.15):
                            return
                    if blob is None:
                        self._set_state(
                            status="error",
                            phase="not_found",
                            message=f"未检测到 {target_color} 色块，请检查光线/吸色或在画面上直接点击目标",
                        )
                        return
                    u, v = float(blob["cx"]), float(blob["cy"])

                grasp_pose, hover_pose, mode = predict_grasp_servos(calib, u, v)
                self._set_state(
                    last_uv=[round(u, 1), round(v, 1)],
                    last_grasp_servos={str(k): int(val) for k, val in grasp_pose.items()},
                    last_hover_servos={str(k): int(val) for k, val in hover_pose.items()},
                    last_fit_mode=mode,
                )

                # Step 2: Hover above block (open jaws)
                self._set_state(
                    phase="hover",
                    message=f"悬停对准 ({int(u)}, {int(v)}) [算法:{mode}]...",
                )
                if not self._move(hover_pose, duration_ms=750, settle_s=0.3):
                    return

                if hover_only:
                    self._set_state(
                        status="done",
                        phase="hover_done",
                        message=f"悬停对准完成！请肉眼确认爪子是否在方块正上方 (模式={mode})",
                    )
                    return

                # Step 3: Descend smoothly to verified grasp pose (open jaws)
                self._set_state(phase="descend", message="平稳下爪到目标位置...")
                if not self._move(grasp_pose, duration_ms=650, settle_s=0.25):
                    return

                # Step 4: Close gripper & hold briefly
                self._set_state(phase="grip", message="合爪抓取中...")
                if not self._move({1: grip_close}, duration_ms=420, settle_s=0.45):
                    return

                # Step 5: Lift straight up to hover height!
                lift_pose = dict(hover_pose)
                lift_pose[1] = grip_close
                self._set_state(phase="lift", message="抬起方块...")
                if not self._move(lift_pose, duration_ms=700, settle_s=0.35):
                    return

                if not do_drop:
                    self._set_state(
                        status="done",
                        phase="lifted",
                        message="抓取并抬起完成！",
                    )
                    return

                # Optional Step 6: Carry to drop zone & release
                self._set_state(phase="drop_move", message="移动到放料区...")
                carry_pose = dict(drop_pose)
                carry_pose[1] = grip_close
                if not self._move(carry_pose, duration_ms=900, settle_s=0.3):
                    return
                self._set_state(phase="release", message="松爪放料...")
                if not self._move({1: grip_open}, duration_ms=420, settle_s=0.3):
                    return
                self._set_state(phase="return", message="回到俯视位...")
                if not self._move(obs_pose, duration_ms=750, settle_s=0.2):
                    return
                self._set_state(status="done", phase="complete", message="抓取→抬起→放料 全流程完成！")
            except Exception as exc:
                self._set_state(status="error", phase="error", message=f"执行出错: {exc}")

        t = threading.Thread(target=_worker, daemon=True, name="teach-grasp-worker")
        with self._lock:
            self._thread = t
        t.start()
        return self.get_state()


# ---------------------------------------------------------------------------
# Mobile-First Zero-Dependency Web UI (/calib)
# ---------------------------------------------------------------------------

CALIB_HTML: str = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no"/>
<title>MasterPi 手机示教标定与一键抓取</title>
<style>
  :root {
    --bg: #f4f6f9; --card: #ffffff; --ink: #1f2328; --muted: #5f6672;
    --line: #dfe3e8; --blue: #1a73e8; --blue-bg: #e8f0fe;
    --green: #188038; --green-bg: #e6f4ea; --red: #d93025; --red-bg: #fce8e6;
    --amber: #b06000; --amber-bg: #fef7e0;
  }
  * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
  body {
    margin: 0; padding-bottom: 48px;
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", Roboto, sans-serif;
    background: var(--bg); color: var(--ink); font-size: 14px; line-height: 1.45;
  }
  .topbar {
    position: sticky; top: 0; z-index: 30; background: #fff; border-bottom: 1px solid var(--line);
    padding: 10px 14px; display: flex; align-items: center; justify-content: space-between; gap: 8px;
  }
  .title { font-weight: 700; font-size: 15px; display: flex; align-items: center; gap: 6px; }
  .badge { font-size: 11px; padding: 2px 8px; border-radius: 999px; background: var(--blue-bg); color: var(--blue); font-weight: 600; }
  .estop {
    background: var(--red); color: #fff; border: none; border-radius: 999px;
    padding: 8px 15px; font-weight: 700; font-size: 13px; cursor: pointer;
  }
  .estop.cleared { background: var(--amber); }
  .wrap { max-width: 680px; margin: 0 auto; padding: 12px; }
  .card {
    background: var(--card); border: 1px solid var(--line); border-radius: 14px;
    padding: 14px; margin-bottom: 12px; box-shadow: 0 1px 2px rgba(0,0,0,0.04);
  }
  h2 { margin: 0 0 6px; font-size: 16px; display: flex; align-items: center; justify-content: space-between; }
  .sub { margin: 0 0 10px; font-size: 12.5px; color: var(--muted); }
  .video-wrap {
    position: relative; width: 100%; aspect-ratio: 4/3; background: #111827;
    border-radius: 10px; overflow: hidden; border: 1px solid var(--line); touch-action: manipulation;
  }
  .video-wrap img { width: 100%; height: 100%; object-fit: fill; display: block; }
  .crosshair {
    position: absolute; width: 24px; height: 24px; margin-left: -12px; margin-top: -12px;
    border: 2px solid #ffeb3b; border-radius: 50%; pointer-events: none;
    box-shadow: 0 0 0 1px rgba(0,0,0,0.6); display: none;
  }
  .crosshair::after {
    content: ""; position: absolute; left: 50%; top: 50%; width: 4px; height: 4px;
    margin: -2px 0 0 -2px; background: #ff3d00; border-radius: 50%;
  }
  .meta-row {
    display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap;
    gap: 6px; margin-top: 8px; font-size: 12px; color: var(--muted);
  }
  .servo-row { padding: 8px 0; border-top: 1px solid #eef0f3; }
  .servo-row:first-child { border-top: none; padding-top: 0; }
  .servo-head {
    display: flex; justify-content: space-between; align-items: center;
    font-size: 13px; font-weight: 600; margin-bottom: 4px;
  }
  .servo-val { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; color: var(--blue); }
  .servo-ctrl { display: flex; align-items: center; gap: 5px; }
  .servo-ctrl input[type=range] { flex: 1; height: 28px; accent-color: var(--blue); }
  .nudge {
    border: 1px solid var(--line); background: #f8f9fa; color: var(--ink);
    border-radius: 8px; padding: 6px 8px; font-size: 12px; font-weight: 700; min-width: 36px;
    cursor: pointer; touch-action: manipulation;
  }
  .nudge:active { background: var(--blue-bg); border-color: var(--blue); }
  .btn-row { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
  button.btn {
    flex: 1 1 auto; min-width: 96px; border: 1px solid var(--line); background: #fff;
    color: var(--ink); border-radius: 10px; padding: 10px 12px; font-size: 13.5px;
    font-weight: 600; cursor: pointer; touch-action: manipulation;
  }
  button.btn:active { transform: scale(0.98); }
  button.primary { background: var(--blue); border-color: var(--blue); color: #fff; }
  button.green { background: var(--green); border-color: var(--green); color: #fff; }
  button.warn { background: var(--amber-bg); border-color: #f9ab00; color: var(--amber); }
  button.danger { background: var(--red-bg); border-color: #f5c2c0; color: var(--red); }
  .chip-row { display: flex; gap: 8px; margin: 8px 0; }
  .chip {
    border: 1px solid var(--line); background: #fff; border-radius: 999px;
    padding: 6px 14px; font-size: 13px; font-weight: 600; cursor: pointer;
  }
  .chip.on-red { background: var(--red-bg); border-color: var(--red); color: var(--red); }
  .chip.on-green { background: var(--green-bg); border-color: var(--green); color: var(--green); }
  .chip.on-blue { background: var(--blue-bg); border-color: var(--blue); color: var(--blue); }
  .status {
    margin-top: 10px; padding: 9px 11px; border-radius: 10px; font-size: 12.5px;
    background: #f8f9fa; border: 1px solid var(--line);
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace; white-space: pre-wrap; word-break: break-word;
  }
  .status.ok { background: var(--green-bg); border-color: #a8dab5; color: #0d652d; }
  .status.err { background: var(--red-bg); border-color: #f5c2c0; color: #a50e0e; }
  .status.run { background: var(--blue-bg); border-color: #aecbfa; color: #174ea6; }
  table { width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 12px; }
  th, td { border-bottom: 1px solid #eef0f3; padding: 6px 4px; text-align: left; font-family: ui-monospace, Menlo, monospace; }
  .del-btn {
    border: none; background: var(--red-bg); color: var(--red); border-radius: 6px;
    padding: 3px 8px; font-size: 11px; font-weight: 700; cursor: pointer;
  }
</style>
</head>
<body>
<div class="topbar">
  <div class="title">MasterPi 手机示教抓举 <span class="badge" id="modeBadge">连接中</span></div>
  <button class="estop" id="estopBtn" onclick="toggleEstop()">急停 E-STOP</button>
</div>

<div class="wrap">
  <!-- Live Camera Card (Tap directly on image to pick target pixel) -->
  <div class="card">
    <div class="video-wrap" id="videoWrap" onclick="onTapVideo(event)">
      <img id="camImg" src="/stream" alt="camera"/>
      <div class="crosshair" id="crosshair"></div>
    </div>
    <div class="meta-row">
      <span id="uvInfo">点击画面可手动锁定目标像素 (u, v)</span>
      <span id="battInfo">-- V | -- cm</span>
    </div>
  </div>

  <!-- Step 1: Servo Jog & Zero / ArmIK Dump -->
  <div class="card">
    <h2>① 手机微调舵机 & 记关键姿态</h2>
    <p class="sub">先摆到俯视位看桌，或手动把爪子摆到合适位置点按钮保存（无需拿尺子量）。</p>
    <div id="servoList"></div>
    <div class="btn-row">
      <button class="btn primary" onclick="goObserve()">去俯视位</button>
      <button class="btn" onclick="savePose('observe')">设为俯视位</button>
      <button class="btn" onclick="savePose('drop')">设为通用放料位</button>
    </div>
    <div class="btn-row">
      <button class="btn" onclick="savePose('drop_red')">设红块料位</button>
      <button class="btn" onclick="savePose('drop_green')">设绿块料位</button>
      <button class="btn" onclick="savePose('drop_blue')">设蓝块料位</button>
    </div>
    <div class="btn-row">
      <button class="btn" onclick="saveGrip('open')">记当前为张爪</button>
      <button class="btn" onclick="saveGrip('close')">记当前为合爪</button>
      <button class="btn warn" onclick="saveZero()">记直立零位</button>
    </div>
    <div class="btn-row">
      <button class="btn" onclick="dumpArmIK()">自动读取真机 ArmIK 参数</button>
      <button class="btn" onclick="goHome()">回 Home 姿态</button>
    </div>
    <div class="status" id="s1Status">提示：点击滑块或 ±1°/±5° 按钮实时微调机械臂</div>
  </div>

  <!-- Step 2: Color Picker (optional) -->
  <div class="card">
    <h2>② 目标颜色（可选，也可直接点画面）</h2>
    <div class="chip-row">
      <button class="chip on-red" id="cRed" onclick="setColor('red')">红色</button>
      <button class="chip" id="cGreen" onclick="setColor('green')">绿色</button>
      <button class="chip" id="cBlue" onclick="setColor('blue')">蓝色</button>
    </div>
    <div class="btn-row">
      <button class="btn" onclick="detectNow()">自动找色块</button>
      <button class="btn" onclick="sampleColor()">吸取画面中心颜色</button>
    </div>
    <div class="status" id="s2Status">尚未检测色块</div>
  </div>

  <!-- Step 3: Teach 1-4 Grasp Points -->
  <div class="card">
    <h2>③ 示教标定（不用测外参/杆长！）</h2>
    <p class="sub">把方块放桌上：① 先在俯视位点「记当前像素」② 用上面按钮挪爪子直到两指正夹住方块两侧 ③ 点「保存示教点」。建议采 3~4 个不同位置（1 个也能先跑通）。</p>
    <div class="btn-row">
      <button class="btn primary" onclick="capturePixel()">1. 记当前像素 (u,v)</button>
      <button class="btn green" onclick="savePoint()">2. 记当前舵机并保存</button>
    </div>
    <div class="status" id="s3Status">待采集：先点击「1. 记当前像素」或直接点上方视频</div>
    <div id="pointsWrap"></div>
  </div>

  <!-- Step 4: Safe Hover Test -> 1-Click Deterministic Pick -->
  <div class="card">
    <h2>④ 安全悬停验证 → 一键抓取抬起</h2>
    <p class="sub">完全确定性状态机（无 RL 黑盒）：先悬停看准不准，再正式抓起。</p>
    <div class="btn-row">
      <button class="btn warn" onclick="runPick(true, false)">① 悬停对准（不落爪）</button>
      <button class="btn green" onclick="runPick(false, false)">② 抓取并抬起</button>
    </div>
    <div class="btn-row">
      <button class="btn primary" onclick="runPick(false, true)">③ 单次抓取→放料</button>
      <button class="btn green" onclick="startAutoSort()">④ 连续多色分拣台</button>
    </div>
    <div class="btn-row">
      <button class="btn danger" onclick="stopPick()">停止动作 / 分拣</button>
      <button class="btn" onclick="exportJson()">导出标定 JSON</button>
    </div>
    <div class="status" id="s4Status">状态：就绪</div>
  </div>
</div>

<script>
const SERVO_META = [
  { id: 6, label: 'ID6 底座左右', min: -90, max: 90 },
  { id: 5, label: 'ID5 大臂俯仰', min: -90, max: 90 },
  { id: 4, label: 'ID4 小臂肘部', min: -90, max: 90 },
  { id: 3, label: 'ID3 腕部/镜头', min: -90, max: 90 },
  { id: 1, label: 'ID1 夹爪开合', min: -90, max: 6 },
];

let halMode = 'rpi4b';
let isEstop = false;
let curColor = 'red';
let curServos = { 1: -65, 3: 68, 4: -72, 5: 24, 6: 0 };
let selectedUV = null;
let lastTimer = null;

function degToPulse(deg) {
  const p = halMode === 'rpi4b' ? (1500 - deg * 1000 / 90) : (1500 + deg * 1000 / 90);
  return Math.max(500, Math.min(2500, Math.round(p)));
}

function setStatus(id, msg, cls) {
  const el = document.getElementById(id);
  el.textContent = msg;
  el.className = 'status' + (cls ? ' ' + cls : '');
}

async function api(path, method, body) {
  const opts = { method: method || 'GET', headers: {} };
  if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  const r = await fetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || ('HTTP ' + r.status));
  return data;
}

function renderServos() {
  const host = document.getElementById('servoList');
  host.innerHTML = SERVO_META.map(s => `
    <div class="servo-row">
      <div class="servo-head">
        <span>${s.label}</span>
        <span class="servo-val" id="sv${s.id}">${curServos[s.id]}° / ${degToPulse(curServos[s.id])}µs</span>
      </div>
      <div class="servo-ctrl">
        <button class="nudge" onclick="nudge(${s.id}, -5)">-5</button>
        <button class="nudge" onclick="nudge(${s.id}, -1)">-1</button>
        <input type="range" id="sr${s.id}" min="${s.min}" max="${s.max}" value="${curServos[s.id]}"
               oninput="onSlide(${s.id}, this.value)"/>
        <button class="nudge" onclick="nudge(${s.id}, 1)">+1</button>
        <button class="nudge" onclick="nudge(${s.id}, 5)">+5</button>
      </div>
    </div>`).join('');
}

function syncServoUI(servos) {
  SERVO_META.forEach(s => {
    const v = servos[String(s.id)] !== undefined ? parseInt(servos[String(s.id)], 10) : curServos[s.id];
    curServos[s.id] = v;
    const r = document.getElementById('sr' + s.id);
    const lbl = document.getElementById('sv' + s.id);
    if (r) r.value = v;
    if (lbl) lbl.textContent = `${v}° / ${degToPulse(v)}µs`;
  });
}

function pushServo(sid, deg, dur) {
  const payload = { duration_ms: dur || 180, servos: {} };
  payload.servos[String(sid)] = deg;
  api('/api/arm/servos', 'POST', payload).catch(e => setStatus('s1Status', e.message, 'err'));
}

function onSlide(sid, val) {
  const v = parseInt(val, 10);
  curServos[sid] = v;
  const lbl = document.getElementById('sv' + sid);
  if (lbl) lbl.textContent = `${v}° / ${degToPulse(v)}µs`;
  clearTimeout(lastTimer);
  lastTimer = setTimeout(() => pushServo(sid, v, 150), 40);
}

function nudge(sid, delta) {
  const meta = SERVO_META.find(m => m.id === sid);
  const v = Math.max(meta.min, Math.min(meta.max, curServos[sid] + delta));
  curServos[sid] = v;
  syncServoUI(curServos);
  pushServo(sid, v, 180);
}

function showCrosshair(u, v) {
  const ch = document.getElementById('crosshair');
  ch.style.left = (u / 640 * 100) + '%';
  ch.style.top = (v / 480 * 100) + '%';
  ch.style.display = 'block';
  document.getElementById('uvInfo').textContent = `已锁像素: (${Math.round(u)}, ${Math.round(v)})`;
}

function onTapVideo(ev) {
  const wrap = document.getElementById('videoWrap');
  const rect = wrap.getBoundingClientRect();
  const u = Math.max(0, Math.min(639, Math.round((ev.clientX - rect.left) / rect.width * 640)));
  const v = Math.max(0, Math.min(479, Math.round((ev.clientY - rect.top) / rect.height * 480)));
  selectedUV = [u, v];
  showCrosshair(u, v);
  setStatus('s3Status', `已锁定手动像素 (${u}, ${v})，现在用滑块把爪子夹住方块后点「2. 记当前舵机并保存」`, 'ok');
}

async function toggleEstop() {
  try {
    if (!isEstop) {
      await api('/api/estop', 'POST', {});
      isEstop = true;
    } else {
      await api('/api/estop/clear', 'POST', {});
      isEstop = false;
    }
    updateEstopBtn();
  } catch (e) { alert(e.message); }
}

function updateEstopBtn() {
  const b = document.getElementById('estopBtn');
  if (isEstop) { b.textContent = '解除急停'; b.className = 'estop cleared'; }
  else { b.textContent = '急停 E-STOP'; b.className = 'estop'; }
}

async function goObserve() {
  try {
    const r = await api('/api/calib/go_observe', 'POST', {});
    syncServoUI(r.servos);
    setStatus('s1Status', '已前往俯视观察位', 'ok');
  } catch (e) { setStatus('s1Status', e.message, 'err'); }
}

async function goHome() {
  try {
    const r = await api('/api/arm/home', 'POST', {});
    syncServoUI(r.servos);
    setStatus('s1Status', '已回 Home 姿态', 'ok');
  } catch (e) { setStatus('s1Status', e.message, 'err'); }
}

async function savePose(which) {
  try {
    const r = await api('/api/calib/save_pose', 'POST', { which: which });
    const names = { observe: '俯视位', drop: '通用放料位', drop_red: '红块料位', drop_green: '绿块料位', drop_blue: '蓝块料位' };
    setStatus('s1Status', `已保存 ${names[which] || which}: ${JSON.stringify(r.pose)}`, 'ok');
  } catch (e) { setStatus('s1Status', e.message, 'err'); }
}

async function saveGrip(which) {
  try {
    const r = await api('/api/calib/save_pose', 'POST', { which: which === 'open' ? 'grip_open' : 'grip_close' });
    setStatus('s1Status', `已保存${which === 'open' ? '张爪' : '合爪'}角度: ID1=${r.deg}° (${degToPulse(r.deg)}µs)`, 'ok');
  } catch (e) { setStatus('s1Status', e.message, 'err'); }
}

async function saveZero() {
  try {
    const r = await api('/api/calib/save_pose', 'POST', { which: 'zero' });
    setStatus('s1Status', `已记录直立零位脉宽: ${JSON.stringify(r.zero_pose_pulse)}`, 'ok');
  } catch (e) { setStatus('s1Status', e.message, 'err'); }
}

async function dumpArmIK() {
  try {
    const r = await api('/api/calib/dump_armik', 'POST', {});
    setStatus('s1Status', 'ArmIK 参数已提取：\n' + JSON.stringify(r.arm_ik_dump, null, 2).slice(0, 600), r.arm_ik_dump.available ? 'ok' : '');
  } catch (e) { setStatus('s1Status', e.message, 'err'); }
}

function setColor(c) {
  curColor = c;
  ['red', 'green', 'blue'].forEach(k => {
    const id = 'c' + k.charAt(0).toUpperCase() + k.slice(1);
    document.getElementById(id).className = 'chip' + (k === c ? ' on-' + c : '');
  });
  api('/api/calib/config', 'POST', { color: c }).catch(() => {});
}

async function detectNow() {
  try {
    const r = await api('/api/wizard/detect?color=' + curColor);
    if (!r.found) { setStatus('s2Status', '未找到 ' + curColor + ' 色块（可点「吸取画面中心颜色」或直接点视频）', 'err'); return null; }
    selectedUV = [r.cx, r.cy];
    showCrosshair(r.cx, r.cy);
    setStatus('s2Status', `检测到 ${curColor}: (${r.cx}, ${r.cy}) 面积=${r.area}px`, 'ok');
    return r;
  } catch (e) { setStatus('s2Status', e.message, 'err'); return null; }
}

async function sampleColor() {
  try {
    await api('/api/wizard/sample_color', 'POST', { color: curColor, awb: true });
    setStatus('s2Status', `已更新 ${curColor} 颜色模板`, 'ok');
    await detectNow();
  } catch (e) { setStatus('s2Status', e.message, 'err'); }
}

async function capturePixel() {
  const det = await detectNow();
  if (det) {
    setStatus('s3Status', `已记录像素 (${det.cx}, ${det.cy})！下一步：挪爪子正夹住方块，然后点「2. 记当前舵机并保存」`, 'ok');
  } else {
    setStatus('s3Status', '没检测到色块，也可以直接用手指点上面视频里的方块位置！', 'err');
  }
}

async function savePoint() {
  if (!selectedUV) { setStatus('s3Status', '请先点「1. 记当前像素」或点击上方视频里的方块！', 'err'); return; }
  try {
    const r = await api('/api/calib/point', 'POST', { u: selectedUV[0], v: selectedUV[1], label: curColor });
    renderPoints(r.calib.points, r.fit);
    setStatus('s3Status', `已保存第 ${r.calib.points.length} 个示教点！拟合模式=${r.fit.mode} RMSE=${JSON.stringify(r.fit.rmse_deg)}°`, 'ok');
  } catch (e) { setStatus('s3Status', e.message, 'err'); }
}

async function delPoint(idx) {
  try {
    const r = await api('/api/calib/point/' + idx, 'DELETE');
    renderPoints(r.calib.points, r.fit);
  } catch (e) { setStatus('s3Status', e.message, 'err'); }
}

function renderPoints(pts, fit) {
  const host = document.getElementById('pointsWrap');
  if (!pts || !pts.length) { host.innerHTML = ''; return; }
  const rows = pts.map((p, i) => `
    <tr>
      <td>#${i+1}</td>
      <td>(${Math.round(p.u)},${Math.round(p.v)})</td>
      <td>${p.servos['6']}/${p.servos['5']}/${p.servos['4']}/${p.servos['3']}°</td>
      <td><button class="del-btn" onclick="delPoint(${i})">删</button></td>
    </tr>`).join('');
  host.innerHTML = `<table><thead><tr><th>点</th><th>像素(u,v)</th><th>6/5/4/3°</th><th></th></tr></thead><tbody>${rows}</tbody></table>
    <div class="meta-row"><span>拟合: <b>${fit.mode}</b> (${fit.count}点) RMSE(°): ${JSON.stringify(fit.rmse_deg || {})}</span></div>`;
}

async function runPick(hoverOnly, doDrop) {
  try {
    const body = { color: curColor, hover_only: hoverOnly, do_drop: doDrop };
    if (hoverOnly && selectedUV) { body.u = selectedUV[0]; body.v = selectedUV[1]; }
    const r = await api('/api/calib/run', 'POST', body);
    setStatus('s4Status', r.state.message, 'run');
  } catch (e) { setStatus('s4Status', e.message, 'err'); }
}

async function startAutoSort() {
  try {
    await api('/api/programs/teach_color_sorter/start', 'POST', { params: {} });
    setStatus('s4Status', '已启动定点连续多色分拣台（带工作区围栏 + 回看原位验真）...', 'run');
  } catch (e) { setStatus('s4Status', e.message, 'err'); }
}

async function stopPick() {
  try {
    await Promise.all([
      api('/api/calib/stop', 'POST', {}).catch(() => ({})),
      api('/api/programs/stop', 'POST', {}).catch(() => ({})),
    ]);
    setStatus('s4Status', '已停止动作与连续分拣', '');
  } catch (e) { setStatus('s4Status', e.message, 'err'); }
}

function exportJson() {
  window.open('/api/calib/export', '_blank');
}

async function refreshAll() {
  try {
    const [h, st] = await Promise.all([api('/api/health'), api('/api/calib/state')]);
    halMode = h.hal_mode || 'rpi4b';
    document.getElementById('modeBadge').textContent = halMode;
    renderServos();
    syncServoUI(st.servos);
    isEstop = !!st.estop;
    updateEstopBtn();
    setColor(st.calib.color || 'red');
    renderPoints(st.calib.points, st.fit);
  } catch (e) {
    document.getElementById('modeBadge').textContent = '离线';
  }
}

setInterval(async () => {
  try {
    const st = await api('/api/calib/state');
    isEstop = !!st.estop;
    updateEstopBtn();
    document.getElementById('battInfo').textContent = `${st.battery_v.toFixed(2)} V | ${st.distance_cm.toFixed(1)} cm`;
    const prog = st.program;
    if (prog && prog.active_program === 'teach_color_sorter') {
      const mt = prog.mission_telemetry || {};
      const cnt = mt.counts || { red: 0, green: 0, blue: 0 };
      setStatus('s4Status', `[连续分拣:${mt.phase || 'running'}/${mt.sort_step || 'idle'}] 模式=${mt.fit_mode || '--'} | 已验真 R:${cnt.red||0} G:${cnt.green||0} B:${cnt.blue||0} | 护盾:${mt.shield_triggered ? '暂停中' : '正常'}`, 'run');
    } else {
      const run = st.runner;
      if (run && run.status !== 'idle') {
        const cls = run.status === 'done' ? 'ok' : (run.status === 'error' ? 'err' : (run.status === 'running' ? 'run' : ''));
        setStatus('s4Status', `[${run.phase}] ${run.message}`, cls);
      }
    }
  } catch (_) {}
}, 900);

refreshAll();
</script>
</body>
</html>
"""
