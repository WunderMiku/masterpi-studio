"""Full end-to-end integration tests for MasterPi Studio Hub Server (server/app.py)."""

from __future__ import annotations

import asyncio
import re
import time
from pathlib import Path
from typing import List, Tuple

import httpx
import pytest
from fastapi.testclient import TestClient

from pi_bridge.hal import SimulatorHAL
from pi_bridge.missions import BUILTIN_MISSIONS
from pi_bridge.program_runner import ProgramRunner, validate_program_code
from server.app import app, hub


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CUSTOM_PROGRAMS_VIEW = PROJECT_ROOT / "web" / "src" / "views" / "CustomProgramsView.tsx"


def _extract_frontend_starter_templates() -> List[Tuple[str, str]]:
    """Parse PROGRAM_TEMPLATES Python code strings directly from CustomProgramsView.tsx."""
    src = CUSTOM_PROGRAMS_VIEW.read_text(encoding="utf-8")
    # Match each template entry's id and backtick-delimited code block
    pattern = re.compile(
        r"id:\s*'([^']+)'[\s\S]*?code:\s*`([\s\S]*?)`,",
        re.MULTILINE,
    )
    matches = pattern.findall(src)
    assert len(matches) >= 3, "Expected at least 3 starter templates in CustomProgramsView.tsx"
    return [(tid, code) for tid, code in matches]


@pytest.fixture()
def client() -> TestClient:
    with TestClient(app) as tc:
        # Ensure clean simulator state with E-Stop cleared before each test
        tc.post("/api/estop/clear")
        yield tc
        tc.post("/api/programs/stop")
        tc.post("/api/stock/mode/unload")
        tc.post("/api/estop/clear")


def test_static_frontend_and_assets_served(client: TestClient) -> None:
    res = client.get("/")
    assert res.status_code == 200
    assert "text/html" in res.headers["content-type"]
    html = res.text
    assert '<div id="root">' in html

    # Verify every built JS/CSS asset referenced in index.html returns 200 OK
    assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', html)
    assert len(assets) >= 2, f"Expected built JS & CSS assets in index.html, got {assets}"
    for asset_path in assets:
        ares = client.get(asset_path)
        assert ares.status_code == 200, f"Asset {asset_path} returned {ares.status_code}"
        assert len(ares.content) > 100


def test_status_snapshot_and_mjpeg_stream(client: TestClient) -> None:
    # 1. GET /api/status contract
    st = client.get("/api/status")
    assert st.status_code == 200
    data = st.json()
    for key in (
        "connected",
        "transport",
        "host",
        "device_id",
        "hw_rev",
        "bridge_available",
        "heartbeat_ok",
        "latency_ms",
        "stock_mode",
        "telemetry",
    ):
        assert key in data, f"Missing key in /api/status: {key}"
    assert data["connected"] is True
    assert data["transport"] == "simulator"
    assert data["telemetry"]["hal_mode"] == "simulator"

    # 2. GET /api/video/snapshot returns valid JPEG (FF D8 ... FF D9)
    snap = client.get("/api/video/snapshot")
    assert snap.status_code == 200
    assert snap.headers["content-type"].startswith("image/jpeg")
    assert snap.content.startswith(b"\xff\xd8")
    assert snap.content.endswith(b"\xff\xd9")

def test_mjpeg_stream_live_http() -> None:
    """GET /api/video/stream yields valid multipart MJPEG frames over real HTTP."""
    import socket
    import threading
    import uvicorn

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = int(s.getsockname()[1])

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    srv = uvicorn.Server(config)
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    deadline = time.time() + 5.0
    while time.time() < deadline and not srv.started:
        time.sleep(0.05)
    assert srv.started, "Live Hub uvicorn server failed to start"

    try:
        with httpx.Client(timeout=5.0) as hc:
            with hc.stream("GET", f"http://127.0.0.1:{port}/api/video/stream") as resp:
                assert resp.status_code == 200
                assert "multipart/x-mixed-replace" in resp.headers["content-type"]
                buf = bytearray()
                frames_found = 0
                for chunk in resp.iter_bytes():
                    buf.extend(chunk)
                    if buf.count(b"--frame") >= 2 and b"\xff\xd8" in buf and b"\xff\xd9" in buf:
                        frames_found = buf.count(b"--frame")
                        break
                    if len(buf) > 1_000_000:
                        break
                assert frames_found >= 2
                assert b"Content-Type: image/jpeg" in buf
    finally:
        srv.should_exit = True
        t.join(timeout=3.0)


