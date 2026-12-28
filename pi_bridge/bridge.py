"""FastAPI Companion Bridge Server for Hiwonder MasterPi (default port 9040).

Coexists cleanly with stock MasterPi RPCServer (:9030) and MjpgServer (:8080):
- Sends `UnloadFunc` to `127.0.0.1:9030` before starting custom programs on real Pi hardware.
- Streams annotated MJPEG video at `/stream` and 10 Hz live telemetry + logs over `/ws/telemetry`.
- Runs identically in Simulator mode (`--mode simulator`) or on RPi 4B / RPi 5 (`--mode auto`).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
import urllib.request
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional

from fastapi import Body, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from . import __version__
from .hal import MasterPiHAL, create_hal
from .program_runner import ProgramRunner, validate_program_code


# ---------------------------------------------------------------------------
# Stock MasterPi RPC Handover Helper (127.0.0.1:9030)
# ---------------------------------------------------------------------------

def unload_stock_rpc(host: str = "127.0.0.1", port: int = 9030, timeout: float = 0.8) -> bool:
    """Ask stock MasterPi RPCServer to stop & unload its active Function cleanly.

    Returns True if stock RPC responded, False if not running / unreachable.
    """
    url = f"http://{host}:{port}/"
    payload = json.dumps({
        "jsonrpc": "2.0",
        "id": int(time.time() * 1000),
        "method": "UnloadFunc",
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "X-JSON-RPC": "UnloadFunc",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------

class VelocityRequest(BaseModel):
    vx: float = 0.0
    vy: float = 0.0
    omega: float = 0.0
    speed: int = Field(default=60, ge=0, le=100)


class MotorsRequest(BaseModel):
    m1: int = 0
    m2: int = 0
    m3: int = 0
    m4: int = 0


class ArmServosRequest(BaseModel):
    duration_ms: int = Field(default=300, ge=20, le=5000)
    servos: Dict[str, float]


class ArmIKRequest(BaseModel):
    x: float = 0.0
    y: float = 12.0
    z: float = 12.0
    pitch: float = 0.0
    pitch_min: float = -90.0
    pitch_max: float = 90.0
    duration_ms: int = Field(default=500, ge=50, le=5000)


class SonarRgbRequest(BaseModel):
    r: int = Field(default=0, ge=0, le=255)
    g: int = Field(default=0, ge=0, le=255)
    b: int = Field(default=0, ge=0, le=255)


class BoardRgbRequest(BaseModel):
    index: int = Field(default=-1, ge=-1, le=1)
    r: int = Field(default=0, ge=0, le=255)
    g: int = Field(default=0, ge=0, le=255)
    b: int = Field(default=0, ge=0, le=255)


class BuzzerRequest(BaseModel):
    pattern: str = "beep"
    freq_hz: int = Field(default=1900, ge=100, le=8000)
    duration_ms: int = Field(default=150, ge=30, le=3000)


class MotorSongRequest(BaseModel):
    song_id: int = Field(default=4, ge=0, le=7)
    loop: bool = False


class SaveProgramRequest(BaseModel):
    id: str
    name: str
    description: str = ""
    code: str
    default_params: Dict[str, Any] = Field(default_factory=dict)


class ValidateProgramRequest(BaseModel):
    code: str


class StartProgramRequest(BaseModel):
    params: Dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# FastAPI App Factory
# ---------------------------------------------------------------------------

def create_bridge_app(
    hal: Optional[MasterPiHAL] = None,
    runner: Optional[ProgramRunner] = None,
    hal_mode: str = "auto",
    stock_rpc_host: str = "127.0.0.1",
    stock_rpc_port: int = 9030,
) -> FastAPI:
    """Create the MasterPi Companion Bridge FastAPI application (port 9040)."""
    _hal = hal if hal is not None else create_hal(mode=hal_mode)
    _runner = runner if runner is not None else ProgramRunner(_hal)
    _owns_hal = hal is None
    from .audio_slots import AudioSlotStore
    from .motor_synth import MotorSynth
    from .teach_grasp import TeachGraspController

    _audio_slots = AudioSlotStore()
    _motor_synth = MotorSynth(enabled=(_hal.mode != "simulator"))
    _calib_ctrl: Optional[TeachGraspController] = None

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            _motor_synth.stop()
            if _calib_ctrl is not None:
                _calib_ctrl.stop("shutdown")
            _runner.stop_program(reason="shutdown")
            if _owns_hal:
                _hal.close()

    app = FastAPI(
        title="MasterPi Studio Companion Bridge",
        version=__version__,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Expose instances for programmatic access & tests
    app.state.hal = _hal
    app.state.runner = _runner
    app.state.motor_synth = _motor_synth

    def _handover_if_real_pi() -> None:
        if _hal.mode != "simulator":
            unloaded = unload_stock_rpc(stock_rpc_host, stock_rpc_port)
            if unloaded:
                _runner._emit_log("Stock RPC UnloadFunc succeeded (conflict-free handover).")

    _calib_ctrl = TeachGraspController(_hal, runner=_runner, handover_cb=_handover_if_real_pi)
    app.state.calib_ctrl = _calib_ctrl

    # -- Health & Telemetry -------------------------------------------------

    @app.get("/api/health")
    async def get_health() -> Dict[str, Any]:
        status = _runner.get_status()
        out: Dict[str, Any] = {
            "ok": True,
            "service": "masterpi-bridge",
            "version": __version__,
            "hal_mode": _hal.mode,
            "active_program": status["active_program"],
        }
        if hasattr(_hal, "get_diagnostics"):
            out["diag"] = _hal.get_diagnostics()  # type: ignore[attr-defined]
        return out

    @app.get("/api/telemetry")
    async def get_telemetry() -> Dict[str, Any]:
        return _runner.get_telemetry_snapshot()

    @app.get("/api/logs")
    async def get_logs(limit: int = 50) -> Dict[str, Any]:
        return {"logs": _runner.get_logs(limit=limit)}

    @app.websocket("/ws/telemetry")
    async def ws_telemetry(websocket: WebSocket) -> None:
        await websocket.accept()
        loop = asyncio.get_running_loop()
        log_queue: asyncio.Queue[Dict[str, Any]] = asyncio.Queue(maxsize=100)

        def _on_log(entry: Dict[str, Any]) -> None:
            def _enqueue() -> None:
                if log_queue.full():
                    try:
                        log_queue.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                try:
                    log_queue.put_nowait(entry)
                except asyncio.QueueFull:
                    pass
            loop.call_soon_threadsafe(_enqueue)

        _runner.subscribe_logs(_on_log)
        try:
            # Send recent buffered logs on initial connect
            for recent in _runner.get_logs(limit=10):
                await websocket.send_json(recent)

            while True:
                # Drain any queued log events immediately
                while not log_queue.empty():
                    ev = log_queue.get_nowait()
                    await websocket.send_json(ev)
                # Push 10 Hz TelemetrySnapshot
                await websocket.send_json(_runner.get_telemetry_snapshot())
                await asyncio.sleep(0.1)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            _runner.unsubscribe_logs(_on_log)

    # -- Video Stream & Snapshot --------------------------------------------

    @app.get("/stream")
    async def video_stream() -> StreamingResponse:
        async def _frame_generator():
            loop = asyncio.get_running_loop()
            while True:
                jpeg = await loop.run_in_executor(None, _runner.get_stream_jpeg, 80)
                if jpeg:
                    yield (
                        b"--frame\r\n"
                        b"Content-Type: image/jpeg\r\n"
                        b"Content-Length: " + str(len(jpeg)).encode("ascii") + b"\r\n\r\n"
                        + jpeg + b"\r\n"
                    )
                await asyncio.sleep(0.066)  # ~15 FPS

        return StreamingResponse(
            _frame_generator(),
            media_type="multipart/x-mixed-replace; boundary=frame",
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
        )

    @app.get("/raw_stream")
    async def video_raw_stream() -> StreamingResponse:
        import io as _io

        def _grab_raw() -> bytes:
            fr = _hal.get_frame()
            if fr is None:
                return b""
            buf = _io.BytesIO()
            fr.convert("RGB").save(buf, format="JPEG", quality=82)
            return buf.getvalue()

        async def _raw_gen():
            loop = asyncio.get_running_loop()
            while True:
                jpeg = await loop.run_in_executor(None, _grab_raw)
                if jpeg:
                    yield (
                        b"--frame\r\n"
                        b"Content-Type: image/jpeg\r\n"
                        b"Content-Length: " + str(len(jpeg)).encode("ascii") + b"\r\n\r\n"
                        + jpeg + b"\r\n"
                    )
                await asyncio.sleep(0.05)

        return StreamingResponse(
            _raw_gen(),
            media_type="multipart/x-mixed-replace; boundary=frame",
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
        )

    @app.get("/snapshot")
    async def video_snapshot() -> Response:
        loop = asyncio.get_running_loop()
        jpeg = await loop.run_in_executor(None, _runner.get_stream_jpeg, 85)
        return Response(content=jpeg, media_type="image/jpeg")

    # -- Safety & E-Stop ----------------------------------------------------

    @app.post("/api/estop")
    async def post_estop() -> Dict[str, Any]:
        _motor_synth.stop()
        _calib_ctrl.handle_estop()
        _runner.handle_estop()
        return {"ok": True, "estop": True}

    @app.post("/api/estop/clear")
    async def post_estop_clear() -> Dict[str, Any]:
        _hal.clear_estop()
        _runner._emit_log("E-Stop cleared.")
        return {"ok": True, "estop": False}

    # -- Direct Actuators (Chassis, Arm, LEDs, Buzzer) ----------------------

    @app.post("/api/chassis/velocity")
    async def post_chassis_velocity(req: VelocityRequest) -> Dict[str, Any]:
        _motor_synth.stop()
        ok = _hal.set_velocity(req.vx, req.vy, req.omega, req.speed)
        if not ok and _hal.estop:
            raise HTTPException(status_code=423, detail="Emergency Stop is active")
        return {"ok": ok, "motors": _hal.get_motors()}

    @app.post("/api/chassis/motors")
    async def post_chassis_motors(req: MotorsRequest) -> Dict[str, Any]:
        _motor_synth.stop()
        ok = _hal.set_motors(req.m1, req.m2, req.m3, req.m4)
        if not ok and _hal.estop:
            raise HTTPException(status_code=423, detail="Emergency Stop is active")
        return {"ok": ok, "motors": _hal.get_motors()}

    @app.post("/api/arm/servos")
    async def post_arm_servos(req: ArmServosRequest) -> Dict[str, Any]:
        ok = _hal.set_pwm_servos(req.servos, duration_ms=req.duration_ms)
        if not ok and _hal.estop:
            raise HTTPException(status_code=423, detail="Emergency Stop is active")
        return {"ok": ok, "servos": _hal.get_servos()}

    @app.post("/api/arm/home")
    async def post_arm_home() -> Dict[str, Any]:
        ok = _hal.home_arm(duration_ms=1000)
        if not ok and _hal.estop:
            raise HTTPException(status_code=423, detail="Emergency Stop is active")
        return {"ok": ok, "servos": _hal.get_servos()}

    @app.post("/api/arm/ik")
    async def post_arm_ik(req: ArmIKRequest) -> Dict[str, Any]:
        ok = _hal.move_arm_ik(req.x, req.y, req.z, req.pitch, req.pitch_min, req.pitch_max, req.duration_ms)
        if not ok and _hal.estop:
            raise HTTPException(status_code=423, detail="Emergency Stop is active")
        return {"ok": ok, "servos": _hal.get_servos()}

    @app.post("/api/sonar/rgb")
    async def post_sonar_rgb(req: SonarRgbRequest) -> Dict[str, Any]:
        _hal.set_sonar_rgb(req.r, req.g, req.b)
        return {"ok": True, "sonar_rgb": [req.r, req.g, req.b]}

    @app.post("/api/board/rgb")
    async def post_board_rgb(req: BoardRgbRequest) -> Dict[str, Any]:
        _hal.set_board_rgb(req.index, req.r, req.g, req.b)
        return {"ok": True, "index": req.index, "rgb": [req.r, req.g, req.b]}

    @app.post("/api/buzzer")
    async def post_buzzer(req: BuzzerRequest) -> Dict[str, Any]:
        _hal.set_buzzer(req.pattern, req.freq_hz, req.duration_ms)
        return {"ok": True, "pattern": req.pattern}

    @app.get("/api/motor_songs")
    async def get_motor_songs() -> Dict[str, Any]:
        return {"songs": _motor_synth.list_songs(), **_motor_synth.status()}

    @app.post("/api/motor_songs/play")
    async def post_motor_songs_play(req: MotorSongRequest) -> Dict[str, Any]:
        if _hal.estop:
            raise HTTPException(status_code=423, detail="Emergency Stop is active")
        if req.song_id > 0 and _runner.get_status().get("state") == "running":
            raise HTTPException(status_code=409, detail="追踪运行中，请先停止追踪再让麦轮唱曲")
        _handover_if_real_pi()
        try:
            st = _motor_synth.play(req.song_id, loop=req.loop)
            return {"ok": True, **st}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/motor_songs/stop")
    async def post_motor_songs_stop() -> Dict[str, Any]:
        was = _motor_synth.stop()
        return {"ok": True, "was_playing": was, **_motor_synth.status()}

    # -- Shared Server-Side Audio Slots (1..7) ------------------------------

    @app.get("/api/audio_slots")
    async def list_audio_slots() -> Dict[str, Any]:
        return {"slots": _audio_slots.list_slots()}

    @app.post("/api/audio_slots/{mask}")
    async def upload_audio_slot(mask: int, request: Request, name: str = "") -> Dict[str, Any]:
        raw_name = name or request.headers.get("X-Filename", "")
        content_type = request.headers.get("Content-Type", "")
        data = await request.body()
        try:
            info = _audio_slots.save_slot(mask, data, raw_name=raw_name, content_type=content_type)
            return {"ok": True, "slot": info}
        except OverflowError as exc:
            raise HTTPException(status_code=413, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/audio_slots/{mask}")
    async def download_audio_slot(mask: int, request: Request) -> Response:
        from .audio_slots import parse_byte_range

        found = _audio_slots.get_slot_file(mask)
        if not found:
            raise HTTPException(status_code=404, detail="Audio slot is empty")
        fpath, mime, _name = found
        size = fpath.stat().st_size
        rng_hdr = request.headers.get("Range") or request.headers.get("range") or ""
        rng = parse_byte_range(rng_hdr, size)
        if rng is not None:
            start, end = rng
            status = 206
            headers = {
                "Accept-Ranges": "bytes",
                "Content-Range": f"bytes {start}-{end}/{size}",
                "Content-Length": str(end - start + 1),
                "Cache-Control": "public, max-age=3600",
            }
        else:
            start, end = 0, max(0, size - 1)
            status = 200
            headers = {
                "Accept-Ranges": "bytes",
                "Content-Length": str(size),
                "Cache-Control": "public, max-age=3600",
            }

        def _iter_file():
            remaining = end - start + 1 if size > 0 else 0
            with open(str(fpath), "rb") as fh:
                fh.seek(start)
                while remaining > 0:
                    chunk = fh.read(min(65536, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk

        return StreamingResponse(_iter_file(), status_code=status, media_type=mime, headers=headers)

    @app.get("/api/audio_slots/{mask}/lyrics")
    async def get_audio_lyrics(mask: int) -> Dict[str, Any]:
        try:
            return _audio_slots.get_lyrics(mask)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/audio_slots/{mask}/lyrics")
    async def upload_audio_lyrics(mask: int, request: Request) -> Dict[str, Any]:
        raw_bytes = await request.body()
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            text = raw_bytes.decode("gbk", errors="ignore")
        try:
            res = _audio_slots.save_lyrics(mask, text)
            res["ok"] = True
            return res
        except OverflowError as exc:
            raise HTTPException(status_code=413, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.delete("/api/audio_slots/{mask}/lyrics")
    async def delete_audio_lyrics(mask: int) -> Dict[str, Any]:
        return {"ok": True, "deleted": _audio_slots.delete_lyrics(mask)}

    @app.get("/api/audio_slots/{mask}/cover")
    async def get_audio_cover(mask: int) -> Response:
        found = _audio_slots.get_cover_file(mask)
        if not found:
            raise HTTPException(status_code=404, detail="No cover")
        fpath, mime = found
        return Response(content=fpath.read_bytes(), media_type=mime, headers={"Cache-Control": "public, max-age=3600"})

    @app.post("/api/audio_slots/{mask}/cover")
    async def upload_audio_cover(mask: int, request: Request) -> Dict[str, Any]:
        data = await request.body()
        ct = request.headers.get("Content-Type", "")
        try:
            res = _audio_slots.save_cover(mask, data, content_type=ct)
            res["ok"] = True
            return res
        except OverflowError as exc:
            raise HTTPException(status_code=413, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/audio_slots/{mask}/meta")
    async def update_audio_meta(mask: int, request: Request) -> Dict[str, Any]:
        body = await request.json()
        try:
            res = _audio_slots.update_meta(mask, str(body.get("title") or ""), str(body.get("artist") or ""))
            res["ok"] = True
            return res
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.delete("/api/audio_slots/{mask}")
    async def delete_audio_slot(mask: int) -> Dict[str, Any]:
        if mask == 0:
            removed = _audio_slots.clear_all()
            return {"ok": True, "removed": removed}
        if mask < 1 or mask > 7:
            raise HTTPException(status_code=400, detail="Slot mask must be 0..7")
        return {"ok": True, "deleted": _audio_slots.delete_slot(mask)}

    # -- Programs & Multi-Sensor Missions -----------------------------------

    @app.get("/api/programs")
    async def list_programs() -> Dict[str, Any]:
        return {"programs": _runner.list_programs()}

    @app.post("/api/programs")
    async def save_program(req: SaveProgramRequest) -> Dict[str, Any]:
        try:
            saved = _runner.save_program(
                program_id=req.id,
                name=req.name,
                description=req.description,
                code=req.code,
                default_params=req.default_params,
            )
            return {"ok": True, "program": saved}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/programs/validate")
    async def validate_program_generic(req: ValidateProgramRequest) -> Dict[str, Any]:
        return validate_program_code(req.code)

    @app.post("/api/programs/stop")
    async def stop_program() -> Dict[str, Any]:
        was_running = _runner.stop_program(reason="user_stop")
        return {"ok": True, "was_running": was_running, **_runner.get_status()}

    @app.post("/api/programs/params")
    async def update_program_params(req: StartProgramRequest) -> Dict[str, Any]:
        updated = _runner.update_params(req.params)
        return {"ok": True, "params": updated, **_runner.get_status()}

    @app.post("/api/programs/{program_id}/validate")
    async def validate_program_by_id(program_id: str, req: ValidateProgramRequest) -> Dict[str, Any]:
        return validate_program_code(req.code)

    @app.post("/api/programs/{program_id}/start")
    async def start_program(
        program_id: str,
        req: Optional[StartProgramRequest] = Body(default=None),
    ) -> Dict[str, Any]:
        _motor_synth.stop()
        _calib_ctrl.stop("切换连续任务")
        _handover_if_real_pi()
        params = req.params if req is not None else {}
        try:
            status = _runner.start_program(program_id, params=params)
            return {"ok": True, **status}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except RuntimeError as exc:
            raise HTTPException(status_code=423, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.delete("/api/programs/{program_id}")
    async def delete_program(program_id: str) -> Dict[str, Any]:
        try:
            deleted = _runner.delete_program(program_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Custom program '{program_id}' not found")
        return {"ok": True, "deleted": program_id}

    # -- Exported Neural RL Policy Hot-Deploy -------------------------------

    @app.get("/api/policy/info")
    async def get_policy_info() -> Dict[str, Any]:
        from .policy_runtime import DEFAULT_CALIB_PATH, DEFAULT_POLICY_PATH, MLPPolicyRuntime, load_table_calibration

        calib = load_table_calibration(DEFAULT_CALIB_PATH)
        if not DEFAULT_POLICY_PATH.exists():
            return {
                "installed": False,
                "path": str(DEFAULT_POLICY_PATH),
                "calibrated": bool(calib.get("calibrated", False)),
                "calib_rmse_cm": calib.get("rmse_cm"),
            }
        try:
            pol = MLPPolicyRuntime.from_file(DEFAULT_POLICY_PATH)
            return {
                "installed": True,
                "calibrated": bool(calib.get("calibrated", False)),
                "calib_rmse_cm": calib.get("rmse_cm"),
                **pol.summary(),
            }
        except Exception as exc:
            return {"installed": False, "error": str(exc), "path": str(DEFAULT_POLICY_PATH)}

    @app.post("/api/policy/upload")
    async def upload_policy(spec: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
        from .policy_runtime import DEFAULT_POLICY_PATH, validate_policy_spec

        try:
            info = validate_policy_spec(spec)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid policy weights: {exc}")
        DEFAULT_POLICY_PATH.parent.mkdir(parents=True, exist_ok=True)
        DEFAULT_POLICY_PATH.write_text(json.dumps(spec, indent=2), encoding="utf-8")
        return {"ok": True, "path": str(DEFAULT_POLICY_PATH), **info}

    # -- Adaptive Color & White-Balance Subjective Calibration --------------

    @app.get("/api/color/profile")
    async def get_color_profile() -> Dict[str, Any]:
        from .missions import DEFAULT_COLOR_PROFILE_PATH, load_color_profiles

        return {
            "ok": True,
            "path": str(DEFAULT_COLOR_PROFILE_PATH),
            "profiles": load_color_profiles(),
        }

    @app.post("/api/color/profile")
    async def update_color_profile(payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
        from .missions import load_color_profiles, save_color_profiles

        cur = load_color_profiles()
        src = payload.get("profiles") if isinstance(payload.get("profiles"), dict) else payload
        for cname, cfg in src.items():
            if isinstance(cfg, dict) and "h_center" in cfg:
                base = dict(cur.get(cname.lower(), cur["red"]))
                base.update({
                    "h_center": float(cfg["h_center"]) % 360.0,
                    "h_tol": max(5.0, min(60.0, float(cfg.get("h_tol", base["h_tol"])))),
                    "s_min": max(0.05, min(0.95, float(cfg.get("s_min", base["s_min"])))),
                    "v_min": max(0.05, min(0.95, float(cfg.get("v_min", base["v_min"])))),
                    "awb": bool(cfg.get("awb", base.get("awb", True))),
                    "calibrated": bool(cfg.get("calibrated", True)),
                })
                cur[cname.lower()] = base
        saved = save_color_profiles(cur)
        return {"ok": True, "path": str(saved), "profiles": cur}

    @app.get("/api/color/preview.jpg")
    async def get_color_preview(color: str = "red") -> Response:
        import io as _io
        from .calibrate_color import render_color_check_overlay
        from .missions import load_color_profiles

        frame = _hal.get_frame()
        overlay, _ = render_color_check_overlay(frame, color.lower(), load_color_profiles())
        if overlay is None:
            raise HTTPException(status_code=503, detail="Camera frame unavailable")
        buf = _io.BytesIO()
        overlay.convert("RGB").save(buf, format="JPEG", quality=85)
        return Response(content=buf.getvalue(), media_type="image/jpeg")

    # -- Single-Screen Tracking & Servo Debug Console (/track) --------------

    @app.get("/track", response_class=HTMLResponse)
    async def get_track_page(theme: str = "hud") -> HTMLResponse:
        from .track_ui import render_track_html

        t = theme if theme in ("hud", "hud_blur", "workbench") else "hud"
        return HTMLResponse(content=render_track_html(pc_hub=False, theme=t))

    @app.post("/api/vision/detections")
    async def post_vision_detections(payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
        from .vision import set_external_detections

        boxes = payload.get("boxes") if isinstance(payload, dict) else []
        source = str(payload.get("source", "yolo_pc")) if isinstance(payload, dict) else "yolo_pc"
        if not isinstance(boxes, list):
            raise HTTPException(status_code=400, detail="`boxes` must be a list")
        return set_external_detections(boxes, source=source)

    @app.get("/api/vision/detections")
    async def get_vision_detections() -> Dict[str, Any]:
        from .vision import _EXT_DET

        age_s = round(max(0.0, time.time() - float(_EXT_DET.get("ts", 0.0))), 3) if _EXT_DET.get("ts") else None
        return {"source": _EXT_DET.get("source", ""), "age_s": age_s, "boxes": list(_EXT_DET.get("boxes") or [])}

    # -- 4-Step Visual Guided Wizard (/wizard & /api/wizard/*) --------------

    @app.get("/wizard", response_class=HTMLResponse)
    async def get_wizard_page() -> HTMLResponse:
        from .wizard import WIZARD_HTML

        return HTMLResponse(content=WIZARD_HTML)

    @app.post("/api/wizard/observe")
    async def wizard_observe() -> Dict[str, Any]:
        from .policy_runtime import MUJOCO_GRIP_MAX_M, MUJOCO_INIT_TCP_M, mujoco_tcp_to_servo_degs

        _handover_if_real_pi()
        _hal.stop_motors()
        degs = mujoco_tcp_to_servo_degs(
            MUJOCO_INIT_TCP_M[0],
            MUJOCO_INIT_TCP_M[1],
            MUJOCO_INIT_TCP_M[2],
            MUJOCO_GRIP_MAX_M,
            prefer_pitch_deg=-75.0,
            grip_open_deg=-65,
            grip_close_deg=4,
        )
        _hal.set_pwm_servos(degs, duration_ms=700)
        pulses = {str(sid): int(round(1500.0 - float(d) * 1000.0 / 90.0)) for sid, d in degs.items()}
        return {"ok": True, "servos": {str(k): int(v) for k, v in degs.items()}, "pulses": pulses}

    @app.get("/api/wizard/detect")
    async def wizard_detect(color: str = "red") -> Dict[str, Any]:
        from .missions import detect_color_blobs, load_color_profiles
        from .policy_runtime import load_table_calibration, pixel_to_table_cm

        frame = _hal.get_frame()
        blobs = detect_color_blobs(frame, colors=[color.lower()], min_pixels=10, profiles=load_color_profiles())
        if not blobs:
            return {"ok": True, "found": False, "color": color.lower()}
        b = blobs[0]
        calib = load_table_calibration()
        tx, ty = pixel_to_table_cm(b["cx"], b["cy"], calib=calib)
        return {
            "ok": True,
            "found": True,
            "color": color.lower(),
            "cx": int(b["cx"]),
            "cy": int(b["cy"]),
            "area": int(b["area"]),
            "components": int(b.get("components", 1)),
            "awb_gains": b.get("awb_gains", [1.0, 1.0, 1.0]),
            "table_x_cm": round(float(tx), 2),
            "table_y_cm": round(float(ty), 2),
        }

    @app.post("/api/wizard/sample_color")
    async def wizard_sample_color(payload: Dict[str, Any] = Body(default={})) -> Dict[str, Any]:
        from .missions import load_color_profiles, sample_center_color_hsv, save_color_profiles

        color = str(payload.get("color", "red")).lower()
        awb = bool(payload.get("awb", True))
        frame = _hal.get_frame()
        sampled = sample_center_color_hsv(frame, box_frac=0.10, awb=awb)
        profs = load_color_profiles()
        profs[color] = sampled
        saved = save_color_profiles(profs)
        return {"ok": True, "color": color, "path": str(saved), "profiles": profs}

    @app.post("/api/wizard/calibrate_table")
    async def wizard_calibrate_table(payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
        import math as _math
        from .policy_runtime import (
            DEFAULT_CALIB_PATH,
            apply_affine_2d,
            fit_affine_2d,
            save_table_calibration,
        )

        pts = payload.get("points")
        if not isinstance(pts, list) or len(pts) < 3:
            raise HTTPException(status_code=400, detail="Need at least 3 calibration points")
        px_pts = [(float(p["px"]), float(p["py"])) for p in pts]
        tb_pts = [(float(p["x_cm"]), float(p["y_cm"])) for p in pts]
        p2t = fit_affine_2d(px_pts, tb_pts)
        t2p = fit_affine_2d(tb_pts, px_pts)
        errs = []
        for (px, py), (tx, ty) in zip(px_pts, tb_pts):
            ex, ey = apply_affine_2d(p2t, px, py)
            errs.append(_math.hypot(ex - tx, ey - ty))
        rmse = round(_math.sqrt(sum(e * e for e in errs) / float(len(errs))), 3)
        calib = {
            "calibrated": True,
            "obs_pitch": -55.0,
            "pixel_to_table": p2t,
            "table_to_pixel": t2p,
            "rmse_cm": rmse,
            "samples": pts,
        }
        saved = save_table_calibration(calib, DEFAULT_CALIB_PATH)
        return {"ok": True, "path": str(saved), "rmse_cm": rmse}

    @app.post("/api/wizard/start_pretrained")
    async def wizard_start_pretrained(payload: Dict[str, Any] = Body(default={})) -> Dict[str, Any]:
        from pathlib import Path as _Path
        from .policy_runtime import DEFAULT_POLICY_PATH, validate_policy_spec

        color = str(payload.get("color", "red")).lower()
        dry_run = bool(payload.get("dry_run", True))
        candidates = (
            _Path(__file__).resolve().parent / "pretrained_policy_arm.json",
            _Path(__file__).resolve().parent.parent / "rl_train" / "mujoco" / "pretrained" / "policy_arm_weights.json",
        )
        pretrained = next((p for p in candidates if p.exists()), None)
        if pretrained is not None:
            spec = json.loads(pretrained.read_text(encoding="utf-8"))
            info = validate_policy_spec(spec)
            DEFAULT_POLICY_PATH.parent.mkdir(parents=True, exist_ok=True)
            DEFAULT_POLICY_PATH.write_text(json.dumps(spec, indent=2), encoding="utf-8")
        elif DEFAULT_POLICY_PATH.exists():
            spec = json.loads(DEFAULT_POLICY_PATH.read_text(encoding="utf-8"))
            info = validate_policy_spec(spec)
        else:
            raise HTTPException(status_code=404, detail="No pretrained or uploaded policy weights found")

        _handover_if_real_pi()
        status = _runner.start_program(
            "rl_policy_runner",
            params={
                "target_color": color,
                "dry_run": dry_run,
                "model_path": str(DEFAULT_POLICY_PATH),
            },
        )
        return {
            "ok": True,
            "task": info.get("task"),
            "model_dims": info.get("layer_dims"),
            "dry_run": dry_run,
            **status,
        }

    # -- Mobile Teach-by-Showing Calibration & Pick-and-Lift (/calib) -------

    @app.get("/calib", response_class=HTMLResponse)
    async def get_calib_page() -> HTMLResponse:
        from .teach_grasp import CALIB_HTML

        return HTMLResponse(content=CALIB_HTML)

    @app.get("/api/calib/state")
    async def calib_get_state() -> Dict[str, Any]:
        from .teach_grasp import fit_pixel_to_joints, load_grasp_calib

        calib = load_grasp_calib()
        return {
            "ok": True,
            "hal_mode": _hal.mode,
            "estop": _hal.estop,
            "battery_v": _hal.get_battery_v(),
            "distance_cm": _hal.get_distance_cm(),
            "servos": _hal.get_servos(),
            "calib": calib,
            "fit": fit_pixel_to_joints(calib.get("points") or []),
            "runner": _calib_ctrl.get_state(),
            "program": _runner.get_status(),
        }

    @app.post("/api/calib/config")
    async def calib_update_config(payload: Dict[str, Any] = Body(default={})) -> Dict[str, Any]:
        from .teach_grasp import load_grasp_calib, save_grasp_calib

        calib = load_grasp_calib()
        if "color" in payload:
            calib["color"] = str(payload["color"]).lower()
        if "hover_offset" in payload and isinstance(payload["hover_offset"], dict):
            calib["hover_offset"] = {str(k): int(v) for k, v in payload["hover_offset"].items()}
        save_grasp_calib(calib)
        return {"ok": True, "calib": calib}

    @app.post("/api/calib/go_observe")
    async def calib_go_observe() -> Dict[str, Any]:
        from .teach_grasp import DEFAULT_OBSERVE_POSE, load_grasp_calib

        _handover_if_real_pi()
        _calib_ctrl.stop("切换俯视位")
        _hal.stop_motors()
        calib = load_grasp_calib()
        pose = {int(k): int(v) for k, v in (calib.get("observe_pose") or DEFAULT_OBSERVE_POSE).items()}
        pose[1] = int(calib.get("gripper_open_deg", -65))
        ok = _hal.set_pwm_servos(pose, duration_ms=700)
        if not ok and _hal.estop:
            raise HTTPException(status_code=423, detail="Emergency Stop is active")
        return {"ok": ok, "servos": _hal.get_servos()}

    @app.post("/api/calib/save_pose")
    async def calib_save_pose(payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
        from .teach_grasp import deg_to_pulse_for_mode, load_grasp_calib, save_grasp_calib

        which = str(payload.get("which", "")).lower()
        servos = _hal.get_servos()
        calib = load_grasp_calib()
        if which == "observe":
            calib["observe_pose"] = dict(servos)
            save_grasp_calib(calib)
            return {"ok": True, "which": which, "pose": servos}
        if which == "drop":
            calib["drop_pose"] = dict(servos)
            save_grasp_calib(calib)
            return {"ok": True, "which": which, "pose": servos}
        if which in ("drop_red", "drop_green", "drop_blue"):
            cname = which.split("_", 1)[1]
            bins = dict(calib.get("drop_bins") or {})
            bins[cname] = dict(servos)
            calib["drop_bins"] = bins
            save_grasp_calib(calib)
            return {"ok": True, "which": which, "color": cname, "pose": servos}
        if which == "grip_open":
            deg = int(servos["1"])
            calib["gripper_open_deg"] = deg
            save_grasp_calib(calib)
            return {"ok": True, "which": which, "deg": deg}
        if which == "grip_close":
            deg = int(servos["1"])
            calib["gripper_close_deg"] = deg
            save_grasp_calib(calib)
            return {"ok": True, "which": which, "deg": deg}
        if which == "zero":
            pulses = {k: deg_to_pulse_for_mode(v, _hal.mode) for k, v in servos.items()}
            calib["zero_pose_deg"] = dict(servos)
            calib["zero_pose_pulse"] = pulses
            save_grasp_calib(calib)
            return {"ok": True, "which": which, "zero_pose_deg": servos, "zero_pose_pulse": pulses}
        raise HTTPException(status_code=400, detail=f"Unknown pose key: {which}")

    @app.post("/api/calib/dump_armik")
    async def calib_dump_armik() -> Dict[str, Any]:
        from .teach_grasp import dump_arm_ik_params, load_grasp_calib, save_grasp_calib

        dumped = dump_arm_ik_params(_hal)
        calib = load_grasp_calib()
        calib["arm_ik_dump"] = dumped
        save_grasp_calib(calib)
        return {"ok": True, "arm_ik_dump": dumped}

    @app.post("/api/calib/point")
    async def calib_add_point(payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
        from .teach_grasp import fit_pixel_to_joints, load_grasp_calib, save_grasp_calib

        u = float(payload["u"])
        v = float(payload["v"])
        label = str(payload.get("label", "red")).lower()
        servos = _hal.get_servos()
        calib = load_grasp_calib()
        pts = list(calib.get("points") or [])
        pts.append({
            "u": round(u, 1),
            "v": round(v, 1),
            "label": label,
            "servos": {k: int(servos[k]) for k in ("3", "4", "5", "6")},
            "ts": round(time.time(), 1),
        })
        calib["points"] = pts
        save_grasp_calib(calib)
        return {"ok": True, "calib": calib, "fit": fit_pixel_to_joints(pts)}

    @app.delete("/api/calib/point/{index}")
    async def calib_delete_point(index: int) -> Dict[str, Any]:
        from .teach_grasp import fit_pixel_to_joints, load_grasp_calib, save_grasp_calib

        calib = load_grasp_calib()
        pts = list(calib.get("points") or [])
        if index < 0 or index >= len(pts):
            raise HTTPException(status_code=404, detail="Point index out of range")
        pts.pop(index)
        calib["points"] = pts
        save_grasp_calib(calib)
        return {"ok": True, "calib": calib, "fit": fit_pixel_to_joints(pts)}

    @app.post("/api/calib/run")
    async def calib_run_pick(payload: Dict[str, Any] = Body(default={})) -> Dict[str, Any]:
        manual_uv = None
        if "u" in payload and "v" in payload and payload["u"] is not None and payload["v"] is not None:
            manual_uv = (float(payload["u"]), float(payload["v"]))
        try:
            state = _calib_ctrl.start(
                color=payload.get("color"),
                hover_only=bool(payload.get("hover_only", False)),
                do_drop=bool(payload.get("do_drop", False)),
                manual_uv=manual_uv,
            )
            return {"ok": True, "state": state}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except RuntimeError as exc:
            raise HTTPException(status_code=423, detail=str(exc))

    @app.post("/api/calib/stop")
    async def calib_stop_pick() -> Dict[str, Any]:
        _calib_ctrl.stop("用户已停止")
        return {"ok": True, "state": _calib_ctrl.get_state()}

    @app.get("/api/calib/export")
    async def calib_export_json() -> Response:
        from .teach_grasp import load_grasp_calib

        data = json.dumps(load_grasp_calib(), indent=2, ensure_ascii=False)
        return Response(
            content=data,
            media_type="application/json",
            headers={"Content-Disposition": "attachment; filename=grasp_calibration.json"},
        )

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="MasterPi Studio Raspberry Pi Companion Bridge")
    parser.add_argument("--host", default=os.environ.get("MASTERPI_BRIDGE_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("MASTERPI_BRIDGE_PORT", "9040")))
    parser.add_argument(
        "--mode",
        default=os.environ.get("MASTERPI_HAL_MODE", "auto"),
        choices=["auto", "rpi5", "rpi4b", "simulator"],
        help="Hardware mode (auto detects RPi5 -> RPi4B -> simulator)",
    )
    args = parser.parse_args()

    import uvicorn

    app = create_bridge_app(hal_mode=args.mode)
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
