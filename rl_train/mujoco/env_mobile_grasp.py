"""Stage 2 (Plan B): MuJoCo 3D Whole-Body Mobile Mecanum + Cartesian IK Grasping.

Real rigid-body contact simulation using `rl_train/mujoco/assets/masterpi_mobile.xml`:
  - 3-DOF holonomic planar mecanum chassis (`vx, vy, yaw_rate` with TT motor stiction deadband)
    coupled with exact closed-form Cartesian IK arm (`dx, dy, dz, grip`) -> 7-dim continuous action.
  - Heading-invariant chassis-local observation (23 dims) so policy generalizes across any
    world orientation and directly matches real MasterPi 4B camera + ultrasonic sensing.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import gymnasium as gym
import mujoco
import numpy as np
from gymnasium import spaces

from .env_arm_grasp import GRIP_MAX_M, GRIP_MIN_M, INIT_TCP, MAX_TCP_DELTA_M, TCP_HIGH, TCP_LOW
from .ik import solve_masterpi_ik

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
MOBILE_XML_PATH = ASSETS_DIR / "masterpi_mobile.xml"

MAX_CHASSIS_VEL_MPS: float = 0.26
MAX_CHASSIS_YAW_RADPS: float = 1.25
MOTOR_STICTION_DEADBAND: float = 0.18


class MasterPiMuJoCoMobileEnv(gym.Env):
    """MuJoCo 3D whole-body mecanum + Cartesian-IK arm grasping environment."""

    metadata = {"render_modes": ["rgb_array"], "render_fps": 20}

    def __init__(
        self,
        domain_randomization: bool = True,
        max_steps: int = 160,
        render_mode: Optional[str] = None,
        render_camera: str = "split",
        render_width: int = 640,
        render_height: int = 480,
    ) -> None:
        super().__init__()
        self.model = mujoco.MjModel.from_xml_path(str(MOBILE_XML_PATH))
        self.data = mujoco.MjData(self.model)

        self.domain_randomization = bool(domain_randomization)
        self.max_steps = max(30, int(max_steps))
        self.n_substeps = 25  # 20 Hz control
        self.render_mode = render_mode
        self.render_camera = render_camera
        self.render_width = int(render_width)
        self.render_height = int(render_height)
        self._renderer: Optional[Any] = None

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

        # Observation: 24 dims (chassis-local heading-invariant)
        self.observation_space = spaces.Box(low=-4.0, high=4.0, shape=(24,), dtype=np.float32)
        # Action: [vx, vy, yaw_rate, dx, dy, dz, grip] in [-1, 1]
        self.action_space = spaces.Box(low=-1.0, high=1.0, shape=(7,), dtype=np.float32)

        self._step_count = 0
        self._hold_steps = 0
        self._prev_block_z = 0.0155
        self._target_tcp = INIT_TCP.copy()
        self._prev_action = np.zeros(7, dtype=np.float32)
        self._rng = np.random.default_rng()

    def _world_to_chassis(self, pt_world: np.ndarray) -> np.ndarray:
        cx, cy, yaw = float(self.data.qpos[0]), float(self.data.qpos[1]), float(self.data.qpos[2])
        dx = float(pt_world[0]) - cx
        dy = float(pt_world[1]) - cy
        c, s = math.cos(yaw), math.sin(yaw)
        lx = c * dx - s * dy
        ly = s * dx + c * dy
        return np.array([lx, ly, float(pt_world[2])], dtype=np.float64)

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
        yaw = float(self.data.qpos[2])
        c, s = math.cos(yaw), math.sin(yaw)
        wvx, wvy, wyaw = float(self.data.qvel[0]), float(self.data.qvel[1]), float(self.data.qvel[2])
        bvx = (c * wvx - s * wvy) / MAX_CHASSIS_VEL_MPS
        bvy = (s * wvx + c * wvy) / MAX_CHASSIS_VEL_MPS
        byaw = wyaw / MAX_CHASSIS_YAW_RADPS

        q_arm = self.data.qpos[3:7] / (math.pi * 0.5)
        dq_arm = np.clip(self.data.qvel[3:7] / 5.0, -2.0, 2.0)
        grip_norm = (float(self.data.qpos[7]) - 0.018) / 0.012

        tcp_local = self._world_to_chassis(self.data.site("gripper_tcp").xpos.copy())
        blk_local = self._world_to_chassis(self.data.site("block_center").xpos.copy())
        if self.domain_randomization:
            blk_local = blk_local + self._rng.normal(0.0, 0.003, size=3)

        rel_local = np.clip((blk_local - tcp_local) / 0.25, -3.5, 3.5)
        blk_n = np.clip(blk_local / 0.40, -3.5, 3.5)
        tcp_n = np.clip((tcp_local - np.array([0.0, 0.18, 0.08])) / 0.15, -3.0, 3.0)

        raw_sonar = float(self.data.sensor("s_sonar_front").data[0])
        if raw_sonar < 0.0 or raw_sonar > 2.5:
            raw_sonar = 2.5
        sonar_n = float(np.clip((raw_sonar - 0.40) / 0.40, -1.0, 1.0))

        dist_xy = math.hypot(blk_local[0], blk_local[1])
        bearing = math.atan2(blk_local[0], max(1e-4, blk_local[1])) / math.pi

        obs = np.concatenate([
            [np.clip(bvx, -2.0, 2.0), np.clip(bvy, -2.0, 2.0), np.clip(byaw, -2.0, 2.0)],
            q_arm,
            dq_arm,
            [grip_norm],
            tcp_n,
            blk_n,
            rel_local,
            [sonar_n, float(np.clip(dist_xy / 0.60, 0.0, 3.0)), float(np.clip(bearing, -1.0, 1.0))],
        ]).astype(np.float32)
        return np.clip(np.nan_to_num(obs, nan=0.0, posinf=4.0, neginf=-4.0), -4.0, 4.0)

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
        self._prev_action = np.zeros(7, dtype=np.float32)

        if self.domain_randomization:
            self.model.body_mass[self._block_bid] = self._base_block_mass * float(self._rng.uniform(0.75, 1.8))
            self.model.geom_friction[self._block_gid, 0] = self._base_block_fric[0] * float(self._rng.uniform(0.8, 1.3))
        else:
            self.model.body_mass[self._block_bid] = self._base_block_mass
            self.model.geom_friction[self._block_gid, 0] = self._base_block_fric[0]

        self._target_tcp = INIT_TCP.copy()
        init_q = solve_masterpi_ik(*self._target_tcp, prefer_pitch_deg=-75.0)
        self.data.qpos[0:3] = [0.0, 0.0, 0.0]
        self.data.qpos[3:7] = init_q
        self.data.qpos[7] = GRIP_MAX_M
        self.data.qpos[8] = GRIP_MAX_M
        self.data.ctrl[0:3] = [0.0, 0.0, 0.0]
        self.data.ctrl[3:7] = init_q
        self.data.ctrl[7] = GRIP_MAX_M

        bx = float(self._rng.uniform(-0.22, 0.22))
        by = float(self._rng.uniform(0.24, 0.56))
        yaw = float(self._rng.uniform(-math.pi * 0.25, math.pi * 0.25))
        self.data.qpos[9:12] = [bx, by, 0.0155]
        self.data.qpos[12:16] = [math.cos(yaw * 0.5), 0.0, 0.0, math.sin(yaw * 0.5)]

        mujoco.mj_forward(self.model, self.data)
        for _ in range(15):
            mujoco.mj_step(self.model, self.data)

        self._prev_block_z = float(self.data.site("block_center").xpos[2])
        return self._get_obs(), {"is_success": False}

    def step(self, action: Any) -> Tuple[np.ndarray, float, bool, bool, Dict[str, Any]]:
        self._step_count += 1
        act = np.clip(np.asarray(action, dtype=np.float32).reshape(7), -1.0, 1.0)

        def _stiction(u: float) -> float:
            return 0.0 if abs(u) < MOTOR_STICTION_DEADBAND else u

        bvx = _stiction(float(act[0])) * MAX_CHASSIS_VEL_MPS
        bvy = _stiction(float(act[1])) * MAX_CHASSIS_VEL_MPS
        yaw_rate = _stiction(float(act[2])) * MAX_CHASSIS_YAW_RADPS

        yaw = float(self.data.qpos[2])
        c, s = math.cos(yaw), math.sin(yaw)
        wvx = c * bvx + s * bvy
        wvy = -s * bvx + c * bvy

        self._target_tcp = np.clip(
            self._target_tcp + act[3:6].astype(np.float64) * MAX_TCP_DELTA_M,
            TCP_LOW,
            TCP_HIGH,
        )
        q_cmd = solve_masterpi_ik(*self._target_tcp, prefer_pitch_deg=-75.0)
        grip_target = GRIP_MIN_M + 0.5 * (float(act[6]) + 1.0) * (GRIP_MAX_M - GRIP_MIN_M)

        self.data.ctrl[0:3] = [wvx, wvy, yaw_rate]
        self.data.ctrl[3:7] = q_cmd
        self.data.ctrl[7] = grip_target

        unstable = False
        for _ in range(self.n_substeps):
            mujoco.mj_step(self.model, self.data)
            if not (np.all(np.isfinite(self.data.qpos)) and np.all(np.isfinite(self.data.qvel))):
                unstable = True
                break

        if unstable:
            return np.zeros(24, dtype=np.float32), -5.0, True, False, {
                "is_success": False,
                "standoff_err_cm": 99.0,
                "dist_3d_cm": 99.0,
                "block_z_cm": 0.0,
                "bilateral_grasp": False,
                "bad_collision": True,
                "unstable": True,
            }

        tcp = self.data.site("gripper_tcp").xpos.copy()
        blk = self.data.site("block_center").xpos.copy()
        blk_local = self._world_to_chassis(blk)
        dist_xy = float(math.hypot(tcp[0] - blk[0], tcp[1] - blk[1]))
        dist_z = abs(float(tcp[2] - blk[2]))
        dist_3d = float(np.linalg.norm(tcp - blk))
        grip_q = float(self.data.qpos[7])
        standoff_err = float(math.hypot(blk_local[0], blk_local[1] - 0.185))
        left_hit, right_hit, bad_collision = self._inspect_contacts()
        bilateral_grasp = left_hit and right_hit

        blk_z = float(blk[2])
        dz_up = max(0.0, blk_z - self._prev_block_z)
        self._prev_block_z = blk_z

        r_approach = 0.35 * (1.0 - math.tanh(3.5 * standoff_err))
        r_reach = 0.50 * (1.0 - math.tanh(12.0 * dist_3d))
        straddling = (dist_xy <= 0.016) and (dist_z <= 0.012)
        r_grasp = 0.0
        if not bilateral_grasp:
            if dist_3d > 0.030 and grip_q > 0.022:
                r_grasp += 0.08
            elif straddling:
                squeeze = float(np.clip(-float(act[6]), 0.0, 1.0))
                r_grasp += 0.65 * squeeze
                if left_hit or right_hit:
                    r_grasp += 0.25
        else:
            r_grasp += 1.20

        r_lift = 0.0
        if bilateral_grasp:
            r_lift += 0.60 * float(np.clip(float(act[5]), 0.0, 1.0))
            if blk_z > 0.024:
                lift_frac = float(np.clip((blk_z - 0.022) / 0.055, 0.0, 1.0))
                r_lift += 14.0 * lift_frac + 100.0 * min(0.02, dz_up)
            if blk_z >= 0.065:
                self._hold_steps += 1
            else:
                self._hold_steps = max(0, self._hold_steps - 1)
        else:
            self._hold_steps = 0

        success = self._hold_steps >= 5
        r_success = 280.0 if success else 0.0
        r_pen = -0.05 + (-1.2 if bad_collision else 0.0) - 0.02 * float(np.sum((act - self._prev_action) ** 2))

        self._prev_action = act.copy()
        reward = float(r_approach + r_reach + r_grasp + r_lift + r_success + r_pen)

        terminated = bool(success)
        truncated = (not terminated) and (self._step_count >= self.max_steps)

        info = {
            "is_success": bool(success),
            "standoff_err_cm": round(standoff_err * 100.0, 2),
            "dist_3d_cm": round(dist_3d * 100.0, 2),
            "block_z_cm": round(blk_z * 100.0, 2),
            "bilateral_grasp": bool(bilateral_grasp),
            "bad_collision": bool(bad_collision),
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
