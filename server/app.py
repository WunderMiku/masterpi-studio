"""MasterPi Studio Hub Server — FastAPI application, WebSocket hub, and SPA host."""

from __future__ import annotations

import asyncio
import json
import time
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Set

from fastapi import Body, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from .bridge_client import BridgeTransport
from .constants import default_telemetry_snapshot
from .discovery import discover_devices, probe_bridge_health, provision_wifi, reset_wifi
from .sim_transport import SimulatorTransport
from .stock_rpc import StockRpcTransport
from .transport import MasterPiTransport

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WEB_DIST_DIR = PROJECT_ROOT / "web" / "dist"


# ---------------------------------------------------------------------------
# Pydantic Request Schemas
# ---------------------------------------------------------------------------

class ConnectRequest(BaseModel):
    mode: str = Field(default="simulator", description="simulator | auto | stock_rpc | bridge")
    host: str = Field(default="127.0.0.1")
    hw_rev: str = Field(default="auto", description="auto | v1.0 | v2")
    rpc_port: int = Field(default=9030)
    bridge_port: int = Field(default=9040)
    video_port: int = Field(default=8080)
    device_id: Optional[str] = Field(default=None)


class WifiProvisionRequest(BaseModel):
    host: str = Field(default="192.168.149.1")
    ssid: str
    password: str = Field(default="")


class WifiResetRequest(BaseModel):
    host: str


class ChassisRequest(BaseModel):
    vx: float = 0.0
    vy: float = 0.0
    omega: float = 0.0
    speed: int = 60


class MotorsRequest(BaseModel):
    m1: int = 0
    m2: int = 0
    m3: int = 0
    m4: int = 0


class ArmServosRequest(BaseModel):
    duration_ms: int = 200
    servos: Dict[str, int]


class ArmKeyframe(BaseModel):
    duration_ms: int = 500
    hold_ms: int = 100
    servos: Dict[str, int]


class ArmSequenceRequest(BaseModel):
    keyframes: List[ArmKeyframe]
    loop: bool = False


class SonarRgbRequest(BaseModel):
    r: int = 0
    g: int = 0
    b: int = 0


class BoardRgbRequest(BaseModel):
    index: int = -1
    r: int = 0
    g: int = 0
    b: int = 0


class BuzzerRequest(BaseModel):
    pattern: str = "beep"
    freq_hz: int = 2000
    duration_ms: int = 150


class StockModeLoadRequest(BaseModel):
    func_id: int


class StockModeStartRequest(BaseModel):
    params: Dict[str, Any] = Field(default_factory=dict)


class StockLabSetRequest(BaseModel):
    color: str
    min: List[int]
    max: List[int]


class ProgramSaveRequest(BaseModel):
    id: str
    name: str
    description: str = ""
    code: str
    default_params: Dict[str, Any] = Field(default_factory=dict)


class ProgramValidateRequest(BaseModel):
    code: str


class ProgramStartRequest(BaseModel):
    params: Dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Hub State & WebSocket Broadcaster
# ---------------------------------------------------------------------------

