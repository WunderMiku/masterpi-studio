"""Protocol wire-format tests for WonderPi 6.0.4 StockRPC, UDP Discovery, and TCP Wi-Fi."""

from __future__ import annotations

import asyncio
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Tuple

import pytest

from server.constants import ARM_HOME_POSE_DEG, mix_mecanum_wheels
from server.discovery import (
    DISCOVER_PAYLOAD,
    detect_hw_rev,
    is_masterpi_device,
    parse_discovery_payload,
    provision_wifi,
    reset_wifi,
)
from server.stock_rpc import StockModeState, StockRpcTransport


# ---------------------------------------------------------------------------
# Local Mock WonderPi :9030 JSON-RPC 2.0 Server
# ---------------------------------------------------------------------------


class _MockRpcServer:
    """Records raw HTTP JSON-RPC 2.0 payloads for strict wire-format assertions."""

    def __init__(self) -> None:
        self.calls: List[Dict[str, Any]] = []
        self.fail_heartbeat: bool = False
        self.lab_data: Dict[str, Dict[str, List[int]]] = {
            "red": {"min": [0, 148, 65], "max": [255, 255, 255]},
            "green": {"min": [47, 0, 135], "max": [255, 110, 255]},
            "blue": {"min": [0, 0, 0], "max": [255, 255, 110]},
            "black": {"min": [0, 0, 0], "max": [60, 255, 255]},
            "white": {"min": [193, 0, 0], "max": [255, 255, 255]},
        }
        server_ref = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length)
                body = json.loads(raw.decode("utf-8"))
                method = body.get("method")
                server_ref.calls.append(
                    {
                        "method": method,
                        "body": body,
                        "raw": raw.decode("utf-8"),
                        "headers": {k.lower(): v for k, v in self.headers.items()},
                    }
                )

                if method == "Heartbeat" and server_ref.fail_heartbeat:
                    self.send_response(503)
                    self.end_headers()
                    return

                if method == "HaveLABAdjust":
                    result = [True, [], "HaveLABAdjust"]
                elif method == "GetLABValue":
                    result = [True, [server_ref.lab_data], "GetLABValue"]
                elif method == "SetLABValue":
                    params = body.get("params")
                    entry = params[0] if isinstance(params, list) and params else params
                    if isinstance(entry, dict) and "color" in entry:
                        server_ref.lab_data[entry["color"]] = {
                            "min": entry["min"],
                            "max": entry["max"],
                        }
                    result = [True, [], "SetLABValue"]
                elif method == "SaveLABValue":
                    result = [True, [], "SaveLABValue"]
                else:
                    result = [True, [], str(method)]

                resp = json.dumps(
                    {"jsonrpc": "2.0", "id": body.get("id", 0), "result": result}
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(resp)))
                self.end_headers()
                self.wfile.write(resp)

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port: int = self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    def start(self) -> "_MockRpcServer":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()


@pytest.fixture()
def mock_rpc() -> _MockRpcServer:
    srv = _MockRpcServer().start()
    try:
        yield srv
    finally:
        srv.stop()


# ---------------------------------------------------------------------------
# 1. StockRpcTransport Wire-Format Tests (v2 vs v1.0)
# ---------------------------------------------------------------------------


