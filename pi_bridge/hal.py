"""Hardware Abstraction Layer (HAL) for Hiwonder MasterPi.

Provides a unified, safety-clamped interface across:
- RPi5HAL: Raspberry Pi 5 (common.ros_robot_controller_sdk + common.mecanum + common.sonar)
- RPi4BHAL: Raspberry Pi 4B (HiwonderSDK.Board + HiwonderSDK.mecanum + HiwonderSDK.Sonar)
- SimulatorHAL: Full physics-inspired virtual MasterPi with 2D arena, raycasted
  ultrasonic sensor, 5-DOF arm kinematics, battery model, and live 640x480 JPEG camera renderer.
"""

from __future__ import annotations

import inspect
import io
import math
import os
import threading
import time
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore
    ImageFont = None  # type: ignore

# ---------------------------------------------------------------------------
# Shared Hardware Safety & Coordinate Constants
# ---------------------------------------------------------------------------

SERVO_IDS: Tuple[int, ...] = (1, 3, 4, 5, 6)  # ID 2 is unused on MasterPi
SERVO_LIMITS: Dict[int, Tuple[int, int]] = {
    1: (-90, 6),   # Gripper
    3: (-90, 90),  # Wrist pitch (holds camera)
    4: (-90, 90),  # Elbow pitch
    5: (-90, 90),  # Shoulder pitch
    6: (-90, 90),  # Base pan/yaw
}
HOME_POSE: Dict[int, int] = {
    1: 4,
    3: 74,
    4: -80,
    5: 66,
    6: 0,
}

MOTOR_MIN: int = -100
MOTOR_MAX: int = 100
PULSE_MIN: int = 500
PULSE_MAX: int = 2500

ARMIK_Y_MIN_CM: float = 0.0
ARMIK_Z_MIN_CM: float = -3.0

BATTERY_LOW_V: float = 7.0
BATTERY_CRITICAL_V: float = 6.6

DEFAULT_CAMERA_WIDTH: int = 640
DEFAULT_CAMERA_HEIGHT: int = 480


def deg_to_pulse(deg: float) -> int:
    """Convert signed servo angle in degrees to PWM pulse width in microseconds."""
    pulse = round(1500 + (float(deg) / 90.0) * 1000.0)
    return max(PULSE_MIN, min(PULSE_MAX, int(pulse)))


def pulse_to_deg(pulse: float) -> float:
    """Convert PWM pulse width (500..2500 us) to signed degrees (-90..90)."""
    deg = ((float(pulse) - 1500.0) / 1000.0) * 90.0
    return max(-90.0, min(90.0, deg))


def clamp_servo_angle(servo_id: int, deg: float) -> int:
    """Clamp a servo angle to the hardware-safe range for that MasterPi servo ID."""
    if servo_id not in SERVO_LIMITS:
        raise ValueError(f"Unsupported MasterPi servo ID: {servo_id} (valid: {SERVO_IDS})")
    lo, hi = SERVO_LIMITS[servo_id]
    return int(max(lo, min(hi, round(float(deg)))))


def clamp_motor(duty: float) -> int:
    """Clamp a DC motor duty cycle to [-100, 100]."""
    return int(max(MOTOR_MIN, min(MOTOR_MAX, round(float(duty)))))


def clamp_rgb(value: float) -> int:
    """Clamp an RGB channel to [0, 255]."""
    return int(max(0, min(255, round(float(value)))))


def clamp_arm_ik(x: float, y: float, z: float) -> Tuple[float, float, float]:
    """Enforce MasterPi ArmIK workspace bounds (y >= 0, z >= -3 cm)."""
    cx = max(-25.0, min(25.0, float(x)))
    cy = max(ARMIK_Y_MIN_CM, min(28.0, float(y)))
    cz = max(ARMIK_Z_MIN_CM, min(28.0, float(z)))
    return (cx, cy, cz)


def mix_mecanum_wheels(vx: float, vy: float, omega: float, speed: int = 100) -> List[int]:
    """Mix normalized (vx, vy, omega) in [-1, 1] and speed [0..100] into [m1, m2, m3, m4].

    Convention (MasterPi standard/v2):
      vy > 0: forward
      vx > 0: strafe right
      omega > 0: rotate clockwise (right) -> [+, -, +, -]
    """
    vx_c = max(-1.0, min(1.0, float(vx)))
    vy_c = max(-1.0, min(1.0, float(vy)))
    om_c = max(-1.0, min(1.0, float(omega)))
    spd = max(0, min(100, int(round(float(speed)))))

    raw = [
        vy_c + vx_c + om_c,  # M1 front-left
        vy_c - vx_c - om_c,  # M2 front-right
        vy_c - vx_c + om_c,  # M3 rear-left
        vy_c + vx_c - om_c,  # M4 rear-right
    ]
    peak = max(1.0, max(abs(v) for v in raw))
    return [clamp_motor((v / peak) * spd) for v in raw]


def velocity_to_polar(vx: float, vy: float, omega: float, speed: int = 100) -> Tuple[float, float, float]:
    """Convert normalized (vx, vy, omega, speed) to MasterPi MecanumChassis polar args.

    Returns (velocity_mm_s, direction_deg, angular_rate):
      90 deg = forward, 270 deg = backward, 0 deg = right, 180 deg = left.
    """
    vx_c = max(-1.0, min(1.0, float(vx)))
    vy_c = max(-1.0, min(1.0, float(vy)))
    om_c = max(-1.0, min(1.0, float(omega)))
    spd = max(0, min(100, int(round(float(speed)))))

    mag = min(1.0, math.hypot(vx_c, vy_c))
    vel = mag * spd
    direction = (math.degrees(math.atan2(vy_c, vx_c)) % 360.0) if mag > 1e-4 else 90.0
    angular_rate = om_c * (spd / 100.0) * 1.5
    return (vel, direction, angular_rate)


def _read_linux_cpu_temp() -> float:
    """Read Raspberry Pi / Linux SoC temperature in Celsius, falling back gracefully."""
    thermal_path = "/sys/class/thermal/thermal_zone0/temp"
    try:
        if os.path.exists(thermal_path):
            with open(thermal_path, "r", encoding="utf-8") as fh:
                return round(float(fh.read().strip()) / 1000.0, 1)
    except Exception:
        pass
    return 46.5


def _jpeg_from_pil(img: Any, quality: int = 80) -> bytes:
    """Encode a PIL Image to JPEG bytes."""
    buf = io.BytesIO()
    rgb = img.convert("RGB") if img.mode != "RGB" else img
    rgb.save(buf, format="JPEG", quality=max(30, min(95, int(quality))))
    return buf.getvalue()


def _make_fallback_image(text: str = "MasterPi Camera") -> Any:
    """Create a simple 640x480 placeholder PIL image if camera stream is unavailable."""
    if Image is None:
        return None
    img = Image.new("RGB", (DEFAULT_CAMERA_WIDTH, DEFAULT_CAMERA_HEIGHT), (18, 24, 38))
    draw = ImageDraw.Draw(img)
    draw.rectangle([16, 16, DEFAULT_CAMERA_WIDTH - 16, DEFAULT_CAMERA_HEIGHT - 16], outline=(56, 189, 248), width=2)
    draw.text((220, 226), text, fill=(226, 232, 240))
    return img


# ---------------------------------------------------------------------------
# Base MasterPiHAL
# ---------------------------------------------------------------------------

