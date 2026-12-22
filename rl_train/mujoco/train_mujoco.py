"""PC / Colab MuJoCo 3D Physics RL Trainer for Hiwonder MasterPi 4B.

Trains Stage 1 (5-DOF Arm + Gripper 3D Contact Grasping) or Stage 2 (Whole-Body
Mecanum Chassis + 5-DOF Arm Mobile Grasping) using Stable-Baselines3 SAC/PPO on
your NVIDIA GPU (or Colab T4 GPU), then exports a zero-dependency JSON policy!

Examples on PC (with NVIDIA GPU):
  python -m rl_train.mujoco.train_mujoco --task arm --algo sac --device cuda --steps 300000 --n-envs 8
  python -m rl_train.mujoco.train_mujoco --task mobile --algo sac --device cuda --steps 600000 --n-envs 8

Examples on Google Colab (T4 GPU, 2 vCPU):
  python -m rl_train.mujoco.train_mujoco --task arm --algo sac --device cuda --steps 200000 --n-envs 2 --record-mp4
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any, Callable, Optional

from .env_arm_grasp import MasterPiMuJoCoArmEnv
from .env_mobile_grasp import MasterPiMuJoCoMobileEnv


def make_env_fn(task: str, domain_randomization: bool = True, seed: int = 0) -> Callable[[], Any]:
    def _init() -> Any:
        if task == "mobile":
            env: Any = MasterPiMuJoCoMobileEnv(domain_randomization=domain_randomization)
        else:
            env = MasterPiMuJoCoArmEnv(domain_randomization=domain_randomization)
        env.reset(seed=seed)
        return env

    return _init


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="Train MasterPi 4B MuJoCo 3D Physics RL Policy")
    parser.add_argument("--task", default="arm", choices=("arm", "mobile"), help="arm (Stage 1) or mobile (Stage 2)")
    parser.add_argument("--algo", default="sac", choices=("sac", "ppo"), help="RL algorithm (default: sac)")
    parser.add_argument("--device", default="auto", choices=("auto", "cuda", "cpu"))
    parser.add_argument("--steps", type=int, default=300_000, help="Total training timesteps")
    parser.add_argument("--n-envs", type=int, default=4, help="Parallel MuJoCo envs (8~12 on desktop, 2 on Colab)")
    parser.add_argument("--lr", type=float, default=3e-4, help="Learning rate")
    parser.add_argument("--hidden", default="128,128", help="MLP hidden layer sizes, e.g. 128,128 or 64,64")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--no-dr", action="store_true", help="Disable Domain Randomization")
    parser.add_argument("--out-dir", default="rl_train/mujoco/runs", help="Output directory for checkpoints & videos")
    parser.add_argument("--resume", default=None, help="Optional .zip checkpoint to resume from")
    parser.add_argument("--record-mp4", action="store_true", help="Render 3D evaluation MP4 after training")
    args = parser.parse_args(argv)

    import torch
    from stable_baselines3 import PPO, SAC
    from stable_baselines3.common.callbacks import EvalCallback
    from stable_baselines3.common.monitor import Monitor
    from stable_baselines3.common.vec_env import DummyVecEnv, SubprocVecEnv, VecNormalize

    from rl_train.export_policy import export_sb3_to_json

    out_dir = Path(args.out_dir) / f"{args.task}_{args.algo}"
    out_dir.mkdir(parents=True, exist_ok=True)

    device = args.device
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    gpu_name = torch.cuda.get_device_name(0) if (device == "cuda" and torch.cuda.is_available()) else "CPU"
    print(
        f"[MuJoCo-RL] task={args.task} | algo={args.algo.upper()} | device={device} ({gpu_name}) "
        f"| n_envs={args.n_envs} | steps={args.steps}",
        flush=True,
    )

    from stable_baselines3.common.monitor import Monitor

    def _make_monitored_env(seed_val: int, dr: bool) -> Callable[[], Any]:
        def _init() -> Any:
            return Monitor(make_env_fn(args.task, domain_randomization=dr, seed=seed_val)())
        return _init

    n_envs = max(1, int(args.n_envs))
    env_fns = [_make_monitored_env(args.seed + i, not args.no_dr) for i in range(n_envs)]
    vec_cls = SubprocVecEnv if n_envs > 1 else DummyVecEnv
    vec_env: Any = vec_cls(env_fns)

    eval_env: Any = DummyVecEnv([_make_monitored_env(args.seed + 999, True)])

    vecnorm_path = out_dir / "vecnormalize.pkl"
    if args.resume and vecnorm_path.exists():
        vec_env = VecNormalize.load(str(vecnorm_path), vec_env)
        vec_env.training = True
    else:
        vec_env = VecNormalize(vec_env, norm_obs=True, norm_reward=False, clip_obs=10.0)
    eval_env = VecNormalize(eval_env, norm_obs=True, norm_reward=False, clip_obs=10.0, training=False)

    hidden = [int(x) for x in args.hidden.split(",") if x.strip()] or [128, 128]
    algo_cls = SAC if args.algo == "sac" else PPO

    import importlib.util

    tb_log = str(out_dir / "tb_logs") if importlib.util.find_spec("tensorboard") is not None else None

    if args.resume:
        model = algo_cls.load(args.resume, env=vec_env, device=device)
    elif args.algo == "sac":
        act_dim = int(vec_env.action_space.shape[0])
        model = SAC(
            "MlpPolicy",
            vec_env,
            learning_rate=args.lr,
            buffer_size=200_000,
            learning_starts=min(2_500, max(500, args.steps // 30)),
            batch_size=256,
            tau=0.005,
            gamma=0.98,
            train_freq=(2, "step"),
            gradient_steps=4,
            ent_coef="auto",
            target_entropy=-0.65 * float(act_dim),
            policy_kwargs={"net_arch": hidden, "activation_fn": torch.nn.Tanh},
            tensorboard_log=tb_log,
            device=device,
            seed=args.seed,
            verbose=1,
        )
    else:
        model = PPO(
            "MlpPolicy",
            vec_env,
            learning_rate=args.lr,
            n_steps=512,
            batch_size=256,
            n_epochs=10,
            gamma=0.98,
            gae_lambda=0.95,
            clip_range=0.2,
            policy_kwargs={"net_arch": {"pi": hidden, "vf": hidden}, "activation_fn": torch.nn.Tanh},
            tensorboard_log=tb_log,
            device=device,
            seed=args.seed,
            verbose=1,
        )

    best_dir = out_dir / "best"
    best_dir.mkdir(parents=True, exist_ok=True)
    best_success_zip = best_dir / "best_success_model.zip"
    best_vecnorm_pkl = best_dir / "best_vecnormalize.pkl"

    class SuccessAwareEvalCallback(EvalCallback):
        def __init__(self, *cb_args: Any, **cb_kwargs: Any) -> None:
            super().__init__(*cb_args, **cb_kwargs)
            self.best_success_rate: float = -1.0
            self.best_success_reward: float = -1e9

        def _on_step(self) -> bool:
            prev_evals = len(self.evaluations_results)
            cont = super()._on_step()
            if len(self.evaluations_results) > prev_evals:
                sr = float(sum(self.evaluations_successes[-1]) / max(1, len(self.evaluations_successes[-1]))) if self.evaluations_successes else 0.0
                mr = float(sum(self.evaluations_results[-1]) / max(1, len(self.evaluations_results[-1])))
                if (sr > self.best_success_rate + 1e-6) or (
                    abs(sr - self.best_success_rate) <= 1e-6 and mr > self.best_success_reward
                ):
                    self.best_success_rate = sr
                    self.best_success_reward = mr
                    self.model.save(str(best_success_zip))
                    vec_env.save(str(best_vecnorm_pkl))
                    print(
                        f"  [BestSuccess] 保存最优胜率权重: success={sr * 100:.1f}%, reward={mr:.1f}",
                        flush=True,
                    )
            return cont

    eval_cb = SuccessAwareEvalCallback(
        eval_env,
        best_model_save_path=str(best_dir),
        log_path=str(out_dir / "eval_logs"),
        eval_freq=max(5_000, args.steps // 15) // n_envs,
        n_eval_episodes=20,
        deterministic=True,
        render=False,
    )

    final_zip = out_dir / f"masterpi_mujoco_{args.task}_{args.algo}.zip"
    t0 = time.time()
    try:
        model.learn(total_timesteps=int(args.steps), callback=eval_cb, progress_bar=False)
        model.save(str(final_zip))
        vec_env.save(str(vecnorm_path))
    finally:
        vec_env.close()
        eval_env.close()

    elapsed = time.time() - t0
    print(
        f"[MuJoCo-RL] 训练完成，耗时 {elapsed:.1f}s！最优评估胜率={eval_cb.best_success_rate * 100:.1f}%",
        flush=True,
    )

    best_zip = best_dir / "best_model.zip"
    if best_success_zip.exists() and best_vecnorm_pkl.exists():
        chosen, chosen_vn = best_success_zip, best_vecnorm_pkl
    elif best_zip.exists():
        chosen, chosen_vn = best_zip, vecnorm_path
    else:
        chosen, chosen_vn = final_zip, vecnorm_path

    export_json = out_dir / f"policy_{args.task}_weights.json"
    export_sb3_to_json(
        model_zip=chosen,
        algo=args.algo,
        out_json=export_json,
        vecnorm_pkl=chosen_vn,
        verify_samples=100,
        task=f"masterpi_mujoco_{args.task}",
    )

    if args.record_mp4:
        from .viewer import record_rollout_mp4

        mp4_path = out_dir / f"rollout_{args.task}_{args.algo}.mp4"
        record_rollout_mp4(
            task=args.task,
            policy_json=export_json,
            out_mp4=mp4_path,
            episodes=3,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
