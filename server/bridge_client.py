"""BridgeTransport — connects MasterPi Studio Hub Server to remote pi_bridge (:9040)."""

from __future__ import annotations

import asyncio
import copy
import json
import time
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx
import websockets

from .constants import (
    DEFAULT_LAB_THRESHOLDS,
    STOCK_MODE_IDS,
    clamp_int,
    clamp_lab_triplet,
    clamp_rgb,
    clamp_servos_dict,
    default_telemetry_snapshot,
)
from .stock_rpc import StockRpcTransport
from .transport import LogCallback, MasterPiTransport


class BridgeTransport(MasterPiTransport):
    """Client for remote MasterPi Companion Bridge (`http://<ip>:9040`).

    - Relays real-time 10 Hz telemetry + log events from `WS /ws/telemetry`
    - Proxies teleop, E-Stop, custom programs, multi-sensor missions, and `/stream` MJPEG
    - Optionally delegates Stock MasterPi modes (`LoadFunc` / LAB) to stock port `9030` if reachable,
      falling back to local simulated state if stock RPC is not running on the Pi.
    """

    transport_name = "bridge"

    def __init__(
        self,
        host: str = "192.168.149.1",
        bridge_port: int = 9040,
        rpc_port: int = 9030,
        video_port: int = 8080,
        hw_rev: str = "v2",
        device_id: Optional[str] = None,
        log_fn: Optional[LogCallback] = None,
    ) -> None:
        super().__init__(log_fn=log_fn)
        self.host = host
        self.bridge_port = bridge_port
        self.rpc_port = rpc_port
        self.video_port = video_port
        self.hw_rev = "v1.0" if hw_rev == "v1.0" else "v2"
        self.device_id = device_id or f"MASTERPI_BRIDGE:{host}"
        self.bridge_available = True

        self._client: Optional[httpx.AsyncClient] = None
        self._ws_task: Optional[asyncio.Task[None]] = None
        self._telemetry: Dict[str, Any] = default_telemetry_snapshot("bridge")
        self._stock_fallback: Optional[StockRpcTransport] = None
        self._stock_mode_func_id: Optional[int] = None
        self._stock_mode_running: bool = False
        self._lab_cache: Dict[str, Dict[str, List[int]]] = copy.deepcopy(DEFAULT_LAB_THRESHOLDS)
        self._latest_jpeg: Optional[bytes] = None

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.bridge_port}"

    @property
    def ws_url(self) -> str:
        return f"ws://{self.host}:{self.bridge_port}/ws/telemetry"

    def is_estop(self) -> bool:
        return bool(self._telemetry.get("estop", False))

    async def _req(self, method: str, path: str, **kwargs: Any) -> Any:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=6.0)
        url = f"{self.base_url}{path}"
        t0 = time.perf_counter()
        resp = await self._client.request(method, url, **kwargs)
        self.latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if resp.status_code >= 400:
            try:
                detail = resp.json()
            except Exception:
                detail = resp.text
            raise RuntimeError(f"Pi Bridge error ({resp.status_code}) on {path}: {detail}")
        return resp.json()

    async def connect(self) -> None:
        self._client = httpx.AsyncClient(timeout=6.0)
        try:
            health = await self._req("GET", "/api/health")
            if not isinstance(health, dict) or not health.get("ok"):
                raise ConnectionError(f"Unexpected health response from {self.base_url}: {health}")
            snap = await self._req("GET", "/api/telemetry")
            if isinstance(snap, dict):
                self._telemetry = snap
        except Exception as exc:
            await self._close_client()
            raise ConnectionError(f"Unable to connect to Pi Bridge at {self.base_url}: {exc}") from exc

        self.connected = True
        self.heartbeat_ok = True
        self.bridge_available = True

        # Optional: probe stock :9030 RPC for stock mode delegation
        try:
            stock = StockRpcTransport(
                host=self.host,
                rpc_port=self.rpc_port,
                video_port=self.video_port,
                hw_rev=self.hw_rev,
                device_id=self.device_id,
                heartbeat_interval_s=2.5,
                log_fn=self._emit_log,
            )
            await stock.connect()
            self._stock_fallback = stock
        except Exception:
            self._stock_fallback = None

        self._ws_task = asyncio.create_task(self._ws_relay_loop())
        self._emit_log(
            "info",
            f"Connected to Pi Bridge at {self.base_url} "
            f"(hal={health.get('hal_mode', 'unknown')}, RTT {self.latency_ms:.1f} ms)",
        )

    async def disconnect(self) -> None:
        await self.arm_player.stop()
        self.connected = False
        self.heartbeat_ok = False

        if self._ws_task is not None:
            self._ws_task.cancel()
            try:
                await self._ws_task
            except asyncio.CancelledError:
                pass
            self._ws_task = None

        if self._stock_fallback is not None:
            try:
                await self._stock_fallback.disconnect()
            except Exception:
                pass
            self._stock_fallback = None

        await self._close_client()
        self._emit_log("info", f"Disconnected from Pi Bridge {self.base_url}")

    async def _close_client(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _ws_relay_loop(self) -> None:
        backoff = 0.5
        while self.connected:
            try:
                async with websockets.connect(self.ws_url, ping_interval=5, ping_timeout=5) as ws:
                    self.heartbeat_ok = True
                    backoff = 0.5
                    async for raw in ws:
                        if not self.connected:
                            break
                        try:
                            msg = json.loads(raw)
                        except Exception:
                            continue
                        if not isinstance(msg, dict):
                            continue
                        if msg.get("type") == "log":
                            self._emit_log(
                                str(msg.get("level", "info")),
                                str(msg.get("msg", "")),
                            )
                        elif msg.get("type") == "telemetry" and isinstance(msg.get("data"), dict):
                            self._telemetry = msg["data"]
                        elif "ts" in msg and "servos" in msg:
                            self._telemetry = msg
            except asyncio.CancelledError:
                break
            except Exception as exc:
                if not self.connected:
                    break
                # Poll /api/telemetry once to check if HTTP is still alive
                try:
                    snap = await self._req("GET", "/api/telemetry")
                    if isinstance(snap, dict):
                        self._telemetry = snap
                        self.heartbeat_ok = True
                except Exception:
                    self.heartbeat_ok = False
                    self._emit_log("warn", f"Pi Bridge telemetry stream reconnecting: {exc}")
                await asyncio.sleep(backoff)
                backoff = min(3.0, backoff * 1.5)

    async def get_status(self) -> Dict[str, Any]:
        if self._stock_fallback is not None:
            stock_mode = {
                "func_id": self._stock_fallback._func_id,
                "running": self._stock_fallback._mode_state.value == "RUNNING",
            }
        else:
            stock_mode = {
                "func_id": self._stock_mode_func_id,
                "running": self._stock_mode_running,
            }
        return {
            "connected": self.connected,
            "transport": self.transport_name,
            "host": self.host,
            "device_id": self.device_id,
            "hw_rev": self.hw_rev,
            "bridge_available": True,
            "heartbeat_ok": self.heartbeat_ok,
            "latency_ms": self.latency_ms,
            "stock_mode": stock_mode,
            "telemetry": copy.deepcopy(self._telemetry),
        }

    # --- E-Stop ---
    async def estop(self) -> Dict[str, Any]:
        await self.arm_player.stop()
        res = await self._req("POST", "/api/estop")
        self._telemetry["estop"] = True
        if self._stock_fallback is not None:
            try:
                await self._stock_fallback.estop()
            except Exception:
                pass
        return res

    async def clear_estop(self) -> Dict[str, Any]:
        res = await self._req("POST", "/api/estop/clear")
        self._telemetry["estop"] = False
        if self._stock_fallback is not None:
            try:
                await self._stock_fallback.clear_estop()
            except Exception:
                pass
        return res

    # --- Teleop ---
    async def set_chassis(self, vx: float, vy: float, omega: float, speed: int) -> Dict[str, Any]:
        return await self._req(
            "POST",
            "/api/chassis/velocity",
            json={"vx": vx, "vy": vy, "omega": omega, "speed": clamp_int(speed, 0, 100)},
        )

    async def set_motors(self, m1: int, m2: int, m3: int, m4: int) -> Dict[str, Any]:
        return await self._req(
            "POST",
            "/api/chassis/motors",
            json={
                "m1": clamp_int(m1, -100, 100),
                "m2": clamp_int(m2, -100, 100),
                "m3": clamp_int(m3, -100, 100),
                "m4": clamp_int(m4, -100, 100),
            },
        )

    async def set_arm(self, duration_ms: int, servos: Dict[int, int]) -> Dict[str, Any]:
        clamped = clamp_servos_dict(servos)
        return await self._req(
            "POST",
            "/api/arm/servos",
            json={
                "duration_ms": clamp_int(duration_ms, 20, 5000),
                "servos": {str(k): v for k, v in clamped.items()},
            },
        )

    async def arm_home(self) -> Dict[str, Any]:
        await self.arm_player.stop()
        return await self._req("POST", "/api/arm/home")

    async def set_sonar_rgb(self, r: int, g: int, b: int) -> Dict[str, Any]:
        rr, gg, bb = clamp_rgb(r, g, b)
        return await self._req("POST", "/api/sonar/rgb", json={"r": rr, "g": gg, "b": bb})

    async def set_board_rgb(self, index: int, r: int, g: int, b: int) -> Dict[str, Any]:
        rr, gg, bb = clamp_rgb(r, g, b)
        idx = index if index in (-1, 0, 1) else -1
        return await self._req("POST", "/api/board/rgb", json={"index": idx, "r": rr, "g": gg, "b": bb})

    async def set_buzzer(self, pattern: str, freq_hz: int, duration_ms: int) -> Dict[str, Any]:
        return await self._req(
            "POST",
            "/api/buzzer",
            json={
                "pattern": pattern,
                "freq_hz": clamp_int(freq_hz, 100, 8000),
                "duration_ms": clamp_int(duration_ms, 30, 3000),
            },
        )

    # --- Stock Modes (delegate to port 9030 if available, else track locally) ---
    async def stock_mode_load(self, func_id: int) -> Dict[str, Any]:
        if func_id not in STOCK_MODE_IDS:
            raise ValueError(f"Unsupported stock mode func_id: {func_id}")
        if self._stock_fallback is not None:
            return await self._stock_fallback.stock_mode_load(func_id)
        self._stock_mode_func_id = func_id
        self._stock_mode_running = func_id == 9
        return {"ok": True, "func_id": func_id, "running": self._stock_mode_running, "simulated": True}

    async def stock_mode_start(self, params: Dict[str, Any]) -> Dict[str, Any]:
        if self._stock_fallback is not None:
            return await self._stock_fallback.stock_mode_start(params)
        if self._stock_mode_func_id is None:
            raise RuntimeError("No stock mode loaded")
        self._stock_mode_running = True
        return {"ok": True, "func_id": self._stock_mode_func_id, "running": True, "simulated": True}

    async def stock_mode_stop(self) -> Dict[str, Any]:
        if self._stock_fallback is not None:
            return await self._stock_fallback.stock_mode_stop()
        self._stock_mode_running = False
        return {"ok": True, "func_id": self._stock_mode_func_id, "running": False, "simulated": True}

    async def stock_mode_unload(self) -> Dict[str, Any]:
        if self._stock_fallback is not None:
            return await self._stock_fallback.stock_mode_unload()
        self._stock_mode_func_id = None
        self._stock_mode_running = False
        return {"ok": True, "func_id": None, "running": False, "simulated": True}

    async def stock_lab_get(self) -> Dict[str, Dict[str, List[int]]]:
        if self._stock_fallback is not None:
            return await self._stock_fallback.stock_lab_get()
        return copy.deepcopy(self._lab_cache)

    async def stock_lab_set(self, color: str, min_lab: List[int], max_lab: List[int]) -> Dict[str, Any]:
        if self._stock_fallback is not None:
            return await self._stock_fallback.stock_lab_set(color, min_lab, max_lab)
        mn = clamp_lab_triplet(min_lab)
        mx = clamp_lab_triplet(max_lab)
        self._lab_cache[color] = {"min": mn, "max": mx}
        return {"ok": True, "color": color, "min": mn, "max": mx, "simulated": True}

    async def stock_lab_save(self) -> Dict[str, Any]:
        if self._stock_fallback is not None:
            return await self._stock_fallback.stock_lab_save()
        return {"ok": True, "simulated": True}

    # --- Programs ---
    async def list_programs(self) -> Dict[str, Any]:
        return await self._req("GET", "/api/programs")

    async def save_program(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return await self._req("POST", "/api/programs", json=payload)

    async def delete_program(self, program_id: str) -> Dict[str, Any]:
        return await self._req("DELETE", f"/api/programs/{program_id}")

    async def validate_program(self, code: str) -> Dict[str, Any]:
        return await self._req("POST", "/api/programs/validate", json={"code": code})

    async def start_program(self, program_id: str, params: Dict[str, Any]) -> Dict[str, Any]:
        return await self._req("POST", f"/api/programs/{program_id}/start", json={"params": params})

    async def stop_program(self) -> Dict[str, Any]:
        return await self._req("POST", "/api/programs/stop")

    async def update_program_params(self, params: Dict[str, Any]) -> Dict[str, Any]:
        return await self._req("POST", "/api/programs/params", json={"params": params})

    # --- Video ---
    async def get_snapshot_jpeg(self) -> bytes:
        # Prefer pi_bridge /snapshot, then extract one frame from /stream, then stock :8080 snapshot
        async with httpx.AsyncClient(timeout=4.0) as client:
            try:
                resp = await client.get(f"{self.base_url}/snapshot")
                if resp.status_code == 200 and resp.content.startswith(b"\xff\xd8"):
                    self._latest_jpeg = resp.content
                    return resp.content
            except Exception:
                pass
            try:
                async with client.stream("GET", f"{self.base_url}/stream") as resp:
                    buf = bytearray()
                    async for chunk in resp.aiter_bytes(chunk_size=16384):
                        buf.extend(chunk)
                        start = buf.find(b"\xff\xd8")
                        if start != -1:
                            end = buf.find(b"\xff\xd9", start + 2)
                            if end != -1:
                                frame = bytes(buf[start : end + 2])
                                self._latest_jpeg = frame
                                return frame
                        if len(buf) > 512_000:
                            break
            except Exception:
                pass
            if self._latest_jpeg:
                return self._latest_jpeg
            resp = await client.get(f"http://{self.host}:{self.video_port}/?action=snapshot")
            resp.raise_for_status()
            return resp.content

    async def stream_mjpeg(self) -> AsyncIterator[bytes]:
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream("GET", f"{self.base_url}/stream") as resp:
                resp.raise_for_status()
                async for chunk in resp.aiter_bytes(chunk_size=16384):
                    yield chunk
