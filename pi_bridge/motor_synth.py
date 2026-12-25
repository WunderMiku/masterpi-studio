"""I2C mecanum-wheel coil synthesizer for MasterPi (register 31 on 0x7A).

Plays classic monophonic melodies safely using phase-locked I2C timing and
brownout-safe duty limits (quad <= 60, dual <= 78, solo <= 86).
Python 3.7+ compatible.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Dict, List, Optional, Tuple

_I2C_ADDR = 0x7A
_MOTOR_REG = 31

# (freq_hz, beats); freq_hz == 0 means rest.
NoteList = List[Tuple[float, float]]

MOTOR_SONGS: Dict[int, Dict[str, Any]] = {
    1: {
        "name": "小星星",
        "code": "001",
        "bpm": 118,
        "mode": "quad",
        "tr": -12,
        "duty": (60, 34),
        "notes": [
            (262, 1), (262, 1), (392, 1), (392, 1), (440, 1), (440, 1), (392, 2),
            (349, 1), (349, 1), (330, 1), (330, 1), (294, 1), (294, 1), (262, 2),
            (392, 1), (392, 1), (349, 1), (349, 1), (330, 1), (330, 1), (294, 2),
            (392, 1), (392, 1), (349, 1), (349, 1), (330, 1), (330, 1), (294, 2),
        ],
    },
    2: {
        "name": "欢乐颂",
        "code": "010",
        "bpm": 128,
        "mode": "quad",
        "tr": -12,
        "duty": (60, 36),
        "notes": [
            (330, 1), (330, 1), (349, 1), (392, 1), (392, 1), (349, 1), (330, 1), (294, 1),
            (262, 1), (262, 1), (294, 1), (330, 1), (330, 1.5), (294, 0.5), (294, 2),
            (330, 1), (330, 1), (349, 1), (392, 1), (392, 1), (349, 1), (330, 1), (294, 1),
            (262, 1), (262, 1), (294, 1), (330, 1), (294, 1.5), (262, 0.5), (262, 2),
        ],
    },
    3: {
        "name": "铃儿响叮当",
        "code": "011",
        "bpm": 152,
        "mode": "quad",
        "tr": -12,
        "duty": (60, 36),
        "notes": [
            (330, 1), (330, 1), (330, 2), (330, 1), (330, 1), (330, 2),
            (330, 1), (392, 1), (262, 1.5), (294, 0.5), (330, 4),
            (349, 1), (349, 1), (349, 1.5), (349, 0.5), (349, 1), (330, 1), (330, 1), (330, 0.5), (330, 0.5),
            (330, 1), (294, 1), (294, 1), (330, 1), (294, 2), (392, 2),
        ],
    },
    4: {
        "name": "帝国进行曲",
        "code": "100",
        "bpm": 108,
        "mode": "dual",
        "tr": -12,
        "duty": (76, 52),
        "notes": [
            (392, 1), (392, 1), (392, 1), (311, 0.75), (466, 0.25), (392, 1), (311, 0.75), (466, 0.25), (392, 2),
            (587, 1), (587, 1), (587, 1), (622, 0.75), (466, 0.25), (370, 1), (311, 0.75), (466, 0.25), (392, 2),
        ],
    },
    5: {
        "name": "生日快乐",
        "code": "101",
        "bpm": 120,
        "mode": "quad",
        "tr": -12,
        "duty": (60, 34),
        "notes": [
            (262, 0.75), (262, 0.25), (294, 1), (262, 1), (349, 1), (330, 2),
            (262, 0.75), (262, 0.25), (294, 1), (262, 1), (392, 1), (349, 2),
            (262, 0.75), (262, 0.25), (523, 1), (440, 1), (349, 1), (330, 1), (294, 2),
            (466, 0.75), (466, 0.25), (440, 1), (349, 1), (392, 1), (349, 2),
        ],
    },
    6: {
        "name": "两只老虎",
        "code": "110",
        "bpm": 132,
        "mode": "quad",
        "tr": -12,
        "duty": (60, 36),
        "notes": [
            (262, 1), (294, 1), (330, 1), (262, 1), (262, 1), (294, 1), (330, 1), (262, 1),
            (330, 1), (349, 1), (392, 2), (330, 1), (349, 1), (392, 2),
            (392, 0.5), (440, 0.5), (392, 0.5), (349, 0.5), (330, 1), (262, 1),
            (392, 0.5), (440, 0.5), (392, 0.5), (349, 0.5), (330, 1), (262, 1),
            (262, 1), (196, 1), (262, 2), (262, 1), (196, 1), (262, 2),
        ],
    },
    7: {
        "name": "超级马里奥",
        "code": "111",
        "bpm": 162,
        "mode": "solo",
        "tr": -12,
        "duty": (84, 62),
        "notes": [
            (659, 0.5), (659, 0.5), (0, 0.5), (659, 0.5), (0, 0.5), (523, 0.5), (659, 1), (784, 1), (0, 1), (392, 1), (0, 1),
            (523, 0.75), (0, 0.5), (392, 0.75), (0, 0.5), (330, 0.75), (0, 0.5), (440, 0.75), (494, 0.75), (466, 0.5), (440, 1),
            (392, 0.65), (659, 0.65), (784, 0.65), (880, 1), (698, 0.5), (784, 0.5), (0, 0.5), (659, 1), (523, 0.5), (587, 0.5), (494, 1),
        ],
    },
}


def _write_mode(bus: Any, i2c_msg: Any, mode: str, val: int) -> None:
    p = val & 0xFF
    n = (-val) & 0xFF
    if mode == "quad":
        bus.i2c_rdwr(i2c_msg.write(_I2C_ADDR, [_MOTOR_REG, n, p, n, p]))
    elif mode == "dual":
        bus.i2c_rdwr(i2c_msg.write(_I2C_ADDR, [_MOTOR_REG, n, p]))
    else:
        bus.i2c_rdwr(i2c_msg.write(_I2C_ADDR, [_MOTOR_REG, n]))


def _stop_all(bus: Any, i2c_msg: Any) -> None:
    try:
        bus.i2c_rdwr(i2c_msg.write(_I2C_ADDR, [_MOTOR_REG, 0, 0, 0, 0]))
    except Exception:
        pass


class MotorSynth:
    """Thread-safe background player for classic motor-coil melodies."""

    def __init__(self, enabled: bool = True) -> None:
        self._enabled = enabled
        self._lock = threading.Lock()
        self._stop_ev = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._song_id = 0
        self._last_error: str = ""

    def list_songs(self) -> List[Dict[str, Any]]:
        return [
            {
                "id": sid,
                "code": cfg["code"],
                "name": cfg["name"],
                "bpm": cfg["bpm"],
                "mode": cfg["mode"],
            }
            for sid, cfg in sorted(MOTOR_SONGS.items())
        ]

    def status(self) -> Dict[str, Any]:
        with self._lock:
            alive = self._thread is not None and self._thread.is_alive()
            sid = self._song_id if alive else 0
            cfg = MOTOR_SONGS.get(sid)
            return {
                "playing": alive,
                "song_id": sid,
                "name": cfg["name"] if cfg else "",
                "code": cfg["code"] if cfg else "000",
                "error": self._last_error,
            }

    def stop(self) -> bool:
        with self._lock:
            t = self._thread
            self._stop_ev.set()
            was_running = t is not None and t.is_alive()
        if t is not None and t is not threading.current_thread():
            t.join(timeout=1.2)
        with self._lock:
            self._song_id = 0
            if self._thread is t:
                self._thread = None
        return was_running

    def play(self, song_id: int, loop: bool = False) -> Dict[str, Any]:
        if song_id == 0:
            self.stop()
            return self.status()
        if song_id not in MOTOR_SONGS:
            raise ValueError(f"Unknown motor song id: {song_id}")
        self.stop()
        with self._lock:
            self._stop_ev = threading.Event()
            ev = self._stop_ev
            self._song_id = song_id
            self._last_error = ""
            t = threading.Thread(
                target=self._run_song,
                args=(song_id, loop, ev),
                name="motor-synth",
                daemon=True,
            )
            self._thread = t
            t.start()
        return self.status()

    def _run_song(self, song_id: int, loop: bool, stop_ev: threading.Event) -> None:
        cfg = MOTOR_SONGS[song_id]
        beat_s = 60.0 / float(cfg["bpm"])
        mode = str(cfg["mode"])
        scale = 2.0 ** (float(cfg["tr"]) / 12.0)
        d_start, d_end = cfg["duty"]
        gap_s = 0.020
        bus = None
        i2c_msg = None
        try:
            if self._enabled:
                from smbus2 import SMBus, i2c_msg as _i2c_msg

                bus = SMBus(1)
                i2c_msg = _i2c_msg
            while not stop_ev.is_set():
                for raw_hz, beats in cfg["notes"]:
                    if stop_ev.is_set():
                        break
                    tot = beat_s * float(beats)
                    if raw_hz <= 0:
                        if bus is not None:
                            _stop_all(bus, i2c_msg)
                        if stop_ev.wait(tot):
                            break
                        continue
                    dur = max(0.035, tot - gap_s)
                    if bus is None:
                        if stop_ev.wait(tot):
                            break
                        continue
                    freq = float(raw_hz) * scale
                    half = 0.5 / freq
                    t0 = time.perf_counter()
                    t_end = t0 + dur
                    t_next = t0
                    sign = 1
                    while t_next < t_end and not stop_ev.is_set():
                        prog = min(1.0, (t_next - t0) / dur)
                        duty = int(round(d_start + (d_end - d_start) * prog))
                        _write_mode(bus, i2c_msg, mode, duty if sign > 0 else -duty)
                        sign = -sign
                        t_next += half
                        now = time.perf_counter()
                        if now < t_next:
                            while time.perf_counter() < t_next and not stop_ev.is_set():
                                pass
                        elif now - t_next > half:
                            t_next = now
                    _stop_all(bus, i2c_msg)
                    if stop_ev.wait(gap_s):
                        break
                if not loop:
                    break
                if stop_ev.wait(0.35):
                    break
        except Exception as exc:
            with self._lock:
                self._last_error = str(exc)
        finally:
            if bus is not None:
                _stop_all(bus, i2c_msg)
                try:
                    bus.close()
                except Exception:
                    pass
            with self._lock:
                if self._stop_ev is stop_ev:
                    self._song_id = 0
                    self._thread = None
