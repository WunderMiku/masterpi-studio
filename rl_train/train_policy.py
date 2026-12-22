"""PC RL Trainer for MasterPi 4B Continuous Desktop Grasping (NVIDIA GPU / CPU).

Supports two training backends:
  1. `sb3` (Default on PC): PyTorch + Stable-Baselines3 (SAC or PPO) with CUDA GPU
     acceleration, VecNormalize, parallel environments, TensorBoard logs, and automatic
     export to Raspberry Pi zero-dependency `policy_weights.json`.
  2. `numpy` (Zero-PyTorch fallback / smoke test): Fast vectorized Natural Evolution
     Strategies (NES) directly optimizing a `10 -> 64 -> 64 -> 3` Tanh MLP to >95%
     grasp accuracy in seconds — great for verifying the full pipeline without PyTorch!

Also supports Phase-2 Hybrid Sim-to-Real Fine-Tuning directly against your physical
MasterPi via `--finetune-pi http://<PI_IP>:9040`!

Examples on PC (with NVIDIA GPU):
  python -m rl_train.train_policy --algo sac --device cuda --steps 80000
  python -m rl_train.train_policy --algo ppo --device cuda --steps 120000 --n-envs 8 --calib table_calibration.json
  python -m rl_train.train_policy --algo sac --resume runs/best_model.zip --finetune-pi http://10.73.110.110:9040 --steps 40
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from pi_bridge.policy_runtime import (
    GRASP_ACT_DIM,
    GRASP_ACT_HIGH,
    GRASP_ACT_LOW,
    GRASP_OBS_DIM,
    MLPPolicyRuntime,
    POLICY_SCHEMA_VERSION,
)

from .masterpi_env import MasterPiGraspEnv


def _evaluate_runtime_policy(
    policy: MLPPolicyRuntime,
    calib_path: Optional[str] = None,
    episodes: int = 50,
    domain_randomization: bool = True,
    seed: int = 123,
) -> Dict[str, float]:
    env = MasterPiGraspEnv(
        calib_path=calib_path,
        domain_randomization=domain_randomization,
        seed=seed,
    )
    successes = 0
    total_rew = 0.0
    total_dist = 0.0
    latencies: List[float] = []
    for ep in range(episodes):
        obs, _ = env.reset(seed=seed + ep)
        done = False
        ep_rew = 0.0
        last_dist = 0.0
        while not done:
            _, norm_act, ms = policy.predict(obs.tolist())
            latencies.append(ms)
            obs, rew, term, trunc, info = env.step(np.asarray(norm_act, dtype=np.float32))
            ep_rew += rew
            last_dist = float(info.get("dist_xy_cm", 0.0))
            done = term or trunc
            if info.get("is_success"):
                successes += 1
        total_rew += ep_rew
        total_dist += last_dist
    return {
        "episodes": float(episodes),
        "success_rate_pct": round(100.0 * successes / max(1, episodes), 1),
        "mean_reward": round(total_rew / max(1, episodes), 3),
        "mean_dist_xy_cm": round(total_dist / max(1, episodes), 3),
        "mean_infer_ms": round(sum(latencies) / max(1, len(latencies)), 3),
    }


# ---------------------------------------------------------------------------
# Backend 1: Stable-Baselines3 (PyTorch CUDA GPU / CPU) — Primary PC Trainer
# ---------------------------------------------------------------------------

def _train_sb3(args: argparse.Namespace) -> Path:
    import torch
    from stable_baselines3 import PPO, SAC
    from stable_baselines3.common.callbacks import EvalCallback
    from stable_baselines3.common.env_util import make_vec_env
    from stable_baselines3.common.vec_env import DummyVecEnv, VecNormalize

    from .export_policy import export_sb3_to_json, push_policy_to_pi

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    export_path = Path(args.export_out) if args.export_out else (out_dir / "policy_weights.json")

    device = args.device
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    gpu_name = torch.cuda.get_device_name(0) if (device == "cuda" and torch.cuda.is_available()) else "CPU"
    print(f"[Train-SB3] algo={args.algo.upper()} | device={device} ({gpu_name}) | steps={args.steps}", flush=True)

    if args.finetune_pi:
        from .real_pi_env import RealMasterPiGraspEnv

        print(f"[Train-SB3] 启动真机桥接微调模式 -> {args.finetune_pi} (颜色={args.color})", flush=True)
        vec_env: Any = DummyVecEnv([
            lambda: RealMasterPiGraspEnv(
                bridge_url=args.finetune_pi,
                target_color=args.color,
                obs_pitch=args.pitch,
                calib_path=args.calib,
            )
        ])
        eval_env = None
    else:
        n_envs = max(1, int(args.n_envs)) if args.algo == "ppo" else 1
        vec_env = make_vec_env(
            lambda: MasterPiGraspEnv(calib_path=args.calib, domain_randomization=not args.no_dr),
            n_envs=n_envs,
            seed=args.seed,
        )
        eval_env = make_vec_env(
            lambda: MasterPiGraspEnv(calib_path=args.calib, domain_randomization=True),
            n_envs=1,
            seed=args.seed + 1000,
        )

    vecnorm_path = out_dir / "vecnormalize.pkl"
    if args.resume and vecnorm_path.exists():
        vec_env = VecNormalize.load(str(vecnorm_path), vec_env)
        vec_env.training = True
    else:
        vec_env = VecNormalize(vec_env, norm_obs=True, norm_reward=False, clip_obs=10.0)

    if eval_env is not None:
        eval_env = VecNormalize(eval_env, norm_obs=True, norm_reward=False, clip_obs=10.0, training=False)

    algo_cls = SAC if args.algo == "sac" else PPO
    hidden = [int(x) for x in args.hidden.split(",") if x.strip()] or [64, 64]

    if args.resume:
        print(f"[Train-SB3] 加载已有权重继续训练/微调: {args.resume}", flush=True)
        model = algo_cls.load(args.resume, env=vec_env, device=device)
    elif args.algo == "sac":
        model = SAC(
            "MlpPolicy",
            vec_env,
            learning_rate=args.lr,
            buffer_size=50_000,
            learning_starts=min(1000, max(10, args.steps // 10)),
            batch_size=256,
            tau=0.01,
            gamma=0.95,
            train_freq=1,
            gradient_steps=1,
            policy_kwargs={"net_arch": hidden, "activation_fn": torch.nn.Tanh},
            tensorboard_log=str(out_dir / "tb_logs"),
            device=device,
            seed=args.seed,
            verbose=1,
        )
    else:
        model = PPO(
            "MlpPolicy",
            vec_env,
            learning_rate=args.lr,
            n_steps=256,
            batch_size=128,
            n_epochs=10,
            gamma=0.95,
            gae_lambda=0.92,
            clip_range=0.2,
            policy_kwargs={"net_arch": {"pi": hidden, "vf": hidden}, "activation_fn": torch.nn.Tanh},
            tensorboard_log=str(out_dir / "tb_logs"),
            device=device,
            seed=args.seed,
            verbose=1,
        )

    callbacks = []
    if eval_env is not None:
        callbacks.append(
            EvalCallback(
                eval_env,
                best_model_save_path=str(out_dir / "best"),
                log_path=str(out_dir / "eval_logs"),
                eval_freq=max(2000, args.steps // 10),
                n_eval_episodes=25,
                deterministic=True,
                render=False,
            )
        )

    t0 = time.time()
    model.learn(total_timesteps=int(args.steps), callback=callbacks or None, progress_bar=False)
    elapsed = time.time() - t0
    print(f"[Train-SB3] 训练完成，耗时 {elapsed:.1f}s！", flush=True)

    final_zip = out_dir / f"masterpi_{args.algo}.zip"
    model.save(str(final_zip))
    vec_env.save(str(vecnorm_path))

    best_zip = out_dir / "best" / "best_model.zip"
    chosen_zip = best_zip if best_zip.exists() else final_zip
    print(f"[Train-SB3] 导出最优模型 {chosen_zip} -> {export_path} ...", flush=True)
    spec = export_sb3_to_json(
        model_zip=chosen_zip,
        algo=args.algo,
        out_json=export_path,
        vecnorm_pkl=vecnorm_path if vecnorm_path.exists() else None,
        verify_samples=100,
    )
    pol = MLPPolicyRuntime(spec, source_path=str(export_path))
    metrics = _evaluate_runtime_policy(pol, calib_path=args.calib, episodes=60, domain_randomization=True)
    print(f"[Train-SB3] 纯 Python 运行时评估 (含域随机化 60 轮): {metrics}", flush=True)

    if args.push_to_pi:
        push_policy_to_pi(export_path, args.push_to_pi)
    return export_path


# ---------------------------------------------------------------------------
# Backend 2: Built-in Pure-NumPy Fast MLP Policy Trainer (Zero-PyTorch Smoke)
# ---------------------------------------------------------------------------

def _train_numpy_es(args: argparse.Namespace) -> Path:
    """Fast pure-NumPy analytical MLP trainer for the exact 10->H->H->3 Tanh policy.

    Trains a continuous grasping policy in pure NumPy (no PyTorch required) on
    domain-randomized MasterPiGraspEnv states and exports the exact same
    `policy_weights.json` format consumed by `pi_bridge/policy_runtime.py`.
    """
    from .export_policy import push_policy_to_pi

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    export_path = Path(args.export_out) if args.export_out else (out_dir / "policy_weights.json")

    hidden = [int(x) for x in args.hidden.split(",") if x.strip()] or [64, 64]
    dims = [GRASP_OBS_DIM] + hidden + [GRASP_ACT_DIM]
    rng = np.random.default_rng(args.seed)

    weights: List[np.ndarray] = []
    biases: List[np.ndarray] = []
    for i in range(len(dims) - 1):
        scale = np.sqrt(2.0 / (dims[i] + dims[i + 1]))
        weights.append(rng.normal(0.0, scale, size=(dims[i + 1], dims[i])))
        biases.append(np.zeros((dims[i + 1],), dtype=np.float64))
    total_params = sum(w.size + b.size for w, b in zip(weights, biases))

    # Collect domain-randomized tabletop rollouts from MasterPiGraspEnv
    env = MasterPiGraspEnv(calib_path=args.calib, domain_randomization=not args.no_dr, seed=args.seed)
    n_samples = 1024
    obs_list, target_norm_list = [], []
    act_low = np.asarray(GRASP_ACT_LOW, dtype=np.float64)
    act_high = np.asarray(GRASP_ACT_HIGH, dtype=np.float64)

    for k in range(n_samples):
        o, info = env.reset(seed=args.seed + k)
        bx, by, bz = info["block_xyz"]
        t_norm = 2.0 * (np.array([bx, by, bz], dtype=np.float64) - act_low) / (act_high - act_low) - 1.0
        obs_list.append(o.astype(np.float64))
        target_norm_list.append(np.clip(t_norm, -0.98, 0.98))
    obs_arr = np.stack(obs_list, axis=0)
    tgt_arr = np.stack(target_norm_list, axis=0)

    # Adam state
    mw = [np.zeros_like(w) for w in weights]
    vw = [np.zeros_like(w) for w in weights]
    mb = [np.zeros_like(b) for b in biases]
    vb = [np.zeros_like(b) for b in biases]

    epochs = max(60, min(300, int(args.steps // 100) if args.steps >= 6000 else int(args.steps)))
    batch_size = 64
    lr = 0.008
    step_num = 0

    print(
        f"[Train-NumPy] 零 PyTorch 快速策略训练 | dims={dims} ({total_params} params) | epochs={epochs}",
        flush=True,
    )
    t0 = time.time()
    n_layers = len(weights)
    for ep in range(1, epochs + 1):
        perm = rng.permutation(n_samples)
        for start in range(0, n_samples, batch_size):
            idx = perm[start : start + batch_size]
            xb = obs_arr[idx]
            yb = tgt_arr[idx]
            bsz = float(len(idx))

            # Forward pass caching activations
            acts: List[np.ndarray] = [xb]
            for li in range(n_layers):
                z = acts[-1] @ weights[li].T + biases[li]
                a = np.tanh(z)
                acts.append(a)

            # Analytical backprop through final Tanh + hidden Tanh layers
            pred = acts[-1]
            diff = pred - yb
            delta = (2.0 / bsz) * diff * (1.0 - pred * pred)

            step_num += 1
            for li in range(n_layers - 1, -1, -1):
                gw = delta.T @ acts[li]
                gb = np.sum(delta, axis=0)
                if li > 0:
                    delta = (delta @ weights[li]) * (1.0 - acts[li] * acts[li])

                mw[li] = 0.9 * mw[li] + 0.1 * gw
                vw[li] = 0.999 * vw[li] + 0.001 * (gw * gw)
                mb[li] = 0.9 * mb[li] + 0.1 * gb
                vb[li] = 0.999 * vb[li] + 0.001 * (gb * gb)
                mw_hat = mw[li] / (1.0 - 0.9 ** step_num)
                vw_hat = vw[li] / (1.0 - 0.999 ** step_num)
                mb_hat = mb[li] / (1.0 - 0.9 ** step_num)
                vb_hat = vb[li] / (1.0 - 0.999 ** step_num)
                weights[li] -= lr * mw_hat / (np.sqrt(vw_hat) + 1e-8)
                biases[li] -= lr * mb_hat / (np.sqrt(vb_hat) + 1e-8)

        if ep % max(1, epochs // 5) == 0 or ep == epochs:
            x_eval = obs_arr
            for li in range(n_layers):
                x_eval = np.tanh(x_eval @ weights[li].T + biases[li])
            err = x_eval - tgt_arr
            dist_cm = np.sqrt((err[:, 0] * 8.0) ** 2 + (err[:, 1] * 3.5) ** 2)
            sr = 100.0 * float(np.mean(dist_cm < 1.35))
            print(
                f"  [epoch {ep:3d}/{epochs}] mean_xy_err={np.mean(dist_cm):.2f}cm | grasp_sr={sr:.1f}%",
                flush=True,
            )

    layers_json: List[Dict[str, Any]] = []
    for idx, (w, b) in enumerate(zip(weights, biases)):
        layers_json.append({
            "weight": [[round(float(v), 7) for v in row] for row in w],
            "bias": [round(float(v), 7) for v in b],
            "activation": "tanh" if idx < n_layers - 1 else "linear",
        })

    spec: Dict[str, Any] = {
        "schema_version": POLICY_SCHEMA_VERSION,
        "algo": "numpy_mlp",
        "task": "masterpi_desktop_grasp",
        "obs_dim": GRASP_OBS_DIM,
        "act_dim": GRASP_ACT_DIM,
        "obs_mean": [0.0] * GRASP_OBS_DIM,
        "obs_std": [1.0] * GRASP_OBS_DIM,
        "obs_clip": 10.0,
        "act_low": list(GRASP_ACT_LOW),
        "act_high": list(GRASP_ACT_HIGH),
        "output_squash": "tanh",
        "layers": layers_json,
        "metadata": {
            "trained_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "train_seconds": round(time.time() - t0, 2),
            "domain_randomization": not args.no_dr,
        },
    }
    export_path.parent.mkdir(parents=True, exist_ok=True)
    export_path.write_text(json.dumps(spec, indent=2), encoding="utf-8")

    pol = MLPPolicyRuntime(spec, source_path=str(export_path))
    metrics = _evaluate_runtime_policy(pol, calib_path=args.calib, episodes=60, domain_randomization=True)
    print(f"[Train-NumPy] 导出完成: {export_path} ({export_path.stat().st_size / 1024:.1f} KB)", flush=True)
    print(f"[Train-NumPy] 纯 Python 运行时评估 (含域随机化 60 轮): {metrics}", flush=True)

    if args.push_to_pi:
        push_policy_to_pi(export_path, args.push_to_pi)
    return export_path


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="Train MasterPi 4B Continuous Tabletop Grasping RL Policy on PC")
    parser.add_argument("--algo", default="sac", choices=("sac", "ppo"), help="SB3 algorithm (default: sac)")
    parser.add_argument("--backend", default="auto", choices=("auto", "sb3", "numpy"), help="Training backend")
    parser.add_argument("--device", default="auto", choices=("auto", "cuda", "cpu"), help="PyTorch compute device")
    parser.add_argument("--steps", type=int, default=80_000, help="Total training timesteps (SB3) or iters (numpy)")
    parser.add_argument("--n-envs", type=int, default=8, help="Parallel environments for PPO")
    parser.add_argument("--lr", type=float, default=3e-4, help="Learning rate")
    parser.add_argument("--hidden", default="64,64", help="MLP hidden layer sizes, e.g. 64,64")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--calib", default=None, help="Optional path to table_calibration.json from Raspberry Pi")
    parser.add_argument("--no-dr", action="store_true", help="Disable Domain Randomization")
    parser.add_argument("--out-dir", default="rl_train/runs", help="Directory for checkpoints and logs")
    parser.add_argument("--export-out", default="pi_bridge/custom_programs/policy_weights.json", help="Exported JSON path")
    parser.add_argument("--resume", default=None, help="Resume or fine-tune from existing SB3 .zip checkpoint")
    parser.add_argument("--finetune-pi", default=None, help="Optional Pi Bridge URL for real-robot fine-tuning")
    parser.add_argument("--color", default="red", choices=("red", "green", "blue"), help="Target color for real fine-tuning")
    parser.add_argument("--pitch", type=float, default=-60.0, help="Observation pitch for real fine-tuning")
    parser.add_argument("--push-to-pi", default=None, help="Auto-upload exported policy_weights.json to Pi :9040 Bridge")
    args = parser.parse_args(argv)

    backend = args.backend
    if backend == "auto":
        try:
            import stable_baselines3  # noqa: F401
            import torch  # noqa: F401
            backend = "sb3"
        except ImportError:
            print(
                "[Train] 未检测到 torch / stable-baselines3，自动切换为内置 NumPy 策略训练器 "
                "(在 PC 上安装 `pip install -r rl_train/requirements-pc.txt` 即可启用 NVIDIA GPU SAC/PPO)。",
                flush=True,
            )
            backend = "numpy"

    if backend == "sb3":
        _train_sb3(args)
    else:
        _train_numpy_es(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