def test_websocket_live_status_and_log_events(client: TestClient) -> None:
    with client.websocket_connect("/ws") as ws:
        # Initial status message
        first = ws.receive_json()
        assert first["type"] == "status"
        assert first["data"]["connected"] is True
        assert "telemetry" in first["data"]

        # Trigger an action that emits a log event
        client.post("/api/stock/mode/load", json={"func_id": 2})

        # Send ping and verify pong + live status + log messages arrive
        ws.send_text("ping")
        seen_types = set()
        seen_log = False
        for _ in range(40):
            msg = ws.receive_json()
            seen_types.add(msg.get("type"))
            if msg.get("type") == "log" and isinstance(msg.get("data"), dict):
                if "msg" in msg["data"] and "level" in msg["data"]:
                    seen_log = True
            if {"status", "pong"}.issubset(seen_types) and seen_log:
                break

        assert "status" in seen_types
        assert "pong" in seen_types
        assert seen_log is True


def test_teleop_chassis_arm_sequence_rgb_buzzer_and_estop(client: TestClient) -> None:
    # Chassis velocity (vy=+1 forward -> all positive motors)
    r = client.post("/api/teleop/chassis", json={"vx": 0.0, "vy": 1.0, "omega": 0.0, "speed": 70})
    assert r.status_code == 200
    assert r.json()["motors"] == [70, 70, 70, 70]

    # Direct motors (clamped)
    r = client.post("/api/teleop/motors", json={"m1": 150, "m2": -150, "m3": 40, "m4": -40})
    assert r.status_code == 200
    assert r.json()["motors"] == [100, -100, 40, -40]

    # Arm servos (ID1 clamped at +6, ID6 clamped at -90)
    r = client.post("/api/teleop/arm", json={"duration_ms": 200, "servos": {"1": 50, "6": -120}})
    assert r.status_code == 200
    assert r.json()["servos"]["1"] == 6
    assert r.json()["servos"]["6"] == -90

    # Arm Home
    r = client.post("/api/teleop/arm/home")
    assert r.status_code == 200
    assert r.json()["servos"] == {"1": 4, "3": 74, "4": -80, "5": 66, "6": 0}

    # Arm Keyframe Sequence start & stop
    r = client.post(
        "/api/teleop/arm/sequence",
        json={
            "loop": True,
            "keyframes": [
                {"duration_ms": 80, "hold_ms": 40, "servos": {"6": -30}},
                {"duration_ms": 80, "hold_ms": 40, "servos": {"6": 30}},
            ],
        },
    )
    assert r.status_code == 200
    assert r.json()["ok"] is True
    time.sleep(0.15)
    r = client.post("/api/teleop/arm/sequence/stop")
    assert r.status_code == 200
    assert r.json()["ok"] is True

    # Sonar RGB, Board RGB, Buzzer
    assert client.post("/api/teleop/sonar_rgb", json={"r": 255, "g": 64, "b": 16}).status_code == 200
    assert client.post("/api/teleop/board_rgb", json={"index": -1, "r": 0, "g": 200, "b": 255}).status_code == 200
    assert client.post("/api/teleop/board_rgb", json={"index": 0, "r": 255, "g": 0, "b": 0}).status_code == 200
    assert client.post("/api/teleop/board_rgb", json={"index": 1, "r": 0, "g": 255, "b": 0}).status_code == 200
    for pattern in ("beep", "double", "alert", "victory", "custom"):
        rb = client.post("/api/teleop/buzzer", json={"pattern": pattern, "freq_hz": 2000, "duration_ms": 120})
        assert rb.status_code == 200

    # Verify telemetry reflects RGB updates
    st = client.get("/api/status").json()["telemetry"]
    assert st["sonar_rgb"] == [255, 64, 16]
    assert st["board_rgb"] == [[255, 0, 0], [0, 255, 0]]

    # E-Stop halts motors & rejects teleop with 409
    assert client.post("/api/estop").status_code == 200
    assert client.get("/api/status").json()["telemetry"]["estop"] is True
    assert client.get("/api/status").json()["telemetry"]["motors"] == [0, 0, 0, 0]
    blocked = client.post("/api/teleop/chassis", json={"vx": 0, "vy": 1, "omega": 0, "speed": 50})
    assert blocked.status_code == 409

    # Clear E-Stop restores teleop
    assert client.post("/api/estop/clear").status_code == 200
    assert client.post("/api/teleop/chassis", json={"vx": 0, "vy": 0, "omega": 0, "speed": 0}).status_code == 200


