"""End-to-end verification tests for PC-to-Pi RL training, export, parity, and deployment."""

from __future__ import annotations

import ast
import json
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np

from pi_bridge.calibrate_table import main as calib_main
from pi_bridge.policy_runtime import (
    GRASP_ACT_DIM,
    GRASP_ACT_HIGH,
    GRASP_ACT_LOW,
    GRASP_OBS_DIM,
    MLPPolicyRuntime,
    POLICY_SCHEMA_VERSION,
    apply_affine_2d,
    build_grasp_obs,
    fit_affine_2d,
    load_table_calibration,
    validate_policy_spec,
)
from rl_train.export_policy import push_policy_to_pi
from rl_train.masterpi_env import MasterPiGraspEnv
from rl_train.real_pi_env import RealMasterPiGraspEnv
from rl_train.train_policy import main as train_main

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_pi_bridge_python37_compatibility() -> None:
    """Ensure every pi_bridge/*.py module stays 100% Python 3.7 (Raspbian Buster) compatible."""
    for py_file in sorted((PROJECT_ROOT / "pi_bridge").glob("*.py")):
        src = py_file.read_text(encoding="utf-8")
        tree = ast.parse(src, filename=str(py_file))
        for node in ast.walk(tree):
            assert not isinstance(node, ast.NamedExpr), f"Python 3.8+ walrus := in {py_file}"
            if hasattr(ast, "Match"):
                assert not isinstance(node, ast.Match), f"Python 3.10+ match/case in {py_file}"
        assert "asyncio.to_thread" not in src, f"Python 3.9+ asyncio.to_thread in {py_file}"


def test_table_calibration_affine_and_cli(tmp_path: Path) -> None:
    out_calib = tmp_path / "table_calibration.json"
    rc = calib_main(["--write-default", "--out", str(out_calib)])
    assert rc == 0
    cal = load_table_calibration(out_calib)
    assert cal["calibrated"] is True
    assert cal["rmse_cm"] is not None and cal["rmse_cm"] < 0.05

    # Round-trip test on arbitrary tabletop point
    u, v = apply_affine_2d(cal["table_to_pixel"], -3.5, 15.2)
    x, y = apply_affine_2d(cal["pixel_to_table"], u, v)
    assert abs(x - (-3.5)) < 0.05
    assert abs(y - 15.2) < 0.05

    # Direct affine solver on rotated/scaled synthetic points
    src = [(100.0, 400.0), (500.0, 390.0), (120.0, 180.0), (520.0, 175.0)]
    dst = [(-5.0, 14.0), (5.0, 14.0), (-5.0, 18.0), (5.0, 18.0)]
    mat = fit_affine_2d(src, dst)
    px, py = apply_affine_2d(mat, 310.0, 285.0)
    assert -1.0 <= px <= 1.0 and 15.0 <= py <= 17.0


