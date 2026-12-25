"""Custom Program & Multi-Sensor Mission Execution Engine for MasterPi Studio.

Manages built-in multi-sensor missions (`BUILTIN_MISSIONS`) and user custom Python
programs stored under `pi_bridge/custom_programs/`.
"""

from __future__ import annotations

import ast
import collections
import io
import json
import math
import re
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple, Union

from .hal import MasterPiHAL, SimulatorHAL
from .missions import (
    BUILTIN_MISSIONS,
    detect_color_blobs,
    detect_line_offset,
    distance_to_rgb,
    draw_hud_badge,
    ensure_pil_rgb,
    load_color_profiles,
)
from .teach_grasp import load_grasp_calib, predict_grasp_servos
from .vision import RobustBlockDetector

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None  # type: ignore


PROGRAM_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")

STARTER_CUSTOM_ID = "custom_rainbow_dancer"
STARTER_CUSTOM_META = {
    "id": STARTER_CUSTOM_ID,
    "name": "Ultrasonic Rainbow Theremin & Arm Dancer / 超声波彩虹光效舞者",
    "description": (
        "Interactive starter custom program: waves the 5-DOF arm in sync with a live HSV rainbow "
        "lightshow across Sonar RGB & Board RGB, while ultrasonic distance modulates buzzer pitch "
        "like a contactless theremin!"
    ),
    "default_params": {
        "wave_speed": 1.6,
        "theremin_min_cm": 8.0,
        "theremin_max_cm": 55.0,
        "enable_sound": True,
    },
}

STARTER_CUSTOM_CODE = '''"""Ultrasonic Rainbow Theremin & Arm Dancer — Custom Program Template.

Demonstrates the MasterPi Studio Custom Program API:
  - setup(robot, params): called once when started
  - step(robot, frame, sensors): called ~12 times/sec with live camera frame & sensor dict
  - teardown(robot): called cleanly on stop or E-Stop
"""

import colorsys
import math
import time

state = {}


def setup(robot, params):
    state["t0"] = time.time()
    state["wave_speed"] = float(params.get("wave_speed", 1.6))
    state["min_cm"] = float(params.get("theremin_min_cm", 8.0))
    state["max_cm"] = float(params.get("theremin_max_cm", 55.0))
    state["enable_sound"] = bool(params.get("enable_sound", True))
    state["last_note_ts"] = 0.0
    robot.stop_motors()
    robot.home_arm(500)
    robot.set_buzzer("victory", 2200, 140)
    robot.log("Rainbow Theremin & Arm Dancer started! Move hand in front of ultrasonic sensor.")


def step(robot, frame, sensors):
    now = time.time()
    elapsed = now - state["t0"]
    dist_cm = float(sensors.get("distance_cm", 40.0))

    # 1. Smooth rainbow hue shifted by time + ultrasonic proximity
    hue = (elapsed * 0.22 + max(0.0, 1.0 - dist_cm / 100.0) * 0.35) % 1.0
    r1, g1, b1 = [int(c * 255) for c in colorsys.hsv_to_rgb(hue, 0.95, 1.0)]
    r2, g2, b2 = [int(c * 255) for c in colorsys.hsv_to_rgb((hue + 0.33) % 1.0, 0.95, 1.0)]
    robot.set_sonar_rgb(r1, g1, b1)
    robot.set_board_rgb(0, r1, g1, b1)
    robot.set_board_rgb(1, r2, g2, b2)

    # 2. Expressive 5-DOF arm wave choreography (auto-clamped by HAL!)
    phase = elapsed * state["wave_speed"]
    base_pan = int(math.sin(phase) * 52)
    wrist_nod = int(66 + math.cos(phase * 2.0) * 18)
    grip_clap = int(-32 + math.sin(phase * 3.0) * 28)
    robot.set_pwm_servos({1: grip_clap, 3: wrist_nod, 4: -76, 5: 62, 6: base_pan}, duration_ms=140)

    # 3. Ultrasonic Theremin: closer hand -> higher buzzer frequency!
    freq_hz = 0
    if state["min_cm"] <= dist_cm <= state["max_cm"]:
        ratio = 1.0 - (dist_cm - state["min_cm"]) / max(1.0, state["max_cm"] - state["min_cm"])
        freq_hz = int(520 + ratio * 2200)
        if state["enable_sound"] and (now - state["last_note_ts"] >= 0.35):
            robot.set_buzzer("custom", freq_hz, 110)
            state["last_note_ts"] = now

    img = ensure_pil_rgb(frame)
    draw_hud_badge(img, f"RAINBOW DANCER | DIST:{dist_cm:.1f}cm NOTE:{freq_hz or '---'}Hz", fg=(r1, g1, b1))

    robot.set_telemetry({
        "phase": "dancing",
        "hue_deg": round(hue * 360.0, 1),
        "theremin_hz": freq_hz,
        "base_pan_deg": base_pan,
        "rgb": [r1, g1, b1],
    })
    return img


def teardown(robot):
    robot.stop_motors()
    robot.home_arm(600)
    robot.set_sonar_rgb(0, 180, 255)
    robot.set_board_rgb(-1, 0, 180, 255)
    robot.log("Rainbow Theremin & Arm Dancer finished.")
'''


