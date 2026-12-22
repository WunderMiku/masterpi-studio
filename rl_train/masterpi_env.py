"""Gymnasium Simulation Environment for MasterPi 4B Continuous Desktop Grasping (Plan A).

Shares the exact 10-dim observation builder (`build_grasp_obs`) and 2D affine tabletop
projection (`load_table_calibration`, `table_cm_to_pixel`) with `pi_bridge/policy_runtime.py`
so trained policies transfer directly to Raspberry Pi 4B with zero feature mismatch.

Features:
  - Accurate MasterPi 4B tabletop workspace: X in [-8, +8] cm, Y in [12.5, 19.5] cm, Z in [1.2, 3.2] cm.
  - Domain Randomization (camera calibration drift, pixel detection jitter, servo backlash,
    variable block size/height, occasional dropped frames) for robust Sim2Real transfer.
  - Dense distance shaping + touch bonus + grasp success reward + action smoothness penalty.
  - Multi-step adaptive grasping (up to 3 attempts if block gets nudged on the desk).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import numpy as np

from pi_bridge.policy_runtime import (
    GRASP_ACT_DIM,
    GRASP_ACT_HIGH,
    GRASP_ACT_LOW,
    GRASP_OBS_DIM,
    build_grasp_obs,
    load_table_calibration,
    table_cm_to_pixel,
)

try:
    import gymnasium as gym
    from gymnasium import spaces
except ImportError:  # pragma: no cover - lightweight fallback when gymnasium isn't installed
    gym = None  # type: ignore
    spaces = None  # type: ignore


class _BaseEnv:
    metadata: Dict[str, Any] = {"render_modes": []}


EnvBase = gym.Env if gym is not None else _BaseEnv


class MasterPiGraspEnv(EnvBase):  # type: ignore[misc]
    """Continuous tabletop visual grasping environment for Hiwonder MasterPi 4B."""

    def __init__(
        self,
        calib_path: Optional[str] = None,
        domain_randomization: bool = True,
        max_steps: int = 3,
        seed: Optional[int] = None,
    ) -> None:
        super().__init__()
        self.calib = load_table_calibration(Path(calib_path) if calib_path else None)
        self.domain_randomization = bool(domain_randomization)
        self.max_steps = max(1, int(max_steps))
        self.rng = np.random.default_rng(seed)

        self.act_low = np.array(GRASP_ACT_LOW, dtype=np.float32)
        self.act_high = np.array(GRASP_ACT_HIGH, dtype=np.float32)

        if spaces is not None:
            self.observation_space = spaces.Box(
                low=-2.0,
                high=2.0,
                shape=(GRASP_OBS_DIM,),
                dtype=np.float32,
            )
            # Normalized continuous actions in [-1, 1]^3 -> mapped to (target_x, target_y, target_z)
            self.action_space = spaces.Box(
                low=-1.0,
                high=1.0,
                shape=(GRASP_ACT_DIM,),
                dtype=np.float32,
            )

        self._step_count: int = 0
        self._block_x: float = 0.0
        self._block_y: float = 16.0
        self._block_z: float = 2.0
        self._block_size_cm: float = 3.0
        self._cam_bias_x: float = 0.0
        self._cam_bias_y: float = 0.0
        self._cam_scale: float = 1.0
        self._backlash_x: float = 0.0
        self._backlash_y: float = 0.0
        self._prev_action: np.ndarray = np.zeros(GRASP_ACT_DIM, dtype=np.float32)
        self._servo6_deg: float = 0.0

    def _action_norm_to_phys(self, action_norm: np.ndarray) -> Tuple[float, float, float]:
        a = np.clip(np.asarray(action_norm, dtype=np.float32), -1.0, 1.0)
        phys = self.act_low + 0.5 * (a + 1.0) * (self.act_high - self.act_low)
        return (float(phys[0]), float(phys[1]), float(phys[2]))

    def _observe(self) -> np.ndarray:
        # Project true tabletop block position into simulated 640x480 downward camera frame
        # Apply per-episode calibration drift (Domain Randomization)
        apparent_x = (self._block_x + self._cam_bias_x) * self._cam_scale
        apparent_y = 16.0 + (self._block_y - 16.0 + self._cam_bias_y) * self._cam_scale
        cx, cy = table_cm_to_pixel(apparent_x, apparent_y, calib=self.calib)

        if self.domain_randomization:
            cx += float(self.rng.normal(0.0, 5.5))
            cy += float(self.rng.normal(0.0, 5.5))

        in_view = (15.0 <= cx <= 625.0) and (15.0 <= cy <= 465.0)
        dropped = self.domain_randomization and (self.rng.random() < 0.03)
        if in_view and not dropped:
            # Apparent pixel area scales with block physical size and inverse distance
            dist_factor = max(0.65, min(1.35, 16.0 / max(10.0, self._block_y)))
            area = float((self._block_size_cm * 18.5 * dist_factor) ** 2)
            if self.domain_randomization:
                area *= float(self.rng.uniform(0.85, 1.15))
            blob: Optional[Dict[str, Any]] = {"cx": cx, "cy": cy, "area": area}
        else:
            blob = None

        # Simulated ultrasonic distance in front of chassis
        dist_cm = max(5.0, float(math.hypot(self._block_x, self._block_y) + self.rng.normal(0.0, 1.2)))
        obs_list = build_grasp_obs(
            blob=blob,
            frame_w=640.0,
            frame_h=480.0,
            dist_cm=dist_cm,
            servos={"6": self._servo6_deg},
            prev_action_norm=self._prev_action.tolist(),
            calib=self.calib,
        )
        return np.asarray(obs_list, dtype=np.float32)

    def reset(
        self,
        *,
        seed: Optional[int] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Tuple[np.ndarray, Dict[str, Any]]:
        if seed is not None:
            self.rng = np.random.default_rng(seed)

        self._step_count = 0
        self._prev_action = np.zeros(GRASP_ACT_DIM, dtype=np.float32)
        self._servo6_deg = 0.0

        # Sample random tabletop block pose inside reachable MasterPi 4B grasp zone
        self._block_x = float(self.rng.uniform(-7.2, 7.2))
        self._block_y = float(self.rng.uniform(13.0, 19.0))

        if self.domain_randomization:
            self._block_z = float(self.rng.uniform(1.7, 2.4))
            self._block_size_cm = float(self.rng.uniform(2.5, 3.5))
            self._cam_bias_x = float(self.rng.uniform(-0.55, 0.55))
            self._cam_bias_y = float(self.rng.uniform(-0.55, 0.55))
            self._cam_scale = float(self.rng.uniform(0.96, 1.04))
            self._backlash_x = float(self.rng.uniform(-0.35, 0.35))
            self._backlash_y = float(self.rng.uniform(-0.35, 0.35))
        else:
            self._block_z = 2.0
            self._block_size_cm = 3.0
            self._cam_bias_x = 0.0
            self._cam_bias_y = 0.0
            self._cam_scale = 1.0
            self._backlash_x = 0.0
            self._backlash_y = 0.0

        obs = self._observe()
        info = {
            "block_xyz": (round(self._block_x, 2), round(self._block_y, 2), round(self._block_z, 2)),
            "is_success": False,
        }
        return obs, info

    def step(self, action: Any) -> Tuple[np.ndarray, float, bool, bool, Dict[str, Any]]:
        self._step_count += 1
        act_norm = np.clip(np.asarray(action, dtype=np.float32).reshape(GRASP_ACT_DIM), -1.0, 1.0)
        cmd_x, cmd_y, cmd_z = self._action_norm_to_phys(act_norm)

        # Simulate real MasterPi servo backlash & slight execution noise
        if self.domain_randomization:
            exec_x = cmd_x + self._backlash_x + float(self.rng.normal(0.0, 0.22))
            exec_y = cmd_y + self._backlash_y + float(self.rng.normal(0.0, 0.22))
            exec_z = cmd_z + float(self.rng.normal(0.0, 0.12))
        else:
            exec_x, exec_y, exec_z = cmd_x, cmd_y, cmd_z

        dist_xy = math.hypot(exec_x - self._block_x, exec_y - self._block_y)
        err_z = abs(exec_z - self._block_z)

        # Smoothness penalty to protect MasterPi VBAT servos from jerky jumps
        act_delta_sq = float(np.sum((act_norm - self._prev_action) ** 2))
        self._prev_action = act_norm.copy()
        self._servo6_deg = float(max(-45.0, min(45.0, math.degrees(math.atan2(cmd_x, max(8.0, cmd_y))))))

        # Grasp physical outcome model (MasterPi gripper jaw opening ~4.5 cm, block ~3 cm)
        catch_tol_xy = max(1.05, self._block_size_cm * 0.45)
        catch_tol_z = 0.85
        touch_tol_xy = catch_tol_xy + 1.35

        caught = (dist_xy <= catch_tol_xy) and (err_z <= catch_tol_z)
        touched = (not caught) and (dist_xy <= touch_tol_xy) and (err_z <= 1.2)

        # Dense + Sparse reward
        reward = -0.60 * dist_xy - 0.45 * err_z - 0.05 * act_delta_sq
        if caught:
            reward += 10.0
        elif touched:
            reward += 2.0
            # Realistic block nudge: gripper bumps block slightly across tabletop
            ang = math.atan2(self._block_y - exec_y, self._block_x - exec_x)
            nudge = float(self.rng.uniform(0.6, 1.8))
            self._block_x = float(np.clip(self._block_x + nudge * math.cos(ang), -7.6, 7.6))
            self._block_y = float(np.clip(self._block_y + nudge * math.sin(ang), 12.8, 19.2))

        terminated = bool(caught)
        truncated = (not terminated) and (self._step_count >= self.max_steps)

        # Robot returns to downward observe pose after each non-terminal attempt
        self._servo6_deg = 0.0
        obs = self._observe()
        info = {
            "is_success": bool(caught),
            "touched": bool(touched),
            "dist_xy_cm": round(dist_xy, 3),
            "err_z_cm": round(err_z, 3),
            "cmd_xyz": (round(cmd_x, 2), round(cmd_y, 2), round(cmd_z, 2)),
            "block_xyz": (round(self._block_x, 2), round(self._block_y, 2), round(self._block_z, 2)),
        }
        return obs, float(reward), terminated, truncated, info