class StudioHubState:
    """Manages active MasterPi transport, WebSocket clients, and log ring buffer."""

    def __init__(self) -> None:
        self.transport: Optional[MasterPiTransport] = None
        self.ws_clients: Set[WebSocket] = set()
        self.log_history: Deque[Dict[str, Any]] = deque(maxlen=120)
        self.discovered_cache: Dict[str, Dict[str, Any]] = {}
        self._connect_lock = asyncio.Lock()
        self._broadcast_task: Optional[asyncio.Task[None]] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def emit_log(self, level: str, msg: str) -> None:
        entry = {
            "ts": round(time.time(), 3),
            "level": level,
            "msg": msg,
        }
        self.log_history.append(entry)
        payload = json.dumps({"type": "log", "data": entry})
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(
                asyncio.create_task,
                self._broadcast_raw(payload),
            )

    async def _broadcast_raw(self, payload: str) -> None:
        if not self.ws_clients:
            return
        dead: List[WebSocket] = []
        for ws in list(self.ws_clients):
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.ws_clients.discard(ws)

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        # Start in Simulator mode by default so the Studio works immediately out-of-the-box
        sim = SimulatorTransport(log_fn=self.emit_log)
        await sim.connect()
        self.transport = sim
        self._broadcast_task = asyncio.create_task(self._status_broadcast_loop())

    async def stop(self) -> None:
        if self._broadcast_task is not None:
            self._broadcast_task.cancel()
            try:
                await self._broadcast_task
            except asyncio.CancelledError:
                pass
            self._broadcast_task = None
        if self.transport is not None:
            try:
                await self.transport.disconnect()
            except Exception:
                pass
            self.transport = None

    async def _status_broadcast_loop(self) -> None:
        while True:
            try:
                if self.ws_clients:
                    status = await self.get_status()
                    payload = json.dumps({"type": "status", "data": status})
                    await self._broadcast_raw(payload)
            except asyncio.CancelledError:
                break
            except Exception:
                pass
            await asyncio.sleep(0.1)  # 10 Hz live telemetry push

    async def get_status(self) -> Dict[str, Any]:
        if self.transport is None:
            return {
                "connected": False,
                "transport": "disconnected",
                "host": "",
                "device_id": "",
                "hw_rev": "v2",
                "bridge_available": False,
                "heartbeat_ok": False,
                "latency_ms": 0.0,
                "stock_mode": {"func_id": None, "running": False},
                "telemetry": default_telemetry_snapshot("disconnected"),
            }
        return await self.transport.get_status()

    def require_transport(self) -> MasterPiTransport:
        if self.transport is None or not self.transport.connected:
            raise HTTPException(status_code=503, detail="Not connected to any MasterPi transport")
        return self.transport

    async def connect_transport(self, req: ConnectRequest) -> Dict[str, Any]:
        async with self._connect_lock:
            mode = req.mode.strip().lower()
            host = req.host.strip() or "127.0.0.1"
            hw_rev = req.hw_rev.strip().lower()

            # Resolve hw_rev from discovery cache if auto
            cached = self.discovered_cache.get(host)
            device_id = req.device_id or (cached.get("device_id") if cached else None)
            if hw_rev == "auto":
                if cached and cached.get("hw_rev") in ("v1.0", "v2"):
                    hw_rev = str(cached["hw_rev"])
                elif device_id and "1.0" in device_id:
                    hw_rev = "v1.0"
                else:
                    hw_rev = "v2"

            new_transport: MasterPiTransport
            if mode == "simulator":
                new_transport = SimulatorTransport(log_fn=self.emit_log)
            elif mode == "bridge":
                new_transport = BridgeTransport(
                    host=host,
                    bridge_port=req.bridge_port,
                    rpc_port=req.rpc_port,
                    video_port=req.video_port,
                    hw_rev=hw_rev,
                    device_id=device_id,
                    log_fn=self.emit_log,
                )
            elif mode == "stock_rpc":
                new_transport = StockRpcTransport(
                    host=host,
                    rpc_port=req.rpc_port,
                    video_port=req.video_port,
                    hw_rev=hw_rev,
                    device_id=device_id,
                    log_fn=self.emit_log,
                )
            elif mode == "auto":
                if host in ("", "simulator", "sim"):
                    new_transport = SimulatorTransport(log_fn=self.emit_log)
                else:
                    health = await probe_bridge_health(host, bridge_port=req.bridge_port, timeout_s=0.8)
                    if health is not None:
                        new_transport = BridgeTransport(
                            host=host,
                            bridge_port=req.bridge_port,
                            rpc_port=req.rpc_port,
                            video_port=req.video_port,
                            hw_rev=hw_rev,
                            device_id=device_id,
                            log_fn=self.emit_log,
                        )
                    else:
                        new_transport = StockRpcTransport(
                            host=host,
                            rpc_port=req.rpc_port,
                            video_port=req.video_port,
                            hw_rev=hw_rev,
                            device_id=device_id,
                            log_fn=self.emit_log,
                        )
            else:
                raise HTTPException(status_code=400, detail=f"Invalid connect mode: {req.mode}")

            # Disconnect previous transport cleanly before connecting the new one
            old = self.transport
            if old is not None:
                try:
                    await old.disconnect()
                except Exception:
                    pass
                self.transport = None

            try:
                await new_transport.connect()
            except Exception as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc

            self.transport = new_transport
            return await self.transport.get_status()

    async def disconnect_transport(self) -> Dict[str, Any]:
        async with self._connect_lock:
            if self.transport is not None:
                await self.transport.disconnect()
                self.transport = None
            return await self.get_status()


hub = StudioHubState()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await hub.start()
    try:
        yield
    finally:
        await hub.stop()