# ---------------------------------------------------------------------------
# AST Validation
# ---------------------------------------------------------------------------

def validate_program_code(code: str) -> Dict[str, Any]:
    """Validate custom program Python code using AST inspection.

    Returns:
      {"valid": bool, "errors": [str], "has_setup": bool, "has_step": bool, "has_teardown": bool}
    """
    errors: List[str] = []
    has_setup = False
    has_step = False
    has_teardown = False

    if not isinstance(code, str) or not code.strip():
        return {
            "valid": False,
            "errors": ["Program source code cannot be empty."],
            "has_setup": False,
            "has_step": False,
            "has_teardown": False,
        }

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        line_info = f" (line {exc.lineno}, col {exc.offset})" if exc.lineno else ""
        return {
            "valid": False,
            "errors": [f"SyntaxError{line_info}: {exc.msg}"],
            "has_setup": False,
            "has_step": False,
            "has_teardown": False,
        }

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == "setup":
                has_setup = True
            elif node.name == "step":
                has_step = True
                if isinstance(node, ast.AsyncFunctionDef):
                    errors.append("`step` must be a synchronous `def step(robot, frame, sensors):` function.")
                else:
                    n_pos = len(getattr(node.args, "posonlyargs", ())) + len(node.args.args)
                    if n_pos < 2 and node.args.vararg is None:
                        errors.append("`step` should accept `(robot, frame, sensors)`.")
            elif node.name == "teardown":
                has_teardown = True

    if not has_step:
        errors.append("Missing required top-level function: `def step(robot, frame, sensors):`.")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "has_setup": has_setup,
        "has_step": has_step,
        "has_teardown": has_teardown,
    }


# ---------------------------------------------------------------------------
# Robot Context Proxy passed to setup / step / teardown
# ---------------------------------------------------------------------------

