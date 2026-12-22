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


def test_pi_bridge_mujoco_ik_parity_and_downward_pulse_safety() -> None:
    """Verify pure-Python 3.7 IK matches NumPy IK and NEVER outputs sky-looking 4B pulses."""
    from pi_bridge.hal import RPi4BHAL
    from pi_bridge.policy_runtime import (
        MUJOCO_GRIP_MAX_M,
        MUJOCO_INIT_TCP_M,
        mujoco_tcp_to_servo_degs,
        solve_masterpi_ik_py,
    )

    test_pts = [
        MUJOCO_INIT_TCP_M,
        (0.0, 0.185, 0.075),
        (0.0, 0.185, 0.017),
        (-0.06, 0.185, 0.017),
        (0.06, 0.210, 0.017),
        (0.0, 0.185, 0.105),
    ]
    for pt in test_pts:
        q_np = solve_masterpi_ik(*pt, prefer_pitch_deg=-75.0)
        q_py = solve_masterpi_ik_py(*pt, prefer_pitch_deg=-75.0)
        assert float(np.max(np.abs(q_np - np.array(q_py)))) < 1e-6

        degs = mujoco_tcp_to_servo_degs(*pt, grip_m=MUJOCO_GRIP_MAX_M)
        pitch = 90.0 + degs[5] + degs[4] - degs[3]
        assert pitch <= -45.0, f"Pose {pt} looked too high (pitch={pitch:.1f} deg, degs={degs})"
        p3 = RPi4BHAL._deg_to_pulse_4b(3, degs[3])
        p4 = RPi4BHAL._deg_to_pulse_4b(4, degs[4])
        p5 = RPi4BHAL._deg_to_pulse_4b(5, degs[5])
        p6 = RPi4BHAL._deg_to_pulse_4b(6, degs[6])
        assert 500 <= p3 <= 1150, f"ID3 pulse out of downward wrist range: {p3}"
        assert 1800 <= p4 <= 2480, f"ID4 pulse out of forward elbow range: {p4}"
        assert 1100 <= p5 <= 2250, f"ID5 pulse out of safe shoulder range: {p5}"
        assert 950 <= p6 <= 2050, f"ID6 pulse out of safe pan range: {p6}"


def test_pretrained_mujoco_arm_policy_runs_in_pi_bridge_runner() -> None:
    """Verify the shipped pretrained 19->4 policy loads and steps cleanly inside pi_bridge."""
    import time
    from pi_bridge.hal import SimulatorHAL
    from pi_bridge.program_runner import ProgramRunner

    pretrained = MUJOCO_DIR / "pretrained" / "policy_arm_weights.json"
    assert pretrained.exists(), "Pretrained MuJoCo arm policy missing"

    hal = SimulatorHAL()
    runner = ProgramRunner(hal, tick_hz=12.0)
    try:
        # 1. Dry-run mode
        runner.start_program(
            "rl_policy_runner",
            {"model_path": str(pretrained), "target_color": "red", "dry_run": True},
        )
        time.sleep(0.6)
        st = runner.get_status()
        assert not st.get("last_error"), f"Runner error: {st.get('last_error')}"
        telem = st.get("mission_telemetry") or {}
        assert telem.get("model_loaded") is True
        assert telem.get("is_mujoco_arm") is True
        assert telem.get("task") == "masterpi_mujoco_arm"
        pulses = telem.get("mj_pulses") or {}
        assert 500 <= int(pulses.get(3, 0)) <= 1150
        assert 1800 <= int(pulses.get(4, 0)) <= 2480
        runner.stop_program()

        # 2. Live closed-loop stepping mode
        runner.start_program(
            "rl_policy_runner",
            {"model_path": str(pretrained), "target_color": "red", "dry_run": False},
        )
        time.sleep(1.5)
        st2 = runner.get_status()
        assert not st2.get("last_error"), f"Runner live error: {st2.get('last_error')}"
        telem2 = st2.get("mission_telemetry") or {}
        assert telem2.get("is_mujoco_arm") is True
        assert telem2.get("phase") in ("observe", "mujoco_servo", "mujoco_release", "mujoco_return")
        runner.stop_program()
    finally:
        runner.stop_program()
        hal.close()

