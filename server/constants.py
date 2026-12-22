"""Shared hardware safety limits, coordinate helpers, and stock defaults for MasterPi Studio."""

from __future__ import annotations

from typing import Dict, Iterable, List, Tuple

# 5-DOF PWM Arm Servo IDs (ID 2 is unused on MasterPi)
VALID_SERVO_IDS: Tuple[int, ...] = (1, 3, 4, 5, 6)

SERVO_LIMITS_DEG: Dict[int, Tuple[int, int]] = {
    1: (-90, 6),    # Gripper
    3: (-90, 90),   # Wrist pitch
    4: (-90, 90),   # Elbow pitch
    5: (-90, 90),   # Shoulder pitch
    6: (-90, 90),   # Base pan
}

ARM_HOME_POSE_DEG: Dict[int, int] = {
    1: 4,
    3: 74,
    4: -80,
    5: 66,
    6: 0,
}

# Stock MasterPi LoadFunc mode IDs
STOCK_MODE_IDS: Dict[int, str] = {
    1: "Remote Control",
    2: "Color Recognition",
    3: "Color Sorting",
    4: "Object Tracking",
    5: "Visual Patrol",
    6: "Obstacle Avoidance",
    9: "LAB Calibration",
}

# Default OpenCV LAB color thresholds (0..255 per channel)
DEFAULT_LAB_THRESHOLDS: Dict[str, Dict[str, List[int]]] = {
    "red": {"min": [0, 148, 65], "max": [255, 255, 255]},
    "green": {"min": [47, 0, 135], "max": [255, 110, 255]},
    "blue": {"min": [0, 0, 0], "max": [255, 255, 110]},
    "black": {"min": [0, 0, 0], "max": [60, 255, 255]},
    "white": {"min": [193, 0, 0], "max": [255, 255, 255]},
}

# Battery thresholds (2S Li-ion)
BATTERY_LOW_V = 7.0
BATTERY_CRITICAL_V = 6.6

# Motor sign polarity multipliers per hardware revision (M1, M2, M3, M4)
# Derived from WonderPi 6.0.4 TruckPiControlActivity (v2) vs MasterPiControl2 (v1.0)
MOTOR_POLARITY_V2: Tuple[int, int, int, int] = (1, 1, 1, 1)
MOTOR_POLARITY_V1: Tuple[int, int, int, int] = (-1, 1, -1, 1)


def clamp_int(value: float | int, low: int, high: int) -> int:
    return max(low, min(high, int(round(value))))


def clamp_float(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


def deg_to_pulse_us(deg: float | int) -> int:
    """Convert signed servo degrees to 500..2500 us PWM pulse width."""
    pulse = round(1500 + (float(deg) / 90.0) * 1000.0)
    return max(500, min(2500, int(pulse)))


def pulse_us_to_deg(pulse_us: int) -> int:
    """Convert 500..2500 us PWM pulse width to signed servo degrees."""
    return int(round(((float(pulse_us) - 1500.0) / 1000.0) * 90.0))


def clamp_servo_angle(servo_id: int, deg: float | int) -> int:
    if servo_id not in SERVO_LIMITS_DEG:
        raise ValueError(f"Unsupported MasterPi servo ID: {servo_id}. Valid IDs: {VALID_SERVO_IDS}")
    low, high = SERVO_LIMITS_DEG[servo_id]
    return clamp_int(deg, low, high)


def clamp_servos_dict(servos: Dict[int | str, float | int]) -> Dict[int, int]:
    """Validate and clamp a {servo_id: deg} mapping."""
    clamped: Dict[int, int] = {}
    for k, v in servos.items():
        sid = int(k)
        if sid not in SERVO_LIMITS_DEG:
            continue
        clamped[sid] = clamp_servo_angle(sid, v)
    return clamped


def clamp_rgb(r: int, g: int, b: int) -> Tuple[int, int, int]:
    return (clamp_int(r, 0, 255), clamp_int(g, 0, 255), clamp_int(b, 0, 255))


def clamp_lab_triplet(values: Iterable[int | float]) -> List[int]:
    arr = list(values)
    if len(arr) != 3:
        raise ValueError("LAB triplet must have exactly 3 values [L, A, B]")
    return [clamp_int(v, 0, 255) for v in arr]


def mix_mecanum_wheels(
    vx: float,
    vy: float,
    omega: float,
    speed: int = 60,
    hw_rev: str = "v2",
) -> Tuple[int, int, int, int]:
    """Compute 4-wheel Mecanum motor duties [-100..100] from (vx, vy, omega, speed).

    Coordinate convention:
      - vx in [-1, 1]: +1 strafe right, -1 strafe left
      - vy in [-1, 1]: +1 forward, -1 backward
      - omega in [-1, 1]: +1 clockwise (rotate right), -1 counter-clockwise (rotate left)
      - speed in [0, 100]: max duty percentage

    Respects WonderPi 6.0.4 v1.0 vs v2 motor polarity:
      - v2 Rotate Right (omega=+1): [1, +100, 2, -100, 3, +100, 4, -100]
      - v1.0 Rotate Right (omega=+1): [1, -100, 2, -100, 3, -100, 4, -100]
    """
    vx = clamp_float(vx, -1.0, 1.0)
    vy = clamp_float(vy, -1.0, 1.0)
    omega = clamp_float(omega, -1.0, 1.0)
    spd = clamp_int(speed, 0, 100)

    if spd == 0 or (abs(vx) < 1e-4 and abs(vy) < 1e-4 and abs(omega) < 1e-4):
        return (0, 0, 0, 0)

    m1 = vy + vx + omega
    m2 = vy - vx - omega
    m3 = vy - vx + omega
    m4 = vy + vx - omega

    max_mag = max(1.0, abs(m1), abs(m2), abs(m3), abs(m4))
    scale = float(spd) / max_mag

    polarity = MOTOR_POLARITY_V1 if hw_rev == "v1.0" else MOTOR_POLARITY_V2
    duties = tuple(
        clamp_int(m * scale * pol, -100, 100)
        for m, pol in zip((m1, m2, m3, m4), polarity)
    )
    return duties  # type: ignore[return-value]


def default_telemetry_snapshot(hal_mode: str = "stock_rpc") -> Dict[str, object]:
    """Return a valid default TelemetrySnapshot structure matching spec #5."""
    import time

    return {
        "ts": round(time.time(), 3),
        "hal_mode": hal_mode,
        "battery_v": 7.8,
        "battery_low": False,
        "ultrasonic_cm": 0.0,
        "sonar_rgb": [0, 0, 0],
        "board_rgb": [[0, 0, 0], [0, 0, 0]],
        "buzzer_active": False,
        "servos": {str(k): v for k, v in ARM_HOME_POSE_DEG.items()},
        "motors": [0, 0, 0, 0],
        "cpu_temp_c": 0.0,
        "active_program": None,
        "program_state": "idle",
        "mission_telemetry": {},
        "estop": False,
    }