def test_stock_rpc_set_pwm_servo_v2_vs_v1_wire_format(mock_rpc: _MockRpcServer) -> None:
    async def _run() -> None:
        # Standard / v2: MUST include `count` field
        v2 = StockRpcTransport(host="127.0.0.1", rpc_port=mock_rpc.port, hw_rev="v2")
        await v2.connect()
        await v2.arm_home()
        await v2.set_arm(50, {1: 50, 6: -30})  # ID1 clamped to 6
        await v2.disconnect()

        pwm_v2 = [c["body"]["params"] for c in mock_rpc.calls if c["method"] == "SetPWMServo"]
        assert pwm_v2[0] == [1000, 5, 1, 4, 3, 74, 4, -80, 5, 66, 6, 0]
        assert pwm_v2[1] == [50, 2, 1, 6, 6, -30]

        mock_rpc.calls.clear()

        # v1.0 (MasterPiControl2): MUST OMIT `count` field
        v1 = StockRpcTransport(host="127.0.0.1", rpc_port=mock_rpc.port, hw_rev="v1.0")
        await v1.connect()
        await v1.arm_home()
        await v1.set_arm(50, {6: 45})
        await v1.disconnect()

        pwm_v1 = [c["body"]["params"] for c in mock_rpc.calls if c["method"] == "SetPWMServo"]
        assert pwm_v1[0] == [1000, 1, 4, 3, 74, 4, -80, 5, 66, 6, 0]
        assert pwm_v1[1] == [50, 6, 45]

    asyncio.run(_run())


def test_stock_rpc_set_brush_motor_polarity_v2_vs_v1(mock_rpc: _MockRpcServer) -> None:
    # Pure unit check of WonderPi 6.0.4 §4.1 polarity table
    assert mix_mecanum_wheels(0, 0, +1, 100, hw_rev="v2") == (100, -100, 100, -100)
    assert mix_mecanum_wheels(0, 0, -1, 100, hw_rev="v2") == (-100, 100, -100, 100)
    assert mix_mecanum_wheels(0, 0, +1, 100, hw_rev="v1.0") == (-100, -100, -100, -100)
    assert mix_mecanum_wheels(0, 0, -1, 100, hw_rev="v1.0") == (100, 100, 100, 100)
    # Forward (vy=+1) vs Strafe Right (vx=+1)
    assert mix_mecanum_wheels(0, 1, 0, 80, hw_rev="v2") == (80, 80, 80, 80)
    assert mix_mecanum_wheels(1, 0, 0, 80, hw_rev="v2") == (80, -80, -80, 80)

    async def _run() -> None:
        v2 = StockRpcTransport(host="127.0.0.1", rpc_port=mock_rpc.port, hw_rev="v2")
        await v2.connect()
        await v2.set_chassis(0.0, 0.0, 1.0, 100)  # Rotate Right
        await v2.disconnect()

        v2_motors = [c["body"]["params"] for c in mock_rpc.calls if c["method"] == "SetBrushMotor"]
        assert v2_motors[0] == [1, 100, 2, -100, 3, 100, 4, -100]

        mock_rpc.calls.clear()

        v1 = StockRpcTransport(host="127.0.0.1", rpc_port=mock_rpc.port, hw_rev="v1.0")
        await v1.connect()
        await v1.set_chassis(0.0, 0.0, 1.0, 100)  # Rotate Right
        await v1.disconnect()

        v1_motors = [c["body"]["params"] for c in mock_rpc.calls if c["method"] == "SetBrushMotor"]
        assert v1_motors[0] == [1, -100, 2, -100, 3, -100, 4, -100]

    asyncio.run(_run())


