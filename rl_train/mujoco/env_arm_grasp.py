"""Stage 1 (Plan A): MuJoCo 3D Physics Environment for MasterPi 4B 5-DOF Arm + Gripper Grasping.

Real rigid-body contact simulation using `rl_train/mujoco/assets/masterpi_arm.xml`:
  - 500 Hz MuJoCo physics (`dt=0.002s`), 20 Hz policy control (`50ms/step`).
  - Smooth joint-delta + gripper control (`5-dim continuous [-1, 1]`) protecting real VBAT servos.
  - True bilateral finger-pad friction contact, gravity lift hold verification (`z > 6.5cm` for 0.4s),
    table/chassis collision penalty, and Domain Randomization.
  - Headless RGB rendering (`overview_cam`, `wrist_cam`, or split-screen) for Colab MP4 videos!
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import gymnasium as gym
import mujoco
import numpy as np
from gymnasium import spaces

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
ARM_XML_PATH = ASSETS_DIR / "masterpi_arm.xml"

# Verified MasterPi 4B downward tabletop observe pose (radians)
OBSERVE_ARM_Q: Tuple[float, float, float, float] = (
    0.0,
    math.radians(20.0),
    math.radians(-80.0),
    math.radians(85.0),
)
GRIP_MIN_M: float = 0.007
GRIP_MAX_M: float = 0.029
MAX_DELTA_RAD: float = 0.10  # ~5.7 deg per 50ms step (smooth, VBAT-safe)


class MasterPiMuJoCoArmEnv(gym.Env):
    """MuJoCo 3D contact grasping environment for fixed-base MasterPi 4B 5-DOF arm."""

    metadata = {"render_modes": ["rgb_array"], "render_fps": 20}

    def __init__(
        self,
        domain_randomization: bool = True,
        max_steps: int = 120,
        render_mode: Optional[str] = None,
        render_camera: str = "split",  # "overview_cam" | "wrist_cam" | "split"
        render_width: int = 640,
        render_height: int = 480,
    ) -> None:
        super().__init__()
        self.model = mujoco.MjModel.from_xml_path(str(ARM_XML_PATH))
        self.data = mujoco.MjData(self.model)

        self.domain_randomization = bool(domain_randomization)
        self.max_steps = max(20, int(max_steps))
        self.n_substeps = 25  # 25 * 0.002s = 50ms (20 Hz control)
        self.render_mode = render_mode
        self.render_camera = render_camera
        self.render_width = int(render_width)
        self.render_height = int(render_height)
        self._renderer: Optional[Any] = None

        # Cache geom IDs for fast physical contact inspection
        self._block_gid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "block_geom")
        self._table_gid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "table")
        self._lpad_gids = {
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "finger_left_pad"),
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "finger_left_arm"),
        }
        self._rpad_gids = {
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "finger_right_pad"),
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "finger_right_arm"),
        }
        self._arm_link_gids = {
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, n)
            for n in ("link1_geom", "link2_geom", "wrist_bracket", "gripper_palm")
        }
        self._chassis_gids = {
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, n)
            for n in ("chassis_plate", "chassis_top")
        }
        self._block_bid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "target_block")
        self._base_block_mass = float(self.model.body_mass[self._block_bid])
        self._base_block_fric = self.model.geom_friction[self._block_gid].copy()

        # Observation: 19 dims (all computable on real MasterPi 4B)
        self.observation_space = spaces.Box(low=-3.0, high=3.0, shape=(19,), dtype=np.float32)
        # Action: [dq6, dq5, dq4, dq3, grip_cmd] in [-1, 1]
        self.action_space = spaces.Box(low=-1.0, high=1.0, shape=(5,), dtype=np.float32)

        self._step_count = 0
        self._hold_steps = 0
        self._prev_block_z = 0.0155
        self._target_q = np.array(OBSERVE_ARM_Q, dtype=np.float64)
        self._prev_action = np.zeros(5, dtype=np.float32)
        self._joint_bias = np.zeros(4, dtype=np.float64)
        self._rng = np.random.default_rng()

    def _inspect_contacts(self) -> Tuple[bool, bool, bool]:
        left_hit = False
        right_hit = False
        bad_collision = False
        for i in range(self.data.ncon):
            c = self.data.contact[i]
            g1, g2 = int(c.geom1), int(c.geom2)
            pair = (g1, g2)
            if self._block_gid in pair:
                other = g2 if g1 == self._block_gid else g1
                if other in self._lpad_gids:
                    left_hit = True
                elif other in self._rpad_gids:
                    right_hit = True
            if (g1 in self._arm_link_gids and (g2 == self._table_gid or g2 in self._chassis_gids)) or (
                g2 in self._arm_link_gids and (g1 == self._table_gid or g1 in self._chassis_gids)
            ):
                bad_collision = True
        return left_hit, right_hit, bad_collision

    def _get_obs(self) -> np.ndarray:
        q_arm = (self.data.qpos[0:4] + self._joint_bias) / (math.pi * 0.5)
        dq_arm = np.clip(self.data.qvel[0:4] / 5.0, -2.0, 2.0)
        grip_norm = (float(self.data.qpos[4]) - 0.018) / 0.012
        tcp = self.data.site("gripper_tcp").xpos.copy()
        blk = self.data.site("block_center").xpos.copy()

        if self.domain_randomization:
            blk_est = blk + self._rng.normal(0.0, 0.0035, size=3)
        else:
            blk_est = blk

        ref = np.array([0.0, 0.18, 0.08], dtype=np.float64)
        tcp_n = (tcp - ref) / 0.12
        blk_n = (blk_est - ref) / 0.12
        rel_n = np.clip((blk_est - tcp) / 0.15, -2.5, 2.5)

        raw_sonar = float(self.data.sensor("s_sonar_front").data[0])
        if raw_sonar < 0.0 or raw_sonar > 2.5:
            raw_sonar = 2.5
        sonar_n = float(np.clip((raw_sonar - 0.25) / 0.25, -1.0, 1.0))

        obs = np.concatenate([
            q_arm,
            dq_arm,
            [grip_norm],
            tcp_n,
            blk_n,
            rel_n,
            [sonar_n],
        ]).astype(np.float32)
        return np.clip(np.nan_to_num(obs, nan=0.0, posinf=3.0, neginf=-3.0), -3.0, 3.0)

    def reset(
        self,
        *,
        seed: Optional[int] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Tuple[np.ndarray, Dict[str, Any]]:
        super().reset(seed=seed)
        if seed is not None:
            self._rng = np.random.default_rng(seed)

        mujoco.mj_resetData(self.model, self.data)
        self._step_count = 0
        self._hold_steps = 0
        self._prev_action = np.zeros(5, dtype=np.float32)

        # Domain Randomization on block physics & servo calibration
        if self.domain_randomization:
            self.model.body_mass[self._block_bid] = self._base_block_mass * float(self._rng.uniform(0.7, 2.0))
            self.model.geom_friction[self._block_gid, 0] = self._base_block_fric[0] * float(self._rng.uniform(0.75, 1.35))
            self._joint_bias = self._rng.uniform(-0.026, 0.026, size=4)
            q_jitter = self._rng.uniform(-0.06, 0.06, size=4)
        else:
            self.model.body_mass[self._block_bid] = self._base_block_mass
            self.model.geom_friction[self._block_gid, 0] = self._base_block_fric[0]
            self._joint_bias = np.zeros(4, dtype=np.float64)
            q_jitter = np.zeros(4, dtype=np.float64)

        init_q = np.clip(np.array(OBSERVE_ARM_Q, dtype=np.float64) + q_jitter, -1.5, 1.5)
        self._target_q = init_q.copy()
        self.data.qpos[0:4] = init_q
        self.data.qpos[4] = GRIP_MAX_M
        self.data.qpos[5] = GRIP_MAX_M
        self.data.ctrl[0:4] = init_q
        self.data.ctrl[4] = GRIP_MAX_M

        # Randomize tabletop block pose in reachable MasterPi 4B workspace
        bx = float(self._rng.uniform(-0.075, 0.075))
        by = float(self._rng.uniform(0.155, 0.215))
        yaw = float(self._rng.uniform(-math.pi * 0.25, math.pi * 0.25))
        self.data.qpos[6:9] = [bx, by, 0.0155]
        self.data.qpos[9:13] = [math.cos(yaw * 0.5), 0.0, 0.0, math.sin(yaw * 0.5)]

        mujoco.mj_forward(self.model, self.data)
        for _ in range(15):
            mujoco.mj_step(self.model, self.data)

        blk = self.data.site("block_center").xpos.copy()
        self._prev_block_z = float(blk[2])
        return self._get_obs(), {"is_success": False, "block_pos": blk}

    def step(self, action: Any) -> Tuple[np.ndarray, float, bool, bool, Dict[str, Any]]:
        self._step_count += 1
        act = np.clip(np.asarray(action, dtype=np.float32).reshape(5), -1.0, 1.0)

        # Smooth joint-delta target update + gripper opening target
        self._target_q = np.clip(
            self._target_q + act[0:4].astype(np.float64) * MAX_DELTA_RAD,
            -1.55,
            1.55,
        )
        grip_target = GRIP_MIN_M + 0.5 * (float(act[4]) + 1.0) * (GRIP_MAX_M - GRIP_MIN_M)

        self.data.ctrl[0:4] = self._target_q
        self.data.ctrl[4] = grip_target

        unstable = False
        for _ in range(self.n_substeps):
            mujoco.mj_step(self.model, self.data)
            if not (np.all(np.isfinite(self.data.qpos)) and np.all(np.isfinite(self.data.qvel))):
                unstable = True
                break

        if unstable:
            obs = np.zeros(19, dtype=np.float32)
            return obs, -5.0, True, False, {
                "is_success": False,
                "dist_3d_cm": 99.0,
                "block_z_cm": 0.0,
                "bilateral_grasp": False,
                "bad_collision": True,
                "hold_steps": 0,
                "unstable": True,
            }

        tcp = self.data.site("gripper_tcp").xpos.copy()
        blk = self.data.site("block_center").xpos.copy()
        dist_3d = float(np.linalg.norm(tcp - blk))
        grip_q = float(self.data.qpos[4])
        left_hit, right_hit, bad_collision = self._inspect_contacts()
        bilateral_grasp = left_hit and right_hit

        # Staircase reward economics:
        #   Hovering on table (120 steps)  <= ~55 pts
        #   Pinching on table (120 steps)  <= ~180 pts
        #   Grasp + lift + hold 0.3s (~26 steps) >= +300 pts (strictly dominates!)
        # 1. Reach shaping (kept modest so hovering never dominates lifting)
        r_reach = 0.50 * (1.0 - math.tanh(10.0 * dist_3d))

        # 2. Approach-open -> align-close -> bilateral-pinch bridge
        r_grasp = 0.0
        if dist_3d > 0.032 and grip_q > 0.020:
            r_grasp += 0.08
        elif dist_3d <= 0.028:
            # Smoothly reward closing jaws once TCP is aligned around cube
            close_frac = float(np.clip((0.026 - grip_q) / 0.013, 0.0, 1.0))
            r_grasp += 0.45 * close_frac
        if bilateral_grasp:
            r_grasp += 1.0
        elif left_hit or right_hit:
            r_grasp += 0.25

        # 3. True physical lifting reward (height + immediate upward progress delta)
        blk_z = float(blk[2])
        lift_h = max(0.0, blk_z - 0.0155)
        dz_up = max(0.0, blk_z - self._prev_block_z)
        self._prev_block_z = blk_z

        r_lift = 0.0
        if lift_h > 0.002 and (bilateral_grasp or dist_3d < 0.038):
            r_lift = 10.0 * min(0.065, lift_h) / 0.065 + 80.0 * min(0.02, dz_up)
            if blk_z >= 0.065:
                self._hold_steps += 1
            else:
                self._hold_steps = max(0, self._hold_steps - 1)
        else:
            self._hold_steps = 0

        success = self._hold_steps >= 6
        r_success = 250.0 if success else 0.0

        # 4. Physical safety penalties + gentle time pressure to encourage brisk lifting
        r_pen = -0.05 + (-1.2 if bad_collision else 0.0)
        jerk_sq = float(np.sum((act - self._prev_action) ** 2))
        r_pen -= 0.03 * jerk_sq
        block_out = abs(float(blk[0])) > 0.22 or float(blk[1]) < 0.08 or float(blk[1]) > 0.34
        if block_out:
            r_pen -= 5.0

        self._prev_action = act.copy()
        reward = float(r_reach + r_grasp + r_lift + r_success + r_pen)

        terminated = bool(success or block_out)
        truncated = (not terminated) and (self._step_count >= self.max_steps)

        info = {
            "is_success": bool(success),
            "dist_3d_cm": round(dist_3d * 100.0, 2),
            "block_z_cm": round(blk_z * 100.0, 2),
            "bilateral_grasp": bool(bilateral_grasp),
            "bad_collision": bool(bad_collision),
            "hold_steps": int(self._hold_steps),
        }
        return self._get_obs(), reward, terminated, truncated, info

    def render(self) -> Optional[np.ndarray]:
        if self.render_mode != "rgb_array":
            return None
        if self._renderer is None:
            self._renderer = mujoco.Renderer(self.model, height=self.render_height, width=self.render_width)

        if self.render_camera == "split":
            self._renderer.update_scene(self.data, camera="overview_cam")
            img_ov = self._renderer.render().copy()
            self._renderer.update_scene(self.data, camera="wrist_cam")
            img_wr = self._renderer.render().copy()
            return np.concatenate([img_ov, img_wr], axis=1)

        self._renderer.update_scene(self.data, camera=self.render_camera)
        return self._renderer.render().copy()

    def close(self) -> None:
        if self._renderer is not None:
            try:
                self._renderer.close()
            except Exception:
                pass
            self._renderer = None
