"""Ultrasonic Rainbow Theremin & Arm Dancer — Custom Program Template.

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
