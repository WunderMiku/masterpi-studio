"""Stage 1 (Plan A): MuJoCo 3D Physics Environment for MasterPi 4B Cartesian IK Grasping.

Real rigid-body contact simulation using `rl_train/mujoco/assets/masterpi_arm.xml`:
  - 500 Hz MuJoCo physics (`dt=0.002s`), 20 Hz policy control (`50ms/step`).
  - Cartesian End-Effector Delta + Gripper action space (`4-dim continuous [-1, 1]`:
    `[dx, dy, dz, grip]`) mapped through exact closed-form MasterPi 4B IK (`solve_masterpi_ik`)
    with safe table floor clamping (`z >= 1.7 cm`), just like FetchPickAndPlace / ManiSkill
    and directly deployable to real MasterPi 4B `ArmIK`!
  - True bilateral finger-pad friction contact, gravity lift hold verification (`z > 6.5cm` for 0.3s),
    staircase reward economics (`lift >> hover`), and Domain Randomization.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import gymnasium as gym
import mujoco
import numpy as np
from gymnasium import spaces

from .ik import solve_masterpi_ik

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
ARM_XML_PATH = ASSETS_DIR / "masterpi_arm.xml"

# Cartesian workspace safe bounds (meters, chassis-local)
TCP_LOW = np.array([-0.095, 0.135, 0.017], dtype=np.float64)
TCP_HIGH = np.array([0.095, 0.230, 0.135], dtype=np.float64)
INIT_TCP = np.array([0.0, 0.175, 0.115], dtype=np.float64)

GRIP_MIN_M: float = 0.007
GRIP_MAX_M: float = 0.029
MAX_TCP_DELTA_M: float = 0.014  # 1.4 cm per 50ms step (smooth & fast: crosses table in ~10 steps)


class MasterPiMuJoCoArmEnv(gym.Env):
    """MuJoCo 3D Cartesian-IK contact grasping environment for MasterPi 4B."""

    metadata = {"render_modes": ["rgb_array"], "render_fps": 20}

    def __init__(
        self,
        domain_randomization: bool = True,
        max_steps: int = 100,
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

        # Observation: 19 dims (joint state, grip, TCP xyz, block xyz, rel xyz, sonar)
        self.observation_space = spaces.Box(low=-3.0, high=3.0, shape=(19,), dtype=np.float32)
        # Action: [dx, dy, dz, grip_cmd] in [-1, 1] (Cartesian TCP delta + gripper)
        self.action_space = spaces.Box(low=-1.0, high=1.0, shape=(4,), dtype=np.float32)

        self._step_count = 0
        self._hold_steps = 0
        self._prev_block_z = 0.0155
        self._target_tcp = INIT_TCP.copy()
        self._prev_action = np.zeros(4, dtype=np.float32)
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
            blk_est = blk + self._rng.normal(0.0, 0.0025, size=3)
        else:
            blk_est = blk

        ref = np.array([0.0, 0.18, 0.08], dtype=np.float64)
        tcp_n = (tcp - ref) / 0.12
        blk_n = (blk_est - ref) / 0.12
        rel_n = np.clip((blk_est - tcp) / 0.12, -2.5, 2.5)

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
        self._prev_action = np.zeros(4, dtype=np.float32)

        # Domain Randomization on block physics & initial TCP jitter
        if self.domain_randomization:
            self.model.body_mass[self._block_bid] = self._base_block_mass * float(self._rng.uniform(0.75, 1.8))
            self.model.geom_friction[self._block_gid, 0] = self._base_block_fric[0] * float(self._rng.uniform(0.8, 1.3))
            self._joint_bias = self._rng.uniform(-0.02, 0.02, size=4)
            tcp_jitter = self._rng.uniform([-0.015, -0.012, -0.012], [0.015, 0.012, 0.012])
        else:
            self.model.body_mass[self._block_bid] = self._base_block_mass
            self.model.geom_friction[self._block_gid, 0] = self._base_block_fric[0]
            self._joint_bias = np.zeros(4, dtype=np.float64)
            tcp_jitter = np.zeros(3, dtype=np.float64)

        self._target_tcp = np.clip(INIT_TCP + tcp_jitter, TCP_LOW, TCP_HIGH)
        init_q = solve_masterpi_ik(*self._target_tcp, prefer_pitch_deg=-75.0)
        self.data.qpos[0:4] = init_q
        self.data.qpos[4] = GRIP_MAX_M
        self.data.qpos[5] = GRIP_MAX_M
        self.data.ctrl[0:4] = init_q
        self.data.ctrl[4] = GRIP_MAX_M

        # Randomize tabletop block pose in verified 100%-reachable MasterPi 4B workspace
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
        act = np.clip(np.asarray(action, dtype=np.float32).reshape(4), -1.0, 1.0)

        # Smooth Cartesian TCP delta -> exact closed-form MasterPi IK
        self._target_tcp = np.clip(
            self._target_tcp + act[0:3].astype(np.float64) * MAX_TCP_DELTA_M,
            TCP_LOW,
            TCP_HIGH,
        )
        q_cmd = solve_masterpi_ik(*self._target_tcp, prefer_pitch_deg=-75.0)
        grip_target = GRIP_MIN_M + 0.5 * (float(act[3]) + 1.0) * (GRIP_MAX_M - GRIP_MIN_M)

        self.data.ctrl[0:4] = q_cmd
        self.data.ctrl[4] = grip_target

        unstable = False
        for _ in range(self.n_substeps):
            mujoco.mj_step(self.model, self.data)
            if not (np.all(np.isfinite(self.data.qpos)) and np.all(np.isfinite(self.data.qvel))):
                unstable = True
                break

        if unstable:
            return np.zeros(19, dtype=np.float32), -5.0, True, False, {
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
        dist_xy = float(math.hypot(tcp[0] - blk[0], tcp[1] - blk[1]))
        dist_z = abs(float(tcp[2] - blk[2]))
        dist_3d = float(np.linalg.norm(tcp - blk))
        grip_q = float(self.data.qpos[4])
        left_hit, right_hit, bad_collision = self._inspect_contacts()
        bilateral_grasp = left_hit and right_hit

        blk_z = float(blk[2])
        dz_up = max(0.0, blk_z - self._prev_block_z)
        self._prev_block_z = blk_z

        # Phase-gated anti-hack staircase reward:
        #   - Hovering / tipping cube on table (no bilateral grasp): <= ~55 pts
        #   - Straddling + squeezing on table (100 steps): <= ~160 pts
        #   - Bilateral grasp + lift > 6.5cm for 5 steps (~25 steps): >= +330 pts
        # 1. Reach & align around cube center
        r_reach = 0.50 * (1.0 - math.tanh(12.0 * dist_3d))

        # 2. Approach-open -> straddle-close -> bilateral-pinch
        straddling = (dist_xy <= 0.016) and (dist_z <= 0.012)
        r_grasp = 0.0
        if not bilateral_grasp:
            if dist_3d > 0.030 and grip_q > 0.022:
                r_grasp += 0.08  # arrive with jaws wide open
            elif straddling:
                # Reward actively commanding gripper closed only once TCP is down around cube
                squeeze = float(np.clip(-float(act[3]), 0.0, 1.0))
                r_grasp += 0.65 * squeeze
                if left_hit or right_hit:
                    r_grasp += 0.25
        else:
            # Bilateral friction pinch achieved!
            r_grasp += 1.20

        # 3. True physical lifting reward (STRICTLY requires bilateral_grasp + clearance above tipped-corner 2.6cm!)
        r_lift = 0.0
        if bilateral_grasp:
            # Immediate upward-lift gradient as soon as bilateral pinch is locked
            r_lift += 0.60 * float(np.clip(float(act[2]), 0.0, 1.0))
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
        r_success = 250.0 if success else 0.0

        r_pen = -0.05 + (-1.2 if bad_collision else 0.0)
        jerk_sq = float(np.sum((act - self._prev_action) ** 2))
        r_pen -= 0.02 * jerk_sq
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
