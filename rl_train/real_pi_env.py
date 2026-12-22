"""Real-Robot Gymnasium Environment talking to Raspberry Pi MasterPi over :9040 Bridge.

Enables Phase-2 Hybrid Sim-to-Real Fine-Tuning:
  - Runs PyTorch / Stable-Baselines3 SAC on your PC (with NVIDIA GPU) while the physical
    MasterPi executes real tabletop grasp attempts over Wi-Fi via `http://<PI_IP>:9040`.
  - Uses the EXACT same 10-dim observation vector (`build_grasp_obs`) and 3-dim continuous
    action bounds (`[-8..8, 12.5..19.5, 1.2..3.2]` cm) as `MasterPiGraspEnv` so a sim-trained
    checkpoint can be resumed seamlessly for 20-50 real episodes!
"""

from __future__ import annotations

import io
import json
import math
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import numpy as np
from PIL import Image

from pi_bridge.missions import detect_color_blobs
from pi_bridge.policy_runtime import (
    GRASP_ACT_DIM,
    GRASP_ACT_HIGH,
    GRASP_ACT_LOW,
    GRASP_OBS_DIM,
    build_grasp_obs,
    load_table_calibration,
)

try:
    import gymnasium as gym
    from gymnasium import spaces
except ImportError:  # pragma: no cover
    gym = None  # type: ignore
    spaces = None  # type: ignore


class _BaseEnv:
    metadata: Dict[str, Any] = {"render_modes": []}


EnvBase = gym.Env if gym is not None else _BaseEnv


