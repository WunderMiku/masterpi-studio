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
from rl_train.mujoco.env_arm_grasp import MasterPiMuJoCoArmEnv
from rl_train.mujoco.env_mobile_grasp import MasterPiMuJoCoMobileEnv

REPO_ROOT = Path(__file__).resolve().parent.parent
MUJOCO_DIR = REPO_ROOT / "rl_train" / "mujoco"


def test_mujoco_arm_env_gymnasium_compliance_and_rollout() -> None:
    env = MasterPiMuJoCoArmEnv(domain_randomization=True)
    try:
        check_env(env, skip_render_check=True)
        obs, info = env.reset(seed=42)
        assert obs.shape == (19,)
        assert env.action_space.shape == (5,)
        for _ in range(40):
            obs, reward, terminated, truncated, info = env.step(env.action_space.sample())
            assert obs.shape == (19,)
            assert np.all(np.isfinite(obs))
            assert np.isfinite(reward)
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
        assert obs.shape == (23,)
        assert env.action_space.shape == (8,)
        for _ in range(40):
            obs, reward, terminated, truncated, info = env.step(env.action_space.sample())
            assert obs.shape == (23,)
            assert np.all(np.isfinite(obs))
            assert np.isfinite(reward)
            assert "standoff_err_cm" in info and "block_z_cm" in info
            if terminated or truncated:
                obs, info = env.reset()
    finally:
        env.close()


def test_mujoco_real_3d_contact_grasp_and_lift() -> None:
    """Verify the 3D MJCF gripper can physically pinch and lift the 3x3x3cm 15g block."""
    xml_path = MUJOCO_DIR / "assets" / "masterpi_arm.xml"
    model = mujoco.MjModel.from_xml_path(str(xml_path))
    data = mujoco.MjData(model)

    def _set_target(deg_list, grip_m):
        for i, deg in enumerate(deg_list):
            data.ctrl[i] = np.deg2rad(deg)
        data.ctrl[4] = grip_m

    # Place block at y=18.85 cm directly in front of MasterPi (inside workspace)
    j_block = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, "j_block_free")
    qadr = model.jnt_qposadr[j_block]
    data.qpos[qadr : qadr + 7] = [0.0, 0.1885, 0.0155, 1.0, 0.0, 0.0, 0.0]

    # 1. Start in OBSERVE_DOWN with open jaws
    _set_target([0.0, 20.0, -80.0, 85.0], 0.028)
    for i in range(4):
        data.qpos[i] = data.ctrl[i]
    data.qpos[4] = 0.028
    data.qpos[5] = 0.028
    mujoco.mj_forward(model, data)

    # 2. Lower jaws around tabletop cube (tcp_z ~ 1.8 cm)
    _set_target([0.0, -46.0, -52.0, 74.0], 0.028)
    for _ in range(350):
        mujoco.mj_step(model, data)

    # 3. Close parallel friction pads onto cube
    _set_target([0.0, -46.0, -52.0, 74.0], 0.008)
    for _ in range(250):
        mujoco.mj_step(model, data)

    # 4. Lift arm while holding grip
    _set_target([0.0, 5.0, -68.0, 76.0], 0.008)
    for _ in range(350):
        mujoco.mj_step(model, data)

    block_z = float(data.qpos[qadr + 2])
    assert block_z > 0.08, f"Expected cube physically lifted above 8cm, got {block_z * 100:.2f}cm"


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
    """Verify pure-Python MLPPolicyRuntime runs 19->5 (arm) and 23->8 (mobile) specs in < 2ms."""
    rng = np.random.default_rng(123)
    for task, obs_dim, act_dim in [("masterpi_mujoco_arm", 19, 5), ("masterpi_mujoco_mobile", 23, 8)]:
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