app = FastAPI(
    title="MasterPi Studio Hub Server",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _handle_err(exc: Exception) -> HTTPException:
    if isinstance(exc, HTTPException):
        return exc
    if isinstance(exc, ValueError):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, KeyError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, PermissionError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, RuntimeError):
        msg = str(exc)
        upper = msg.upper()
        if "E-STOP" in upper or "EMERGENCY STOP" in upper or "NO STOCK MODE" in upper:
            return HTTPException(status_code=409, detail=msg)
        if "REQUIRE PI BRIDGE" in upper:
            return HTTPException(status_code=501, detail=msg)
        return HTTPException(status_code=400, detail=msg)
    return HTTPException(status_code=500, detail=str(exc))


# ---------------------------------------------------------------------------
# System, Discovery, Connection & Wi-Fi Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/health")
async def api_health() -> Dict[str, Any]:
    return {
        "ok": True,
        "service": "masterpi-studio-hub",
        "version": "1.0.0",
        "transport": hub.transport.transport_name if hub.transport else "disconnected",
    }


@app.get("/api/status")
async def api_status() -> Dict[str, Any]:
    return await hub.get_status()


@app.post("/api/discover")
async def api_discover() -> Dict[str, Any]:
    devices = await discover_devices()
    for dev in devices:
        hub.discovered_cache[str(dev["ip"])] = dev
    hub.emit_log("info", f"LAN UDP discovery finished: {len(devices)} MasterPi device(s) found")
    return {"devices": devices}


@app.post("/api/connect")
async def api_connect(req: ConnectRequest) -> Dict[str, Any]:
    return await hub.connect_transport(req)


@app.post("/api/disconnect")
async def api_disconnect() -> Dict[str, Any]:
    return await hub.disconnect_transport()


@app.post("/api/wifi/provision")
async def api_wifi_provision(req: WifiProvisionRequest) -> Dict[str, Any]:
    try:
        res = await provision_wifi(req.host, req.ssid, req.password)
        hub.emit_log("info", f"Sent Wi-Fi provisioning for SSID '{req.ssid}' to {req.host}:9026")
        return res
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/wifi/reset")
async def api_wifi_reset(req: WifiResetRequest) -> Dict[str, Any]:
    try:
        res = await reset_wifi(req.host)
        hub.emit_log("warn", f"Sent Wi-Fi reset (STA -> AP) to {req.host}:9028")
        return res
    except Exception as exc:
        raise _handle_err(exc)


# ---------------------------------------------------------------------------
# E-STOP Endpoints
# ---------------------------------------------------------------------------

@app.post("/api/estop")
async def api_estop() -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.estop()
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/estop/clear")
async def api_estop_clear() -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.clear_estop()
    except Exception as exc:
        raise _handle_err(exc)


# ---------------------------------------------------------------------------
# Teleop Endpoints (all 3 transports)
# ---------------------------------------------------------------------------

@app.post("/api/teleop/chassis")
async def api_teleop_chassis(req: ChassisRequest) -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.set_chassis(req.vx, req.vy, req.omega, req.speed)
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/teleop/motors")
async def api_teleop_motors(req: MotorsRequest) -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.set_motors(req.m1, req.m2, req.m3, req.m4)
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/teleop/arm")
async def api_teleop_arm(req: ArmServosRequest) -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        servos_int = {int(k): int(v) for k, v in req.servos.items()}
        return await t.set_arm(req.duration_ms, servos_int)
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/teleop/arm/home")
async def api_teleop_arm_home() -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.arm_home()
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/teleop/arm/sequence")
async def api_teleop_arm_sequence(req: ArmSequenceRequest) -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        kfs = [kf.model_dump() for kf in req.keyframes]
        return await t.arm_player.start(kfs, loop=req.loop)
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/teleop/arm/sequence/stop")
async def api_teleop_arm_sequence_stop() -> Dict[str, Any]:
    t = hub.require_transport()
    return await t.arm_player.stop()


@app.post("/api/teleop/sonar_rgb")
async def api_teleop_sonar_rgb(req: SonarRgbRequest) -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.set_sonar_rgb(req.r, req.g, req.b)
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/teleop/board_rgb")
async def api_teleop_board_rgb(req: BoardRgbRequest) -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.set_board_rgb(req.index, req.r, req.g, req.b)
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/teleop/buzzer")
async def api_teleop_buzzer(req: BuzzerRequest) -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.set_buzzer(req.pattern, req.freq_hz, req.duration_ms)
    except Exception as exc:
        raise _handle_err(exc)


# ---------------------------------------------------------------------------
# Stock MasterPi Modes & LAB Calibration
# ---------------------------------------------------------------------------