def test_mlp_policy_runtime_numerical_parity_and_speed() -> None:
    """Verify pure-Python MLPPolicyRuntime matches vectorized float64 NumPy math (< 1e-6) for SAC & PPO."""
    rng = np.random.default_rng(99)
    for squash in ("tanh", "clip"):
        w0 = rng.normal(0.0, 0.3, size=(64, GRASP_OBS_DIM))
        b0 = rng.normal(0.0, 0.1, size=(64,))
        w1 = rng.normal(0.0, 0.25, size=(64, 64))
        b1 = rng.normal(0.0, 0.1, size=(64,))
        w2 = rng.normal(0.0, 0.2, size=(GRASP_ACT_DIM, 64))
        b2 = rng.normal(0.0, 0.05, size=(GRASP_ACT_DIM,))
        obs_mean = rng.uniform(-0.3, 0.3, size=(GRASP_OBS_DIM,))
        obs_std = rng.uniform(0.5, 1.5, size=(GRASP_OBS_DIM,))

        spec = {
            "schema_version": POLICY_SCHEMA_VERSION,
            "algo": f"test_{squash}",
            "task": "masterpi_desktop_grasp",
            "obs_dim": GRASP_OBS_DIM,
            "act_dim": GRASP_ACT_DIM,
            "obs_mean": obs_mean.tolist(),
            "obs_std": obs_std.tolist(),
            "obs_clip": 10.0,
            "act_low": list(GRASP_ACT_LOW),
            "act_high": list(GRASP_ACT_HIGH),
            "output_squash": squash,
            "layers": [
                {"weight": w0.tolist(), "bias": b0.tolist(), "activation": "tanh"},
                {"weight": w1.tolist(), "bias": b1.tolist(), "activation": "tanh"},
                {"weight": w2.tolist(), "bias": b2.tolist(), "activation": "linear"},
            ],
        }
        info = validate_policy_spec(spec)
        assert info["param_count"] == (64 * GRASP_OBS_DIM + 64) + (64 * 64 + 64) + (GRASP_ACT_DIM * 64 + GRASP_ACT_DIM)

        runtime = MLPPolicyRuntime(spec)
        max_diff = 0.0
        latencies = []
        for _ in range(100):
            obs = rng.uniform(-1.5, 1.5, size=(GRASP_OBS_DIM,))
            x = np.clip((obs - obs_mean) / obs_std, -10.0, 10.0)
            h1 = np.tanh(w0 @ x + b0)
            h2 = np.tanh(w1 @ h1 + b1)
            raw = w2 @ h2 + b2
            ref_norm = np.tanh(raw) if squash == "tanh" else np.clip(raw, -1.0, 1.0)
            phys, py_norm, ms = runtime.predict(obs.tolist())
            latencies.append(ms)
            diff = float(np.max(np.abs(ref_norm - np.asarray(py_norm))))
            max_diff = max(max_diff, diff)
            for i in range(GRASP_ACT_DIM):
                assert GRASP_ACT_LOW[i] <= phys[i] <= GRASP_ACT_HIGH[i]

        assert max_diff < 1e-6, f"Parity mismatch for {squash}: {max_diff}"
        assert (sum(latencies) / len(latencies)) < 5.0