class RobotContext:
    """Safe facade exposing MasterPiHAL controls + telemetry/logging to running programs."""

    def __init__(self, hal: MasterPiHAL, runner: "ProgramRunner") -> None:
        self.hal = hal
        self._runner = runner

    @property
    def estop(self) -> bool:
        return self.hal.estop

    @property
    def mode(self) -> str:
        return self.hal.mode

    def log(self, msg: str, level: str = "info") -> None:
        self._runner._emit_log(str(msg), level=level)

    def set_telemetry(self, data: Dict[str, Any]) -> None:
        if isinstance(data, dict):
            self._runner._set_mission_telemetry(data)

    def update_telemetry(self, data: Dict[str, Any]) -> None:
        if isinstance(data, dict):
            self._runner._update_mission_telemetry(data)

    # Delegated HAL controls (all safety-clamped inside MasterPiHAL)
    def set_velocity(self, vx: float, vy: float, omega: float = 0.0, speed: int = 60) -> bool:
        return self.hal.set_velocity(vx, vy, omega, speed)

    def set_motors(self, m1: int, m2: int, m3: int, m4: int) -> bool:
        return self.hal.set_motors(m1, m2, m3, m4)

    def stop_motors(self) -> None:
        self.hal.stop_motors()

    def set_pwm_servos(self, servos: Dict[Any, float], duration_ms: int = 300) -> bool:
        return self.hal.set_pwm_servos(servos, duration_ms=duration_ms)

    def set_servo(self, servo_id: int, deg: float, duration_ms: int = 300) -> bool:
        return self.hal.set_servo(servo_id, deg, duration_ms=duration_ms)

    def home_arm(self, duration_ms: int = 1000) -> bool:
        return self.hal.home_arm(duration_ms=duration_ms)

    def move_arm_ik(
        self,
        x: float,
        y: float,
        z: float,
        pitch: float = 0.0,
        pitch_min: float = -90.0,
        pitch_max: float = 90.0,
        duration_ms: int = 500,
    ) -> bool:
        return self.hal.move_arm_ik(x, y, z, pitch, pitch_min, pitch_max, duration_ms)

    def set_gripper(self, deg: float, duration_ms: int = 300) -> bool:
        return self.hal.set_gripper(deg, duration_ms=duration_ms)

    def open_gripper(self, duration_ms: int = 300) -> bool:
        return self.hal.open_gripper(duration_ms=duration_ms)

    def close_gripper(self, duration_ms: int = 300) -> bool:
        return self.hal.close_gripper(duration_ms=duration_ms)

    def set_sonar_rgb(self, r: int, g: int, b: int) -> bool:
        return self.hal.set_sonar_rgb(r, g, b)

    def set_board_rgb(self, index: int, r: int, g: int, b: int) -> bool:
        return self.hal.set_board_rgb(index, r, g, b)

    def set_buzzer(self, pattern: str = "beep", freq_hz: int = 1900, duration_ms: int = 150) -> bool:
        return self.hal.set_buzzer(pattern, freq_hz, duration_ms)

    def get_distance_cm(self) -> float:
        return self.hal.get_distance_cm()

    def get_distance_mm(self) -> int:
        return self.hal.get_distance_mm()

    def get_battery_v(self) -> float:
        return self.hal.get_battery_v()

    def get_servos(self) -> Dict[str, int]:
        return self.hal.get_servos()

    def get_motors(self) -> List[int]:
        return self.hal.get_motors()


# ---------------------------------------------------------------------------
# ProgramRunner
# ---------------------------------------------------------------------------

