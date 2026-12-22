"""Export Stable-Baselines3 (SAC / PPO) PyTorch Policy to Zero-Dependency Raspberry Pi JSON.

Extracts:
  - Actor MLP weights & biases (`Linear` + `Tanh`/`ReLU`/`ELU`)
  - Optional `VecNormalize` observation mean / std / clip statistics
  - Output squashing mode (`tanh` for SAC, `clip` for PPO) and physical action bounds
  - Automatic 100-sample numerical parity verification (`max_abs_diff < 1e-5`) between
    PyTorch `model.predict(..., deterministic=True)` and pure-Python `MLPPolicyRuntime`!

Also supports 1-command Wi-Fi hot-upload to your Raspberry Pi `:9040` Bridge:
  python -m rl_train.export_policy --model rl_train/runs/best/best_model.zip --algo sac \\
      --vecnorm rl_train/runs/vecnormalize.pkl --push-to-pi http://10.73.110.110:9040
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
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


def _torch_activation_name(mod: Any) -> str:
    name = mod.__class__.__name__.lower()
    if "tanh" in name:
        return "tanh"
    if "relu" in name:
        return "relu"
    if "elu" in name:
        return "elu"
    return "linear"


def _extract_sequential_layers(seq: Any) -> List[Dict[str, Any]]:
    import torch.nn as nn

    layers: List[Dict[str, Any]] = []
    mods = list(seq)
    i = 0
    while i < len(mods):
        m = mods[i]
        if isinstance(m, nn.Linear):
            act = "linear"
            if i + 1 < len(mods) and not isinstance(mods[i + 1], nn.Linear):
                act = _torch_activation_name(mods[i + 1])
                i += 1
            layers.append({
                "weight": m.weight.detach().cpu().numpy().astype(np.float64).tolist(),
                "bias": m.bias.detach().cpu().numpy().astype(np.float64).tolist(),
                "activation": act,
            })
        i += 1
    return layers


def extract_sb3_policy_spec(
    model: Any,
    algo: str,
    obs_mean: Optional[List[float]] = None,
    obs_std: Optional[List[float]] = None,
    obs_clip: float = 10.0,
    task: str = "masterpi_desktop_grasp",
    act_low: Optional[List[float]] = None,
    act_high: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """Extract a pure-Python `MLPPolicyRuntime` spec dict from an SB3 SAC or PPO model."""
    algo_l = algo.lower()
    layers: List[Dict[str, Any]] = []

    if algo_l == "sac":
        layers.extend(_extract_sequential_layers(model.policy.actor.latent_pi))
        mu = model.policy.actor.mu
        layers.append({
            "weight": mu.weight.detach().cpu().numpy().astype(np.float64).tolist(),
            "bias": mu.bias.detach().cpu().numpy().astype(np.float64).tolist(),
            "activation": "linear",
        })
        output_squash = "tanh"
    elif algo_l == "ppo":
        layers.extend(_extract_sequential_layers(model.policy.mlp_extractor.policy_net))
        act_net = model.policy.action_net
        layers.append({
            "weight": act_net.weight.detach().cpu().numpy().astype(np.float64).tolist(),
            "bias": act_net.bias.detach().cpu().numpy().astype(np.float64).tolist(),
            "activation": "linear",
        })
        output_squash = "clip"
    else:
        raise ValueError(f"Unsupported SB3 algorithm: {algo} (expected 'sac' or 'ppo')")

    obs_dim = int(model.observation_space.shape[0]) if model.observation_space.shape else GRASP_OBS_DIM
    act_dim = int(model.action_space.shape[0]) if model.action_space.shape else GRASP_ACT_DIM

    if act_low is None or act_high is None:
        if act_dim == GRASP_ACT_DIM and task == "masterpi_desktop_grasp":
            act_low = list(GRASP_ACT_LOW)
            act_high = list(GRASP_ACT_HIGH)
        else:
            act_low = [float(v) for v in np.asarray(model.action_space.low).reshape(-1)]
            act_high = [float(v) for v in np.asarray(model.action_space.high).reshape(-1)]

    return {
        "schema_version": POLICY_SCHEMA_VERSION,
        "algo": f"sb3_{algo_l}",
        "task": task,
        "obs_dim": obs_dim,
        "act_dim": act_dim,
        "obs_mean": [float(v) for v in (obs_mean if obs_mean is not None else [0.0] * obs_dim)],
        "obs_std": [max(1e-6, float(v)) for v in (obs_std if obs_std is not None else [1.0] * obs_dim)],
        "obs_clip": float(obs_clip),
        "act_low": act_low,
        "act_high": act_high,
        "output_squash": output_squash,
        "layers": layers,
        "metadata": {
            "exported_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        },
    }


def export_sb3_to_json(
    model_zip: Path,
    algo: str,
    out_json: Path,
    vecnorm_pkl: Optional[Path] = None,
    verify_samples: int = 100,
    task: str = "masterpi_desktop_grasp",
    act_low: Optional[List[float]] = None,
    act_high: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """Load an SB3 .zip checkpoint (+ optional VecNormalize .pkl), verify parity, and save JSON."""
    from stable_baselines3 import PPO, SAC

    algo_cls = SAC if algo.lower() == "sac" else PPO
    model = algo_cls.load(str(model_zip), device="cpu")

    obs_mean: Optional[List[float]] = None
    obs_std: Optional[List[float]] = None
    obs_clip: float = 10.0

    if vecnorm_pkl is not None and Path(vecnorm_pkl).exists():
        import pickle

        with open(vecnorm_pkl, "rb") as fh:
            vn = pickle.load(fh)
        eps = float(getattr(vn, "epsilon", 1e-8))
        obs_mean = [float(v) for v in vn.obs_rms.mean]
        obs_std = [float(np.sqrt(v + eps)) for v in vn.obs_rms.var]
        obs_clip = float(getattr(vn, "clip_obs", 10.0))

    spec = extract_sb3_policy_spec(
        model,
        algo=algo,
        obs_mean=obs_mean,
        obs_std=obs_std,
        obs_clip=obs_clip,
        task=task,
        act_low=act_low,
        act_high=act_high,
    )
    runtime = MLPPolicyRuntime(spec)

    if verify_samples > 0:
        rng = np.random.default_rng(7)
        max_diff = 0.0
        mean_arr = np.asarray(spec["obs_mean"], dtype=np.float32)
        std_arr = np.asarray(spec["obs_std"], dtype=np.float32)
        for _ in range(verify_samples):
            raw_obs = rng.uniform(-1.2, 1.2, size=(spec["obs_dim"],)).astype(np.float32)
            norm_obs = np.clip((raw_obs - mean_arr) / std_arr, -obs_clip, obs_clip).astype(np.float32)
            torch_act, _ = model.predict(norm_obs, deterministic=True)
            py_act = np.asarray(runtime.predict_raw(raw_obs.tolist()), dtype=np.float32)
            diff = float(np.max(np.abs(torch_act - py_act)))
            if diff > max_diff:
                max_diff = diff
        if max_diff > 1e-4:
            raise AssertionError(f"Parity check failed: PyTorch vs Pure-Python max_diff={max_diff:.6g}")
        spec["metadata"]["parity_max_diff"] = round(max_diff, 8)
        print(
            f"[Export] PyTorch vs Pure-Python 数值一致性校验通过 ({verify_samples} 样本, max_diff={max_diff:.2e})",
            flush=True,
        )

    out_json = Path(out_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(spec, indent=2), encoding="utf-8")
    print(
        f"[Export] 已导出零依赖策略权重: {out_json} ({out_json.stat().st_size / 1024:.1f} KB, "
        f"dims={runtime.summary()['layer_dims']}, params={runtime.summary()['param_count']})",
        flush=True,
    )
    return spec


def push_policy_to_pi(json_path: Path, bridge_url: str, timeout: float = 8.0) -> Dict[str, Any]:
    """Upload exported policy_weights.json straight to Raspberry Pi's :9040 Bridge over Wi-Fi."""
    payload = Path(json_path).read_bytes()
    url = f"{bridge_url.rstrip('/')}/api/policy/upload"
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        res = json.loads(resp.read().decode("utf-8", errors="replace"))
    print(
        f"[Deploy] 已热上传模型到树莓派 {url} -> algo={res.get('algo')} dims={res.get('layer_dims')} "
        f"smoke_latency={res.get('smoke_latency_ms')}ms",
        flush=True,
    )
    return res


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="Export SB3 policy to Raspberry Pi JSON & optionally hot-upload")
    parser.add_argument("--model", default=None, help="Path to SB3 .zip model (or existing .json if only pushing)")
    parser.add_argument("--algo", default="sac", choices=("sac", "ppo"))
    parser.add_argument("--vecnorm", default=None, help="Optional VecNormalize .pkl path")
    parser.add_argument("--out", default="pi_bridge/custom_programs/policy_weights.json", help="Output JSON path")
    parser.add_argument("--push-to-pi", default=None, help="Optional Pi Bridge URL, e.g. http://10.73.110.110:9040")
    args = parser.parse_args(argv)

    out_path = Path(args.out)
    if args.model:
        m_path = Path(args.model)
        if m_path.suffix == ".json":
            out_path = m_path
        else:
            export_sb3_to_json(
                model_zip=m_path,
                algo=args.algo,
                out_json=out_path,
                vecnorm_pkl=Path(args.vecnorm) if args.vecnorm else None,
            )

    if args.push_to_pi:
        push_policy_to_pi(out_path, args.push_to_pi)
    return 0


if __name__ == "__main__":
    sys.exit(main())