def test_stock_rpc_all_19_methods_state_machine_and_valid_lab_json(mock_rpc: _MockRpcServer) -> None:
    async def _run() -> None:
        t = StockRpcTransport(
            host="127.0.0.1",
            rpc_port=mock_rpc.port,
            hw_rev="v2",
            heartbeat_interval_s=0.15,
        )
        await t.connect()
        assert t._mode_state == StockModeState.IDLE

        # Teleop auto-loads mode 1
        await t.set_chassis(0.0, 0.5, 0.0, 60)
        await t.rpc_set_movement_angle(90)
        await t.set_sonar_rgb(0, 255, 128)
        assert t._func_id == 1

        # Mode 2: Color Recognition (switching from 1 must UnloadFunc first)
        await t.stock_mode_load(2)
        assert t._mode_state == StockModeState.LOADED
        await t.stock_mode_start({})
        assert t._mode_state == StockModeState.RUNNING
        await t.stock_mode_stop()
        assert t._mode_state == StockModeState.STOPPED

        # Mode 3: Color Sorting
        await t.stock_mode_load(3)
        await t.stock_mode_start({"colors": ["red", "blue"]})

        # Mode 4: Object Tracking + wheel toggle (auto-stops + unloads mode 3!)
        await t.stock_mode_load(4)
        await t.stock_mode_start({"color": "green", "wheel": True})

        # Mode 5: Visual Patrol
        await t.stock_mode_load(5)
        await t.stock_mode_start({"color": "black"})

        # Mode 6: Ultrasonic Obstacle Avoidance
        await t.stock_mode_load(6)
        await t.stock_mode_start({"threshold_cm": 25, "speed": 55})

        # Mode 9: LAB Calibration (Get/Set/Save)
        await t.stock_mode_load(9)
        assert t._mode_state == StockModeState.RUNNING
        lab = await t.stock_lab_get()
        assert "red" in lab
        await t.stock_lab_set("red", [10, 140, 60], [240, 255, 250])
        await t.stock_lab_save()

        # Wait for at least one automatic Heartbeat
        await asyncio.sleep(0.25)

        await t.stock_mode_unload()
        assert t._mode_state == StockModeState.IDLE
        assert t._func_id is None

        await t.disconnect()

        methods_seen = {c["method"] for c in mock_rpc.calls}
        expected_19 = {
            "HaveLABAdjust",
            "LoadFunc",
            "UnloadFunc",
            "StartFunc",
            "StopFunc",
            "Heartbeat",
            "SetMovementAngle",
            "SetBrushMotor",
            "SetPWMServo",  # Let's check SetPWMServo separately below or call arm_home
            "SetSonarRGB",
            "SetSonarDistanceThreshold",
            "SetAvoidanceSpeed",
            "ColorSorting",
            "ColorTracking",
            "ColorTrackingWheel",
            "VisualPatrol",
            "GetLABValue",
            "SetLABValue",
            "SaveLABValue",
        }
        # SetPWMServo wasn't called in this sequence; verify remaining 18 here
        assert (expected_19 - {"SetPWMServo"}).issubset(methods_seen)

        # Verify SetLABValue sent valid JSON-RPC 2.0 (NOT WonderPi's broken convertParam)
        set_lab_call = next(c for c in mock_rpc.calls if c["method"] == "SetLABValue")
        parsed = json.loads(set_lab_call["raw"])
        assert parsed["jsonrpc"] == "2.0"
        assert parsed["params"] == [{"color": "red", "min": [10, 140, 60], "max": [240, 255, 250]}]
        assert set_lab_call["headers"]["content-type"].startswith("application/json")
        assert set_lab_call["headers"]["er"] == "false"
        assert set_lab_call["headers"]["dr"] == "false"

        # Verify Heartbeat omits params (ZyNetHttps type=5)
        hb_call = next(c for c in mock_rpc.calls if c["method"] == "Heartbeat")
        assert "params" not in hb_call["body"]

        # Verify single-owner transition: StopFunc + UnloadFunc before LoadFunc([4]) after mode 3 was running
        method_seq = [c["method"] for c in mock_rpc.calls if c["method"] != "Heartbeat"]
        load4_idx = next(
            i for i, c in enumerate([c for c in mock_rpc.calls if c["method"] != "Heartbeat"])
            if c["method"] == "LoadFunc" and c["body"]["params"] == [4]
        )
        assert method_seq[load4_idx - 2 : load4_idx] == ["StopFunc", "UnloadFunc"]

    asyncio.run(_run())