def test_masterpi_env_and_train_export_deploy_live_bridge(tmp_path: Path) -> None:
    """Full pipeline E2E: train policy -> export JSON -> hot-upload to live pi_bridge -> run_policy & RealMasterPiGraspEnv."""
    # 1. Verify MasterPiGraspEnv reset/step contract
    env = MasterPiGraspEnv(domain_randomization=True, seed=7)
    obs, info = env.reset(seed=7)
    assert obs.shape == (GRASP_OBS_DIM,)
    obs2, rew, term, trunc, step_info = env.step(np.array([0.0, 0.0, 0.0], dtype=np.float32))
    assert obs2.shape == (GRASP_OBS_DIM,)
    assert isinstance(rew, float)
    assert "dist_xy_cm" in step_info

    # 2. Train a real continuous policy via built-in NumPy backend and export JSON
    policy_json = tmp_path / "policy_weights.json"
    rc = train_main([
        "--backend", "numpy",
        "--steps", "80",
        "--hidden", "24,24",
        "--out-dir", str(tmp_path / "runs"),
        "--export-out", str(policy_json),
        "--seed", "42",
    ])
    assert rc == 0
    assert policy_json.exists()

    pol = MLPPolicyRuntime.from_file(policy_json)
    # Verify trained policy predicts close to true tabletop position on a centered red block
    test_obs = build_grasp_obs({"cx": 320.0, "cy": 240.0, "area": 1800.0}, 640.0, 480.0, 18.0, {"6": 0.0})
    pred_xyz, _, infer_ms = pol.predict(test_obs)
    assert abs(pred_xyz[0] - 0.0) < 2.5, f"Trained policy X too far from 0 cm: {pred_xyz}"
    assert abs(pred_xyz[1] - 16.5) < 2.5, f"Trained policy Y too far from 16.5 cm: {pred_xyz}"
    assert infer_ms < 5.0

    # 3. Spin up a live pi_bridge.bridge server on an ephemeral port & test upload + run_policy + RealMasterPiGraspEnv
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    srv = subprocess.Popen(
        [sys.executable, "-m", "pi_bridge.bridge", "--host", "127.0.0.1", "--port", str(port), "--mode", "simulator"],
        cwd=str(PROJECT_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        url = f"http://127.0.0.1:{port}"
        for _ in range(40):
            try:
                with urllib.request.urlopen(f"{url}/api/health", timeout=1.0) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.15)
        else:
            raise RuntimeError("Live pi_bridge server failed to start")

        # Hot-upload exported policy JSON to bridge
        up_res = push_policy_to_pi(policy_json, url)
        assert up_res["ok"] is True
        assert up_res["obs_dim"] == GRASP_OBS_DIM

        with urllib.request.urlopen(f"{url}/api/policy/info", timeout=2.0) as r:
            pinfo = json.loads(r.read().decode("utf-8"))
        assert pinfo["installed"] is True
        assert pinfo["algo"] == "numpy_mlp"

        # Run on-Pi policy CLI in --dry-run mode for 1 cycle
        p_dry = subprocess.run(
            [
                sys.executable,
                "-m",
                "pi_bridge.run_policy",
                "--bridge-url",
                url,
                "--model",
                str(policy_json),
                "--dry-run",
                "--episodes",
                "1",
            ],
            cwd=str(PROJECT_ROOT),
            check=True,
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert "已完成 1 次策略执行" in p_dry.stdout

        # Run RealMasterPiGraspEnv reset() + 1 step() over HTTP against live bridge
        real_env = RealMasterPiGraspEnv(bridge_url=url, target_color="red", max_steps=1)
        r_obs, _ = real_env.reset()
        assert r_obs.shape == (GRASP_OBS_DIM,)
        r_obs2, r_rew, r_term, r_trunc, r_info = real_env.step(np.array([0.0, 0.0, 0.0], dtype=np.float32))
        assert r_obs2.shape == (GRASP_OBS_DIM,)
        assert isinstance(r_rew, float)
        assert "outcome" in r_info
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=3)
        except Exception:
            srv.kill()
        # Clean up uploaded runtime policy file so workspace stays clean
        default_pol = PROJECT_ROOT / "pi_bridge" / "custom_programs" / "policy_weights.json"
        if default_pol.exists():
            default_pol.unlink()


def test_awb_hsv_color_detection_and_subjective_calibration(tmp_path: Path) -> None:
    """Verify Gray-World AWB + HSV + connected components under warm/dim cast & clutter + API."""
    from fastapi.testclient import TestClient
    from PIL import Image, ImageDraw
    from pi_bridge.bridge import create_bridge_app
    from pi_bridge.calibrate_color import render_color_check_overlay
    from pi_bridge.missions import (
        detect_color_blobs,
        load_color_profiles,
        sample_center_color_hsv,
        save_color_profiles,
    )

    # 1. Warm yellow-tinted indoor lighting where old fixed RGB (g < 105) failed completely,
    #    PLUS a stray small red distractor far away in top-left corner!
    warm_img = Image.new("RGB", (640, 480), (195, 180, 140))  # yellow-warm white desk
    draw = ImageDraw.Draw(warm_img)
    # Main red block centered at (400, 260) under warm cast (g=116 > old 105!)
    draw.rectangle([365, 225, 435, 295], fill=(228, 116, 90))
    # Small stray red clutter at top-left (60, 70)
    draw.rectangle([48, 58, 72, 82], fill=(228, 116, 90))

    blobs = detect_color_blobs(warm_img, colors=["red"], min_pixels=10)
    assert len(blobs) == 1, f"Expected 1 dominant red cluster under warm cast, got {blobs}"
    assert abs(blobs[0]["cx"] - 400) <= 10 and abs(blobs[0]["cy"] - 260) <= 10, f"Clutter dragged centroid: {blobs[0]}"
    assert blobs[0]["components"] >= 2

    # 2. Dim lighting (r=118 < old 170!)
    dim_img = Image.new("RGB", (640, 480), (68, 70, 72))
    ImageDraw.Draw(dim_img).rectangle([280, 200, 360, 280], fill=(118, 36, 34))
    dim_blobs = detect_color_blobs(dim_img, colors=["red"], min_pixels=10)
    assert len(dim_blobs) == 1 and abs(dim_blobs[0]["cx"] - 320) <= 10

    # 3. Subjective center sampling + save/load round-trip + overlay renderer
    sample_img = Image.new("RGB", (640, 480), (180, 175, 165))
    ImageDraw.Draw(sample_img).rectangle([270, 190, 370, 290], fill=(210, 78, 52))
    sampled = sample_center_color_hsv(sample_img, box_frac=0.10, awb=True)
    assert sampled["calibrated"] is True
    prof_path = tmp_path / "color_profile.json"
    profs = load_color_profiles(prof_path)
    profs["red"] = sampled
    save_color_profiles(profs, prof_path)
    reloaded = load_color_profiles(prof_path)
    assert reloaded["red"]["h_center"] == sampled["h_center"]

    overlay, ov_blobs = render_color_check_overlay(sample_img, "red", reloaded)
    assert overlay is not None and len(ov_blobs) == 1

    # 4. Bridge /api/color/profile & /api/color/preview.jpg endpoints
    app = create_bridge_app(hal_mode="simulator")
    default_cp = PROJECT_ROOT / "pi_bridge" / "custom_programs" / "color_profile.json"
    try:
        with TestClient(app) as client:
            r_get = client.get("/api/color/profile")
            assert r_get.status_code == 200 and r_get.json()["ok"] is True

            r_post = client.post("/api/color/profile", json={"red": sampled})
            assert r_post.status_code == 200 and r_post.json()["profiles"]["red"]["calibrated"] is True

            r_jpg = client.get("/api/color/preview.jpg?color=red")
            assert r_jpg.status_code == 200
            assert r_jpg.headers["content-type"].startswith("image/jpeg")
            assert r_jpg.content[:2] == b"\xff\xd8"
    finally:
        if default_cp.exists():
            default_cp.unlink()


def test_guided_web_wizard_end_to_end() -> None:
    """Verify the 4-step /wizard UI and all /api/wizard/* endpoints work end-to-end."""
    from fastapi.testclient import TestClient
    from pi_bridge.bridge import create_bridge_app

    app = create_bridge_app(hal_mode="simulator")
    cleanup_paths = [
        PROJECT_ROOT / "pi_bridge" / "custom_programs" / "color_profile.json",
        PROJECT_ROOT / "pi_bridge" / "custom_programs" / "table_calibration.json",
        PROJECT_ROOT / "pi_bridge" / "custom_programs" / "policy_weights.json",
    ]
    try:
        with TestClient(app) as client:
            r_html = client.get("/wizard")
            assert r_html.status_code == 200
            assert "MasterPi 4B" in r_html.text and "一键吸色" in r_html.text

            r_obs = client.post("/api/wizard/observe", json={})
            assert r_obs.status_code == 200 and r_obs.json()["ok"] is True
            pulses = r_obs.json()["pulses"]
            assert 500 <= int(pulses["3"]) <= 1150 and 1800 <= int(pulses["4"]) <= 2480

            r_det = client.get("/api/wizard/detect?color=red")
            assert r_det.status_code == 200 and r_det.json()["ok"] is True

            r_smp = client.post("/api/wizard/sample_color", json={"color": "red", "awb": True})
            assert r_smp.status_code == 200 and r_smp.json()["ok"] is True

            r_cal = client.post(
                "/api/wizard/calibrate_table",
                json={
                    "points": [
                        {"px": 320, "py": 360, "x_cm": 0.0, "y_cm": 14.0},
                        {"px": 180, "py": 280, "x_cm": -6.0, "y_cm": 16.5},
                        {"px": 460, "py": 280, "x_cm": 6.0, "y_cm": 16.5},
                        {"px": 320, "py": 180, "x_cm": 0.0, "y_cm": 20.0},
                    ]
                },
            )
            assert r_cal.status_code == 200 and r_cal.json()["rmse_cm"] < 1.0

            r_run = client.post("/api/wizard/start_pretrained", json={"color": "red", "dry_run": True})
            assert r_run.status_code == 200
            assert r_run.json()["task"] == "masterpi_mujoco_arm"
            assert r_run.json()["model_dims"] == [19, 128, 128, 4]

            r_stop = client.post("/api/programs/stop", json={})
            assert r_stop.status_code == 200
    finally:
        for p in cleanup_paths:
            if p.exists():
                p.unlink()


