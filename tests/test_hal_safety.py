"""Hardware safety clamp, ArmIK bounds, battery guard, and E-Stop tests."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from pi_bridge.hal import (
    ARMIK_Y_MIN_CM,
    ARMIK_Z_MIN_CM,
    BATTERY_CRITICAL_V,
    BATTERY_LOW_V,
    HOME_POSE,
    SimulatorHAL,
    clamp_arm_ik,
    clamp_motor,
    clamp_servo_angle,
    deg_to_pulse,
    pulse_to_deg,
)
from pi_bridge.program_runner import ProgramRunner
from server.constants import (
    ARM_HOME_POSE_DEG,
    clamp_servo_angle as srv_clamp_servo,
    clamp_servos_dict,
    deg_to_pulse_us,
)


def test_servo_angle_clamps_and_pulse_conversion() -> None:
    # ID 1 (Gripper): [-90, 6]
    assert clamp_servo_angle(1, -120) == -90
    assert clamp_servo_angle(1, -90) == -90
    assert clamp_servo_angle(1, 6) == 6
    assert clamp_servo_angle(1, 45) == 6
    assert srv_clamp_servo(1, 90) == 6
    assert srv_clamp_servo(1, -100) == -90

    # IDs 3..6: [-90, 90]
    for sid in (3, 4, 5, 6):
        assert clamp_servo_angle(sid, -150) == -90
        assert clamp_servo_angle(sid, 150) == 90
        assert clamp_servo_angle(sid, 0) == 0
        assert srv_clamp_servo(sid, 180) == 90
        assert srv_clamp_servo(sid, -180) == -90

    # ID 2 is unused on MasterPi and must be rejected
    with pytest.raises(ValueError):
        clamp_servo_angle(2, 0)
    with pytest.raises(ValueError):
        srv_clamp_servo(2, 0)

    # clamp_servos_dict silently drops invalid ID 2 and clamps valid IDs
    assert clamp_servos_dict({1: 50, 2: 0, 3: -120, 6: 120}) == {1: 6, 3: -90, 6: 90}

    # Home pose consistency across pi_bridge and server
    assert HOME_POSE == ARM_HOME_POSE_DEG == {1: 4, 3: 74, 4: -80, 5: 66, 6: 0}

    # deg <-> pulse conversion: pulse = round(1500 + (deg / 90) * 1000) clamped to [500, 2500]
    assert deg_to_pulse(0) == 1500
    assert deg_to_pulse(-90) == 500
    assert deg_to_pulse(90) == 2500
    assert deg_to_pulse(180) == 2500
    assert deg_to_pulse(-180) == 500
    assert deg_to_pulse_us(0) == 1500
    assert deg_to_pulse_us(90) == 2500
    assert deg_to_pulse_us(-90) == 500
    assert abs(pulse_to_deg(1500) - 0.0) < 0.1
    assert abs(pulse_to_deg(500) - (-90.0)) < 0.1
    assert abs(pulse_to_deg(2500) - 90.0) < 0.1


def test_motor_clamps_and_arm_ik_workspace_bounds() -> None:
    assert clamp_motor(250) == 100
    assert clamp_motor(-250) == -100
    assert clamp_motor(42.4) == 42

    # ArmIK workspace bounds: y >= 0, z >= -3
    assert ARMIK_Y_MIN_CM == 0.0
    assert ARMIK_Z_MIN_CM == -3.0
    cx, cy, cz = clamp_arm_ik(100.0, -15.0, -25.0)
    assert cx == 25.0
    assert cy >= 0.0
    assert cz >= -3.0

    hal = SimulatorHAL()
    assert hal.set_motors(200, -200, 150, -150) is True
    assert hal.get_motors() == [100, -100, 100, -100]

    assert hal.set_pwm_servos({1: 80, 3: 120, 4: -120, 5: 10, 6: -100}, 200) is True
    servos = hal.get_servos()
    assert servos["1"] == 6
    assert servos["3"] == 90
    assert servos["4"] == -90
    assert servos["5"] == 10
    assert servos["6"] == -90

    # move_arm_ik succeeds even with out-of-bounds input because it clamps safely
    assert hal.move_arm_ik(0.0, -5.0, -10.0) is True
    hal.close()


def test_battery_low_and_critical_guards() -> None:
    assert BATTERY_LOW_V == 7.0
    assert BATTERY_CRITICAL_V == 6.6

    hal = SimulatorHAL()
    try:
        # Healthy battery
        hal.set_simulated_battery(7.9)
        assert hal.battery_low is False
        assert hal.battery_critical is False
        assert hal.set_velocity(0.0, 0.5, 0.0, 60) is True
        assert any(m != 0 for m in hal.get_motors())

        # Low warning (< 7.0V, >= 6.6V): warns in telemetry, motion still permitted
        hal.set_simulated_battery(6.85)
        snap = hal.get_telemetry_snapshot()
        assert hal.battery_low is True
        assert hal.battery_critical is False
        assert snap["battery_low"] is True
        assert hal.set_velocity(0.0, 0.5, 0.0, 50) is True

        # Critical (< 6.6V): drive & servo motion inhibited, motors zeroed
        hal.set_simulated_battery(6.45)
        assert hal.battery_low is True
        assert hal.battery_critical is True
        assert hal.set_velocity(0.0, 0.8, 0.0, 80) is False
        assert hal.get_motors() == [0, 0, 0, 0]
        assert hal.set_motors(50, 50, 50, 50) is False
        assert hal.get_motors() == [0, 0, 0, 0]
        assert hal.set_pwm_servos({6: 45}) is False
    finally:
        hal.close()


def test_estop_halts_motors_and_stops_running_program(tmp_path: Path) -> None:
    hal = SimulatorHAL()
    runner = ProgramRunner(hal, programs_dir=tmp_path, tick_hz=15.0)
    try:
        # Drive motors and start a built-in mission
        runner.start_program("autonomous_guardian_patrol", {"speed": 45})
        time.sleep(0.25)
        assert runner.get_status()["program_state"] == "running"

        # Trigger E-Stop
        runner.handle_estop()
        assert hal.estop is True
        assert hal.get_motors() == [0, 0, 0, 0]
        assert runner.get_status()["active_program"] is None
        assert runner.get_status()["program_state"] == "idle"

        # Motion & program start are blocked while E-Stop is latched
        assert hal.set_velocity(0.0, 1.0, 0.0, 60) is False
        assert hal.set_motors(40, 40, 40, 40) is False
        assert hal.set_pwm_servos({6: 30}) is False
        with pytest.raises(RuntimeError, match="Emergency Stop"):
            runner.start_program("radar_sentinel_sentry")

        # Clear E-Stop restores operation
        hal.clear_estop()
        assert hal.estop is False
        assert hal.set_velocity(0.0, 0.5, 0.0, 50) is True
        assert hal.get_motors() == [25, 25, 25, 25]
    finally:
        runner.stop_program()
        hal.close()


def test_simulator_hal_renders_valid_jpeg_640x480() -> None:
    hal = SimulatorHAL()
    try:
        frame = hal.get_frame()
        assert frame is not None
        assert frame.size == (640, 480)
        jpeg = hal.get_frame_jpeg(quality=80)
        assert jpeg.startswith(b"\xff\xd8")
        assert jpeg.endswith(b"\xff\xd9")
        assert len(jpeg) > 2000
    finally:
        hal.close()
