"""Standalone On-Device Neural RL Policy Runner CLI for Raspberry Pi 4B.

Loads an exported zero-dependency `policy_weights.json` (trained on PC with PyTorch/SB3
or the NumPy trainer) and executes continuous tabletop visual grasping directly on
MasterPi — no phone required!

Supports:
  - `--dry-run`: Only predicts (X, Y, Z) target coordinates and draws them on the live
    camera overlay WITHOUT lowering the robotic arm (safest first real-robot check!).
  - Auto-bridge mode (default): Reuses running `masterpi-bridge.service` on `:9040`.
  - `--direct`: Runs directly in-process via `create_hal(mode=...)`.

Examples on Raspberry Pi:
  /opt/masterpi-bridge/.venv/bin/python -m pi_bridge.run_policy --dry-run --color red
  /opt/masterpi-bridge/.venv/bin/python -m pi_bridge.run_policy --color red --episodes 10
"""

from __future__ import annotations

import argparse
import json
import signal
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

from .hal import create_hal
from .policy_runtime import DEFAULT_POLICY_PATH, MLPPolicyRuntime
from .program_runner import ProgramRunner


def _http_json(url: str, payload: Optional[Dict[str, Any]] = None, timeout: float = 3.0) -> Dict[str, Any]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw) if raw else {}


def _bridge_alive(base_url: str) -> Optional[Dict[str, Any]]:
    try:
        return _http_json(f"{base_url.rstrip('/')}/api/health", timeout=1.5)
    except Exception:
        return None


def _run_via_bridge(args: argparse.Namespace, base_url: str, health: Dict[str, Any]) -> int:
    # Push local model file first if caller passed a custom path
    model_path = Path(args.model)
    if model_path.exists():
        spec = json.loads(model_path.read_text(encoding="utf-8"))
        up = _http_json(f"{base_url}/api/policy/upload", payload=spec, timeout=5.0)
        print(
            f"[Policy-CLI] 已同步模型到本机 Bridge: algo={up.get('algo')} "
            f"dims={up.get('layer_dims')} params={up.get('param_count')}",
            flush=True,
        )

    params = {
        "target_color": args.color,
        "obs_pitch": args.pitch,
        "dry_run": bool(args.dry_run),
        "model_path": str(model_path) if model_path.exists() else str(DEFAULT_POLICY_PATH),
    }
    _http_json(f"{base_url}/api/programs/rl_policy_runner/start", payload={"params": params})
    mode_tag = "DRY-RUN（仅预测不落臂）" if args.dry_run else "实机抓取"
    print(
        f"[Policy-CLI] 神经网络策略已启动 [{mode_tag}] | hal={health.get('hal_mode')} "
        f"| 颜色={args.color} | 俯视角={args.pitch}° | 目标轮数={args.episodes or '无限 (Ctrl+C 停止)'}",
        flush=True,
    )

    stop_flag = {"stop": False}

    def _on_sig(_sig: int, _frame: Any) -> None:
        stop_flag["stop"] = True

    signal.signal(signal.SIGINT, _on_sig)
    signal.signal(signal.SIGTERM, _on_sig)

    last_key = ""
    start_attempts: Optional[int] = None
    try:
        while not stop_flag["stop"]:
            telem = _http_json(f"{base_url}/api/telemetry", timeout=2.5)
            mt = telem.get("mission_telemetry") or {}
            attempts = int(mt.get("attempts", 0))
            if start_attempts is None:
                start_attempts = attempts
            phase = str(mt.get("phase", "?"))
            pred = mt.get("predicted_xyz") or [0.0, 0.0, 0.0]
            key = f"{attempts}:{phase}:{round(float(pred[0]), 1)}:{round(float(pred[1]), 1)}:{mt.get('mj_step', 0)}"
            if key != last_key:
                pulses = mt.get("mj_pulses") or {}
                p_str = (
                    f" | pwm(1,3,4,5,6)=({pulses.get('1', pulses.get(1))},"
                    f"{pulses.get('3', pulses.get(3))},{pulses.get('4', pulses.get(4))},"
                    f"{pulses.get('5', pulses.get(5))},{pulses.get('6', pulses.get(6))})"
                    if pulses else ""
                )
                print(
                    f"  [TRY#{attempts:02d}] phase={phase:14s} | pos=({pred[0]:+5.2f}, {pred[1]:5.2f}, {pred[2]:4.2f})cm "
                    f"| infer={float(mt.get('infer_ms', 0.0)):.2f}ms | HIT={mt.get('success_count', 0)}"
                    f"{p_str} | outcome={mt.get('last_outcome', '-')}",
                    flush=True,
                )
                last_key = key
            if args.episodes > 0 and (attempts - start_attempts) >= args.episodes:
                print(f"[Policy-CLI] 已完成 {args.episodes} 次策略执行！", flush=True)
                break
            time.sleep(0.30)
    finally:
        try:
            _http_json(f"{base_url}/api/programs/stop", payload={}, timeout=2.5)
        except Exception:
            pass
        print("[Policy-CLI] 已安全停止。", flush=True)
    return 0


