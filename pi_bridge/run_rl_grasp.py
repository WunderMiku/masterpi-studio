"""Standalone On-Device RL Self-Grasper CLI for Raspberry Pi (no phone required!).

Runs MasterPi's Tabular Q-Learning visual grasping loop directly from a Raspberry Pi
terminal (SSH or VNC) with real-time episode, reward, pose, and Q-table output.

Modes:
  - Auto (default): If `masterpi-bridge.service` is running on 127.0.0.1:9040, drives
    `rl_self_grasper` through the local bridge (zero hardware/I2C/camera contention!).
    Otherwise runs directly in-process using `create_hal(mode=...)`.
  - `--direct`: Run directly in-process against HiwonderSDK (stop `masterpi-bridge.service`
    first if using real hardware, or pass `--mode simulator` for instant offline testing).
  - `--test-pose`: Only move the arm to the downward tabletop observation pose, print
    exact servo angles/pulses & ArmIK status, and exit cleanly.

Examples (on Raspberry Pi):
  /opt/masterpi-bridge/.venv/bin/python -m pi_bridge.run_rl_grasp --color red
  /opt/masterpi-bridge/.venv/bin/python -m pi_bridge.run_rl_grasp --color red --pitch -65 --episodes 20
  /opt/masterpi-bridge/.venv/bin/python -m pi_bridge.run_rl_grasp --test-pose
"""

from __future__ import annotations

import argparse
import json
import signal
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

from .hal import create_hal
from .missions import _move_tabletop_observe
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
    diag = health.get("diag") or {}
    print(
        f"[RL-CLI] 已连接到本机 Bridge ({base_url}) | hal={health.get('hal_mode')} "
        f"| camera_ok={diag.get('camera_ok')} | has_arm_ik={diag.get('has_arm_ik')}",
        flush=True,
    )
    if diag.get("last_hw_error"):
        print(f"[RL-CLI] 提示 last_hw_error: {diag.get('last_hw_error')}", flush=True)

    if args.test_pose:
        print(f"[RL-CLI] 测试俯视桌面姿态 (pitch={args.pitch}°)...", flush=True)
        pitch_c = max(-80.0, min(-25.0, float(args.pitch)))
        _http_json(f"{base_url}/api/arm/servos", payload={"servos": {"1": -65}, "duration_ms": 350})
        ik_ok = False
        try:
            ik_res = _http_json(
                f"{base_url}/api/arm/ik",
                payload={
                    "x": 0.0,
                    "y": 7.0,
                    "z": 11.0,
                    "pitch": pitch_c,
                    "pitch_min": -90.0,
                    "pitch_max": 0.0,
                    "duration_ms": 700,
                },
            )
            ik_ok = bool(ik_res.get("ok", False))
        except Exception:
            ik_ok = False
        if not ik_ok:
            delta = round(pitch_c - (-55.0))
            sh = max(-10, min(45, 20 + delta))
            _http_json(
                f"{base_url}/api/arm/servos",
                payload={"servos": {"1": -65, "3": 85, "4": -80, "5": sh, "6": 0}, "duration_ms": 700},
            )
        time.sleep(0.8)
        telem = _http_json(f"{base_url}/api/telemetry")
        print(
            f"[RL-CLI] 姿态就绪: used_ik={ik_ok} obs_pitch={pitch_c} "
            f"servos={telem.get('servos')}",
            flush=True,
        )
        print("[RL-CLI] 姿态测试完成（机械臂保持俯视观测位）。", flush=True)
        return 0

    params = {
        "target_color": args.color,
        "learning_rate": args.lr,
        "epsilon": args.epsilon,
        "obs_pitch": args.pitch,
        "reset_qtable": bool(args.reset),
    }
    _http_json(f"{base_url}/api/programs/rl_self_grasper/start", payload={"params": params})
    print(
        f"[RL-CLI] RL 自学抓取已在本机启动！颜色={args.color}, 俯视角={args.pitch}°, "
        f"α={args.lr:.2f}, ε={args.epsilon:.2f}, 目标轮数={args.episodes or '无限 (Ctrl+C 停止)'}",
        flush=True,
    )

    stop_flag = {"stop": False}

    def _on_sig(_sig: int, _frame: Any) -> None:
        stop_flag["stop"] = True

    signal.signal(signal.SIGINT, _on_sig)
    signal.signal(signal.SIGTERM, _on_sig)

    last_ep = -1
    last_phase = ""
    start_ep: Optional[int] = None
    try:
        while not stop_flag["stop"]:
            telem = _http_json(f"{base_url}/api/telemetry", timeout=2.5)
            mt = telem.get("mission_telemetry") or {}
            ep = int(mt.get("episode", 0))
            if start_ep is None:
                start_ep = ep
            phase = str(mt.get("phase", "?"))
            if ep != last_ep or phase != last_phase:
                sr = float(mt.get("success_rate_pct", 0.0))
                print(
                    f"  [EP#{ep:02d}] phase={phase:14s} | outcome={str(mt.get('last_outcome', '-')):13s} "
                    f"| R={float(mt.get('last_reward', 0.0)):+5.1f} | HIT={mt.get('success_count', 0)} ({sr:.0f}%) "
                    f"| eps={float(mt.get('epsilon', 0.0)):.2f} | state={mt.get('current_state', '-')} "
                    f"best_a={mt.get('best_action', 0)} (Q={float(mt.get('best_q', 0.0)):+.2f})",
                    flush=True,
                )
                last_ep = ep
                last_phase = phase
            if args.episodes > 0 and (ep - start_ep) >= args.episodes:
                print(f"[RL-CLI] 已完成目标 {args.episodes} 轮训练！", flush=True)
                break
            time.sleep(0.35)
    finally:
        try:
            _http_json(f"{base_url}/api/programs/stop", payload={}, timeout=2.5)
        except Exception:
            pass
        print("[RL-CLI] 已安全停止，Q-Table 已保存到磁盘。", flush=True)
    return 0


