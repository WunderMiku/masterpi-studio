"""SimulatorTransport — runs pi_bridge SimulatorHAL & ProgramRunner in-process."""

from __future__ import annotations

import asyncio
import copy
import math
import time
from typing import Any, AsyncIterator, Dict, List, Optional

from pi_bridge.hal import SimulatorHAL
from pi_bridge.program_runner import ProgramRunner, validate_program_code

from .constants import (
    DEFAULT_LAB_THRESHOLDS,
    STOCK_MODE_IDS,
    clamp_int,
    clamp_lab_triplet,
    clamp_rgb,
    clamp_servos_dict,
)
from .transport import LogCallback, MasterPiTransport


class SimulatorTransport(MasterPiTransport):
    """In-process MasterPi simulator powered by `pi_bridge.hal.SimulatorHAL` and `ProgramRunner`.

    Provides out-of-the-box live simulated video, telemetry, E-Stop, teleop, arm choreography,
    all 3 multi-sensor missions, custom program execution, AND full simulation of stock
    WonderPi modes (`LoadFunc` 1..6, 9) and LAB color thresholds.
    """

    transport_name = "simulator"

    def __init__(self, log_fn: Optional[LogCallback] = None) -> None:
        super().__init__(log_fn=log_fn)
        self.host = "127.0.0.1"
        self.device_id = "MASTERPI_SIM:00000001"
        self.hw_rev = "v2"
        self.bridge_available = True
        self.heartbeat_ok = True
        self.latency_ms = 0.8

        self.hal: Optional[SimulatorHAL] = None
        self.runner: Optional[ProgramRunner] = None

        # Simulated stock WonderPi state (Modes 1..6, 9 + LAB thresholds)
        self._stock_func_id: Optional[int] = None
        self._stock_running: bool = False
        self._stock_params: Dict[str, Any] = {}
        self._stock_task: Optional[asyncio.Task[None]] = None
        self._lab_thresholds: Dict[str, Dict[str, List[int]]] = copy.deepcopy(DEFAULT_LAB_THRESHOLDS)
        self._lab_saved_thresholds: Dict[str, Dict[str, List[int]]] = copy.deepcopy(DEFAULT_LAB_THRESHOLDS)

    def _on_runner_log(self, entry: Dict[str, Any]) -> None:
        level = str(entry.get("level", "info"))
        msg = str(entry.get("msg", ""))
        self._emit_log(level, msg)

    def is_estop(self) -> bool:
        return bool(self.hal.estop) if self.hal is not None else False

    async def connect(self) -> None:
        self.hal = SimulatorHAL()
        self.runner = ProgramRunner(self.hal, tick_hz=12.0)
        self.runner.subscribe_logs(self._on_runner_log)
        self.connected = True
        self.heartbeat_ok = True
        self.latency_ms = 0.8
        self._emit_log("info", "MasterPi SimulatorHAL + ProgramRunner started in-process")

    async def disconnect(self) -> None:
        await self.arm_player.stop()
        await self._stop_stock_sim_task()
        if self.runner is not None:
            try:
                self.runner.stop_program(reason="disconnect")
                self.runner.unsubscribe_logs(self._on_runner_log)
            except Exception:
                pass
        if self.hal is not None:
            try:
                self.hal.stop_motors()
                self.hal.close()
            except Exception:
                pass
        self.connected = False
        self.heartbeat_ok = False
        self._stock_func_id = None
        self._stock_running = False
        self._emit_log("info", "Simulator disconnected")

    def _require_ready(self) -> tuple[SimulatorHAL, ProgramRunner]:
        if self.hal is None or self.runner is None or not self.connected:
            raise RuntimeError("Simulator transport is not connected")
        return self.hal, self.runner

    async def get_status(self) -> Dict[str, Any]:
        hal, runner = self._require_ready()
        snap = runner.get_telemetry_snapshot()
        if self._stock_func_id is not None and not snap.get("active_program"):
            mt = dict(snap.get("mission_telemetry") or {})
            mt.update(
                {
                    "stock_mode_id": self._stock_func_id,
                    "stock_mode_name": STOCK_MODE_IDS.get(self._stock_func_id, "Unknown"),
                    "stock_mode_running": self._stock_running,
                    "stock_mode_params": dict(self._stock_params),
                }
            )
            snap["mission_telemetry"] = mt

        return {
            "connected": self.connected,
            "transport": self.transport_name,
            "host": self.host,
            "device_id": self.device_id,
            "hw_rev": self.hw_rev,
            "bridge_available": True,
            "heartbeat_ok": True,
            "latency_ms": self.latency_ms,
            "stock_mode": {
                "func_id": self._stock_func_id,
                "running": self._stock_running,
            },
            "telemetry": snap,
        }

    # --- E-STOP ---
    async def estop(self) -> Dict[str, Any]:
        _, runner = self._require_ready()
        await self.arm_player.stop()
        await self._stop_stock_sim_task()
        self._stock_running = False
        runner.handle_estop()
        self._emit_log("warn", "E-STOP engaged: motors halted, programs & sequences stopped")
        return {"ok": True, "estop": True}

    async def clear_estop(self) -> Dict[str, Any]:
        hal, _ = self._require_ready()
        hal.clear_estop()
        self._emit_log("info", "E-STOP cleared")
        return {"ok": True, "estop": False}

    # --- Teleop ---
    async def set_chassis(self, vx: float, vy: float, omega: float, speed: int) -> Dict[str, Any]:
        hal, _ = self._require_ready()
        if hal.estop:
            raise RuntimeError("E-STOP is active; clear E-STOP first")
        ok = hal.set_velocity(vx, vy, omega, clamp_int(speed, 0, 100))
        return {"ok": ok, "motors": hal.get_motors()}

    async def set_motors(self, m1: int, m2: int, m3: int, m4: int) -> Dict[str, Any]:
        hal, _ = self._require_ready()
        if hal.estop:
            raise RuntimeError("E-STOP is active; clear E-STOP first")
        ok = hal.set_motors(
            clamp_int(m1, -100, 100),
            clamp_int(m2, -100, 100),
            clamp_int(m3, -100, 100),
            clamp_int(m4, -100, 100),
        )
        return {"ok": ok, "motors": hal.get_motors()}

    async def set_arm(self, duration_ms: int, servos: Dict[int, int]) -> Dict[str, Any]:
        hal, _ = self._require_ready()
        if hal.estop:
            raise RuntimeError("E-STOP is active; clear E-STOP first")
        clamped = clamp_servos_dict(servos)
        ok = hal.set_pwm_servos(clamped, clamp_int(duration_ms, 20, 10000))
        return {"ok": ok, "servos": hal.get_servos()}

    async def arm_home(self) -> Dict[str, Any]:
        hal, _ = self._require_ready()
        await self.arm_player.stop()
        if hal.estop:
            raise RuntimeError("E-STOP is active; clear E-STOP first")
        ok = hal.home_arm(1000)
        return {"ok": ok, "servos": hal.get_servos()}

    async def set_sonar_rgb(self, r: int, g: int, b: int) -> Dict[str, Any]:
        hal, _ = self._require_ready()
        rr, gg, bb = clamp_rgb(r, g, b)
        ok = hal.set_sonar_rgb(rr, gg, bb)
        return {"ok": ok, "sonar_rgb": [rr, gg, bb]}

    async def set_board_rgb(self, index: int, r: int, g: int, b: int) -> Dict[str, Any]:
        hal, _ = self._require_ready()
        rr, gg, bb = clamp_rgb(r, g, b)
        idx = index if index in (-1, 0, 1) else -1
        ok = hal.set_board_rgb(idx, rr, gg, bb)
        return {"ok": ok, "index": idx, "rgb": [rr, gg, bb]}

    async def set_buzzer(self, pattern: str, freq_hz: int, duration_ms: int) -> Dict[str, Any]:
        hal, _ = self._require_ready()
        ok = hal.set_buzzer(
            pattern=pattern,
            freq_hz=clamp_int(freq_hz, 100, 5000),
            duration_ms=clamp_int(duration_ms, 20, 5000),
        )
        return {"ok": ok, "pattern": pattern}

    # --- Simulated Stock MasterPi Modes (1..6, 9) ---
    async def _stop_stock_sim_task(self) -> None:
        if self._stock_task is not None and not self._stock_task.done():
            self._stock_task.cancel()
            try:
                await self._stock_task
            except asyncio.CancelledError:
                pass
        self._stock_task = None

    async def _stock_sim_loop(self, func_id: int, params: Dict[str, Any]) -> None:
        hal, _ = self._require_ready()
        t0 = time.monotonic()
        mode_name = STOCK_MODE_IDS.get(func_id, f"Mode {func_id}")
        hal.set_hud_context(f"STOCK:{mode_name}", "running")
        try:
            while self._stock_running and not hal.estop:
                elapsed = time.monotonic() - t0
                if func_id == 2:
                    # Color Recognition: gentle pan scan + LED match
                    pan = int(round(35 * math.sin(elapsed * 0.9)))
                    hal.set_pwm_servos({6: pan, 3: 55}, 150)
                    color_idx = int(elapsed / 2.0) % 3
                    rgb = [(255, 40, 40), (0, 230, 120), (40, 140, 255)][color_idx]
                    hal.set_sonar_rgb(*rgb)
                elif func_id == 3:
                    # Color Sorting: sweep arm between pickup & bin poses
                    phase = int(elapsed / 1.5) % 4
                    if phase == 0:
                        hal.set_pwm_servos({1: -45, 3: 45, 4: -55, 5: 40, 6: 0}, 350)
                    elif phase == 1:
                        hal.set_pwm_servos({1: 4}, 250)
                    elif phase == 2:
                        hal.set_pwm_servos({6: -55, 4: -70, 5: 55}, 400)
                    else:
                        hal.set_pwm_servos({1: -45, 6: 0}, 350)
                elif func_id == 4:
                    # Object Tracking: smooth pan/tilt tracking + optional wheel chase
                    pan = int(round(40 * math.sin(elapsed * 1.1)))
                    tilt = int(round(60 + 15 * math.cos(elapsed * 0.8)))
                    hal.set_pwm_servos({6: pan, 3: tilt}, 120)
                    if params.get("wheel"):
                        hal.set_velocity(0.0, 0.25, -pan / 90.0, 35)
                    else:
                        hal.stop_motors()
                elif func_id == 5:
                    # Visual Patrol: downward camera pose + steady forward patrol with gentle steer
                    hal.set_pwm_servos({3: 25, 4: -45, 5: 50, 6: 0}, 200)
                    steer = 0.25 * math.sin(elapsed * 0.7)
                    hal.set_velocity(0.0, 0.55, steer, 40)
                    hal.set_sonar_rgb(0, 220, 160)
                elif func_id == 6:
                    # Ultrasonic Obstacle Avoidance: honor threshold_cm (10..50) & speed (40..100)
                    thresh = clamp_int(params.get("threshold_cm", 30), 10, 50)
                    spd = clamp_int(params.get("speed", 40), 40, 100)
                    dist = hal.get_distance_cm()
                    if dist < thresh:
                        hal.set_sonar_rgb(255, 50, 50)
                        hal.set_velocity(0.0, 0.0, 0.7, spd)
                    else:
                        hal.set_sonar_rgb(0, 230, 140)
                        hal.set_velocity(0.0, 0.65, 0.0, spd)
                elif func_id == 9:
                    # LAB Calibration preview
                    hal.stop_motors()
                    hal.set_sonar_rgb(56, 189, 248)
                await asyncio.sleep(0.12)
        except asyncio.CancelledError:
            raise
        finally:
            if self.hal is not None:
                self.hal.stop_motors()
                self.hal.set_hud_context("IDLE", "idle")

    async def stock_mode_load(self, func_id: int) -> Dict[str, Any]:
        hal, runner = self._require_ready()
        if func_id not in STOCK_MODE_IDS:
            raise ValueError(f"Unsupported stock mode func_id: {func_id}")

        # Stop any active custom/mission program before loading a stock mode
        if runner.get_status().get("active_program"):
            runner.stop_program(reason="stock_mode_load")

        await self._stop_stock_sim_task()
        self._stock_func_id = func_id
        self._stock_running = func_id == 9
        self._stock_params = {}
        hal.set_hud_context(f"STOCK:{STOCK_MODE_IDS[func_id]}", "loaded")
        self._emit_log("info", f"[Sim] Loaded stock mode {func_id} ({STOCK_MODE_IDS[func_id]})")
        return {"ok": True, "func_id": func_id, "running": self._stock_running}

    async def stock_mode_start(self, params: Dict[str, Any]) -> Dict[str, Any]:
        hal, runner = self._require_ready()
        if hal.estop:
            raise RuntimeError("Cannot start stock mode while E-STOP is active")
        if self._stock_func_id is None:
            raise RuntimeError("No stock mode is loaded; call /api/stock/mode/load first")
        if runner.get_status().get("active_program"):
            runner.stop_program(reason="stock_mode_start")

        await self._stop_stock_sim_task()
        self._stock_params = dict(params or {})
        self._stock_running = True
        if self._stock_func_id != 1:
            self._stock_task = asyncio.create_task(
                self._stock_sim_loop(self._stock_func_id, self._stock_params)
            )
        self._emit_log(
            "info",
            f"[Sim] Started stock mode {self._stock_func_id} ({STOCK_MODE_IDS[self._stock_func_id]})",
        )
        return {"ok": True, "func_id": self._stock_func_id, "running": True}

    async def stock_mode_stop(self) -> Dict[str, Any]:
        hal, _ = self._require_ready()
        self._stock_running = False
        await self._stop_stock_sim_task()
        hal.stop_motors()
        if self._stock_func_id is not None:
            hal.set_hud_context(f"STOCK:{STOCK_MODE_IDS[self._stock_func_id]}", "stopped")
            self._emit_log("info", f"[Sim] Stopped stock mode {self._stock_func_id}")
        return {"ok": True, "func_id": self._stock_func_id, "running": False}

    async def stock_mode_unload(self) -> Dict[str, Any]:
        hal, _ = self._require_ready()
        self._stock_running = False
        await self._stop_stock_sim_task()
        hal.stop_motors()
        prev = self._stock_func_id
        self._stock_func_id = None
        self._stock_params = {}
        hal.set_hud_context("IDLE", "idle")
        if prev is not None:
            self._emit_log("info", f"[Sim] Unloaded stock mode {prev}")
        return {"ok": True, "func_id": None, "running": False}

    async def stock_lab_get(self) -> Dict[str, Dict[str, List[int]]]:
        return copy.deepcopy(self._lab_thresholds)

    async def stock_lab_set(self, color: str, min_lab: List[int], max_lab: List[int]) -> Dict[str, Any]:
        mn = clamp_lab_triplet(min_lab)
        mx = clamp_lab_triplet(max_lab)
        self._lab_thresholds[color] = {"min": mn, "max": mx}
        return {"ok": True, "color": color, "min": mn, "max": mx}

    async def stock_lab_save(self) -> Dict[str, Any]:
        self._lab_saved_thresholds = copy.deepcopy(self._lab_thresholds)
        self._emit_log("info", "[Sim] Saved LAB color thresholds")
        return {"ok": True}

    # --- Programs & Multi-Sensor Missions ---
    async def list_programs(self) -> Dict[str, Any]:
        _, runner = self._require_ready()
        return {"programs": runner.list_programs()}

    async def save_program(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        _, runner = self._require_ready()
        saved = runner.save_program(
            program_id=str(payload["id"]),
            name=str(payload.get("name", payload["id"])),
            description=str(payload.get("description", "")),
            code=str(payload["code"]),
            default_params=payload.get("default_params") or {},
        )
        return {"ok": True, "program": saved}

    async def delete_program(self, program_id: str) -> Dict[str, Any]:
        _, runner = self._require_ready()
        deleted = runner.delete_program(program_id)
        if not deleted:
            raise KeyError(f"Program '{program_id}' not found")
        return {"ok": True, "deleted": program_id}

    async def validate_program(self, code: str) -> Dict[str, Any]:
        return validate_program_code(code)

    async def start_program(self, program_id: str, params: Dict[str, Any]) -> Dict[str, Any]:
        hal, runner = self._require_ready()
        if hal.estop:
            raise RuntimeError("Cannot start program while E-STOP is active")
        # Cleanly stop any simulated stock mode first
        if self._stock_running:
            await self.stock_mode_stop()
        status = runner.start_program(program_id, params=params or {})
        return {"ok": True, **status}

    async def stop_program(self) -> Dict[str, Any]:
        _, runner = self._require_ready()
        stopped = runner.stop_program(reason="user_stop")
        return {"ok": True, "stopped": stopped}

    async def update_program_params(self, params: Dict[str, Any]) -> Dict[str, Any]:
        _, runner = self._require_ready()
        updated = runner.update_params(params or {})
        return {"ok": True, "params": updated, **runner.get_status()}

    # --- Video ---
    async def get_snapshot_jpeg(self) -> bytes:
        _, runner = self._require_ready()
        return await asyncio.to_thread(runner.get_stream_jpeg, 82)

    async def stream_mjpeg(self) -> AsyncIterator[bytes]:
        while self.connected and self.runner is not None:
            try:
                jpeg = await asyncio.to_thread(self.runner.get_stream_jpeg, 78)
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    + f"Content-Length: {len(jpeg)}\r\n\r\n".encode("ascii")
                    + jpeg
                    + b"\r\n"
                )
            except asyncio.CancelledError:
                break
            except Exception:
                await asyncio.sleep(0.15)
                continue
            await asyncio.sleep(0.08)  # ~12.5 FPS live simulator video