@app.post("/api/stock/mode/load")
async def api_stock_mode_load(req: StockModeLoadRequest) -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.stock_mode_load(req.func_id)
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/stock/mode/start")
async def api_stock_mode_start(
    req: Optional[StockModeStartRequest] = Body(default=None),
) -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.stock_mode_start(req.params if req else {})
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/stock/mode/stop")
async def api_stock_mode_stop() -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.stock_mode_stop()
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/stock/mode/unload")
async def api_stock_mode_unload() -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.stock_mode_unload()
    except Exception as exc:
        raise _handle_err(exc)


@app.get("/api/stock/lab")
async def api_stock_lab_get() -> Dict[str, Dict[str, List[int]]]:
    t = hub.require_transport()
    try:
        return await t.stock_lab_get()
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/stock/lab/set")
async def api_stock_lab_set(req: StockLabSetRequest) -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.stock_lab_set(req.color, req.min, req.max)
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/stock/lab/save")
async def api_stock_lab_save() -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.stock_lab_save()
    except Exception as exc:
        raise _handle_err(exc)


# ---------------------------------------------------------------------------
# Programs & Multi-Sensor Missions
# ---------------------------------------------------------------------------

@app.get("/api/programs")
async def api_programs_list() -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.list_programs()
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/programs")
async def api_programs_save(req: ProgramSaveRequest) -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.save_program(req.model_dump())
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/programs/validate")
async def api_programs_validate(req: ProgramValidateRequest) -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.validate_program(req.code)
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/programs/stop")
async def api_programs_stop() -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.stop_program()
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/programs/params")
async def api_programs_update_params(
    req: Optional[ProgramStartRequest] = Body(default=None),
) -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.update_program_params(req.params if req else {})
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/programs/{program_id}/validate")
async def api_program_validate_by_id(program_id: str, req: ProgramValidateRequest) -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.validate_program(req.code)
    except Exception as exc:
        raise _handle_err(exc)


@app.post("/api/programs/{program_id}/start")
async def api_programs_start(
    program_id: str,
    req: Optional[ProgramStartRequest] = Body(default=None),
) -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.start_program(program_id, req.params if req else {})
    except Exception as exc:
        raise _handle_err(exc)


@app.delete("/api/programs/{program_id}")
async def api_programs_delete(program_id: str) -> Dict[str, Any]:
    t = hub.require_transport()
    try:
        return await t.delete_program(program_id)
    except Exception as exc:
        raise _handle_err(exc)


# ---------------------------------------------------------------------------
# Video Stream & Snapshot Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/video/stream")
async def api_video_stream() -> StreamingResponse:
    t = hub.require_transport()
    return StreamingResponse(
        t.stream_mjpeg(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Connection": "close",
        },
    )


@app.get("/api/video/snapshot")
async def api_video_snapshot() -> Response:
    t = hub.require_transport()
    try:
        jpeg = await t.get_snapshot_jpeg()
        return Response(
            content=jpeg,
            media_type="image/jpeg",
            headers={"Cache-Control": "no-cache"},
        )
    except Exception as exc:
        raise _handle_err(exc)


# ---------------------------------------------------------------------------
# Live Telemetry & Log WebSocket (/ws)
# ---------------------------------------------------------------------------

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    hub.ws_clients.add(ws)
    try:
        # Send immediate initial status + recent log replay
        status = await hub.get_status()
        await ws.send_text(json.dumps({"type": "status", "data": status}))
        for entry in list(hub.log_history)[-30:]:
            await ws.send_text(json.dumps({"type": "log", "data": entry}))

        # Keep socket alive and respond to optional client pings
        while True:
            msg = await ws.receive_text()
            if msg == "ping":
                await ws.send_text(json.dumps({"type": "pong", "ts": time.time()}))
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        hub.ws_clients.discard(ws)


# ---------------------------------------------------------------------------
# Built Frontend Static File Hosting (SPA fallback)
# ---------------------------------------------------------------------------

@app.get("/{full_path:path}")
async def serve_spa(full_path: str) -> Response:
    if full_path.startswith("api/") or full_path == "api" or full_path == "ws":
        raise HTTPException(status_code=404, detail="API endpoint not found")

    if WEB_DIST_DIR.is_dir():
        target = (WEB_DIST_DIR / full_path).resolve()
        dist_root = WEB_DIST_DIR.resolve()
        if full_path and str(target).startswith(str(dist_root)) and target.is_file():
            return FileResponse(target)
        index_file = dist_root / "index.html"
        if index_file.is_file():
            return FileResponse(index_file)

    return JSONResponse(
        {
            "service": "MasterPi Studio Hub Server",
            "status": "running",
            "frontend_built": False,
            "hint": "Build the frontend in /home/antigravity/masterpi-studio/web or run Vite dev server.",
        }
    )