def _run_direct(args: argparse.Namespace) -> int:
    hal = create_hal(mode=args.mode)
    diag = hal.get_diagnostics() if hasattr(hal, "get_diagnostics") else {}
    print(
        f"[RL-CLI] Direct 模式启动 | hal={hal.mode} | diag={diag}",
        flush=True,
    )

    if args.test_pose:
        try:
            class _MiniRobot:
                def __init__(self, h: Any) -> None:
                    self.hal = h
                def set_pwm_servos(self, s: Dict[int, int], duration_ms: int = 300) -> bool:
                    return self.hal.set_pwm_servos(s, duration_ms=duration_ms)
                def move_arm_ik(self, x: float, y: float, z: float, pitch: float = 0.0,
                                pitch_min: float = -90.0, pitch_max: float = 90.0, duration_ms: int = 500) -> bool:
                    return self.hal.move_arm_ik(x, y, z, pitch, pitch_min, pitch_max, duration_ms)

            used_ik = _move_tabletop_observe(_MiniRobot(hal), duration_ms=700, obs_pitch=args.pitch)
            print(
                f"[RL-CLI] 俯视桌面姿态已下发: used_ik={used_ik} pitch={args.pitch}° servos={hal.get_servos()}",
                flush=True,
            )
            time.sleep(0.8)
            return 0
        finally:
            hal.close()

    runner = ProgramRunner(hal, tick_hz=12.0)
    stop_flag = {"stop": False}

    def _on_sig(_sig: int, _frame: Any) -> None:
        stop_flag["stop"] = True

    signal.signal(signal.SIGINT, _on_sig)
    signal.signal(signal.SIGTERM, _on_sig)

    params = {
        "target_color": args.color,
        "learning_rate": args.lr,
        "epsilon": args.epsilon,
        "obs_pitch": args.pitch,
        "reset_qtable": bool(args.reset),
    }
    try:
        runner.start_program("rl_self_grasper", params)
        print(
            f"[RL-CLI] RL 自学抓取直接运行中！颜色={args.color}, 俯视角={args.pitch}°, "
            f"α={args.lr:.2f}, ε={args.epsilon:.2f}, 目标轮数={args.episodes or '无限 (Ctrl+C 停止)'}",
            flush=True,
        )
        last_ep = -1
        last_phase = ""
        start_ep: Optional[int] = None
        while not stop_flag["stop"]:
            st = runner.get_status()
            if st.get("last_error"):
                print(f"[RL-CLI] ERROR: {st['last_error']}", file=sys.stderr, flush=True)
                return 1
            mt = st.get("mission_telemetry") or {}
            ep = int(mt.get("episode", 0))
            if start_ep is None:
                start_ep = ep
            phase = str(mt.get("phase", "?"))
            if ep != last_ep or phase != last_phase:
                sr = float(mt.get("success_rate_pct", 0.0))
                print(
                    f"  [EP#{ep:02d}] phase={phase:14s} | outcome={str(mt.get('last_outcome', '-')):13s} "
                    f"| R={float(mt.get('last_reward', 0.0)):+5.1f} | HIT={mt.get('success_count', 0)} ({sr:.0f}%) "
                    f"| eps={float(mt.get('epsilon', 0.0)):.2f} | state={mt.get('current_state', '-')} "
                    f"best_a={mt.get('best_action', 0)} (Q={float(mt.get('best_q', 0.0)):+.2f})",
                    flush=True,
                )
                last_ep = ep
                last_phase = phase
            if args.episodes > 0 and (ep - start_ep) >= args.episodes:
                print(f"[RL-CLI] 已完成目标 {args.episodes} 轮训练！", flush=True)
                break
            time.sleep(0.25)
    finally:
        runner.stop_program(reason="cli_exit")
        hal.close()
        print("[RL-CLI] 已安全停止，Q-Table 已保存到磁盘。", flush=True)
    return 0


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="MasterPi On-Device RL Self-Grasper (no phone required)")
    parser.add_argument("--color", default="red", choices=("red", "green", "blue"), help="Target block color")
    parser.add_argument("--pitch", type=float, default=-60.0, help="Observation downward pitch angle (-80..-25 deg)")
    parser.add_argument("--lr", type=float, default=0.45, help="Q-learning alpha (0.05..0.95)")
    parser.add_argument("--epsilon", type=float, default=0.60, help="Initial exploration rate (0.05..0.95)")
    parser.add_argument("--episodes", type=int, default=0, help="Stop automatically after N episodes (0 = continuous)")
    parser.add_argument("--reset", action="store_true", help="Reset saved Q-Table before starting")
    parser.add_argument("--direct", action="store_true", help="Run directly in-process instead of local :9040 bridge")
    parser.add_argument("--mode", default="auto", choices=("auto", "rpi4b", "rpi5", "simulator"), help="HAL mode for --direct")
    parser.add_argument("--bridge-url", default="http://127.0.0.1:9040", help="Local bridge URL")
    parser.add_argument("--test-pose", action="store_true", help="Only move to downward tabletop observe pose and exit")
    args = parser.parse_args(argv)

    if not args.direct:
        health = _bridge_alive(args.bridge_url)
        if health is not None:
            return _run_via_bridge(args, args.bridge_url, health)
        print(f"[RL-CLI] 未检测到本机 Bridge ({args.bridge_url})，自动切换为 Direct 本机直跑模式...", flush=True)

    return _run_direct(args)


if __name__ == "__main__":
    sys.exit(main())
