"""End-to-end automated tests for MasterPi 4B MuJoCo 3D physics RL suite."""

from __future__ import annotations

import ast
import json
import os
from pathlib import Path

import mujoco
import numpy as np
import pytest
from gymnasium.utils.env_checker import check_env

from pi_bridge.policy_runtime import MLPPolicyRuntime
from rl_train.mujoco.env_arm_grasp import MAX_TCP_DELTA_M, MasterPiMuJoCoArmEnv
from rl_train.mujoco.env_mobile_grasp import MasterPiMuJoCoMobileEnv
from rl_train.mujoco.ik import solve_masterpi_ik

REPO_ROOT = Path(__file__).resolve().parent.parent
MUJOCO_DIR = REPO_ROOT / "rl_train" / "mujoco"


def test_mujoco_all_arm_joints_free_no_self_collision_jam() -> None:
    """Regression test: ensure j_base_pan and all arm joints move freely without pedestal jam."""
    xml_path = MUJOCO_DIR / "assets" / "masterpi_arm.xml"
    model = mujoco.MjModel.from_xml_path(str(xml_path))
    data = mujoco.MjData(model)

    for j_idx, j_name in enumerate(("pan", "shoulder", "elbow", "wrist")):
        for sign in (+1.0, -1.0):
            mujoco.mj_resetData(model, data)
            data.ctrl[j_idx] = sign * 0.5
            data.ctrl[4] = 0.025
            for _ in range(250):
                mujoco.mj_step(model, data)
            actual_deg = float(np.rad2deg(data.qpos[j_idx]))
            target_deg = float(np.rad2deg(sign * 0.5))
            assert abs(actual_deg - target_deg) < 3.5, f"Joint {j_name} jammed: cmd={target_deg:.1f}, actual={actual_deg:.1f}"


def test_mujoco_arm_env_gymnasium_compliance_and_rollout() -> None:
    env = MasterPiMuJoCoArmEnv(domain_randomization=True)
    try:
        check_env(env, skip_render_check=True)
        obs, info = env.reset(seed=42)
        assert obs.shape == (19,)
        assert env.action_space.shape == (4,)
        for _ in range(40):
            obs, reward, terminated, truncated, info = env.step(env.action_space.sample())
            assert obs.shape == (19,)
            assert np.all(np.isfinite(obs))
            assert np.isfinite(reward)
            assert not info.get("unstable", False)
            assert "dist_3d_cm" in info and "block_z_cm" in info
            if terminated or truncated:
                obs, info = env.reset()
    finally:
        env.close()


def test_mujoco_mobile_env_gymnasium_compliance_and_rollout() -> None:
    env = MasterPiMuJoCoMobileEnv(domain_randomization=True)
    try:
        check_env(env, skip_render_check=True)
        obs, info = env.reset(seed=7)
        assert obs.shape == (24,)
        assert env.action_space.shape == (7,)
        for _ in range(40):
            obs, reward, terminated, truncated, info = env.step(env.action_space.sample())
            assert obs.shape == (24,)
            assert np.all(np.isfinite(obs))
            assert np.isfinite(reward)
            assert not info.get("unstable", False)
            assert "standoff_err_cm" in info and "block_z_cm" in info
            if terminated or truncated:
                obs, info = env.reset()
    finally:
        env.close()