class RealMasterPiGraspEnv(EnvBase):  # type: ignore[misc]
    """Wi-Fi Gymnasium wrapper around Raspberry Pi `pi_bridge` (:9040) for Sim2Real fine-tuning."""

    def __init__(
        self,
        bridge_url: str = "http://10.73.110.110:9040",
        target_color: str = "red",
        obs_pitch: float = -60.0,
        calib_path: Optional[str] = None,
        max_steps: int = 2,
    ) -> None:
        super().__init__()
        self.bridge_url = bridge_url.rstrip("/")
        self.target_color = target_color.lower()
        self.obs_pitch = max(-80.0, min(-25.0, float(obs_pitch)))
        self.calib = load_table_calibration(Path(calib_path) if calib_path else None)
        self.max_steps = max(1, int(max_steps))

        self.act_low = np.array(GRASP_ACT_LOW, dtype=np.float32)
        self.act_high = np.array(GRASP_ACT_HIGH, dtype=np.float32)

        if spaces is not None:
            self.observation_space = spaces.Box(low=-2.0, high=2.0, shape=(GRASP_OBS_DIM,), dtype=np.float32)
            self.action_space = spaces.Box(low=-1.0, high=1.0, shape=(GRASP_ACT_DIM,), dtype=np.float32)

        self._step_count = 0
        self._prev_action = np.zeros(GRASP_ACT_DIM, dtype=np.float32)
        self._last_blob: Optional[Dict[str, Any]] = None

    def _http_json(self, path: str, payload: Optional[Dict[str, Any]] = None, timeout: float = 4.0) -> Dict[str, Any]:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(
            f"{self.bridge_url}{path}",
            data=data,
            headers=headers,
            method="POST" if data is not None else "GET",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw else {}

    def _get_snapshot(self) -> Image.Image:
        req = urllib.request.Request(f"{self.bridge_url}/snapshot")
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            return Image.open(io.BytesIO(resp.read())).convert("RGB")

    def _move_observe(self) -> None:
        self._http_json("/api/arm/servos", {"servos": {"1": -65}, "duration_ms": 350})
        ik_ok = False
        try:
            r = self._http_json(
                "/api/arm/ik",
                {
                    "x": 0.0,
                    "y": 7.0,
                    "z": 11.0,
                    "pitch": self.obs_pitch,
                    "pitch_min": -90.0,
                    "pitch_max": 0.0,
                    "duration_ms": 700,
                },
            )
            ik_ok = bool(r.get("ok", False))
        except Exception:
            ik_ok = False
        if not ik_ok:
            delta = round(self.obs_pitch - (-55.0))
            sh = max(-10, min(45, 20 + delta))
            self._http_json("/api/arm/servos", {"servos": {"1": -65, "3": 85, "4": -80, "5": sh, "6": 0}, "duration_ms": 700})
        time.sleep(0.85)

    def _read_obs(self) -> Tuple[np.ndarray, Optional[Dict[str, Any]]]:
        img = self._get_snapshot()
        telem = self._http_json("/api/telemetry")
        blobs = detect_color_blobs(img, colors=[self.target_color], min_pixels=10)
        top = blobs[0] if blobs else None
        obs = build_grasp_obs(
            blob=top,
            frame_w=img.size[0],
            frame_h=img.size[1],
            dist_cm=float(telem.get("ultrasonic_cm", 35.0)),
            servos=telem.get("servos"),
            prev_action_norm=self._prev_action.tolist(),
            calib=self.calib,
        )
        return (np.asarray(obs, dtype=np.float32), top)

    def reset(
        self,
        *,
        seed: Optional[int] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Tuple[np.ndarray, Dict[str, Any]]:
        self._step_count = 0
        self._prev_action = np.zeros(GRASP_ACT_DIM, dtype=np.float32)
        self._http_json("/api/programs/stop", {})
        self._move_observe()

        # Wait briefly until a target block is visible on the tabletop
        obs, blob = self._read_obs()
        wait_loops = 0
        while blob is None and wait_loops < 15:
            time.sleep(0.4)
            obs, blob = self._read_obs()
            wait_loops += 1
        self._last_blob = blob
        return obs, {"blob_found": blob is not None}

    def step(self, action: Any) -> Tuple[np.ndarray, float, bool, bool, Dict[str, Any]]:
        self._step_count += 1
        act_norm = np.clip(np.asarray(action, dtype=np.float32).reshape(GRASP_ACT_DIM), -1.0, 1.0)
        phys = self.act_low + 0.5 * (act_norm + 1.0) * (self.act_high - self.act_low)
        tx, ty, tz = float(phys[0]), float(phys[1]), float(phys[2])
        pan_deg = max(-45, min(45, round(math.degrees(math.atan2(tx, max(8.0, ty))))))

        before = self._last_blob or {"cx": 320.0, "cy": 240.0, "area": 40}

        # 1. Hover above target
        self._http_json("/api/arm/servos", {"servos": {"1": -65}, "duration_ms": 280})
        if not self._http_json(
            "/api/arm/ik",
            {"x": tx, "y": ty, "z": 8.5, "pitch": -75.0, "pitch_min": -90.0, "pitch_max": -30.0, "duration_ms": 500},
        ).get("ok", False):
            self._http_json("/api/arm/servos", {"servos": {"1": -65, "3": 82, "4": -60, "5": -10, "6": pan_deg}, "duration_ms": 500})
        time.sleep(0.58)

        # 2. Lower to tabletop grasp coordinate
        if not self._http_json(
            "/api/arm/ik",
            {"x": tx, "y": ty, "z": tz, "pitch": -90.0, "pitch_min": -90.0, "pitch_max": -45.0, "duration_ms": 540},
        ).get("ok", False):
            t = max(0.0, min(1.0, (ty - 14.0) / 3.0))
            self._http_json(
                "/api/arm/servos",
                {
                    "servos": {
                        "1": -65,
                        "3": round(78 - 3 * t),
                        "4": round(-62 + 17 * t),
                        "5": round(-28 - 14 * t),
                        "6": pan_deg,
                    },
                    "duration_ms": 540,
                },
            )
        time.sleep(0.62)

        # 3. Close gripper & lift check
        self._http_json("/api/arm/servos", {"servos": {"1": 4}, "duration_ms": 340})
        time.sleep(0.45)
        if not self._http_json(
            "/api/arm/ik",
            {"x": tx * 0.5, "y": 10.0, "z": 15.0, "pitch": -40.0, "pitch_min": -90.0, "pitch_max": 0.0, "duration_ms": 540},
        ).get("ok", False):
            self._http_json("/api/arm/servos", {"servos": {"1": 4, "3": 78, "4": -65, "5": 10, "6": pan_deg}, "duration_ms": 540})
        time.sleep(0.72)

        # 4. Evaluate visual reward in lifted view
        lift_img = self._get_snapshot()
        w, h = lift_img.size
        lift_blobs = detect_color_blobs(lift_img, colors=[self.target_color], min_pixels=10)
        top_lift = lift_blobs[0] if lift_blobs else None
        caught = (
            top_lift is not None
            and top_lift["area"] >= max(30, int(before["area"] * 0.45))
            and (w * 0.22 <= top_lift["cx"] <= w * 0.78)
        )

        reward = -1.5
        outcome = "missed"
        if caught:
            reward = 10.0
            outcome = "grasp_success"
            self._http_json("/api/buzzer", {"pattern": "victory", "freq_hz": 2600, "duration_ms": 140})
            # Release block gently back on desk
            self._http_json("/api/arm/ik", {"x": tx, "y": ty, "z": tz + 0.5, "pitch": -90.0, "pitch_min": -90.0, "pitch_max": -45.0, "duration_ms": 480})
            time.sleep(0.55)
            self._http_json("/api/arm/servos", {"servos": {"1": -65}, "duration_ms": 320})
            time.sleep(0.35)
            self._move_observe()
            obs, blob = self._read_obs()
        else:
            self._move_observe()
            obs, blob = self._read_obs()
            if blob is None:
                reward = 2.5
                outcome = "touched_block"
            else:
                shift = math.hypot(blob["cx"] - before["cx"], blob["cy"] - before["cy"])
                if shift >= 24.0:
                    reward = 2.5
                    outcome = "touched_block"

        self._prev_action = act_norm.copy()
        self._last_blob = blob
        terminated = bool(caught)
        truncated = (not terminated) and (self._step_count >= self.max_steps)
        return obs, float(reward), terminated, truncated, {
            "is_success": bool(caught),
            "outcome": outcome,
            "cmd_xyz": (round(tx, 2), round(ty, 2), round(tz, 2)),
        }