def test_stock_modes_2_to_6_and_9_plus_lab(client: TestClient) -> None:
    mode_params = {
        2: {},
        3: {"colors": ["red", "green"]},
        4: {"color": "blue", "wheel": True},
        5: {"color": "black"},
        6: {"threshold_cm": 28, "speed": 50},
        9: {},
    }
    for fid, params in mode_params.items():
        r_load = client.post("/api/stock/mode/load", json={"func_id": fid})
        assert r_load.status_code == 200
        assert r_load.json()["func_id"] == fid

        r_start = client.post("/api/stock/mode/start", json={"params": params})
        assert r_start.status_code == 200
        assert r_start.json()["running"] is True

        st = client.get("/api/status").json()
        assert st["stock_mode"]["func_id"] == fid
        assert st["stock_mode"]["running"] is True

        time.sleep(0.15)
        r_stop = client.post("/api/stock/mode/stop")
        assert r_stop.status_code == 200
        assert r_stop.json()["running"] is False

        r_unload = client.post("/api/stock/mode/unload")
        assert r_unload.status_code == 200
        assert r_unload.json()["func_id"] is None

    # LAB Get / Set / Save
    lab = client.get("/api/stock/lab")
    assert lab.status_code == 200
    assert "red" in lab.json()

    r_set = client.post(
        "/api/stock/lab/set",
        json={"color": "red", "min": [5, 145, 70], "max": [250, 255, 245]},
    )
    assert r_set.status_code == 200
    assert r_set.json()["min"] == [5, 145, 70]
    assert client.get("/api/stock/lab").json()["red"]["min"] == [5, 145, 70]

    r_save = client.post("/api/stock/lab/save")
    assert r_save.status_code == 200
    assert r_save.json()["ok"] is True