class ProgramRunner:
    """Manages built-in missions, custom Python programs, and isolated execution threads."""

    def __init__(
        self,
        hal: MasterPiHAL,
        programs_dir: Optional[Union[str, Path]] = None,
        tick_hz: float = 12.0,
    ) -> None:
        self.hal = hal
        self.programs_dir = (
            Path(programs_dir)
            if programs_dir is not None
            else Path(__file__).resolve().parent / "custom_programs"
        )
        self.programs_dir.mkdir(parents=True, exist_ok=True)
        self._tick_interval = 1.0 / max(2.0, min(30.0, float(tick_hz)))

        self._lock = threading.RLock()
        self._active_program: Optional[str] = None
        self._program_state: str = "idle"  # "idle" | "running" | "stopping" | "error"
        self._mission_telemetry: Dict[str, Any] = {}
        self._active_params: Dict[str, Any] = {}
        self._last_error: Optional[str] = None

        self._stop_event: Optional[threading.Event] = None
        self._worker_thread: Optional[threading.Thread] = None

        # Annotated frame buffer for MJPEG streaming
        self._annotated_jpeg: Optional[bytes] = None
        self._annotated_ts: float = 0.0

        # Log ring buffer & live subscribers
        self._logs: Deque[Dict[str, Any]] = collections.deque(maxlen=250)
        self._log_subscribers: List[Callable[[Dict[str, Any]], None]] = []

        self._ensure_starter_program()

    # -- Starter Custom Program Seeding -------------------------------------

    def _ensure_starter_program(self) -> None:
        py_path = self.programs_dir / f"{STARTER_CUSTOM_ID}.py"
        meta_path = self.programs_dir / f"{STARTER_CUSTOM_ID}.meta.json"
        if not py_path.exists():
            py_path.write_text(STARTER_CUSTOM_CODE, encoding="utf-8")
        if not meta_path.exists():
            meta_path.write_text(json.dumps(STARTER_CUSTOM_META, indent=2, ensure_ascii=False), encoding="utf-8")

    # -- Logging & Subscribers ----------------------------------------------

    def subscribe_logs(self, callback: Callable[[Dict[str, Any]], None]) -> None:
        with self._lock:
            if callback not in self._log_subscribers:
                self._log_subscribers.append(callback)

    def unsubscribe_logs(self, callback: Callable[[Dict[str, Any]], None]) -> None:
        with self._lock:
            if callback in self._log_subscribers:
                self._log_subscribers.remove(callback)

    def _emit_log(self, msg: str, level: str = "info") -> None:
        entry = {
            "type": "log",
            "ts": round(time.time(), 3),
            "level": level if level in ("info", "warn", "error") else "info",
            "msg": str(msg),
        }
        with self._lock:
            self._logs.append(entry)
            subs = list(self._log_subscribers)
        for cb in subs:
            try:
                cb(entry)
            except Exception:
                pass

    def get_logs(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            items = list(self._logs)
        return items[-max(1, int(limit)):]

    # -- Program Catalog CRUD -----------------------------------------------

    def _serialize_builtin(self, mission: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "id": mission["id"],
            "name": mission["name"],
            "description": mission["description"],
            "builtin": True,
            "category": mission.get("category", "mission"),
            "default_params": dict(mission.get("default_params", {})),
            "code": mission.get("code", ""),
        }

    def _load_custom_program(self, py_path: Path) -> Dict[str, Any]:
        prog_id = py_path.stem
        code = py_path.read_text(encoding="utf-8")
        meta_path = py_path.with_suffix(".meta.json")
        meta: Dict[str, Any] = {}
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        return {
            "id": prog_id,
            "name": str(meta.get("name") or prog_id.replace("_", " ").title()),
            "description": str(meta.get("description") or "User custom Python program"),
            "builtin": False,
            "category": "custom",
            "default_params": dict(meta.get("default_params") or {}),
            "code": code,
        }

    def list_programs(self) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = [self._serialize_builtin(m) for m in BUILTIN_MISSIONS.values()]
        for py_path in sorted(self.programs_dir.glob("*.py")):
            if py_path.stem in BUILTIN_MISSIONS or py_path.name.startswith("_"):
                continue
            try:
                items.append(self._load_custom_program(py_path))
            except Exception:
                continue
        return items

    def get_program(self, program_id: str) -> Optional[Dict[str, Any]]:
        if program_id in BUILTIN_MISSIONS:
            return self._serialize_builtin(BUILTIN_MISSIONS[program_id])
        if not PROGRAM_ID_RE.match(program_id):
            return None
        py_path = self.programs_dir / f"{program_id}.py"
        if py_path.exists():
            return self._load_custom_program(py_path)
        return None

    def save_program(
        self,
        program_id: str,
        name: str,
        description: str,
        code: str,
        default_params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        pid = str(program_id or "").strip()
        if not PROGRAM_ID_RE.match(pid):
            raise ValueError("Invalid program id (use 1-64 alphanumeric, '_' or '-' chars).")
        if pid in BUILTIN_MISSIONS:
            raise ValueError(f"Cannot overwrite built-in mission '{pid}'. Save under a new custom ID.")

        validation = validate_program_code(code)
        if not validation["valid"]:
            raise ValueError("Program validation failed: " + "; ".join(validation["errors"]))

        py_path = self.programs_dir / f"{pid}.py"
        meta_path = self.programs_dir / f"{pid}.meta.json"
        meta = {
            "id": pid,
            "name": str(name or pid),
            "description": str(description or ""),
            "default_params": dict(default_params or {}),
        }
        py_path.write_text(code, encoding="utf-8")
        meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        self._emit_log(f"Saved custom program '{pid}' ({meta['name']})")
        return self._load_custom_program(py_path)

    def delete_program(self, program_id: str) -> bool:
        pid = str(program_id or "").strip()
        if pid in BUILTIN_MISSIONS:
            raise ValueError(f"Cannot delete built-in mission '{pid}'.")
        if not PROGRAM_ID_RE.match(pid):
            return False
        py_path = self.programs_dir / f"{pid}.py"
        meta_path = self.programs_dir / f"{pid}.meta.json"
        if not py_path.exists():
            return False

        if self._active_program == pid:
            self.stop_program(reason="deleted")

        if py_path.exists():
            py_path.unlink()
        if meta_path.exists():
            meta_path.unlink()
        self._emit_log(f"Deleted custom program '{pid}'")
        return True

    # -- Telemetry & Annotated Frames ---------------------------------------

    def _set_mission_telemetry(self, data: Dict[str, Any]) -> None:
        with self._lock:
            self._mission_telemetry = dict(data)

    def _update_mission_telemetry(self, data: Dict[str, Any]) -> None:
        with self._lock:
            self._mission_telemetry.update(data)

    def _publish_annotated_frame(self, frame: Any) -> None:
        if frame is None or Image is None:
            return
        try:
            img = ensure_pil_rgb(frame)
            if isinstance(img, Image.Image):
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=80)
                with self._lock:
                    self._annotated_jpeg = buf.getvalue()
                    self._annotated_ts = time.time()
        except Exception:
            pass

    def get_stream_jpeg(self, quality: int = 80) -> bytes:
        """Return latest annotated program JPEG if active & fresh, else raw HAL frame JPEG."""
        with self._lock:
            if (
                self._active_program is not None
                and self._annotated_jpeg is not None
                and (time.time() - self._annotated_ts) < 1.5
            ):
                return self._annotated_jpeg
        return self.hal.get_frame_jpeg(quality=quality)

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "active_program": self._active_program,
                "program_state": self._program_state,
                "mission_telemetry": dict(self._mission_telemetry),
                "last_error": self._last_error,
            }

    def get_telemetry_snapshot(self) -> Dict[str, Any]:
        with self._lock:
            active = self._active_program
            pstate = self._program_state
            mtelem = dict(self._mission_telemetry)
        return self.hal.get_telemetry_snapshot(
            active_program=active,
            program_state=pstate,
            mission_telemetry=mtelem,
        )

    # -- Execution Lifecycle ------------------------------------------------

    def _load_callables(
        self, program_id: str
    ) -> Tuple[str, Dict[str, Any], Optional[Callable], Callable, Optional[Callable]]:
        if program_id in BUILTIN_MISSIONS:
            m = BUILTIN_MISSIONS[program_id]
            return (
                m["name"],
                dict(m.get("default_params", {})),
                m.get("setup"),
                m["step"],
                m.get("teardown"),
            )

        prog = self.get_program(program_id)
        if prog is None:
            raise KeyError(f"Program not found: {program_id}")

        validation = validate_program_code(prog["code"])
        if not validation["valid"]:
            raise ValueError("Invalid program code: " + "; ".join(validation["errors"]))

        namespace: Dict[str, Any] = {
            "__name__": f"masterpi_program_{program_id}",
            "math": math,
            "time": time,
            "detect_color_blobs": detect_color_blobs,
            "detect_line_offset": detect_line_offset,
            "distance_to_rgb": distance_to_rgb,
            "draw_hud_badge": draw_hud_badge,
            "ensure_pil_rgb": ensure_pil_rgb,
            "load_color_profiles": load_color_profiles,
            "load_grasp_calib": load_grasp_calib,
            "predict_grasp_servos": predict_grasp_servos,
            "RobustBlockDetector": RobustBlockDetector,
        }
        exec(compile(prog["code"], f"<program:{program_id}>", "exec"), namespace)
        step_fn = namespace.get("step")
        if not callable(step_fn):
            raise ValueError("Custom program does not define a callable `step` function.")
        setup_fn = namespace.get("setup") if callable(namespace.get("setup")) else None
        teardown_fn = namespace.get("teardown") if callable(namespace.get("teardown")) else None
        return (prog["name"], dict(prog.get("default_params", {})), setup_fn, step_fn, teardown_fn)

    def start_program(self, program_id: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Stop any active program and start the requested built-in or custom program."""
        if self.hal.estop:
            raise RuntimeError("Emergency Stop is latched. Clear E-Stop before starting a program.")

        self.stop_program(reason="switching")

        prog_name, defaults, setup_fn, step_fn, teardown_fn = self._load_callables(program_id)
        merged_params = dict(defaults)
        if params:
            merged_params.update(params)

        stop_evt = threading.Event()
        with self._lock:
            self._stop_event = stop_evt
            self._active_program = program_id
            self._program_state = "running"
            self._mission_telemetry = {}
            self._active_params = merged_params
            self._last_error = None
            self._annotated_jpeg = None
            self._annotated_ts = 0.0

        if isinstance(self.hal, SimulatorHAL):
            self.hal.set_hud_context(f"RUN: {program_id}", "running")

        self._emit_log(f"Starting program '{program_id}' ({prog_name})")

        def _loop() -> None:
            robot = RobotContext(self.hal, self)
            try:
                if setup_fn is not None:
                    setup_fn(robot, merged_params)

                while not stop_evt.is_set():
                    tick_start = time.time()
                    if self.hal.estop:
                        self._emit_log(f"Program '{program_id}' halted by E-Stop.", "warn")
                        break

                    frame = self.hal.get_frame()
                    with self._lock:
                        live_params = dict(self._active_params)
                    sensors = {
                        "distance_cm": self.hal.get_distance_cm(),
                        "distance_mm": self.hal.get_distance_mm(),
                        "battery_v": self.hal.get_battery_v(),
                        "battery_low": self.hal.battery_low,
                        "servos": self.hal.get_servos(),
                        "motors": self.hal.get_motors(),
                        "cpu_temp_c": self.hal.get_cpu_temp_c(),
                        "params": live_params,
                        "ts": time.time(),
                    }

                    result_frame = step_fn(robot, frame, sensors)
                    if result_frame is not None:
                        self._publish_annotated_frame(result_frame)
                    elif frame is not None:
                        self._publish_annotated_frame(frame)

                    elapsed = time.time() - tick_start
                    wait_s = max(0.005, self._tick_interval - elapsed)
                    if stop_evt.wait(wait_s):
                        break
            except Exception as exc:
                tb = traceback.format_exc(limit=4)
                with self._lock:
                    self._last_error = f"{type(exc).__name__}: {exc}"
                    self._program_state = "error"
                self._emit_log(f"Program '{program_id}' crashed: {exc}\n{tb}", "error")
            finally:
                try:
                    if teardown_fn is not None:
                        teardown_fn(robot)
                except Exception as td_exc:
                    self._emit_log(f"Teardown error in '{program_id}': {td_exc}", "warn")
                self.hal.stop_motors()
                with self._lock:
                    if self._stop_event is stop_evt:
                        self._active_program = None
                        if self._program_state != "error":
                            self._program_state = "idle"
                        self._annotated_jpeg = None
                if isinstance(self.hal, SimulatorHAL):
                    self.hal.set_hud_context("IDLE — READY", "idle")

        t = threading.Thread(target=_loop, daemon=True, name=f"program-{program_id}")
        with self._lock:
            self._worker_thread = t
        t.start()
        return self.get_status()

    def update_params(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Hot-update parameters for the currently running program without restarting."""
        if not isinstance(params, dict):
            return {}
        with self._lock:
            self._active_params.update(params)
            return dict(self._active_params)

    def stop_program(self, reason: str = "stopped") -> bool:
        """Stop any currently running program cleanly and halt motors."""
        with self._lock:
            evt = self._stop_event
            worker = self._worker_thread
            was_active = self._active_program is not None
            if was_active:
                self._program_state = "stopping"
            if evt is not None:
                evt.set()

        if worker is not None and worker.is_alive() and worker is not threading.current_thread():
            worker.join(timeout=2.0)

        self.hal.stop_motors()
        with self._lock:
            self._active_program = None
            self._program_state = "idle"
            self._annotated_jpeg = None
            self._annotated_ts = 0.0
            self._worker_thread = None
            self._stop_event = None
        if isinstance(self.hal, SimulatorHAL):
            self.hal.set_hud_context("IDLE — READY", "idle")
        if was_active:
            self._emit_log(f"Program stopped ({reason}).")
        return was_active

    def handle_estop(self) -> None:
        """Immediate E-Stop override: latch HAL E-Stop and terminate active program."""
        self.hal.trigger_estop()
        self.stop_program(reason="estop")
        self._emit_log("EMERGENCY STOP triggered — motors halted and active program terminated.", "warn")
