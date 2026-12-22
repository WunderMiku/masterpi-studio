"""Live integration test between server BridgeTransport and pi_bridge (:9040)."""

from __future__ import annotations

import asyncio
import socket
import threading
import time
from pathlib import Path
from typing import List, Tuple

import pytest
import uvicorn

from pi_bridge.bridge import create_bridge_app
from pi_bridge.hal import SimulatorHAL
from pi_bridge.program_runner import ProgramRunner
from server.bridge_client import BridgeTransport


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture()
def live_bridge(tmp_path: Path):
    port = _free_port()
    hal = SimulatorHAL()
    runner = ProgramRunner(hal, programs_dir=tmp_path, tick_hz=15.0)
    bridge_app = create_bridge_app(hal=hal, runner=runner)

    config = uvicorn.Config(bridge_app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    # Wait for uvicorn to bind and start accepting connections
    deadline = time.time() + 5.0
    while time.time() < deadline:
        if server.started:
            break
        time.sleep(0.05)
    assert server.started, "Live pi_bridge uvicorn server failed to start"

    try:
        yield port, hal, runner
    finally:
        server.should_exit = True
        thread.join(timeout=3.0)
        runner.stop_program()
        hal.close()


def test_bridge_transport_end_to_end_with_live_pi_bridge(live_bridge) -> None:
    port, hal, _runner = live_bridge
    logs: List[Tuple[str, str]] = []

    async def _run() -> None:
        bt = BridgeTransport(
            host="127.0.0.1",
            bridge_port=port,
            rpc_port=1,  # unreachable so optional stock fallback stays None cleanly
            video_port=1,
            log_fn=lambda lvl, msg: logs.append((lvl, msg)),
        )
        await bt.connect()
        try:
            assert bt.connected is True
            assert bt.bridge_available is True

            # Wait briefly for WS /ws/telemetry relay to populate live telemetry
            await asyncio.sleep(0.25)
            status = await bt.get_status()
            assert status["transport"] == "bridge"
            assert status["heartbeat_ok"] is True
            assert status["telemetry"]["hal_mode"] == "simulator"

            # Teleop chassis, motors, arm (including edge duration_ms > 5000), RGB, buzzer (edge duration_ms)
            res_ch = await bt.set_chassis(0.0, 0.8, 0.0, 60)
            assert res_ch["ok"] is True
            assert res_ch["motors"] == [48, 48, 48, 48]

            res_m = await bt.set_motors(50, -50, 50, -50)
            assert res_m["motors"] == [50, -50, 50, -50]

            # Edge duration_ms=9000 must clamp to pi_bridge max (5000) without HTTP 422
            res_arm = await bt.set_arm(9000, {1: 40, 6: -45})
            assert res_arm["ok"] is True
            assert res_arm["servos"]["1"] == 6
            assert res_arm["servos"]["6"] == -45

            res_home = await bt.arm_home()
            assert res_home["servos"] == {"1": 4, "3": 74, "4": -80, "5": 66, "6": 0}

            assert (await bt.set_sonar_rgb(12, 240, 180))["ok"] is True
            assert (await bt.set_board_rgb(-1, 255, 100, 20))["ok"] is True

            # Edge buzzer durations (20ms & 4500ms) must clamp to pi_bridge [30, 3000] without HTTP 422
            assert (await bt.set_buzzer("beep", 2000, 20))["ok"] is True
            assert (await bt.set_buzzer("custom", 2200, 4500))["ok"] is True

            # Snapshot JPEG & MJPEG stream
            jpeg = await bt.get_snapshot_jpeg()
            assert jpeg.startswith(b"\xff\xd8")
            assert jpeg.endswith(b"\xff\xd9")

            stream_buf = bytearray()
            async for chunk in bt.stream_mjpeg():
                stream_buf.extend(chunk)
                if stream_buf.count(b"--frame") >= 2 and b"\xff\xd8" in stream_buf:
                    break
            assert b"Content-Type: image/jpeg" in stream_buf

            # Programs CRUD + start radar_sentinel_sentry and verify radar_points arrive via WS relay
            progs = await bt.list_programs()
            assert len(progs["programs"]) >= 4

            val = await bt.validate_program("def step(robot, frame, sensors):\n    return frame\n")
            assert val["valid"] is True

            await bt.start_program("radar_sentinel_sentry", {"sweep_step_deg": 15})
            await asyncio.sleep(0.5)
            st_run = await bt.get_status()
            assert st_run["telemetry"]["active_program"] == "radar_sentinel_sentry"
            assert st_run["telemetry"]["program_state"] == "running"
            radar_pts = st_run["telemetry"]["mission_telemetry"].get("radar_points", [])
            assert isinstance(radar_pts, list) and len(radar_pts) >= 2

            # E-Stop terminates mission & latches estop=True
            await bt.estop()
            await asyncio.sleep(0.2)
            assert hal.estop is True
            st_estop = await bt.get_status()
            assert st_estop["telemetry"]["estop"] is True
            assert st_estop["telemetry"]["active_program"] is None
            assert st_estop["telemetry"]["motors"] == [0, 0, 0, 0]

            # Clear E-Stop
            await bt.clear_estop()
            assert hal.estop is False

            # Verify WS relayed logs from pi_bridge
            assert any("Radar Sentinel" in msg for _, msg in logs)
        finally:
            await bt.disconnect()

    asyncio.run(_run())