def test_all_builtin_multisensor_missions_and_telemetry(client: TestClient) -> None:
    progs = client.get("/api/programs").json()["programs"]
    mission_ids = {p["id"] for p in progs if p["category"] == "mission"}
    assert mission_ids == {
        "teach_color_sorter",
        "anti_jitter_pid_tracker",
        "rl_self_grasper",
        "rl_policy_runner",
        "autonomous_guardian_patrol",
        "radar_sentinel_sentry",
        "smart_color_warehouse",
    }

    # 0. Anti-Jitter PID Visual Tracker + live hot-tuning via POST /api/programs/params
    r = client.post("/api/programs/anti_jitter_pid_tracker/start", json={"params": {"kp": 0.06, "deadband_in_px": 10}})
    assert r.status_code == 200
    time.sleep(0.30)
    u = client.post(
        "/api/programs/params",
        json={"params": {"kp": 0.04, "kd": 0.015, "ema_alpha": 0.25, "deadband_in_px": 14, "enable_wheel": True}},
    )
    assert u.status_code == 200
    assert u.json()["params"]["kp"] == 0.04
    time.sleep(0.30)
    st = client.get("/api/status").json()["telemetry"]
    assert st["active_program"] == "anti_jitter_pid_tracker"
    mt = st["mission_telemetry"]
    assert mt["active_params"]["kp"] == 0.04
    assert mt["active_params"]["ema_alpha"] == 0.25
    assert "filtered_err_x" in mt and "raw_rms_px" in mt
    assert client.post("/api/programs/stop").status_code == 200

    # 0b. RL Self-Grasper runtime execution + live telemetry
    r_rl = client.post(
        "/api/programs/rl_self_grasper/start",
        json={"params": {"target_color": "red", "learning_rate": 0.45, "epsilon": 0.6, "reset_qtable": True}},
    )
    assert r_rl.status_code == 200
    time.sleep(0.95)
    st_rl = client.get("/api/status").json()["telemetry"]
    assert st_rl["active_program"] == "rl_self_grasper"
    assert st_rl["program_state"] == "running"
    assert "phase" in st_rl["mission_telemetry"] and "epsilon" in st_rl["mission_telemetry"]
    assert client.post("/api/programs/stop").status_code == 200

    # 1. Autonomous Guardian Patrol
    r = client.post("/api/programs/autonomous_guardian_patrol/start", json={"params": {"speed": 42}})
    assert r.status_code == 200
    time.sleep(0.45)
    st = client.get("/api/status").json()["telemetry"]
    assert st["active_program"] == "autonomous_guardian_patrol"
    assert st["program_state"] == "running"
    mt = st["mission_telemetry"]
    assert "phase" in mt and "obstacle_cm" in mt and "fetched_count" in mt
    assert client.post("/api/programs/stop").status_code == 200

    # 2. Radar Sentinel Sentry — MUST populate radar_points & sweep_angle_deg
    r = client.post("/api/programs/radar_sentinel_sentry/start", json={"params": {"sweep_step_deg": 15}})
    assert r.status_code == 200
    time.sleep(0.55)
    st = client.get("/api/status").json()["telemetry"]
    assert st["active_program"] == "radar_sentinel_sentry"
    assert st["program_state"] == "running"
    mt = st["mission_telemetry"]
    assert "sweep_angle_deg" in mt
    assert isinstance(mt.get("radar_points"), list) and len(mt["radar_points"]) >= 2
    pt = mt["radar_points"][0]
    assert "angle_deg" in pt and "distance_cm" in pt and "threat" in pt
    assert client.post("/api/programs/stop").status_code == 200

    # 3. Smart Color Warehouse — normal run + ultrasonic safety shield (<15 cm) pause & auto-resume
    r = client.post("/api/programs/smart_color_warehouse/start", json={"params": {"shield_cm": 15.0}})
    assert r.status_code == 200
    time.sleep(0.35)
    st = client.get("/api/status").json()["telemetry"]
    assert st["active_program"] == "smart_color_warehouse"
    assert st["program_state"] == "running"
    assert "counts" in st["mission_telemetry"]

    # Inject obstacle < 15 cm to verify safety shield triggers
    sim_hal = getattr(hub.transport, "hal", None)
    assert isinstance(sim_hal, SimulatorHAL)
    sim_hal.set_simulated_obstacle_cm(10.0)
    time.sleep(0.25)
    st_paused = client.get("/api/status").json()["telemetry"]
    assert st_paused["mission_telemetry"]["phase"] == "safety_shield_paused"
    assert st_paused["mission_telemetry"]["shield_triggered"] is True

    # Clear obstacle -> auto-resumes
    sim_hal.set_simulated_obstacle_cm(50.0)
    time.sleep(0.25)
    st_resumed = client.get("/api/status").json()["telemetry"]
    assert st_resumed["mission_telemetry"]["shield_triggered"] is False
    sim_hal.set_simulated_obstacle_cm(None)
    assert client.post("/api/programs/stop").status_code == 200


def test_custom_program_crud_validation_and_execution(client: TestClient) -> None:
    # Syntax error rejected
    bad_syntax = client.post("/api/programs/validate", json={"code": "def step(robot, frame, sensors)\n  pass"})
    assert bad_syntax.status_code == 200
    assert bad_syntax.json()["valid"] is False
    assert len(bad_syntax.json()["errors"]) >= 1

    # Missing step() rejected
    no_step = client.post("/api/programs/validate", json={"code": "def setup(robot, params):\n    pass\n"})
    assert no_step.status_code == 200
    assert no_step.json()["valid"] is False
    assert no_step.json()["has_setup"] is True
    assert no_step.json()["has_step"] is False

    # Valid program lifecycle: validate -> save -> start -> verify -> stop -> delete
    prog_id = "pytest_e2e_verifier_prog"
    code = (
        "state = {'ticks': 0}\n"
        "def setup(robot, params):\n"
        "    state['tag'] = params.get('tag', 'ok')\n"
        "    robot.log('verifier-custom-setup')\n"
        "def step(robot, frame, sensors):\n"
        "    state['ticks'] += 1\n"
        "    d = sensors['distance_cm']\n"
        "    robot.set_sonar_rgb(10, 200, 120)\n"
        "    robot.set_telemetry({'ticks': state['ticks'], 'tag': state['tag'], 'dist': d})\n"
        "    return frame\n"
        "def teardown(robot):\n"
        "    robot.stop_motors()\n"
    )
    try:
        val = client.post("/api/programs/validate", json={"code": code}).json()
        assert val["valid"] is True and val["has_setup"] is True and val["has_step"] is True

        saved = client.post(
            "/api/programs",
            json={
                "id": prog_id,
                "name": "Verifier E2E Test",
                "description": "Created by pytest",
                "code": code,
                "default_params": {"tag": "v1"},
            },
        )
        assert saved.status_code == 200
        assert saved.json()["ok"] is True

        ids = [p["id"] for p in client.get("/api/programs").json()["programs"]]
        assert prog_id in ids

        started = client.post(f"/api/programs/{prog_id}/start", json={"params": {"tag": "live"}})
        assert started.status_code == 200
        time.sleep(0.35)

        st = client.get("/api/status").json()["telemetry"]
        assert st["active_program"] == prog_id
        assert st["program_state"] == "running"
        assert st["mission_telemetry"]["tag"] == "live"
        assert st["mission_telemetry"]["ticks"] >= 2

        assert client.post("/api/programs/stop").status_code == 200

        # Builtin mission cannot be deleted
        del_builtin = client.delete("/api/programs/radar_sentinel_sentry")
        assert del_builtin.status_code == 400
    finally:
        client.post("/api/programs/stop")
        del_res = client.delete(f"/api/programs/{prog_id}")
        assert del_res.status_code == 200
        ids_after = [p["id"] for p in client.get("/api/programs").json()["programs"]]
        assert prog_id not in ids_after