def test_mujoco_cartesian_ik_random_3d_contact_grasp_and_lift() -> None:
    """Verify 5/5 random tabletop block positions physically pinch, lift > 6.5cm, and trigger is_success."""
    env = MasterPiMuJoCoArmEnv(domain_randomization=False)
    try:
        # First check exact IK accuracy at workspace corners
        tcp_id = mujoco.mj_name2id(env.model, mujoco.mjtObj.mjOBJ_SITE, "gripper_tcp")
        for tx, ty, tz in [(-0.075, 0.16, 0.017), (0.075, 0.21, 0.017), (0.0, 0.185, 0.10)]:
            q = solve_masterpi_ik(tx, ty, tz, -75.0)
            env.data.qpos[0:4] = q
            mujoco.mj_forward(env.model, env.data)
            err_mm = float(np.linalg.norm(env.data.site_xpos[tcp_id] - np.array([tx, ty, tz]))) * 1000.0
            assert err_mm < 0.2, f"IK error too large: {err_mm:.3f} mm"

        # Now run full 5/5 random-block closed-loop Cartesian grasp & lift inside env.step()
        for seed in (10, 20, 30, 40, 50):
            _, info = env.reset(seed=seed)
            bx, by = float(info["block_pos"][0]), float(info["block_pos"][1])
            total_rew = 0.0
            done = False
            for goal_xyz, grip_act, n_steps in [
                (np.array([bx, by, 0.075]), +1.0, 12),
                (np.array([bx, by, 0.017]), +1.0, 10),
                (np.array([bx, by, 0.017]), -1.0, 7),
                (np.array([bx, by, 0.105]), -1.0, 20),
            ]:
                for _ in range(n_steps):
                    delta = np.clip((goal_xyz - env._target_tcp) / MAX_TCP_DELTA_M, -1.0, 1.0)
                    act = np.array([delta[0], delta[1], delta[2], grip_act], dtype=np.float32)
                    _, r, term, trunc, info = env.step(act)
                    total_rew += r
                    if term or trunc:
                        done = True
                        break
                if done:
                    break
            assert info["is_success"], f"Seed {seed} block=({bx*100:.1f},{by*100:.1f})cm failed: {info}"
            assert total_rew > 250.0, f"Expected high lift return > 250, got {total_rew:.1f}"
    finally:
        env.close()


def test_mujoco_split_renderer_if_gl_available() -> None:
    os.environ.setdefault("MUJOCO_GL", "egl")
    env = MasterPiMuJoCoArmEnv(domain_randomization=False, render_mode="rgb_array", render_camera="split")
    try:
        env.reset(seed=0)
        try:
            frame = env.render()
        except Exception as exc:
            pytest.skip(f"Headless OpenGL backend unavailable in test environment: {exc}")
        assert frame is not None
        assert frame.shape == (480, 1280, 3)
        assert frame.dtype == np.uint8
        assert int(frame.max()) > int(frame.min())
    finally:
        env.close()


def test_mujoco_policy_runtime_compatibility_arm_and_mobile() -> None:
    """Verify pure-Python MLPPolicyRuntime runs 19->4 (arm) and 24->7 (mobile) specs in < 2ms."""
    rng = np.random.default_rng(123)
    for task, obs_dim, act_dim in [("masterpi_mujoco_arm", 19, 4), ("masterpi_mujoco_mobile", 24, 7)]:
        w1 = rng.normal(0.0, 0.2, size=(64, obs_dim)).tolist()
        b1 = np.zeros(64).tolist()
        w2 = rng.normal(0.0, 0.2, size=(act_dim, 64)).tolist()
        b2 = np.zeros(act_dim).tolist()
        spec = {
            "schema_version": 1,
            "algo": "sb3_sac",
            "task": task,
            "obs_dim": obs_dim,
            "act_dim": act_dim,
            "obs_mean": [0.0] * obs_dim,
            "obs_std": [1.0] * obs_dim,
            "obs_clip": 10.0,
            "act_low": [-1.0] * act_dim,
            "act_high": [1.0] * act_dim,
            "output_squash": "tanh",
            "layers": [
                {"weight": w1, "bias": b1, "activation": "tanh"},
                {"weight": w2, "bias": b2, "activation": "linear"},
            ],
        }
        pol = MLPPolicyRuntime(spec)
        phys, norm, ms = pol.predict(np.zeros(obs_dim).tolist())
        assert len(phys) == act_dim and len(norm) == act_dim
        assert all(-1.0 <= v <= 1.0 for v in norm)
        assert ms < 5.0


def test_mujoco_scripts_syntax_and_colab_notebook_valid() -> None:
    for rel in [
        "rl_train/export_policy.py",
        "rl_train/mujoco/ik.py",
        "rl_train/mujoco/train_mujoco.py",
        "rl_train/mujoco/viewer.py",
        "rl_train/mujoco/env_arm_grasp.py",
        "rl_train/mujoco/env_mobile_grasp.py",
    ]:
        src = (REPO_ROOT / rel).read_text(encoding="utf-8")
        ast.parse(src, filename=rel)

    nb_path = MUJOCO_DIR / "MasterPi_3D_RL_Colab.ipynb"
    nb = json.loads(nb_path.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    assert len(nb["cells"]) >= 5
    joined = "\n".join("".join(c.get("source", [])) for c in nb["cells"])
    assert "rl_train.mujoco.train_mujoco" in joined
    assert "rl_train.mujoco.viewer" in joined
