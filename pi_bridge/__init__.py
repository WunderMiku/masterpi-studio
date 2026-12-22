"""MasterPi Studio Raspberry Pi Companion Bridge & Multi-Sensor Program Engine."""

from .hal import (
    BATTERY_CRITICAL_V,
    BATTERY_LOW_V,
    HOME_POSE,
    SERVO_IDS,
    SERVO_LIMITS,
    MasterPiHAL,
    RPi4BHAL,
    RPi5HAL,
    SimulatorHAL,
    clamp_arm_ik,
    clamp_motor,
    clamp_rgb,
    clamp_servo_angle,
    create_hal,
    deg_to_pulse,
    mix_mecanum_wheels,
    pulse_to_deg,
    velocity_to_polar,
)
from .missions import BUILTIN_MISSIONS
from .program_runner import ProgramRunner, RobotContext, validate_program_code

__version__ = "1.0.0"

__all__ = [
    "__version__",
    "BATTERY_CRITICAL_V",
    "BATTERY_LOW_V",
    "BUILTIN_MISSIONS",
    "HOME_POSE",
    "MasterPiHAL",
    "ProgramRunner",
    "RPi4BHAL",
    "RPi5HAL",
    "RobotContext",
    "SERVO_IDS",
    "SERVO_LIMITS",
    "SimulatorHAL",
    "clamp_arm_ik",
    "clamp_motor",
    "clamp_rgb",
    "clamp_servo_angle",
    "create_hal",
    "deg_to_pulse",
    "mix_mecanum_wheels",
    "pulse_to_deg",
    "validate_program_code",
    "velocity_to_polar",
]