def test_all_shipped_starter_templates_and_cloned_missions_execute_cleanly(tmp_path: Path) -> None:
    """Validate AST and execute EVERY starter template from web/src/ AND pi_bridge/."""
    hal = SimulatorHAL()
    runner = ProgramRunner(hal, programs_dir=tmp_path, tick_hz=15.0)
    try:
        templates: List[Tuple[str, str]] = []
        # 1. Frontend starter templates from CustomProgramsView.tsx
        templates.extend(_extract_frontend_starter_templates())
        # 2. Seeded custom_rainbow_dancer starter program from pi_bridge
        rainbow = runner.get_program("custom_rainbow_dancer")
        assert rainbow is not None
        templates.append(("custom_rainbow_dancer", rainbow["code"]))
        # 3. Cloned built-in mission source previews (_M1_CODE, _M2_CODE, _M3_CODE)
        for mid, mdata in BUILTIN_MISSIONS.items():
            templates.append((f"clone_{mid}", mdata["code"]))

        for tpl_id, code in templates:
            val = validate_program_code(code)
            assert val["valid"] is True, f"Template '{tpl_id}' failed AST validation: {val['errors']}"
            assert val["has_step"] is True, f"Template '{tpl_id}' missing step()"

            safe_id = f"tpl_{tpl_id}"
            runner.save_program(safe_id, tpl_id, "template test", code, {})
            runner.start_program(safe_id, {})
            time.sleep(0.32)

            status = runner.get_status()
            assert status["last_error"] is None, f"Template '{tpl_id}' crashed: {status['last_error']}"
            assert status["program_state"] == "running", f"Template '{tpl_id}' not running: {status}"
            assert isinstance(status["mission_telemetry"], dict) and len(status["mission_telemetry"]) > 0, (
                f"Template '{tpl_id}' did not publish mission_telemetry"
            )
            runner.stop_program(reason="test_done")
    finally:
        runner.stop_program()
        hal.close()


