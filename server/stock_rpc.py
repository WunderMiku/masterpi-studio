"""Faithful WonderPi 6.0.4 HTTP JSON-RPC 2.0 transport for unmodified stock MasterPi."""

from __future__ import annotations

import asyncio
import copy
import time
from enum import Enum
from typing import Any, AsyncIterator, Dict, List, Optional, Sequence

import httpx

from .constants import (
    ARM_HOME_POSE_DEG,
    DEFAULT_LAB_THRESHOLDS,
    STOCK_MODE_IDS,
    clamp_int,
    clamp_lab_triplet,
    clamp_rgb,
    clamp_servos_dict,
    default_telemetry_snapshot,
    mix_mecanum_wheels,
)
from .transport import LogCallback, MasterPiTransport


class StockModeState(str, Enum):
    IDLE = "IDLE"
    LOADED = "LOADED"
    RUNNING = "RUNNING"
    STOPPED = "STOPPED"


class StockRpcTransport(MasterPiTransport):
    """Complete JSON-RPC 2.0 client covering all 19 MasterPi RPCs on port 9030.

    - Supports v1.0 and v2 wire formats (`SetPWMServo` count field & `SetBrushMotor` polarity)
    - Enforces single-owner mode state machine (`IDLE -> LOADED -> RUNNING -> STOPPED -> IDLE`)
    - Runs automatic 2.0 s background `Heartbeat` watchdog tracking RTT & failures
    - Sends clean valid JSON-RPC 2.0 for `SetLABValue` (fixing WonderPi's `convertParam` bug)
    - Supports proportional Mecanum teleop via client-side inverse kinematics -> `SetBrushMotor`
    - Supports atomic 5-servo poses & keyframe choreography via `SetPWMServo`
    """

    transport_name = "stock_rpc"

    def __init__(
        self,
        host: str = "192.168.149.1",
        rpc_port: int = 9030,
        video_port: int = 8080,
        hw_rev: str = "v2",
        device_id: Optional[str] = None,
        heartbeat_interval_s: float = 2.0,
        log_fn: Optional[LogCallback] = None,
    ) -> None:
        super().__init__(log_fn=log_fn)
        self.host = host
        self.rpc_port = rpc_port
        self.video_port = video_port
        self.hw_rev = "v1.0" if hw_rev == "v1.0" else "v2"
        self.device_id = device_id or f"MASTERPI{'_1.0' if self.hw_rev == 'v1.0' else ''}:{host}"
        self.bridge_available = False
        self._heartbeat_interval_s = heartbeat_interval_s

        self._client: Optional[httpx.AsyncClient] = None
        self._rpc_lock = asyncio.Lock()
        self._mode_lock = asyncio.Lock()
        self._hb_task: Optional[asyncio.Task[None]] = None
        self._hb_failures = 0

        self._mode_state: StockModeState = StockModeState.IDLE
        self._func_id: Optional[int] = None
        self._have_lab_adjust: bool = True
        self._estop: bool = False

        # Shadow telemetry state (stock firmware exposes no numeric telemetry RPCs)
        self._servos: Dict[int, int] = dict(ARM_HOME_POSE_DEG)
        self._motors: List[int] = [0, 0, 0, 0]
        self._sonar_rgb: List[int] = [0, 0, 0]
        self._lab_cache: Dict[str, Dict[str, List[int]]] = copy.deepcopy(DEFAULT_LAB_THRESHOLDS)
        self._avoid_threshold_cm: int = 30
        self._avoid_speed: int = 40

    @property
    def rpc_url(self) -> str:
        return f"http://{self.host}:{self.rpc_port}/"

    @property
    def video_stream_url(self) -> str:
        return f"http://{self.host}:{self.video_port}/?action=stream"

    @property
    def video_snapshot_url(self) -> str:
        return f"http://{self.host}:{self.video_port}/?action=snapshot"

    def is_estop(self) -> bool:
        return self._estop

    # ------------------------------------------------------------------
    # Low-level JSON-RPC 2.0 client (all 19 MasterPi RPCs)
    # ------------------------------------------------------------------

    async def rpc_call(
        self,
        method: str,
        params: Optional[Any] = None,
        timeout_s: float = 4.0,
    ) -> Dict[str, Any]:
        """Execute a single JSON-RPC 2.0 POST request to `http://<ip>:9030/`."""
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=timeout_s)

        req_id = int(time.time() * 1000)
        body: Dict[str, Any] = {
            "id": req_id,
            "jsonrpc": "2.0",
            "method": method,
        }
        if params is not None:
            body["params"] = params

        headers = {
            "Content-Type": "application/json",
            "X-JSON-RPC": method,
            "deviceid": self.device_id,
            "er": "false",
            "dr": "false",
        }

        t0 = time.perf_counter()
        async with self._rpc_lock:
            resp = await self._client.post(
                self.rpc_url,
                json=body,
                headers=headers,
                timeout=timeout_s,
            )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.latency_ms = round(elapsed_ms, 2)
        resp.raise_for_status()

        try:
            data = resp.json()
        except Exception:
            data = {"jsonrpc": "2.0", "id": req_id, "result": [True, [], method]}

        if isinstance(data, dict) and "error" in data and data["error"] is not None:
            err = data["error"]
            raise RuntimeError(f"JSON-RPC error in {method}: {err}")
        return data

    # --- Explicit 19 RPC wrapper methods ---

    async def rpc_have_lab_adjust(self) -> bool:
        data = await self.rpc_call("HaveLABAdjust")
        res = data.get("result")
        if isinstance(res, list) and len(res) >= 1:
            return bool(res[0])
        return bool(res)

    async def rpc_load_func(self, func_id: int) -> Dict[str, Any]:
        return await self.rpc_call("LoadFunc", [int(func_id)])

    async def rpc_unload_func(self) -> Dict[str, Any]:
        return await self.rpc_call("UnloadFunc")

    async def rpc_start_func(self) -> Dict[str, Any]:
        return await self.rpc_call("StartFunc")

    async def rpc_stop_func(self) -> Dict[str, Any]:
        return await self.rpc_call("StopFunc")

    async def rpc_heartbeat(self) -> Dict[str, Any]:
        return await self.rpc_call("Heartbeat", timeout_s=2.5)

    async def rpc_set_movement_angle(self, angle: int) -> Dict[str, Any]:
        val = -1 if angle < 0 else clamp_int(angle, 0, 360)
        return await self.rpc_call("SetMovementAngle", [val])

    async def rpc_set_brush_motor(self, m1: int, m2: int, m3: int, m4: int) -> Dict[str, Any]:
        vals = [
            1, clamp_int(m1, -100, 100),
            2, clamp_int(m2, -100, 100),
            3, clamp_int(m3, -100, 100),
            4, clamp_int(m4, -100, 100),
        ]
        self._motors = [vals[1], vals[3], vals[5], vals[7]]
        return await self.rpc_call("SetBrushMotor", vals)

    def build_set_pwm_servo_params(self, duration_ms: int, servos: Dict[int, int]) -> List[int]:
        """Build exact SetPWMServo params honoring v1.0 vs v2 `count` field difference."""
        clamped = clamp_servos_dict(servos)
        if not clamped:
            raise ValueError("No valid servo IDs provided (valid: 1, 3, 4, 5, 6)")
        dur = clamp_int(duration_ms, 20, 10000)
        ordered = sorted(clamped.items(), key=lambda kv: kv[0])
        if self.hw_rev == "v1.0":
            # MasterPiControl2 (v1.0): [duration_ms, id1, deg1, ...] (NO count field)
            params: List[int] = [dur]
        else:
            # TruckPiControlActivity (standard/v2): [duration_ms, count, id1, deg1, ...]
            params = [dur, len(ordered)]
        for sid, deg in ordered:
            params.extend([sid, deg])
        return params

    async def rpc_set_pwm_servo(self, duration_ms: int, servos: Dict[int, int]) -> Dict[str, Any]:
        clamped = clamp_servos_dict(servos)
        params = self.build_set_pwm_servo_params(duration_ms, clamped)
        res = await self.rpc_call("SetPWMServo", params)
        self._servos.update(clamped)
        return res

    async def rpc_set_sonar_rgb(self, r: int, g: int, b: int, index: int = 0) -> Dict[str, Any]:
        rr, gg, bb = clamp_rgb(r, g, b)
        self._sonar_rgb = [rr, gg, bb]
        return await self.rpc_call("SetSonarRGB", [clamp_int(index, 0, 2), rr, gg, bb])

    async def rpc_set_sonar_distance_threshold(self, cm: int) -> Dict[str, Any]:
        val = clamp_int(cm, 10, 50)
        self._avoid_threshold_cm = val
        return await self.rpc_call("SetSonarDistanceThreshold", [val])

    async def rpc_set_avoidance_speed(self, speed: int) -> Dict[str, Any]:
        val = clamp_int(speed, 40, 100)
        self._avoid_speed = val
        return await self.rpc_call("SetAvoidanceSpeed", [val])

    async def rpc_color_sorting(self, colors: Sequence[str]) -> Dict[str, Any]:
        valid = [c for c in colors if c in ("red", "green", "blue")]
        if not valid:
            valid = ["red", "green", "blue"]
        return await self.rpc_call("ColorSorting", valid)

    async def rpc_color_tracking(self, color: str) -> Dict[str, Any]:
        if color not in ("red", "green", "blue"):
            raise ValueError("ColorTracking color must be 'red', 'green', or 'blue'")
        return await self.rpc_call("ColorTracking", [color])

    async def rpc_color_tracking_wheel(self, enable: bool) -> Dict[str, Any]:
        return await self.rpc_call("ColorTrackingWheel", [1 if enable else 0])

    async def rpc_visual_patrol(self, color: str) -> Dict[str, Any]:
        if color not in ("black", "red"):
            raise ValueError("VisualPatrol color must be 'black' or 'red'")
        return await self.rpc_call("VisualPatrol", [color])

    async def rpc_get_lab_value(self) -> Dict[str, Dict[str, List[int]]]:
        data = await self.rpc_call("GetLABValue")
        res = data.get("result")
        if isinstance(res, list) and len(res) >= 2:
            payload = res[1]
            if isinstance(payload, list) and payload and isinstance(payload[0], dict):
                self._lab_cache = payload[0]
            elif isinstance(payload, dict):
                self._lab_cache = payload
        return copy.deepcopy(self._lab_cache)

    async def rpc_set_lab_value(self, color: str, min_lab: List[int], max_lab: List[int]) -> Dict[str, Any]:
        """Clean valid JSON-RPC 2.0 SetLABValue (fixes WonderPi convertParam bug)."""
        mn = clamp_lab_triplet(min_lab)
        mx = clamp_lab_triplet(max_lab)
        entry = {"color": color, "min": mn, "max": mx}
        try:
            res = await self.rpc_call("SetLABValue", [entry])
        except RuntimeError:
            # Fallback to named kwargs if Pi RPCServer expects dict params
            res = await self.rpc_call("SetLABValue", entry)
        self._lab_cache[color] = {"min": mn, "max": mx}
        return res

    async def rpc_save_lab_value(self) -> Dict[str, Any]:
        return await self.rpc_call("SaveLABValue")

    # ------------------------------------------------------------------
    # Lifecycle & 2.0s Heartbeat Watchdog
    # ------------------------------------------------------------------

    async def connect(self) -> None:
        self._client = httpx.AsyncClient(timeout=5.0)
        self._estop = False
        self._hb_failures = 0
        try:
            self._have_lab_adjust = await self.rpc_have_lab_adjust()
            self.heartbeat_ok = True
        except Exception as exc:
            # Try a Heartbeat probe as fallback in case older firmware lacks HaveLABAdjust
            try:
                await self.rpc_heartbeat()
                self.heartbeat_ok = True
                self._have_lab_adjust = False
            except Exception as hb_exc:
                await self._close_client()
                raise ConnectionError(
                    f"Unable to reach stock MasterPi JSON-RPC at {self.rpc_url}: {hb_exc}"
                ) from exc

        self.connected = True
        self._hb_task = asyncio.create_task(self._heartbeat_loop())
        self._emit_log(
            "info",
            f"Connected to stock MasterPi ({self.hw_rev}) at {self.host}:{self.rpc_port} "
            f"(RTT {self.latency_ms:.1f} ms, LAB={self._have_lab_adjust})",
        )

    async def disconnect(self) -> None:
        await self.arm_player.stop()
        if self._hb_task is not None:
            self._hb_task.cancel()
            try:
                await self._hb_task
            except asyncio.CancelledError:
                pass
            self._hb_task = None

        if self.connected and self._client is not None:
            try:
                if self._func_id == 1:
                    await self.rpc_set_brush_motor(0, 0, 0, 0)
                await self.stock_mode_unload()
            except Exception:
                pass

        self.connected = False
        self.heartbeat_ok = False
        await self._close_client()
        self._emit_log("info", f"Disconnected from stock MasterPi {self.host}")

    async def _close_client(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _heartbeat_loop(self) -> None:
        while self.connected:
            await asyncio.sleep(self._heartbeat_interval_s)
            if not self.connected:
                break
            try:
                await self.rpc_heartbeat()
                if not self.heartbeat_ok:
                    self._emit_log("info", f"Heartbeat recovered ({self.latency_ms:.1f} ms)")
                self._hb_failures = 0
                self.heartbeat_ok = True
            except asyncio.CancelledError:
                break
            except Exception as exc:
                self._hb_failures += 1
                if self._hb_failures >= 3 and self.heartbeat_ok:
                    self.heartbeat_ok = False
                    self._emit_log(
                        "error",
                        f"Heartbeat lost after {self._hb_failures} consecutive failures: {exc}",
                    )

    # ------------------------------------------------------------------
    # Status & E-Stop
    # ------------------------------------------------------------------

    async def get_status(self) -> Dict[str, Any]:
        snap = default_telemetry_snapshot("stock_rpc")
        snap["servos"] = {str(k): v for k, v in self._servos.items()}
        snap["motors"] = list(self._motors)
        snap["sonar_rgb"] = list(self._sonar_rgb)
        snap["estop"] = self._estop
        snap["mission_telemetry"] = {
            "stock_mode_state": self._mode_state.value,
            "have_lab_adjust": self._have_lab_adjust,
            "arm_sequence_running": self.arm_player.running,
        }
        return {
            "connected": self.connected,
            "transport": self.transport_name,
            "host": self.host,
            "device_id": self.device_id,
            "hw_rev": self.hw_rev,
            "bridge_available": False,
            "heartbeat_ok": self.heartbeat_ok,
            "latency_ms": self.latency_ms,
            "stock_mode": {
                "func_id": self._func_id,
                "running": self._mode_state == StockModeState.RUNNING,
            },
            "telemetry": snap,
        }

    async def estop(self) -> Dict[str, Any]:
        self._estop = True
        await self.arm_player.stop()
        try:
            await self.rpc_set_brush_motor(0, 0, 0, 0)
        except Exception:
            pass
        try:
            await self.rpc_set_movement_angle(-1)
        except Exception:
            pass
        if self._mode_state == StockModeState.RUNNING:
            try:
                await self.rpc_stop_func()
                self._mode_state = StockModeState.STOPPED
            except Exception:
                pass
        self._emit_log("warn", "E-STOP engaged: motors halted and active mode stopped")
        return {"ok": True, "estop": True}

    async def clear_estop(self) -> Dict[str, Any]:
        self._estop = False
        self._emit_log("info", "E-STOP cleared")
        return {"ok": True, "estop": False}

    # ------------------------------------------------------------------
    # Teleop (auto-ensures LoadFunc([1]))
    # ------------------------------------------------------------------

    async def _ensure_teleop_mode(self) -> None:
        if self._estop:
            raise RuntimeError("E-STOP is active; clear E-STOP before sending teleop commands")
        if self._func_id != 1:
            await self.stock_mode_load(1)

    async def set_chassis(self, vx: float, vy: float, omega: float, speed: int) -> Dict[str, Any]:
        await self._ensure_teleop_mode()
        m1, m2, m3, m4 = mix_mecanum_wheels(vx, vy, omega, speed, hw_rev=self.hw_rev)
        await self.rpc_set_brush_motor(m1, m2, m3, m4)
        return {"ok": True, "motors": [m1, m2, m3, m4]}

    async def set_motors(self, m1: int, m2: int, m3: int, m4: int) -> Dict[str, Any]:
        await self._ensure_teleop_mode()
        await self.rpc_set_brush_motor(m1, m2, m3, m4)
        return {"ok": True, "motors": list(self._motors)}

    async def set_arm(self, duration_ms: int, servos: Dict[int, int]) -> Dict[str, Any]:
        await self._ensure_teleop_mode()
        clamped = clamp_servos_dict(servos)
        await self.rpc_set_pwm_servo(duration_ms, clamped)
        return {"ok": True, "servos": {str(k): v for k, v in self._servos.items()}}

    async def arm_home(self) -> Dict[str, Any]:
        await self.arm_player.stop()
        await self._ensure_teleop_mode()
        await self.rpc_set_pwm_servo(1000, dict(ARM_HOME_POSE_DEG))
        return {"ok": True, "servos": {str(k): v for k, v in self._servos.items()}}

    async def set_sonar_rgb(self, r: int, g: int, b: int) -> Dict[str, Any]:
        if self._func_id not in (1, 6):
            await self._ensure_teleop_mode()
        await self.rpc_set_sonar_rgb(r, g, b, index=0)
        return {"ok": True, "sonar_rgb": list(self._sonar_rgb)}

    async def set_board_rgb(self, index: int, r: int, g: int, b: int) -> Dict[str, Any]:
        return {
            "ok": False,
            "supported": False,
            "message": "Onboard RGB LEDs require Pi Bridge mode (not exposed in stock MasterPi RPC).",
        }

    async def set_buzzer(self, pattern: str, freq_hz: int, duration_ms: int) -> Dict[str, Any]:
        return {
            "ok": False,
            "supported": False,
            "message": "Buzzer control requires Pi Bridge mode (not exposed in stock MasterPi RPC).",
        }

    # ------------------------------------------------------------------
    # Single-owner Stock Mode State Machine
    # IDLE -> LOADED -> RUNNING -> STOPPED -> IDLE
    # ------------------------------------------------------------------

    async def stock_mode_load(self, func_id: int) -> Dict[str, Any]:
        if func_id not in STOCK_MODE_IDS:
            raise ValueError(f"Unsupported stock MasterPi func_id: {func_id}")

        async with self._mode_lock:
            if self._func_id is not None and self._func_id != func_id:
                if self._mode_state == StockModeState.RUNNING:
                    await self.rpc_stop_func()
                    self._mode_state = StockModeState.STOPPED
                await self.rpc_unload_func()
                self._mode_state = StockModeState.IDLE
                self._func_id = None

            if self._func_id != func_id:
                await self.rpc_load_func(func_id)
                self._func_id = func_id
                self._mode_state = StockModeState.LOADED
                if func_id == 9:
                    # WonderPi waits 200ms after LoadFunc([9]) before StartFunc/GetLABValue
                    await asyncio.sleep(0.2)
                    await self.rpc_start_func()
                    self._mode_state = StockModeState.RUNNING
                self._emit_log("info", f"Loaded stock mode {func_id} ({STOCK_MODE_IDS[func_id]})")

        return {
            "ok": True,
            "func_id": self._func_id,
            "state": self._mode_state.value,
            "running": self._mode_state == StockModeState.RUNNING,
        }

    async def stock_mode_start(self, params: Dict[str, Any]) -> Dict[str, Any]:
        if self._estop:
            raise RuntimeError("Cannot start mode while E-STOP is active")
        async with self._mode_lock:
            if self._func_id is None:
                raise RuntimeError("No stock mode is loaded; call /api/stock/mode/load first")

            fid = self._func_id
            if fid != 1:
                await self.rpc_start_func()

            # Apply mode-specific RPC parameters per WonderPi 6.0.4 §5.2
            if fid == 3:
                colors = params.get("colors", ["red", "green", "blue"])
                await self.rpc_color_sorting(colors)
            elif fid == 4:
                color = params.get("color", "red")
                wheel = bool(params.get("wheel", False))
                await self.rpc_color_tracking(color)
                await self.rpc_color_tracking_wheel(wheel)
            elif fid == 5:
                color = params.get("color", "black")
                await self.rpc_visual_patrol(color)
            elif fid == 6:
                if "threshold_cm" in params:
                    await self.rpc_set_sonar_distance_threshold(int(params["threshold_cm"]))
                if "speed" in params:
                    await self.rpc_set_avoidance_speed(int(params["speed"]))
                if "rgb" in params and isinstance(params["rgb"], (list, tuple)) and len(params["rgb"]) == 3:
                    r, g, b = params["rgb"]
                    await self.rpc_set_sonar_rgb(int(r), int(g), int(b))

            self._mode_state = StockModeState.RUNNING
            self._emit_log("info", f"Started stock mode {fid} ({STOCK_MODE_IDS[fid]}) with params={params}")

        return {"ok": True, "func_id": self._func_id, "running": True}

    async def stock_mode_stop(self) -> Dict[str, Any]:
        async with self._mode_lock:
            if self._func_id == 1:
                await self.rpc_set_brush_motor(0, 0, 0, 0)
                await self.rpc_set_movement_angle(-1)
            elif self._func_id is not None and self._mode_state == StockModeState.RUNNING:
                await self.rpc_stop_func()
            if self._func_id is not None:
                self._mode_state = StockModeState.STOPPED
                self._emit_log("info", f"Stopped stock mode {self._func_id}")
        return {"ok": True, "func_id": self._func_id, "running": False}

    async def stock_mode_unload(self) -> Dict[str, Any]:
        async with self._mode_lock:
            if self._mode_state == StockModeState.RUNNING and self._func_id not in (None, 1):
                try:
                    await self.rpc_stop_func()
                except Exception:
                    pass
            if self._func_id is not None:
                try:
                    await self.rpc_unload_func()
                except Exception:
                    pass
                self._emit_log("info", f"Unloaded stock mode {self._func_id}")
            self._func_id = None
            self._mode_state = StockModeState.IDLE
        return {"ok": True, "func_id": None, "running": False}

    async def stock_lab_get(self) -> Dict[str, Dict[str, List[int]]]:
        return await self.rpc_get_lab_value()

    async def stock_lab_set(self, color: str, min_lab: List[int], max_lab: List[int]) -> Dict[str, Any]:
        await self.rpc_set_lab_value(color, min_lab, max_lab)
        return {"ok": True, "color": color, "min": self._lab_cache[color]["min"], "max": self._lab_cache[color]["max"]}

    async def stock_lab_save(self) -> Dict[str, Any]:
        await self.rpc_save_lab_value()
        return {"ok": True}

    # ------------------------------------------------------------------
    # Programs (not supported on unmodified stock firmware)
    # ------------------------------------------------------------------

    def _programs_unsupported(self) -> RuntimeError:
        return RuntimeError(
            "Custom programs and multi-sensor missions require Pi Bridge mode (port 9040) or Simulator mode."
        )

    async def list_programs(self) -> Dict[str, Any]:
        return {"programs": [], "supported": False}

    async def save_program(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        raise self._programs_unsupported()

    async def delete_program(self, program_id: str) -> Dict[str, Any]:
        raise self._programs_unsupported()

    async def validate_program(self, code: str) -> Dict[str, Any]:
        # Allow local AST validation even when connected to stock firmware
        from .validation import validate_program_code

        return validate_program_code(code)

    async def start_program(self, program_id: str, params: Dict[str, Any]) -> Dict[str, Any]:
        raise self._programs_unsupported()

    async def stop_program(self) -> Dict[str, Any]:
        return {"ok": True}

    async def update_program_params(self, params: Dict[str, Any]) -> Dict[str, Any]:
        raise self._programs_unsupported()

    # ------------------------------------------------------------------
    # Video Proxy (port 8080 MJPG-Streamer)
    # ------------------------------------------------------------------

    async def get_snapshot_jpeg(self) -> bytes:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.get(self.video_snapshot_url)
            resp.raise_for_status()
            return resp.content

    async def stream_mjpeg(self) -> AsyncIterator[bytes]:
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream("GET", self.video_stream_url) as resp:
                resp.raise_for_status()
                async for chunk in resp.aiter_bytes(chunk_size=16384):
                    yield chunk