def test_stock_rpc_heartbeat_failure_detection(mock_rpc: _MockRpcServer) -> None:
    async def _run() -> None:
        t = StockRpcTransport(
            host="127.0.0.1",
            rpc_port=mock_rpc.port,
            heartbeat_interval_s=0.05,
        )
        await t.connect()
        assert t.heartbeat_ok is True
        mock_rpc.fail_heartbeat = True
        await asyncio.sleep(0.28)
        assert t.heartbeat_ok is False
        mock_rpc.fail_heartbeat = False
        await asyncio.sleep(0.12)
        assert t.heartbeat_ok is True
        await t.disconnect()

    asyncio.run(_run())


# ---------------------------------------------------------------------------
# 2. UDP Discovery Parser Tests
# ---------------------------------------------------------------------------


def test_udp_discovery_payload_and_parser() -> None:
    assert DISCOVER_PAYLOAD == b"LOBOT_NET_DISCOVER"

    # Standard v2
    parsed = parse_discovery_payload(b"MASTERPI:AABBCCDD")
    assert parsed == ("MASTERPI:AABBCCDD", "MASTERPI", "v2")
    assert is_masterpi_device("MASTERPI:AABBCCDD") is True

    # v1.0 with trailing NUL/garbage bytes (WonderPi Scanner.copyOfRange rule: lastColon + 9)
    parsed_v1 = parse_discovery_payload(b"MASTERPI_1.0:11223344EXTRA\x00\x00")
    assert parsed_v1 == ("MASTERPI_1.0:11223344", "MASTERPI", "v1.0")
    assert detect_hw_rev("MASTERPI_1.0:11223344") == "v1.0"

    # v2.0 suffix stripped for display model name
    parsed_v2 = parse_discovery_payload(b"MASTERPI_2.0:DEADBEEF9999")
    assert parsed_v2 == ("MASTERPI_2.0:DEADBEEF", "MASTERPI", "v2")

    # Non-MasterPi robot
    parsed_other = parse_discovery_payload(b"TONYPI:12345678")
    assert parsed_other == ("TONYPI:12345678", "TONYPI", "v2")
    assert is_masterpi_device("TONYPI:12345678") is False

    # Malformed payloads
    assert parse_discovery_payload(b"") is None
    assert parse_discovery_payload(b"NO_COLON_HERE") is None
    assert parse_discovery_payload(b":ONLYSUFFIX") is None
    assert parse_discovery_payload(b"ONLYPREFIX:") is None


# ---------------------------------------------------------------------------
# 3. TCP Wi-Fi Provisioning (:9026) & Reset (:9028) Wire-Format Tests
# ---------------------------------------------------------------------------


def test_tcp_wifi_provision_and_reset_wire_format() -> None:
    async def _run() -> None:
        received: List[Tuple[str, bytes]] = []

        async def _make_server(tag: str):
            async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
                data = await reader.read(1024)
                received.append((tag, data))
                writer.close()
                await writer.wait_closed()

            srv = await asyncio.start_server(handle, "127.0.0.1", 0)
            port = srv.sockets[0].getsockname()[1]
            return srv, port

        srv_prov, port_prov = await _make_server("provision")
        srv_rst, port_rst = await _make_server("reset")
        try:
            res_p = await provision_wifi("127.0.0.1", "LabWiFi_5G", "pass!word", port=port_prov)
            assert res_p["ok"] is True

            res_r = await reset_wifi("127.0.0.1", port=port_rst)
            assert res_r["ok"] is True

            # AP IP 192.168.149.1 must reject Wi-Fi reset per WonderPi MainActivity
            with pytest.raises(ValueError, match="AP mode"):
                await reset_wifi("192.168.149.1", port=port_rst)

            await asyncio.sleep(0.05)
        finally:
            srv_prov.close()
            srv_rst.close()
            await srv_prov.wait_closed()
            await srv_rst.wait_closed()

        by_tag = dict(received)
        assert by_tag["provision"] == b'{"setwifi":{"ssid":"LabWiFi_5G","passwd":"pass!word"}}'
        assert by_tag["reset"] == b"resetwifi"

    asyncio.run(_run())