def test_teach_color_sorter_real_robot_safeguards(tmp_path: Path) -> None:
    """Verify ROI fence, stillness gate, anti-sweep lift, self-occlusion immunity, and closed-loop verify."""
    from PIL import Image, ImageDraw
    from pi_bridge.missions import _M7_STATE, _m7_build_poses, m7_setup, m7_step, m7_teardown
    from pi_bridge.teach_grasp import default_grasp_calib, save_grasp_calib

    calib = default_grasp_calib()
    calib["points"] = [
        {"u": 200.0, "v": 220.0, "label": "red", "servos": {"3": 76, "4": -55, "5": -34, "6": -18}},
        {"u": 440.0, "v": 220.0, "label": "green", "servos": {"3": 76, "4": -55, "5": -34, "6": 18}},
        {"u": 320.0, "v": 350.0, "label": "blue", "servos": {"3": 78, "4": -64, "5": -26, "6": 0}},
    ]
    calib["drop_bins"] = {"red": {"3": 55, "4": -60, "5": 20, "6": -78}}
    calib_file = save_grasp_calib(calib, tmp_path / "grasp_calibration.json")

    # 1. Verify decoupled anti-sweep pose chain (vertical lift keeps ID6 locked before high slew)
    poses = _m7_build_poses(calib, "red", 210.0, 320.0, {"red_bin_deg": -75})
    assert poses["fit_mode"] == "affine"
    assert poses["lift"][6] == poses["grasp"][6]
    assert poses["lift"][5] > poses["grasp"][5]
    assert poses["slew_high"][6] == -78 and poses["slew_high"][5] >= poses["drop"][5]

    def _make_desk(blocks: List[Tuple[Tuple[int, int, int], int, int]]) -> Image.Image:
        im = Image.new("RGB", (640, 480), (120, 122, 126))
        dr = ImageDraw.Draw(im)
        for rgb, cx, cy in blocks:
            dr.rectangle([cx - 18, cy - 18, cx + 18, cy + 18], fill=rgb)
        return im

    hal = SimulatorHAL()
    hal.mode = "rpi4b_mock"  # Force real-hardware strict closed-loop verification
    runner = ProgramRunner(hal, programs_dir=tmp_path)
    from pi_bridge.program_runner import RobotContext

    rob = RobotContext(hal, runner)
    params = {"calib_path": str(calib_file), "settle_ms": 200, "max_retries": 0, "shield_cm": 15.0}
    m7_setup(rob, params)
    _M7_STATE["settle_until"] = 0.0

    # Frame has: far out-of-ROI blue (320, 80), back-row green (410, 230), front-row red (230, 330)
    f_both = _make_desk([((40, 110, 245), 320, 80), ((30, 210, 80), 410, 230), ((235, 45, 50), 230, 330)])
    base_sens = {"distance_cm": 60.0, "battery_v": 7.9, "params": params}

    # 2. Scanning: 10 cm hand triggers safety shield; clearing to 60 cm locks front-row RED (larger cy) after 3 still frames
    m7_step(rob, f_both, {**base_sens, "distance_cm": 10.0})
    assert _M7_STATE["phase"] == "safety_shield_paused"
    for _ in range(4):
        m7_step(rob, f_both, base_sens)
    assert _M7_STATE["phase"] == "sorting" and _M7_STATE["active_color"] == "red"
    assert runner.get_status()["mission_telemetry"]["out_of_roi_blocks"] == 1

    # 3. Self-occlusion immunity: during low-cone 'descend', 10 cm claw self-echo must NOT pause the arm!
    _M7_STATE["step_idx"] = 1  # descend
    m7_step(rob, f_both, {**base_sens, "distance_cm": 10.0})
    assert _M7_STATE["phase"] == "sorting" and _M7_STATE["shield_triggered"] is False

    # 4. Closed-loop miss -> skip (max_retries=0): RED stays at (230, 330) -> counts['red'] stays 0 & spot skipped!
    _M7_STATE.update({"phase": "verify_origin", "pending_verify": True, "verify_color": "red", "verify_uv": [230.0, 330.0], "verify_frames": 1})
    m7_step(rob, f_both, base_sens)
    assert _M7_STATE["counts"]["red"] == 0 and _M7_STATE["skipped_count"] == 1

    # Next scan automatically skips stuck RED and locks back-row GREEN!
    for _ in range(3):
        m7_step(rob, f_both, base_sens)
    assert _M7_STATE["phase"] == "sorting" and _M7_STATE["active_color"] == "green"

    # 5. Closed-loop success: GREEN disappears from desk -> counts['green'] == 1, then empty ROI -> table_clear
    f_empty = _make_desk([])
    _M7_STATE.update({"phase": "verify_origin", "pending_verify": True, "verify_color": "green", "verify_uv": [410.0, 230.0], "verify_frames": 1})
    m7_step(rob, f_empty, base_sens)
    assert _M7_STATE["counts"]["green"] == 1 and _M7_STATE["last_verified"] == "verified_ok"

    _M7_STATE["empty_since"] = time.time() - 2.0
    m7_step(rob, f_empty, base_sens)
    assert _M7_STATE["phase"] == "table_clear"
    m7_teardown(rob)
    hal.close()