class MasterPiHAL:
    """Abstract base HAL enforcing hardware safety clamps, E-Stop, and battery guards."""

    mode: str = "base"

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._estop: bool = False
        self._servos: Dict[int, int] = dict(HOME_POSE)
        self._motors: List[int] = [0, 0, 0, 0]
        self._sonar_rgb: List[int] = [0, 180, 255]
        self._board_rgb: List[List[int]] = [[0, 180, 255], [0, 180, 255]]
        self._buzzer_active: bool = False
        self._buzzer_until: float = 0.0
        self._buzzer_freq_hz: int = 0
        self._buzzer_pattern: str = "off"
        self._battery_v: float = 7.92
        self._ultrasonic_cm: float = 42.0
        self._cpu_temp_c: float = 47.0
        self._last_motion_ts: float = time.time()

    # -- Safety & E-Stop ----------------------------------------------------

    @property
    def estop(self) -> bool:
        with self._lock:
            return self._estop

    @property
    def battery_low(self) -> bool:
        return self.get_battery_v() < BATTERY_LOW_V

    @property
    def battery_critical(self) -> bool:
        return self.get_battery_v() < BATTERY_CRITICAL_V

    def trigger_estop(self) -> None:
        """Latch hardware E-Stop, immediately zero motors, and silence buzzer."""
        with self._lock:
            self._estop = True
            self._motors = [0, 0, 0, 0]
            self._buzzer_active = False
            self._buzzer_until = 0.0
            self._hw_set_motors([0, 0, 0, 0])
            self._hw_stop_buzzer()

    def clear_estop(self) -> None:
        """Clear hardware E-Stop latch."""
        with self._lock:
            self._estop = False

    def _motion_allowed(self) -> bool:
        if self._estop:
            return False
        if self.get_battery_v() < BATTERY_CRITICAL_V:
            # Critical battery inhibits high-current drive to protect 2S Li-ion cells
            self._motors = [0, 0, 0, 0]
            self._hw_set_motors([0, 0, 0, 0])
            return False
        return True

    # -- Chassis ------------------------------------------------------------

    def set_velocity(self, vx: float, vy: float, omega: float = 0.0, speed: int = 60) -> bool:
        """Drive mecanum chassis using normalized (vx, vy, omega) in [-1, 1] and speed [0..100]."""
        with self._lock:
            if not self._motion_allowed():
                return False
            vx_c = max(-1.0, min(1.0, float(vx)))
            vy_c = max(-1.0, min(1.0, float(vy)))
            om_c = max(-1.0, min(1.0, float(omega)))
            spd = max(0, min(100, int(round(float(speed)))))
            motors = mix_mecanum_wheels(vx_c, vy_c, om_c, spd)
            self._motors = motors
            self._last_motion_ts = time.time()
            self._hw_set_velocity(vx_c, vy_c, om_c, spd, motors)
            return True

    def set_motors(self, m1: int, m2: int, m3: int, m4: int) -> bool:
        """Directly set 4 brushed DC motor duties, clamped to [-100, 100]."""
        with self._lock:
            motors = [clamp_motor(m1), clamp_motor(m2), clamp_motor(m3), clamp_motor(m4)]
            if any(m != 0 for m in motors) and not self._motion_allowed():
                return False
            self._motors = motors
            self._last_motion_ts = time.time()
            self._hw_set_motors(motors)
            return True

    def stop_motors(self) -> None:
        """Stop all 4 chassis motors (always allowed, even during E-Stop)."""
        with self._lock:
            self._motors = [0, 0, 0, 0]
            self._hw_set_motors([0, 0, 0, 0])

    # -- 5-DOF Robotic Arm --------------------------------------------------

    def set_pwm_servos(self, servos: Dict[Any, float], duration_ms: int = 300) -> bool:
        """Move one or more MasterPi PWM servos (IDs 1, 3, 4, 5, 6) with hard angle clamps."""
        with self._lock:
            if not self._motion_allowed():
                return False
            dur = max(20, min(5000, int(round(float(duration_ms)))))
            clamped: Dict[int, int] = {}
            for raw_id, raw_deg in servos.items():
                sid = int(raw_id)
                if sid not in SERVO_LIMITS:
                    continue
                clamped[sid] = clamp_servo_angle(sid, raw_deg)
            if not clamped:
                return False
            self._servos.update(clamped)
            self._last_motion_ts = time.time()
            self._hw_set_pwm_servos(clamped, dur)
            return True

    def set_servo(self, servo_id: int, deg: float, duration_ms: int = 300) -> bool:
        """Convenience wrapper to move a single PWM servo."""
        return self.set_pwm_servos({int(servo_id): deg}, duration_ms=duration_ms)

    def home_arm(self, duration_ms: int = 1000) -> bool:
        """Return all 5 arm servos to the canonical MasterPi home pose."""
        return self.set_pwm_servos(dict(HOME_POSE), duration_ms=duration_ms)

    def set_gripper(self, deg: float, duration_ms: int = 300) -> bool:
        """Set gripper servo ID 1 angle (clamped to [-90, 6])."""
        return self.set_servo(1, deg, duration_ms=duration_ms)

    def open_gripper(self, duration_ms: int = 300) -> bool:
        """Open MasterPi gripper."""
        return self.set_gripper(-62, duration_ms=duration_ms)

    def close_gripper(self, duration_ms: int = 300) -> bool:
        """Close MasterPi gripper safely within [-90, 6]."""
        return self.set_gripper(4, duration_ms=duration_ms)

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
        """Move arm end-effector to Cartesian (x, y, z) cm with hard workspace clamps (y>=0, z>=-3)."""
        with self._lock:
            if not self._motion_allowed():
                return False
            cx, cy, cz = clamp_arm_ik(x, y, z)
            dur = max(50, min(5000, int(round(float(duration_ms)))))
            return self._hw_move_arm_ik(cx, cy, cz, float(pitch), float(pitch_min), float(pitch_max), dur)

    # -- LEDs & Buzzer ------------------------------------------------------

    def set_sonar_rgb(self, r: int, g: int, b: int) -> bool:
        """Set RGB color on the ultrasonic sensor's built-in LEDs."""
        with self._lock:
            rgb = [clamp_rgb(r), clamp_rgb(g), clamp_rgb(b)]
            self._sonar_rgb = rgb
            self._hw_set_sonar_rgb(rgb[0], rgb[1], rgb[2])
            return True

    def set_board_rgb(self, index: int, r: int, g: int, b: int) -> bool:
        """Set expansion board RGB LEDs (index 0, 1, or -1 for both)."""
        with self._lock:
            rgb = [clamp_rgb(r), clamp_rgb(g), clamp_rgb(b)]
            idx = int(index)
            if idx == -1:
                self._board_rgb[0] = list(rgb)
                self._board_rgb[1] = list(rgb)
            elif idx in (0, 1):
                self._board_rgb[idx] = list(rgb)
            else:
                raise ValueError("Board RGB index must be 0, 1, or -1")
            self._hw_set_board_rgb(idx, rgb[0], rgb[1], rgb[2])
            return True

    def set_buzzer(self, pattern: str = "beep", freq_hz: int = 1900, duration_ms: int = 150) -> bool:
        """Play a non-blocking buzzer pattern ('beep', 'double', 'alert', 'victory', 'custom', 'off')."""
        with self._lock:
            pat = str(pattern or "beep").lower()
            freq = max(100, min(8000, int(round(float(freq_hz)))))
            dur = max(30, min(3000, int(round(float(duration_ms)))))
            if pat == "off":
                self._buzzer_active = False
                self._buzzer_until = 0.0
                self._buzzer_pattern = "off"
                self._hw_stop_buzzer()
                return True

            total_ms = {
                "beep": min(dur, 250),
                "double": 360,
                "alert": 600,
                "victory": 550,
                "custom": dur,
            }.get(pat, dur)

            self._buzzer_active = True
            self._buzzer_freq_hz = freq
            self._buzzer_pattern = pat
            self._buzzer_until = time.time() + (total_ms / 1000.0)
            self._hw_play_buzzer(pat, freq, dur)
            return True

    # -- Sensors & Telemetry ------------------------------------------------

    def get_distance_mm(self) -> int:
        with self._lock:
            return int(round(self._hw_get_distance_mm()))

    def get_distance_cm(self) -> float:
        return round(self.get_distance_mm() / 10.0, 1)

    def get_battery_mv(self) -> int:
        with self._lock:
            return int(round(self._hw_get_battery_mv()))

    def get_battery_v(self) -> float:
        return round(self.get_battery_mv() / 1000.0, 2)

    def get_cpu_temp_c(self) -> float:
        with self._lock:
            self._cpu_temp_c = self._hw_get_cpu_temp_c()
            return round(self._cpu_temp_c, 1)

    def get_servos(self) -> Dict[str, int]:
        with self._lock:
            return {str(sid): int(round(self._servos[sid])) for sid in SERVO_IDS}

    def get_motors(self) -> List[int]:
        with self._lock:
            return [int(m) for m in self._motors]

    def get_frame(self) -> Any:
        """Return the latest camera frame as a PIL RGB Image."""
        return self._hw_get_frame()

    def get_frame_jpeg(self, quality: int = 80) -> bytes:
        """Return the latest camera frame encoded as JPEG bytes."""
        frame = self.get_frame()
        if frame is None:
            return b""
        return _jpeg_from_pil(frame, quality=quality)

    def get_telemetry_snapshot(
        self,
        active_program: Optional[str] = None,
        program_state: str = "idle",
        mission_telemetry: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Return TelemetrySnapshot JSON matching the MasterPi Studio contract."""
        with self._lock:
            now = time.time()
            if self._buzzer_active and now >= self._buzzer_until:
                self._buzzer_active = False
            batt_v = self.get_battery_v()
            dist_cm = self.get_distance_cm()
            cpu_c = self.get_cpu_temp_c()
            return {
                "ts": round(now, 3),
                "hal_mode": self.mode,
                "battery_v": batt_v,
                "battery_low": batt_v < BATTERY_LOW_V,
                "ultrasonic_cm": dist_cm,
                "sonar_rgb": list(self._sonar_rgb),
                "board_rgb": [list(self._board_rgb[0]), list(self._board_rgb[1])],
                "buzzer_active": bool(self._buzzer_active),
                "servos": self.get_servos(),
                "motors": self.get_motors(),
                "cpu_temp_c": cpu_c,
                "active_program": active_program,
                "program_state": program_state,
                "mission_telemetry": dict(mission_telemetry or {}),
                "estop": bool(self._estop),
            }

    def close(self) -> None:
        """Safely halt actuators on shutdown."""
        self.stop_motors()
        self._hw_stop_buzzer()

    # -- Subclass Hardware Hooks --------------------------------------------

    def _hw_set_velocity(self, vx: float, vy: float, omega: float, speed: int, motors: List[int]) -> None:
        self._hw_set_motors(motors)

    def _hw_set_motors(self, motors: List[int]) -> None:
        pass

    def _hw_set_pwm_servos(self, servos: Dict[int, int], duration_ms: int) -> None:
        pass

    def _hw_move_arm_ik(
        self, x: float, y: float, z: float, pitch: float, pitch_min: float, pitch_max: float, duration_ms: int
    ) -> bool:
        return False

    def _hw_set_sonar_rgb(self, r: int, g: int, b: int) -> None:
        pass

    def _hw_set_board_rgb(self, index: int, r: int, g: int, b: int) -> None:
        pass

    def _hw_play_buzzer(self, pattern: str, freq_hz: int, duration_ms: int) -> None:
        pass

    def _hw_stop_buzzer(self) -> None:
        pass

    def _hw_get_distance_mm(self) -> float:
        return self._ultrasonic_cm * 10.0

    def _hw_get_battery_mv(self) -> float:
        return self._battery_v * 1000.0

    def _hw_get_cpu_temp_c(self) -> float:
        return _read_linux_cpu_temp()

    def _hw_get_frame(self) -> Any:
        return _make_fallback_image("MasterPi HAL")


# ---------------------------------------------------------------------------
# Shared HTTP Camera Grabber for Real Raspberry Pi (MjpgServer on :8080)
# ---------------------------------------------------------------------------

class _PiCameraReader:
    """Background MJPEG stream reader for stock MasterPi MjpgServer (:8080/?action=stream).

    MasterPi's MjpgServer.py serves MJPEG over `/?action=stream` (not `/?action=snapshot`).
    Reading the stream in a lightweight daemon thread avoids locking `/dev/video0` and
    keeps the latest decoded RGB frame ready in RAM with <1ms latency.
    """

    def __init__(self, stream_url: str = "http://127.0.0.1:8080/?action=stream") -> None:
        self.stream_url = stream_url
        self._lock = threading.Lock()
        self._last_jpeg: Optional[bytes] = None
        self._last_frame: Any = None
        self._last_frame_ts: float = 0.0
        self._last_error: str = ""
        self._stop_evt = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="pi-mjpg-reader")
        self._thread.start()

    @property
    def ok(self) -> bool:
        with self._lock:
            return self._last_jpeg is not None and (time.time() - self._last_frame_ts) < 4.0

    @property
    def last_error(self) -> str:
        with self._lock:
            return self._last_error

    def close(self) -> None:
        self._stop_evt.set()

    def _loop(self) -> None:
        candidate_urls = [
            self.stream_url,
            "http://127.0.0.1:8080?action=stream",
            "http://127.0.0.1:8080/stream?topic=/usb_cam/image_raw",
            "http://127.0.0.1:8080/stream?topic=/app/image_result",
        ]
        idx = 0
        while not self._stop_evt.is_set():
            url = candidate_urls[idx % len(candidate_urls)]
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "MasterPiBridge/1.0"})
                with urllib.request.urlopen(req, timeout=4.0) as resp:
                    buf = bytearray()
                    while not self._stop_evt.is_set():
                        chunk = resp.read(8192)
                        if not chunk:
                            break
                        buf.extend(chunk)
                        if len(buf) > 1_200_000:
                            del buf[: len(buf) - 200_000]
                        while True:
                            soi = buf.find(b"\xff\xd8")
                            if soi < 0:
                                if len(buf) > 4:
                                    del buf[:-2]
                                break
                            eoi = buf.find(b"\xff\xd9", soi + 2)
                            if eoi < 0:
                                if soi > 0:
                                    del buf[:soi]
                                break
                            jpeg = bytes(buf[soi : eoi + 2])
                            del buf[: eoi + 2]
                            if len(jpeg) > 512:
                                with self._lock:
                                    self._last_jpeg = jpeg
                                    self._last_frame = None  # decode lazily on read()
                                    self._last_frame_ts = time.time()
                                    self._last_error = ""
            except Exception as exc:
                with self._lock:
                    self._last_error = f"{url}: {exc}"
                idx += 1
                self._stop_evt.wait(0.8)

    def read(self) -> Any:
        if Image is None:
            return None
        with self._lock:
            if self._last_frame is not None:
                return self._last_frame.copy()
            raw = self._last_jpeg
        if raw:
            try:
                img = Image.open(io.BytesIO(raw)).convert("RGB")
                with self._lock:
                    self._last_frame = img
                return img.copy()
            except Exception as exc:
                with self._lock:
                    self._last_error = f"decode: {exc}"
        return _make_fallback_image("Waiting for MjpgServer :8080")


# ---------------------------------------------------------------------------
# RPi 4B HAL (HiwonderSDK)
# ---------------------------------------------------------------------------

class RPi4BHAL(MasterPiHAL):
    """MasterPi Raspberry Pi 4B HAL (RaspAdapter v3.5 / HiwonderSDK)."""

    mode: str = "rpi4b"

    def __init__(self, camera_url: str = "http://127.0.0.1:8080/?action=stream") -> None:
        super().__init__()
        # Lazy imports so non-Pi hosts can import this module cleanly
        import HiwonderSDK.Board as Board  # type: ignore
        import HiwonderSDK.mecanum as mecanum  # type: ignore
        import HiwonderSDK.Sonar as Sonar  # type: ignore

        self._Board = Board
        self._chassis = mecanum.MecanumChassis()
        self._last_hw_error: str = ""
        self._raw_battery_mv: Optional[float] = None
        self._pwm_pulse_arity: Optional[int] = None
        self._batch_pulse_broken: bool = False
        try:
            self._sonar = Sonar.Sonar()
        except Exception as exc:
            self._sonar = None
            self._last_hw_error = f"Sonar init: {exc}"
        try:
            from ArmIK.ArmMoveIK import ArmIK  # type: ignore
            self._ak = ArmIK()
        except Exception as exc:
            self._ak = None
            self._last_hw_error = f"ArmIK init: {exc}"

        self._camera = _PiCameraReader(camera_url)
        self._buzzer_stop_evt = threading.Event()
        print(
            f"[RPi4BHAL] Loaded HiwonderSDK.Board "
            f"(setMotor={self._sig_str(getattr(Board, 'setMotor', None))}, "
            f"setPWMServoPulse={self._sig_str(getattr(Board, 'setPWMServoPulse', None))}, "
            f"setPWMServosPulse={self._sig_str(getattr(Board, 'setPWMServosPulse', None))}, "
            f"chassis.set_velocity={self._sig_str(getattr(self._chassis, 'set_velocity', None))}, "
            f"sonar={self._sonar is not None}, arm_ik={self._ak is not None})",
            flush=True,
        )

    @staticmethod
    def _sig_str(fn: Any) -> str:
        if fn is None:
            return "None"
        try:
            return str(inspect.signature(fn))
        except Exception:
            return "callable"

    def get_diagnostics(self) -> Dict[str, Any]:
        return {
            "hal_mode": self.mode,
            "raw_battery_mv": self._raw_battery_mv,
            "battery_v": self.get_battery_v(),
            "camera_ok": self._camera.ok,
            "camera_error": self._camera.last_error,
            "last_hw_error": self._last_hw_error,
            "sig_setMotor": self._sig_str(getattr(self._Board, "setMotor", None)),
            "sig_setPWMServoPulse": self._sig_str(getattr(self._Board, "setPWMServoPulse", None)),
            "sig_setPWMServosPulse": self._sig_str(getattr(self._Board, "setPWMServosPulse", None)),
            "sig_set_velocity": self._sig_str(getattr(self._chassis, "set_velocity", None)),
            "has_sonar": self._sonar is not None,
            "has_arm_ik": self._ak is not None,
        }

    def close(self) -> None:
        self._camera.close()
        super().close()

    def _motion_allowed(self) -> bool:
        # On real RPi 4B hardware, only block motion on explicit E-Stop.
        # Do NOT hard-lock manual control on noisy/USB/uncalibrated battery ADC readings!
        return not self._estop

    def _hw_set_velocity(self, vx: float, vy: float, omega: float, speed: int, motors: List[int]) -> None:
        # Try Board.setMotor directly first; fall back to MecanumChassis.set_velocity if unavailable or errors.
        if hasattr(self._Board, "setMotor"):
            ok = self._hw_set_motors(motors)
            if ok:
                return
        try:
            if abs(vx) < 1e-3 and abs(vy) < 1e-3 and abs(omega) < 1e-3:
                self._chassis.set_velocity(0, 90, 0)
            else:
                vel, direction, yaw = velocity_to_polar(vx, vy, omega, speed)
                self._chassis.set_velocity(vel, direction, yaw)
        except Exception as exc:
            self._last_hw_error = f"set_velocity: {exc}"
            print(f"[RPi4BHAL] {self._last_hw_error}", flush=True)

    def _hw_set_motors(self, motors: List[int]) -> bool:
        all_ok = True
        for idx, duty in enumerate(motors, start=1):
            try:
                self._Board.setMotor(idx, int(duty))
            except Exception as exc:
                all_ok = False
                self._last_hw_error = f"setMotor({idx},{duty}): {exc}"
                print(f"[RPi4BHAL] {self._last_hw_error}", flush=True)
        return all_ok

    def _call_single_servo_pulse(self, sid: int, pulse: int, duration_ms: int) -> None:
        fn = self._Board.setPWMServoPulse
        if self._pwm_pulse_arity is None:
            try:
                sig = inspect.signature(fn)
                pos_params = [
                    p
                    for p in sig.parameters.values()
                    if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
                ]
                has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in sig.parameters.values())
                self._pwm_pulse_arity = 3 if (has_varargs or len(pos_params) >= 3) else 2
            except Exception:
                self._pwm_pulse_arity = 3

        if self._pwm_pulse_arity >= 3:
            try:
                fn(int(sid), int(pulse), int(duration_ms))
                return
            except TypeError:
                self._pwm_pulse_arity = 2
        fn(int(sid), int(pulse))

    @staticmethod
    def _deg_to_pulse_4b(sid: int, deg: float) -> int:
        """Convert signed WonderPi degrees (-90..90) to MasterPi 4B PWM pulse (500..2500 us).

        Verified physically & kinematically on MasterPi 4B hardware:
          HOME_POSE = {1: 4, 3: 74, 4: -80, 5: 66, 6: 0} (level forward, pitch ~ +2 deg):
            ID1: 1456 us (closed) .. 2500 us (-90 deg max wide open)
            ID3:  678 us (+74 deg wrist down relative to forearm; 556 us = +85 deg steeper down)
            ID4: 2389 us (-80 deg elbow bent forward)
            ID5:  767 us (+66 deg shoulder tilted back; 1278 us=+20 deg upright; 1811 us=-28 deg forward/down)
            ID6: 1500 us (base centered, -deg -> >1500 left, +deg -> <1500 right).
        """
        pulse = round(1500.0 - (float(deg) / 90.0) * 1000.0)
        return max(PULSE_MIN, min(PULSE_MAX, int(pulse)))

    def _hw_set_pwm_servos(self, servos: Dict[int, int], duration_ms: int) -> None:
        # 1) Try batch Board.setPWMServosPulse([dur, count, id1, pulse1, ...]) if present & working
        if hasattr(self._Board, "setPWMServosPulse") and not self._batch_pulse_broken:
            try:
                args: List[int] = [int(duration_ms), len(servos)]
                for sid, deg in servos.items():
                    args.extend([int(sid), self._deg_to_pulse_4b(int(sid), deg)])
                self._Board.setPWMServosPulse(args)
                return
            except Exception as exc:
                self._batch_pulse_broken = True
                self._last_hw_error = f"setPWMServosPulse fallback: {exc}"
                print(f"[RPi4BHAL] {self._last_hw_error}", flush=True)

        # 2) Universal single-servo fallback supporting BOTH 2-arg (id, pulse) & 3-arg (id, pulse, dur)
        if hasattr(self._Board, "setPWMServoPulse"):
            for sid, deg in servos.items():
                try:
                    self._call_single_servo_pulse(
                        int(sid),
                        self._deg_to_pulse_4b(int(sid), deg),
                        int(duration_ms),
                    )
                except Exception as exc:
                    self._last_hw_error = f"setPWMServoPulse({sid}): {exc}"
                    print(f"[RPi4BHAL] {self._last_hw_error}", flush=True)

    def _hw_move_arm_ik(
        self, x: float, y: float, z: float, pitch: float, pitch_min: float, pitch_max: float, duration_ms: int
    ) -> bool:
        if self._ak is None:
            return False
        try:
            res = self._ak.setPitchRangeMoving((x, y, z), pitch, pitch_min, pitch_max, duration_ms)
            if not res:
                return False
            # Sync cached logical servo degrees if ArmIK returned its servo pulse map
            servo_map = res[0] if (isinstance(res, (tuple, list)) and len(res) > 0 and isinstance(res[0], dict)) else None
            if isinstance(servo_map, dict):
                for key, sid in (("servo3", 3), ("servo4", 4), ("servo5", 5), ("servo6", 6)):
                    if key in servo_map:
                        deg = round((1500.0 - float(servo_map[key])) * 90.0 / 1000.0)
                        self._servos[sid] = clamp_servo_angle(sid, deg)
            return True
        except Exception as exc:
            self._last_hw_error = f"ArmIK: {exc}"
            print(f"[RPi4BHAL] {self._last_hw_error}", flush=True)
            return False

    def _hw_set_sonar_rgb(self, r: int, g: int, b: int) -> None:
        if self._sonar is None:
            return
        try:
            self._sonar.setRGBMode(0)
            color = self._Board.PixelColor(r, g, b)
            self._sonar.setPixelColor(0, color)
            self._sonar.setPixelColor(1, color)
        except Exception as exc:
            self._last_hw_error = f"sonarRGB: {exc}"

    def _hw_set_board_rgb(self, index: int, r: int, g: int, b: int) -> None:
        try:
            color = self._Board.PixelColor(r, g, b)
            indices = (0, 1) if index == -1 else (index,)
            for idx in indices:
                self._Board.RGB.setPixelColor(idx, color)
            self._Board.RGB.show()
        except Exception as exc:
            self._last_hw_error = f"boardRGB: {exc}"

    def _hw_play_buzzer(self, pattern: str, freq_hz: int, duration_ms: int) -> None:
        self._buzzer_stop_evt.set()
        self._buzzer_stop_evt = threading.Event()
        stop_evt = self._buzzer_stop_evt

        pulses: List[Tuple[float, float]] = {
            "beep": [(min(duration_ms, 250) / 1000.0, 0.0)],
            "double": [(0.1, 0.08), (0.1, 0.0)],
            "alert": [(0.12, 0.08), (0.12, 0.08), (0.18, 0.0)],
            "victory": [(0.08, 0.05), (0.08, 0.05), (0.22, 0.0)],
            "custom": [(duration_ms / 1000.0, 0.0)],
        }.get(pattern, [(0.12, 0.0)])

        def _worker() -> None:
            try:
                for on_s, off_s in pulses:
                    if stop_evt.is_set():
                        break
                    self._Board.setBuzzer(1)
                    if stop_evt.wait(on_s):
                        break
                    self._Board.setBuzzer(0)
                    if off_s > 0 and stop_evt.wait(off_s):
                        break
            finally:
                try:
                    self._Board.setBuzzer(0)
                except Exception:
                    pass

        threading.Thread(target=_worker, daemon=True, name="rpi4b-buzzer").start()

    def _hw_stop_buzzer(self) -> None:
        self._buzzer_stop_evt.set()
        try:
            self._Board.setBuzzer(0)
        except Exception:
            pass

    def _hw_get_distance_mm(self) -> float:
        if self._sonar is not None:
            try:
                d = float(self._sonar.getDistance())
                if 0 < d < 5000:
                    self._ultrasonic_cm = d / 10.0
                    return d
            except Exception as exc:
                self._last_hw_error = f"sonar: {exc}"
        return self._ultrasonic_cm * 10.0

    def _hw_get_battery_mv(self) -> float:
        try:
            if hasattr(self._Board, "getBattery"):
                mv = self._Board.getBattery()
                if mv is not None:
                    self._raw_battery_mv = float(mv)
                    # Only update voltage when within realistic 2S Li-ion pack range (5.5V..9.5V)
                    if 5500 <= float(mv) <= 9500:
                        self._battery_v = float(mv) / 1000.0
                        return float(mv)
        except Exception as exc:
            self._last_hw_error = f"getBattery: {exc}"
        return self._battery_v * 1000.0

    def _hw_get_frame(self) -> Any:
        return self._camera.read()


# ---------------------------------------------------------------------------
# RPi 5 HAL (common.ros_robot_controller_sdk)
# ---------------------------------------------------------------------------

class RPi5HAL(MasterPiHAL):
    """MasterPi Raspberry Pi 5 HAL (RasAdapter5 / Board A UART STM32 SDK)."""

    mode: str = "rpi5"

    def __init__(self, camera_url: str = "http://127.0.0.1:8080/?action=stream") -> None:
        super().__init__()
        from common.ros_robot_controller_sdk import Board  # type: ignore
        import common.mecanum as mecanum  # type: ignore
        import common.sonar as Sonar  # type: ignore

        self._board = Board()
        try:
            self._board.enable_reception()
        except Exception:
            pass

        self._chassis = mecanum.MecanumChassis()
        try:
            self._sonar = Sonar.Sonar()
        except Exception:
            self._sonar = None
        try:
            from kinematics.arm_move_ik import ArmIK  # type: ignore
            self._ak = ArmIK()
        except Exception:
            self._ak = None

        self._camera = _PiCameraReader(camera_url)

    def _hw_set_velocity(self, vx: float, vy: float, omega: float, speed: int, motors: List[int]) -> None:
        try:
            if abs(vx) < 1e-3 and abs(vy) < 1e-3 and abs(omega) < 1e-3:
                self._chassis.set_velocity(0, 90, 0)
            else:
                vel, direction, yaw = velocity_to_polar(vx, vy, omega, speed)
                self._chassis.set_velocity(vel, direction, yaw)
        except Exception:
            self._hw_set_motors(motors)

    def _hw_set_motors(self, motors: List[int]) -> None:
        try:
            self._board.set_motor_duty([[i + 1, int(m)] for i, m in enumerate(motors)])
        except Exception:
            pass

    def _hw_set_pwm_servos(self, servos: Dict[int, int], duration_ms: int) -> None:
        try:
            sec = max(0.02, float(duration_ms) / 1000.0)
            positions = [[int(sid), deg_to_pulse(deg)] for sid, deg in servos.items()]
            self._board.pwm_servo_set_position(sec, positions)
        except Exception:
            pass

    def _hw_move_arm_ik(
        self, x: float, y: float, z: float, pitch: float, pitch_min: float, pitch_max: float, duration_ms: int
    ) -> bool:
        if self._ak is None:
            return False
        try:
            res = self._ak.setPitchRangeMoving((x, y, z), pitch, pitch_min, pitch_max, duration_ms)
            return bool(res)
        except Exception:
            return False

    def _hw_set_sonar_rgb(self, r: int, g: int, b: int) -> None:
        if self._sonar is None:
            return
        try:
            self._sonar.setRGBMode(0)
            color = (r << 16) | (g << 8) | b
            self._sonar.setPixelColor(0, color)
            self._sonar.setPixelColor(1, color)
        except Exception:
            pass

    def _hw_set_board_rgb(self, index: int, r: int, g: int, b: int) -> None:
        try:
            # RPi 5 STM32 SDK uses 1-based LED indices (1 and 2)
            if index == -1:
                self._board.set_rgb([[1, r, g, b], [2, r, g, b]])
            else:
                self._board.set_rgb([[int(index) + 1, r, g, b]])
        except Exception:
            pass

    def _hw_play_buzzer(self, pattern: str, freq_hz: int, duration_ms: int) -> None:
        try:
            if pattern == "beep":
                self._board.set_buzzer(freq_hz, min(duration_ms, 250) / 1000.0, 0.02, 1)
            elif pattern == "double":
                self._board.set_buzzer(freq_hz, 0.1, 0.08, 2)
            elif pattern == "alert":
                self._board.set_buzzer(2400, 0.12, 0.08, 3)
            elif pattern == "victory":
                self._board.set_buzzer(2800, 0.12, 0.06, 3)
            else:
                self._board.set_buzzer(freq_hz, duration_ms / 1000.0, 0.02, 1)
        except Exception:
            pass

    def _hw_stop_buzzer(self) -> None:
        try:
            self._board.set_buzzer(1900, 0.0, 0.0, 0)
        except Exception:
            pass

    def _hw_get_distance_mm(self) -> float:
        if self._sonar is not None:
            try:
                d = float(self._sonar.getDistance())
                if 0 < d < 5000:
                    self._ultrasonic_cm = d / 10.0
                    return d
            except Exception:
                pass
        return self._ultrasonic_cm * 10.0

    def _hw_get_battery_mv(self) -> float:
        try:
            mv = self._board.get_battery()
            if mv is not None and mv > 3000:
                self._battery_v = float(mv) / 1000.0
                return float(mv)
        except Exception:
            pass
        return self._battery_v * 1000.0

    def _hw_get_frame(self) -> Any:
        return self._camera.read()


# ---------------------------------------------------------------------------
# Rich Physics-Inspired SimulatorHAL
# ---------------------------------------------------------------------------

@dataclass
class _SimBlock:
    block_id: str
    color: str  # "red" | "green" | "blue"
    rgb: Tuple[int, int, int]
    x: float
    y: float
    home_x: float
    home_y: float
    size_cm: float = 10.0
    held: bool = False
    sorted_count: int = 0


@dataclass
class _SimServoTrack:
    start_deg: float
    target_deg: float
    start_ts: float
    duration_s: float

    def value(self, now: float) -> float:
        if self.duration_s <= 1e-4:
            return self.target_deg
        t = max(0.0, min(1.0, (now - self.start_ts) / self.duration_s))
        # Smoothstep easing for natural servo feel
        t_smooth = t * t * (3.0 - 2.0 * t)
        return self.start_deg + (self.target_deg - self.start_deg) * t_smooth


class SimulatorHAL(MasterPiHAL):
    """Physics-inspired virtual MasterPi with 2D arena, raycast sonar, and 640x480 camera."""

    mode: str = "simulator"

    # Arena dimensions in cm: X in [-120, 120], Y in [-90, 90]
    ARENA_HALF_W: float = 120.0
    ARENA_HALF_H: float = 90.0

    def __init__(self) -> None:
        super().__init__()
        now = time.time()
        self._sim_start_ts: float = now
        self._last_physics_ts: float = now

        # Robot 2D pose in arena (cm, degrees; 90 deg = +Y "north")
        self.pose_x: float = 0.0
        self.pose_y: float = -48.0
        self.heading_deg: float = 90.0

        # Smooth servo interpolation tracks (for visual rendering & raycast smoothness)
        self._servo_tracks: Dict[int, _SimServoTrack] = {
            sid: _SimServoTrack(float(HOME_POSE[sid]), float(HOME_POSE[sid]), now, 0.0)
            for sid in SERVO_IDS
        }
        self._visual_servos: Dict[int, float] = {sid: float(HOME_POSE[sid]) for sid in SERVO_IDS}

        # Patrol oval track parameters (centered at 0, 0; semi-axes 68 cm x 48 cm)
        self._track_rx: float = 68.0
        self._track_ry: float = 48.0

        # Colored target blocks positioned along/near the arena workspace
        self._blocks: List[_SimBlock] = [
            _SimBlock("blk_red", "red", (235, 58, 68), -18.0, 2.0, -18.0, 2.0),
            _SimBlock("blk_green", "green", (46, 204, 113), 18.0, 8.0, 18.0, 8.0),
            _SimBlock("blk_blue", "blue", (59, 130, 246), 0.0, 22.0, 0.0, 22.0),
        ]

        # Moving obstacle / intruder box (oscillates smoothly across upper arena)
        self._obstacle_x: float = 38.0
        self._obstacle_y: float = 38.0
        self._obstacle_half_w: float = 14.0
        self._obstacle_half_h: float = 10.0
        self._obstacle_override_cm: Optional[float] = None

        # Telemetry extras for HUD
        self._battery_v = 7.96
        self._natural_battery_v = 7.96
        self._battery_override_v: Optional[float] = None
        self._cpu_temp_c = 47.4
        self._frame_counter: int = 0
        self._fps: float = 15.0
        self._last_frame_ts: float = now
        self._active_hud_label: str = "IDLE — READY"
        self._hud_state: str = "idle"
        self._buzzer_events: List[Dict[str, Any]] = []

        # Cached font
        self._font = ImageFont.load_default() if ImageFont is not None else None

    # -- Simulator Controls (helpful for demos & tests) ---------------------

    def set_hud_context(self, label: str, state: str = "idle") -> None:
        with self._lock:
            self._active_hud_label = label
            self._hud_state = state

    def set_simulated_battery(self, volts: Optional[float]) -> None:
        """Override battery voltage (or pass None to restore natural simulation)."""
        with self._lock:
            if volts is None:
                self._battery_override_v = None
                self._battery_v = self._natural_battery_v
            else:
                self._battery_override_v = max(5.5, min(8.4, float(volts)))
                self._battery_v = self._battery_override_v

    def set_simulated_obstacle_cm(self, dist_cm: Optional[float]) -> None:
        """Override ultrasonic distance for deterministic testing (None = raycast)."""
        with self._lock:
            self._obstacle_override_cm = None if dist_cm is None else max(2.0, min(400.0, float(dist_cm)))

    def reset_arena(self) -> None:
        """Reset virtual robot pose, blocks, and battery."""
        with self._lock:
            self.pose_x = 0.0
            self.pose_y = -48.0
            self.heading_deg = 90.0
            self._motors = [0, 0, 0, 0]
            self._battery_override_v = None
            self._obstacle_override_cm = None
            self._battery_v = 7.96
            self._natural_battery_v = 7.96
            for blk in self._blocks:
                blk.x = blk.home_x
                blk.y = blk.home_y
                blk.held = False
            self.home_arm(300)

    def get_arena_state(self) -> Dict[str, Any]:
        """Return current 2D arena state for inspection/debugging."""
        with self._lock:
            self._step_physics()
            return {
                "pose": {"x": round(self.pose_x, 2), "y": round(self.pose_y, 2), "heading_deg": round(self.heading_deg, 1)},
                "obstacle": {"x": round(self._obstacle_x, 2), "y": round(self._obstacle_y, 2)},
                "blocks": [
                    {"id": b.block_id, "color": b.color, "x": round(b.x, 1), "y": round(b.y, 1), "held": b.held}
                    for b in self._blocks
                ],
                "ultrasonic_cm": self.get_distance_cm(),
            }

    # -- Hardware Hooks -----------------------------------------------------

    def _hw_set_motors(self, motors: List[int]) -> None:
        self._step_physics()

    def _hw_set_pwm_servos(self, servos: Dict[int, int], duration_ms: int) -> None:
        now = time.time()
        self._step_physics(now)
        dur_s = max(0.02, float(duration_ms) / 1000.0)
        for sid, target in servos.items():
            cur = self._servo_tracks[sid].value(now)
            self._servo_tracks[sid] = _SimServoTrack(cur, float(target), now, dur_s)

    def _hw_move_arm_ik(
        self, x: float, y: float, z: float, pitch: float, pitch_min: float, pitch_max: float, duration_ms: int
    ) -> bool:
        """Analytical planar + base-pan 5-DOF IK approximation matching MasterPi 4B geometry."""
        # Base pan (ID 6): +X is right, +Y is forward
        base_deg = math.degrees(math.atan2(x, max(1.0, y)))
        reach = math.hypot(x, y)
        # Verified MasterPi 4B chain: pitch = 90 + deg5 + deg4 - deg3
        shoulder_deg = clamp_servo_angle(5, 66.0 - (reach - 6.0) * 5.2 - (18.0 - z) * 4.2)
        elbow_deg = clamp_servo_angle(4, -80.0 + max(0.0, reach - 10.0) * 3.8)
        wrist_deg = clamp_servo_angle(3, 90.0 + shoulder_deg + elbow_deg - float(pitch))

        targets = {
            6: clamp_servo_angle(6, base_deg),
            5: shoulder_deg,
            4: elbow_deg,
            3: wrist_deg,
        }
        self._servos.update(targets)
        self._hw_set_pwm_servos(targets, duration_ms)
        return True

    def _hw_play_buzzer(self, pattern: str, freq_hz: int, duration_ms: int) -> None:
        self._buzzer_events.append({
            "ts": round(time.time(), 3),
            "pattern": pattern,
            "freq_hz": freq_hz,
            "duration_ms": duration_ms,
        })
        if len(self._buzzer_events) > 50:
            self._buzzer_events = self._buzzer_events[-50:]

    def _hw_get_distance_mm(self) -> float:
        self._step_physics()
        if self._obstacle_override_cm is not None:
            self._ultrasonic_cm = self._obstacle_override_cm
            return self._ultrasonic_cm * 10.0

        # Raycast from front of robot along heading + arm base pan offset
        # (At home ID6=0 this points straight ahead; sweeping ID6 builds a realistic 180-deg radar!)
        pan_deg = self._servos[6]
        ray_angle_deg = self.heading_deg - pan_deg
        rad = math.radians(ray_angle_deg)
        dx = math.cos(rad)
        dy = math.sin(rad)

        # Sensor origin 8 cm in front of robot center
        ox = self.pose_x + math.cos(math.radians(self.heading_deg)) * 8.0
        oy = self.pose_y + math.sin(math.radians(self.heading_deg)) * 8.0

        min_t = 350.0

        # 1. Arena walls
        if abs(dx) > 1e-6:
            for wall_x in (-self.ARENA_HALF_W, self.ARENA_HALF_W):
                t = (wall_x - ox) / dx
                if 1.0 < t < min_t:
                    min_t = t
        if abs(dy) > 1e-6:
            for wall_y in (-self.ARENA_HALF_H, self.ARENA_HALF_H):
                t = (wall_y - oy) / dy
                if 1.0 < t < min_t:
                    min_t = t

        # 2. Moving obstacle AABB
        hit_obs = self._ray_aabb(
            ox, oy, dx, dy,
            self._obstacle_x - self._obstacle_half_w,
            self._obstacle_x + self._obstacle_half_w,
            self._obstacle_y - self._obstacle_half_h,
            self._obstacle_y + self._obstacle_half_h,
        )
        if hit_obs is not None and 2.0 < hit_obs < min_t:
            min_t = hit_obs

        # 3. Unheld colored blocks (smaller boxes)
        for blk in self._blocks:
            if blk.held:
                continue
            half = blk.size_cm * 0.5
            hit_b = self._ray_aabb(
                ox, oy, dx, dy,
                blk.x - half, blk.x + half,
                blk.y - half, blk.y + half,
            )
            if hit_b is not None and 2.0 < hit_b < min_t:
                min_t = hit_b

        # Slight realistic sensor jitter (+/- 0.3 cm)
        jitter = math.sin(time.time() * 9.7) * 0.25
        dist_cm = max(3.0, min(350.0, min_t + jitter))
        self._ultrasonic_cm = dist_cm
        return dist_cm * 10.0

    def _hw_get_battery_mv(self) -> float:
        self._step_physics()
        return self._battery_v * 1000.0

    def _hw_get_cpu_temp_c(self) -> float:
        t = time.time() - self._sim_start_ts
        load = sum(abs(m) for m in self._motors) / 400.0
        return round(46.2 + load * 4.5 + math.sin(t * 0.35) * 0.6, 1)

    def get_servos(self) -> Dict[str, int]:
        with self._lock:
            self._step_physics()
            return {str(sid): int(round(self._servos[sid])) for sid in SERVO_IDS}

    # -- Physics Integration ------------------------------------------------

    @staticmethod
    def _ray_aabb(
        ox: float, oy: float, dx: float, dy: float,
        min_x: float, max_x: float, min_y: float, max_y: float,
    ) -> Optional[float]:
        tmin = -1e9
        tmax = 1e9
        if abs(dx) < 1e-6:
            if ox < min_x or ox > max_x:
                return None
        else:
            tx1 = (min_x - ox) / dx
            tx2 = (max_x - ox) / dx
            tmin = max(tmin, min(tx1, tx2))
            tmax = min(tmax, max(tx1, tx2))

        if abs(dy) < 1e-6:
            if oy < min_y or oy > max_y:
                return None
        else:
            ty1 = (min_y - oy) / dy
            ty2 = (max_y - oy) / dy
            tmin = max(tmin, min(ty1, ty2))
            tmax = min(tmax, max(ty1, ty2))

        if tmax >= max(0.0, tmin):
            return tmin if tmin >= 0.0 else tmax
        return None

    def _step_physics(self, now: Optional[float] = None) -> None:
        t = time.time() if now is None else now
        dt = max(0.0, min(0.25, t - self._last_physics_ts))
        self._last_physics_ts = t
        elapsed = t - self._sim_start_ts

        # 1. Update smoothly interpolated visual servo angles (self._servos keeps commanded targets)
        for sid in SERVO_IDS:
            self._visual_servos[sid] = self._servo_tracks[sid].value(t)

        # 2. Integrate Mecanum chassis forward kinematics from [m1, m2, m3, m4]
        # Inverse of mix_mecanum_wheels:
        #   vy = (m1 + m2 + m3 + m4) / 400
        #   vx = (m1 - m2 - m3 + m4) / 400
        #   omega = (m1 - m2 + m3 - m4) / 400  (+ is CW, i.e. heading_deg decreases)
        m1, m2, m3, m4 = self._motors
        vy_norm = (m1 + m2 + m3 + m4) / 400.0
        vx_norm = (m1 - m2 - m3 + m4) / 400.0
        om_norm = (m1 - m2 + m3 - m4) / 400.0

        max_lin_cm_s = 34.0
        max_yaw_deg_s = 85.0

        self.heading_deg = (self.heading_deg - om_norm * max_yaw_deg_s * dt) % 360.0
        rad = math.radians(self.heading_deg)
        fwd_x, fwd_y = math.cos(rad), math.sin(rad)
        right_x, right_y = math.sin(rad), -math.cos(rad)

        new_x = self.pose_x + (fwd_x * vy_norm + right_x * vx_norm) * max_lin_cm_s * dt
        new_y = self.pose_y + (fwd_y * vy_norm + right_y * vx_norm) * max_lin_cm_s * dt

        margin = 14.0
        self.pose_x = max(-self.ARENA_HALF_W + margin, min(self.ARENA_HALF_W - margin, new_x))
        self.pose_y = max(-self.ARENA_HALF_H + margin, min(self.ARENA_HALF_H - margin, new_y))

        # 3. Animate moving obstacle wall smoothly across arena
        self._obstacle_x = math.sin(elapsed * 0.42) * 52.0
        self._obstacle_y = 46.0 + math.cos(elapsed * 0.27) * 14.0

        # 4. Arm gripper interaction with nearby blocks
        grip_closed = self._visual_servos[1] > -18
        arm_reach_cm = max(8.0, min(28.0, 14.0 + (74 - self._visual_servos[5]) * 0.18))
        arm_angle = math.radians(self.heading_deg - self._visual_servos[6])
        tip_x = self.pose_x + math.cos(arm_angle) * arm_reach_cm
        tip_y = self.pose_y + math.sin(arm_angle) * arm_reach_cm

        held_block = next((b for b in self._blocks if b.held), None)
        if held_block is not None:
            if grip_closed:
                held_block.x = tip_x
                held_block.y = tip_y
            else:
                held_block.held = False
                # If dropped far from origin, respawn near center shortly after or keep in drop zone
                if math.hypot(held_block.x - held_block.home_x, held_block.y - held_block.home_y) > 15.0:
                    held_block.sorted_count += 1
                    held_block.x = held_block.home_x
                    held_block.y = held_block.home_y
        elif grip_closed and self._servos[5] < 48:
            for blk in self._blocks:
                if math.hypot(blk.x - tip_x, blk.y - tip_y) < 16.0:
                    blk.held = True
                    break

        # 5. Battery discharge simulation
        if self._battery_override_v is not None:
            self._battery_v = self._battery_override_v
        else:
            motor_load = sum(abs(m) for m in self._motors) / 400.0
            # Very gentle realistic drain (~0.001 V/s under load) so simulator stays healthy for hours
            drain = (0.00005 + motor_load * 0.0006) * dt
            self._natural_battery_v = max(6.75, self._natural_battery_v - drain)
            self._battery_v = self._natural_battery_v

        # 6. Auto-clear buzzer flag
        if self._buzzer_active and t >= self._buzzer_until:
            self._buzzer_active = False

    # -- Live 640x480 Synthetic Camera Renderer (Pillow) --------------------

    def _hw_get_frame(self) -> Any:
        if Image is None:
            return None
        with self._lock:
            now = time.time()
            self._step_physics(now)
            dt_frame = max(0.001, now - self._last_frame_ts)
            self._fps = self._fps * 0.85 + min(60.0, 1.0 / dt_frame) * 0.15
            self._last_frame_ts = now
            self._frame_counter += 1

            w, h = DEFAULT_CAMERA_WIDTH, DEFAULT_CAMERA_HEIGHT
            img = Image.new("RGB", (w, h), (13, 19, 33))
            draw = ImageDraw.Draw(img)

            # Camera pitch shifts horizon slightly with wrist servo ID 3
            pitch_offset = int((self._servos[3] - 74) * 0.9)
            horizon_y = max(95, min(215, 148 + pitch_offset))

            # 1. Backdrop / Studio ceiling & arena walls
            draw.rectangle([0, 0, w, horizon_y], fill=(15, 23, 42))
            draw.rectangle([0, horizon_y, w, h], fill=(24, 34, 52))
            draw.line([(0, horizon_y), (w, horizon_y)], fill=(51, 65, 85), width=2)

            # Subtle horizon studio wall panels
            pan_shift = int(self._servos[6] * 3.0)
            for gx in range(-6, 8):
                sx = (gx * 96 - pan_shift) % (w + 160) - 80
                draw.line([(sx, 40), (sx, horizon_y)], fill=(26, 38, 60), width=1)

            # 2. Perspective floor grid (grounded in robot world coordinates)
            cam_yaw_deg = self.heading_deg - self._servos[6]
            cam_rad = math.radians(cam_yaw_deg)
            fwd_x, fwd_y = math.cos(cam_rad), math.sin(cam_rad)
            right_x, right_y = math.sin(cam_rad), -math.cos(cam_rad)

            def project(wx: float, wy: float, wz: float = 0.0) -> Optional[Tuple[int, int, float]]:
                rx = wx - self.pose_x
                ry = wy - self.pose_y
                depth = rx * fwd_x + ry * fwd_y
                lateral = rx * right_x + ry * right_y
                if depth < 5.0 or depth > 260.0:
                    return None
                focal = 360.0
                cam_h = 22.0
                sx = int(w * 0.5 + (lateral / depth) * focal)
                sy = int(horizon_y + ((cam_h - wz) / depth) * focal)
                return (sx, sy, depth)

            # Draw floor grid lines
            for gx in range(-120, 121, 30):
                pts = []
                for gy in range(-90, 91, 15):
                    p = project(float(gx), float(gy), 0.0)
                    if p is not None and -100 <= p[0] <= w + 100 and horizon_y <= p[1] <= h + 80:
                        pts.append((p[0], p[1]))
                if len(pts) >= 2:
                    draw.line(pts, fill=(36, 51, 76), width=1)
            for gy in range(-90, 91, 30):
                pts = []
                for gx in range(-120, 121, 15):
                    p = project(float(gx), float(gy), 0.0)
                    if p is not None and -100 <= p[0] <= w + 100 and horizon_y <= p[1] <= h + 80:
                        pts.append((p[0], p[1]))
                if len(pts) >= 2:
                    draw.line(pts, fill=(36, 51, 76), width=1)

            # 3. Patrol Track Line (high-contrast dark/amber-bordered oval tape on floor)
            track_pts: List[Tuple[int, int]] = []
            for i in range(73):
                ang = (i / 72.0) * math.tau
                tx = math.cos(ang) * self._track_rx
                ty = math.sin(ang) * self._track_ry
                p = project(tx, ty, 0.2)
                if p is not None and -120 <= p[0] <= w + 120 and horizon_y <= p[1] <= h + 100:
                    track_pts.append((p[0], p[1]))
                else:
                    if len(track_pts) >= 2:
                        draw.line(track_pts, fill=(10, 10, 14), width=18)
                        draw.line(track_pts, fill=(245, 197, 66), width=2)
                    track_pts = []
            if len(track_pts) >= 2:
                draw.line(track_pts, fill=(10, 10, 14), width=18)
                draw.line(track_pts, fill=(245, 197, 66), width=2)

            # 4. Depth-sorted 3D objects: Moving obstacle + Colored blocks
            renderables: List[Tuple[float, str, Any]] = []
            obs_p = project(self._obstacle_x, self._obstacle_y, 0.0)
            if obs_p is not None:
                renderables.append((obs_p[2], "obstacle", obs_p))

            for blk in self._blocks:
                if blk.held:
                    continue
                bp = project(blk.x, blk.y, 0.0)
                if bp is not None:
                    renderables.append((bp[2], "block", (bp, blk)))

            renderables.sort(key=lambda item: item[0], reverse=True)

            for depth, kind, payload in renderables:
                scale = 360.0 / max(10.0, depth)
                if kind == "obstacle":
                    sx, sy, _ = payload
                    bw = max(14, int(self._obstacle_half_w * 2.0 * scale))
                    bh = max(16, int(22.0 * scale))
                    x0, y0, x1, y1 = sx - bw // 2, sy - bh, sx + bw // 2, sy
                    draw.rectangle([x0, y0, x1, y1], fill=(217, 119, 6), outline=(253, 224, 71), width=2)
                    # Hazard stripes
                    stripe_step = max(8, bw // 5)
                    for st in range(x0 + 4, x1 - 4, stripe_step):
                        draw.line([(st, y0 + 2), (min(x1 - 2, st + stripe_step // 2), y1 - 2)], fill=(30, 27, 24), width=3)
                    draw.text((max(8, x0 + 4), max(horizon_y - 16, y0 - 14)), f"OBSTACLE {depth:.0f}cm", fill=(253, 224, 71))
                elif kind == "block":
                    (sx, sy, _), blk = payload
                    sz = max(12, int(blk.size_cm * 1.35 * scale))
                    x0, y0, x1, y1 = sx - sz // 2, sy - sz, sx + sz // 2, sy
                    r, g, b = blk.rgb
                    top_col = (min(255, r + 35), min(255, g + 35), min(255, b + 35))
                    side_col = (max(0, r - 45), max(0, g - 45), max(0, b - 45))
                    # 3D cube top cap + front face
                    cap_h = max(4, sz // 4)
                    draw.polygon([(x0, y0), (x1, y0), (x1 - cap_h, y0 - cap_h), (x0 + cap_h, y0 - cap_h)], fill=top_col)
                    draw.rectangle([x0, y0, x1, y1], fill=(r, g, b), outline=side_col, width=2)
                    draw.text((x0 + 2, max(horizon_y, y0 - cap_h - 12)), blk.color.upper(), fill=(241, 245, 249))

            # 5. Foreground 5-DOF Arm Gripper Prongs (responds live to Servo IDs 1, 3, 4, 5)
            grip_open_px = int((6 - self._visual_servos[1]) * 0.72) + 14
            arm_lift_px = int((74 - self._visual_servos[5]) * 0.7 + (self._visual_servos[4] + 80) * 0.35)
            claw_y = max(310, min(445, 428 - arm_lift_px))
            cx = w // 2
            # Left & right mechanical prongs
            draw.polygon(
                [(cx - grip_open_px - 26, h), (cx - grip_open_px - 8, claw_y), (cx - grip_open_px + 6, claw_y), (cx - grip_open_px - 6, h)],
                fill=(71, 85, 105),
                outline=(148, 163, 184),
            )
            draw.polygon(
                [(cx + grip_open_px + 26, h), (cx + grip_open_px + 8, claw_y), (cx + grip_open_px - 6, claw_y), (cx + grip_open_px + 6, h)],
                fill=(71, 85, 105),
                outline=(148, 163, 184),
            )
            # If holding a block, render it right between the jaws!
            held_blk = next((b for b in self._blocks if b.held), None)
            if held_blk is not None:
                draw.rectangle([cx - 20, claw_y - 18, cx + 20, claw_y + 18], fill=held_blk.rgb, outline=(255, 255, 255), width=2)
                draw.text((cx - 14, claw_y - 6), held_blk.color[:3].upper(), fill=(255, 255, 255))

            # 6. Top-Right Mini Tactical Arena Map Inset
            self._draw_minimap(draw, w - 154, 42, 142, 108)

            # 7. Crisp Studio Telemetry HUD Bars
            dist_cm = self._hw_get_distance_mm() / 10.0
            batt_v = self._battery_v

            # Top header bar
            draw.rectangle([0, 0, w, 32], fill=(9, 14, 24))
            draw.line([(0, 32), (w, 32)], fill=(30, 41, 59), width=1)
            draw.text((10, 10), f"MASTERPI SIM | {self._active_hud_label[:28]}", fill=(56, 189, 248))

            dist_col = (239, 68, 68) if dist_cm < 20 else ((245, 158, 11) if dist_cm < 45 else (52, 211, 153))
            draw.text((370, 10), f"SONAR:{dist_cm:5.1f}cm", fill=dist_col)

            batt_col = (239, 68, 68) if batt_v < BATTERY_LOW_V else (52, 211, 153)
            draw.text((490, 10), f"BAT:{batt_v:.2f}V", fill=batt_col)
            draw.text((575, 10), f"{self._fps:4.1f}fps", fill=(148, 163, 184))

            # Bottom telemetry strip
            draw.rectangle([0, h - 34, w, h], fill=(9, 14, 24))
            draw.line([(0, h - 34), (w, h - 34)], fill=(30, 41, 59), width=1)
            s = self._servos
            draw.text((10, h - 24), f"ARM S1:{s[1]:+3d} S3:{s[3]:+3d} S4:{s[4]:+3d} S5:{s[5]:+3d} S6:{s[6]:+3d}", fill=(203, 213, 225))
            m = self._motors
            draw.text((318, h - 24), f"M[{m[0]:+3d},{m[1]:+3d},{m[2]:+3d},{m[3]:+3d}]", fill=(148, 163, 184))

            # RGB LED indicator circles (Sonar + Board RGB1 & RGB2)
            sr, sg, sb = self._sonar_rgb
            draw.ellipse([522, h - 25, 538, h - 9], fill=(sr, sg, sb), outline=(226, 232, 240))
            b0 = tuple(self._board_rgb[0])
            b1 = tuple(self._board_rgb[1])
            draw.ellipse([548, h - 25, 562, h - 11], fill=b0, outline=(148, 163, 184))
            draw.ellipse([568, h - 25, 582, h - 11], fill=b1, outline=(148, 163, 184))
            if self._buzzer_active:
                draw.rectangle([590, h - 26, 632, h - 8], fill=(245, 158, 11))
                draw.text((595, h - 22), "BEEP!", fill=(15, 23, 42))
            else:
                draw.text((592, h - 22), "QUIET", fill=(71, 85, 105))

            # Emergency Stop banner
            if self._estop:
                draw.rectangle([140, 196, 500, 266], fill=(153, 27, 27), outline=(254, 202, 202), width=3)
                draw.text((225, 214), "EMERGENCY STOP LATCHED", fill=(255, 255, 255))
                draw.text((205, 236), "Clear E-Stop to resume motion", fill=(254, 226, 226))

            return img

    def _draw_minimap(self, draw: Any, x0: int, y0: int, mw: int, mh: int) -> None:
        draw.rectangle([x0, y0, x0 + mw, y0 + mh], fill=(10, 17, 30), outline=(56, 189, 248), width=1)

        def to_map(wx: float, wy: float) -> Tuple[int, int]:
            mx = int(x0 + ((wx + self.ARENA_HALF_W) / (2.0 * self.ARENA_HALF_W)) * mw)
            my = int(y0 + ((self.ARENA_HALF_H - wy) / (2.0 * self.ARENA_HALF_H)) * mh)
            return (mx, my)

        # Patrol track ellipse
        tl = to_map(-self._track_rx, self._track_ry)
        br = to_map(self._track_rx, -self._track_ry)
        draw.ellipse([tl[0], tl[1], br[0], br[1]], outline=(120, 105, 45), width=2)

        # Moving obstacle
        o0 = to_map(self._obstacle_x - self._obstacle_half_w, self._obstacle_y + self._obstacle_half_h)
        o1 = to_map(self._obstacle_x + self._obstacle_half_w, self._obstacle_y - self._obstacle_half_h)
        draw.rectangle([o0[0], o0[1], o1[0], o1[1]], fill=(217, 119, 6), outline=(253, 224, 71))

        # Blocks
        for blk in self._blocks:
            bx, by = to_map(blk.x, blk.y)
            draw.rectangle([bx - 3, by - 3, bx + 3, by + 3], fill=blk.rgb)

        # Robot & ultrasonic beam ray
        rx, ry = to_map(self.pose_x, self.pose_y)
        ray_deg = self.heading_deg - self._servos[6]
        dist = min(110.0, self._ultrasonic_cm)
        ex = self.pose_x + math.cos(math.radians(ray_deg)) * dist
        ey = self.pose_y + math.sin(math.radians(ray_deg)) * dist
        tx, ty = to_map(ex, ey)
        draw.line([(rx, ry), (tx, ty)], fill=(56, 189, 248), width=1)
        draw.ellipse([rx - 4, ry - 4, rx + 4, ry + 4], fill=(52, 211, 153), outline=(255, 255, 255))
        hx = rx + int(math.cos(math.radians(self.heading_deg)) * 8)
        hy = ry - int(math.sin(math.radians(self.heading_deg)) * 8)
        draw.line([(rx, ry), (hx, hy)], fill=(255, 255, 255), width=2)


# ---------------------------------------------------------------------------
# HAL Factory
# ---------------------------------------------------------------------------

def create_hal(mode: str = "auto", camera_url: str = "http://127.0.0.1:8080/?action=snapshot") -> MasterPiHAL:
    """Create a MasterPi HAL instance.

    mode="auto" attempts: RPi5HAL -> RPi4BHAL -> SimulatorHAL.
    """
    req = str(mode or "auto").strip().lower()
    if req == "simulator":
        return SimulatorHAL()
    if req == "rpi5":
        return RPi5HAL(camera_url=camera_url)
    if req == "rpi4b":
        return RPi4BHAL(camera_url=camera_url)
    if req != "auto":
        raise ValueError(f"Unknown HAL mode: {mode!r} (expected 'auto', 'rpi5', 'rpi4b', 'simulator')")

    for cls in (RPi5HAL, RPi4BHAL):
        try:
            return cls(camera_url=camera_url)
        except Exception:
            continue
    return SimulatorHAL()