def _run_direct(args: argparse.Namespace) -> int:
    model_path = Path(args.model)
    pol = MLPPolicyRuntime.from_file(model_path)
    info = pol.summary()
    print(
        f"[Policy-CLI] Direct 模式加载模型成功: {model_path} "
        f"(algo={info['algo']}, dims={info['layer_dims']}, params={info['param_count']})",
        flush=True,
    )

    hal = create_hal(mode=args.mode)
    runner = ProgramRunner(hal, tick_hz=12.0)
    stop_flag = {"stop": False}

    def _on_sig(_sig: int, _frame: Any) -> None:
        stop_flag["stop"] = True

    signal.signal(signal.SIGINT, _on_sig)
    signal.signal(signal.SIGTERM, _on_sig)

    try:
        runner.start_program(
            "rl_policy_runner",
            {
                "target_color": args.color,
                "obs_pitch": args.pitch,
                "dry_run": bool(args.dry_run),
                "model_path": str(model_path),
            },
        )
        last_key = ""
        start_attempts: Optional[int] = None
        while not stop_flag["stop"]:
            st = runner.get_status()
            if st.get("last_error"):
                print(f"[Policy-CLI] ERROR: {st['last_error']}", file=sys.stderr, flush=True)
                return 1
            mt = st.get("mission_telemetry") or {}
            attempts = int(mt.get("attempts", 0))
            if start_attempts is None:
                start_attempts = attempts
            phase = str(mt.get("phase", "?"))
            pred = mt.get("predicted_xyz") or [0.0, 0.0, 0.0]
            key = f"{attempts}:{phase}:{round(float(pred[0]), 1)}:{round(float(pred[1]), 1)}"
            if key != last_key:
                print(
                    f"  [TRY#{attempts:02d}] phase={phase:14s} | pred=({pred[0]:+5.2f}, {pred[1]:5.2f}, {pred[2]:4.2f})cm "
                    f"| infer={float(mt.get('infer_ms', 0.0)):.2f}ms | HIT={mt.get('success_count', 0)} "
                    f"| outcome={mt.get('last_outcome', '-')}",
                    flush=True,
                )
                last_key = key
            if args.episodes > 0 and (attempts - start_attempts) >= args.episodes:
                print(f"[Policy-CLI] 已完成 {args.episodes} 次策略执行！", flush=True)
                break
            time.sleep(0.25)
    finally:
        runner.stop_program(reason="cli_exit")
        hal.close()
        print("[Policy-CLI] 已安全停止。", flush=True)
    return 0


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="MasterPi On-Device Exported Neural RL Policy Runner")
    parser.add_argument("--model", default=str(DEFAULT_POLICY_PATH), help="Path to exported policy_weights.json")
    parser.add_argument("--color", default="red", choices=("red", "green", "blue"), help="Target block color")
    parser.add_argument("--pitch", type=float, default=-60.0, help="Observation downward pitch (-80..-25 deg)")
    parser.add_argument("--dry-run", action="store_true", help="Predict only without moving arm down to grasp")
    parser.add_argument("--episodes", type=int, default=0, help="Stop after N grasp attempts (0 = continuous)")
    parser.add_argument("--direct", action="store_true", help="Run directly in-process instead of local :9040 bridge")
    parser.add_argument("--mode", default="auto", choices=("auto", "rpi4b", "rpi5", "simulator"))
    parser.add_argument("--bridge-url", default="http://127.0.0.1:9040", help="Local bridge URL")
    args = parser.parse_args(argv)

    if not args.direct:
        health = _bridge_alive(args.bridge_url)
        if health is not None:
            return _run_via_bridge(args, args.bridge_url, health)
        print(f"[Policy-CLI] 未检测到本机 Bridge ({args.bridge_url})，切换为 Direct 模式...", flush=True)

    return _run_direct(args)


if __name__ == "__main__":
    sys.exit(main())
