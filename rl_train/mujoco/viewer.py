"""Interactive 3D Viewer & Headless MP4/PNG Renderer for MasterPi 4B MuJoCo Simulation.

Modes:
  1. Interactive 3D Window (on your Windows/Linux/macOS PC):
       python -m rl_train.mujoco.viewer --task arm
       python -m rl_train.mujoco.viewer --task arm --policy rl_train/mujoco/runs/arm_sac/policy_arm_weights.json
     Tip: In MuJoCo's interactive viewer, hold Ctrl + Right-Click to drag the block around
          and test your trained policy's real-time disturbance recovery!

  2. Headless MP4 Rollout Video (ideal for Google Colab or SSH):
       python -m rl_train.mujoco.viewer --task arm --policy policy_arm_weights.json --record-mp4 rollout.mp4

  3. Headless PNG Snapshot (quick 3D model sanity check):
       python -m rl_train.mujoco.viewer --task arm --snapshot preview.png
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any, List, Optional

import mujoco
import numpy as np

from pi_bridge.policy_runtime import MLPPolicyRuntime

from .env_arm_grasp import MasterPiMuJoCoArmEnv
from .env_mobile_grasp import MasterPiMuJoCoMobileEnv


def _make_env(task: str, render_mode: Optional[str] = None, camera: str = "split") -> Any:
    if task == "mobile":
        return MasterPiMuJoCoMobileEnv(domain_randomization=False, render_mode=render_mode, render_camera=camera)
    return MasterPiMuJoCoArmEnv(domain_randomization=False, render_mode=render_mode, render_camera=camera)


def save_snapshot_png(task: str, out_png: Path, camera: str = "split") -> Path:
    from PIL import Image

    env = _make_env(task, render_mode="rgb_array", camera=camera)
    try:
        env.reset(seed=42)
        frame = env.render()
        if frame is None:
            raise RuntimeError("Renderer returned None frame")
        out_png.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(frame).save(str(out_png))
        print(f"[Viewer] 3D 预览图已保存: {out_png} ({frame.shape[1]}x{frame.shape[0]})", flush=True)
        return out_png
    finally:
        env.close()


def record_rollout_mp4(
    task: str,
    out_mp4: Path,
    policy_json: Optional[Path] = None,
    episodes: int = 3,
    camera: str = "split",
) -> Path:
    import imageio.v2 as imageio

    pol = MLPPolicyRuntime.from_file(policy_json) if (policy_json is not None and Path(policy_json).exists()) else None
    env = _make_env(task, render_mode="rgb_array", camera=camera)
    frames: List[np.ndarray] = []
    successes = 0
    try:
        for ep in range(episodes):
            obs, _ = env.reset(seed=100 + ep)
            done = False
            while not done:
                frame = env.render()
                if frame is not None:
                    frames.append(frame)
                if pol is not None:
                    _, norm_act, _ = pol.predict(obs.tolist())
                    act = np.asarray(norm_act, dtype=np.float32)
                else:
                    # Gentle demo wave when no policy is loaded
                    act = np.zeros(env.action_space.shape, dtype=np.float32)
                obs, _, term, trunc, info = env.step(act)
                done = term or trunc
                if info.get("is_success"):
                    successes += 1
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        imageio.mimsave(str(out_mp4), frames, fps=20)
        print(
            f"[Viewer] 3D 回放视频已保存: {out_mp4} ({len(frames)} 帧, 胜率 {successes}/{episodes})",
            flush=True,
        )
        return out_mp4
    finally:
        env.close()


def launch_interactive(task: str, policy_json: Optional[Path] = None) -> None:
    import mujoco.viewer

    pol = MLPPolicyRuntime.from_file(policy_json) if (policy_json is not None and Path(policy_json).exists()) else None
    env = _make_env(task, render_mode=None)
    obs, _ = env.reset(seed=42)
    print(
        f"[Viewer] 正在打开 MuJoCo 交互 3D 窗口 (task={task}, policy={'已加载' if pol else '静态展示'})...\n"
        "提示：按住 Ctrl + 右键拖拽方块可实时测试抗干扰；关闭窗口退出。",
        flush=True,
    )
    ep = 1
    with mujoco.viewer.launch_passive(env.model, env.data) as viewer:
        while viewer.is_running():
            t0 = time.perf_counter()
            if pol is not None:
                _, norm_act, _ = pol.predict(obs.tolist())
                act = np.asarray(norm_act, dtype=np.float32)
                obs, rew, term, trunc, info = env.step(act)
                if term or trunc:
                    print(
                        f"  [EP#{ep}] success={info.get('is_success')} block_z={info.get('block_z_cm')}cm "
                        f"dist={info.get('dist_3d_cm')}cm",
                        flush=True,
                    )
                    ep += 1
                    obs, _ = env.reset(seed=42 + ep)
            else:
                mujoco.mj_step(env.model, env.data)
            viewer.sync()
            sleep_s = max(0.0, 0.05 - (time.perf_counter() - t0))
            if sleep_s > 0:
                time.sleep(sleep_s)
    env.close()


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="MasterPi 4B MuJoCo 3D Viewer & Video Renderer")
    parser.add_argument("--task", default="arm", choices=("arm", "mobile"))
    parser.add_argument("--policy", default=None, help="Optional exported policy_*_weights.json")
    parser.add_argument("--camera", default="split", choices=("split", "overview_cam", "wrist_cam"))
    parser.add_argument("--snapshot", default=None, help="Render a single 3D PNG preview and exit")
    parser.add_argument("--record-mp4", default=None, help="Render headless 3D rollout MP4 video and exit")
    parser.add_argument("--episodes", type=int, default=3, help="Number of episodes for --record-mp4")
    args = parser.parse_args(argv)

    pol_path = Path(args.policy) if args.policy else None
    if args.snapshot:
        save_snapshot_png(args.task, Path(args.snapshot), camera=args.camera)
        return 0
    if args.record_mp4:
        record_rollout_mp4(args.task, Path(args.record_mp4), policy_json=pol_path, episodes=args.episodes, camera=args.camera)
        return 0

    launch_interactive(args.task, policy_json=pol_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
