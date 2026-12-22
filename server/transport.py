"""Base transport interface and shared arm keyframe choreography player."""

from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from typing import Any, AsyncIterator, Awaitable, Callable, Dict, List, Optional

from .constants import clamp_int, clamp_servos_dict

LogCallback = Callable[[str, str], None]


class ArmSequencePlayer:
    """Plays multi-keyframe 5-DOF arm choreographies over any transport."""

    def __init__(
        self,
        send_arm_fn: Callable[[int, Dict[int, int]], Awaitable[Dict[str, Any]]],
        is_estop_fn: Callable[[], bool],
        log_fn: Optional[LogCallback] = None,
    ) -> None:
        self._send_arm = send_arm_fn
        self._is_estop = is_estop_fn
        self._log = log_fn
        self._task: Optional[asyncio.Task[None]] = None
        self._running = False

    @property
    def running(self) -> bool:
        return self._running and self._task is not None and not self._task.done()

    async def start(self, keyframes: List[Dict[str, Any]], loop: bool = False) -> Dict[str, Any]:
        await self.stop()
        if not keyframes:
            raise ValueError("Keyframes list must not be empty")
        if self._is_estop():
            raise RuntimeError("Cannot play arm sequence while E-STOP is active")

        sanitized: List[Dict[str, Any]] = []
        for kf in keyframes:
            dur = clamp_int(kf.get("duration_ms", 500), 20, 10000)
            hold = clamp_int(kf.get("hold_ms", 100), 0, 30000)
            servos = clamp_servos_dict(kf.get("servos", {}))
            if not servos:
                continue
            sanitized.append({"duration_ms": dur, "hold_ms": hold, "servos": servos})

        if not sanitized:
            raise ValueError("No valid servo targets in keyframes")

        self._running = True
        self._task = asyncio.create_task(self._run_loop(sanitized, loop))
        if self._log:
            self._log("info", f"Started arm choreography ({len(sanitized)} keyframes, loop={loop})")
        return {"ok": True, "keyframes": len(sanitized), "loop": loop}

    async def stop(self) -> Dict[str, Any]:
        was_running = self.running
        self._running = False
        if self._task is not None and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        if was_running and self._log:
            self._log("info", "Stopped arm choreography")
        return {"ok": True, "stopped": was_running}

    async def _run_loop(self, keyframes: List[Dict[str, Any]], loop: bool) -> None:
        try:
            while self._running:
                for idx, kf in enumerate(keyframes):
                    if not self._running or self._is_estop():
                        return
                    await self._send_arm(kf["duration_ms"], kf["servos"])
                    wait_s = (kf["duration_ms"] + kf["hold_ms"]) / 1000.0
                    # Sleep in small slices so stop/estop cancels promptly
                    end_t = time.monotonic() + wait_s
                    while self._running and not self._is_estop():
                        rem = end_t - time.monotonic()
                        if rem <= 0:
                            break
                        await asyncio.sleep(min(0.05, rem))
                if not loop:
                    break
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if self._log:
                self._log("error", f"Arm choreography error: {exc}")
        finally:
            self._running = False


class MasterPiTransport(ABC):
    """Unified async transport interface implemented by Simulator, StockRPC, and Bridge."""

    transport_name: str = "simulator"

    def __init__(self, log_fn: Optional[LogCallback] = None) -> None:
        self._log_fn = log_fn
        self.connected: bool = False
        self.host: str = "127.0.0.1"
        self.device_id: str = "MASTERPI:00000000"
        self.hw_rev: str = "v2"
        self.bridge_available: bool = False
        self.heartbeat_ok: bool = True
        self.latency_ms: float = 0.0
        self.arm_player = ArmSequencePlayer(
            send_arm_fn=self.set_arm,
            is_estop_fn=self.is_estop,
            log_fn=self._emit_log,
        )

    def _emit_log(self, level: str, msg: str) -> None:
        if self._log_fn:
            self._log_fn(level, msg)

    @abstractmethod
    async def connect(self) -> None:
        ...

    @abstractmethod
    async def disconnect(self) -> None:
        ...

    @abstractmethod
    def is_estop(self) -> bool:
        ...

    @abstractmethod
    async def get_status(self) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def estop(self) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def clear_estop(self) -> Dict[str, Any]:
        ...

    # --- Teleop ---
    @abstractmethod
    async def set_chassis(self, vx: float, vy: float, omega: float, speed: int) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def set_motors(self, m1: int, m2: int, m3: int, m4: int) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def set_arm(self, duration_ms: int, servos: Dict[int, int]) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def arm_home(self) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def set_sonar_rgb(self, r: int, g: int, b: int) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def set_board_rgb(self, index: int, r: int, g: int, b: int) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def set_buzzer(self, pattern: str, freq_hz: int, duration_ms: int) -> Dict[str, Any]:
        ...

    # --- Stock MasterPi Modes ---
    @abstractmethod
    async def stock_mode_load(self, func_id: int) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def stock_mode_start(self, params: Dict[str, Any]) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def stock_mode_stop(self) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def stock_mode_unload(self) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def stock_lab_get(self) -> Dict[str, Dict[str, List[int]]]:
        ...

    @abstractmethod
    async def stock_lab_set(self, color: str, min_lab: List[int], max_lab: List[int]) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def stock_lab_save(self) -> Dict[str, Any]:
        ...

    # --- Programs & Multi-Sensor Missions ---
    @abstractmethod
    async def list_programs(self) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def save_program(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def delete_program(self, program_id: str) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def validate_program(self, code: str) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def start_program(self, program_id: str, params: Dict[str, Any]) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def stop_program(self) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def update_program_params(self, params: Dict[str, Any]) -> Dict[str, Any]:
        ...

    # --- Video ---
    @abstractmethod
    async def get_snapshot_jpeg(self) -> bytes:
        ...

    @abstractmethod
    def stream_mjpeg(self) -> AsyncIterator[bytes]:
        ...
