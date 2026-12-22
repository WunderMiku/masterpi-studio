"""Interactive Subjective Color & White-Balance Calibration CLI for MasterPi 4B.

Combines Gray-World Auto White Balance + HSV + Connected-Component clustering with
a fast human-in-the-loop visual check so you can visually verify with your own eyes
that MasterPi locks cleanly onto ONLY your target block under your room's lighting.

Usage on Raspberry Pi:
  /opt/masterpi-bridge/.venv/bin/python -m pi_bridge.calibrate_color --color red

Controls inside the interactive prompt:
  s       : Sample the block placed inside the center cyan crosshair box
  Enter/c : Re-capture & visually verify current detection (move block around desk!)
  + / -   : Loosen / tighten HSV tolerance in real time
  w       : Toggle Gray-World Auto White Balance (AWB) on/off
  r       : Reset to built-in defaults
  y       : Save & hot-apply to running :9040 Bridge (no service restart needed!)
  q       : Quit without saving
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore

from .hal import create_hal
from .missions import (
    DEFAULT_COLOR_PROFILES,
    DEFAULT_COLOR_PROFILE_PATH,
    _m6_move_mujoco_observe,
    detect_color_blobs,
    draw_hud_badge,
    load_color_profiles,
    sample_center_color_hsv,
    save_color_profiles,
)


def _http_json(url: str, payload: Optional[Dict[str, Any]] = None, timeout: float = 3.0) -> Dict[str, Any]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw) if raw else {}


def _http_bytes(url: str, timeout: float = 3.0) -> bytes:
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def render_color_check_overlay(
    frame: Any,
    color: str,
    profiles: Dict[str, Dict[str, Any]],
) -> Any:
    """Annotate frame with center cyan sample box, detected blob green bbox, and HSV/AWB HUD."""
    if Image is None or frame is None:
        return frame
    img = frame.copy() if isinstance(frame, Image.Image) else Image.open(io.BytesIO(frame)).convert("RGB")
    draw = ImageDraw.Draw(img)
    w, h = img.size

    # Center 10% cyan sampling box + crosshair
    bw = max(24, int(w * 0.10))
    bh = max(24, int(h * 0.10))
    cx, cy = w // 2, h // 2
    draw.rectangle([cx - bw // 2, cy - bh // 2, cx + bw // 2, cy + bh // 2], outline=(34, 211, 238), width=2)
    draw.line([(cx - 10, cy), (cx + 10, cy)], fill=(34, 211, 238), width=1)
    draw.line([(cx, cy - 10), (cx, cy + 10)], fill=(34, 211, 238), width=1)

    blobs = detect_color_blobs(img, colors=[color], min_pixels=10, profiles=profiles)
    cfg = profiles.get(color, DEFAULT_COLOR_PROFILES["red"])
    if blobs:
        b = blobs[0]
        draw.rectangle([b["x0"], b["y0"], b["x1"], b["y1"]], outline=(34, 197, 94), width=3)
        draw.ellipse([b["cx"] - 5, b["cy"] - 5, b["cx"] + 5, b["cy"] + 5], fill=(250, 204, 21))
        hud = (
            f"CHECK [{color.upper()}] LOCKED ({b['cx']},{b['cy']}) area={b['area']} "
            f"clusters={b.get('components', 1)} | H={cfg['h_center']}+/-{cfg['h_tol']} "
            f"S>={cfg['s_min']} V>={cfg['v_min']} AWB={cfg.get('awb', True)}"
        )
        draw_hud_badge(img, hud, (20, 83, 45), (134, 239, 172), xy=(10, 10))
    else:
        hud = (
            f"CHECK [{color.upper()}] NOT FOUND | H={cfg['h_center']}+/-{cfg['h_tol']} "
            f"S>={cfg['s_min']} V>={cfg['v_min']} AWB={cfg.get('awb', True)}"
        )
        draw_hud_badge(img, hud, (127, 29, 29), (254, 202, 202), xy=(10, 10))
    return img, blobs


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="Interactive MasterPi 4B Color & White-Balance Subjective Calibration")
    parser.add_argument("--color", default="red", choices=("red", "green", "blue"))
    parser.add_argument("--bridge", default="http://127.0.0.1:9040", help="Running local pi_bridge URL")
    parser.add_argument("--direct", action="store_true", help="Open HAL directly instead of local bridge")
    parser.add_argument("--mode", default="auto", choices=("auto", "rpi5", "rpi4b", "simulator"))
    parser.add_argument("--snapshot-out", default="/tmp/color_check.jpg", help="Annotated JPEG path for visual inspection")
    parser.add_argument("--out", default=str(DEFAULT_COLOR_PROFILE_PATH), help="Output color_profile.json path")
    args = parser.parse_args(argv)

    color = args.color.lower()
    profiles = load_color_profiles(Path(args.out))
    cfg = dict(profiles.get(color, DEFAULT_COLOR_PROFILES[color]))

    use_bridge = False
    hal = None
    if not args.direct:
        try:
            health = _http_json(f"{args.bridge.rstrip('/')}/api/health", timeout=1.5)
            if health.get("ok"):
                use_bridge = True
                # Move arm to safe downward observe pose via Bridge servo endpoint
                from .policy_runtime import MUJOCO_GRIP_MAX_M, MUJOCO_INIT_TCP_M, mujoco_tcp_to_servo_degs
                degs = mujoco_tcp_to_servo_degs(*MUJOCO_INIT_TCP_M, MUJOCO_GRIP_MAX_M)
                _http_json(
                    f"{args.bridge.rstrip('/')}/api/arm/servos",
                    payload={"servos": {str(k): int(v) for k, v in degs.items()}, "duration_ms": 700},
                    timeout=2.5,
                )
        except Exception:
            use_bridge = False

    if not use_bridge:
        hal = create_hal(mode=args.mode)

        class _MiniRob:
            def __init__(self, h: Any) -> None:
                self.hal = h

            def set_pwm_servos(self, s: Dict[int, int], duration_ms: int = 600) -> bool:
                return self.hal.set_pwm_servos(s, duration_ms)

        _m6_move_mujoco_observe(_MiniRob(hal), duration_ms=700)

    def _grab_frame() -> Any:
        if use_bridge:
            raw = _http_bytes(f"{args.bridge.rstrip('/')}/snapshot", timeout=3.0)
            return Image.open(io.BytesIO(raw)).convert("RGB")
        return hal.get_frame()  # type: ignore[union-attr]

    def _push_live_preview(cur_profiles: Dict[str, Dict[str, Any]]) -> None:
        if use_bridge:
            try:
                _http_json(f"{args.bridge.rstrip('/')}/api/color/profile", payload=cur_profiles, timeout=2.0)
            except Exception:
                pass

    print(
        f"\n[ColorCalib] 主观颜色 & 白平衡校验已启动 (目标颜色={color}, via={'bridge' if use_bridge else 'direct'})\n"
        f"  1) 机械臂已平稳摆到 -55° 俯视桌面位。\n"
        f"  2) 浏览器打开实时叠加预览: {args.bridge.rstrip('/')}/api/color/preview.jpg?color={color}\n"
        f"     (或在树莓派本地查看叠加图: {args.snapshot_out})\n"
        f"  操作指令:\n"
        f"    s     = 吸色采样（先把色块放到画面正中青色框里）\n"
        f"    Enter = 刷新主观校验（把色块挪到桌面各处测试是否稳锁、无误检）\n"
        f"    + / - = 放宽 / 收紧 HSV 阈值\n"
        f"    w     = 开关 Gray-World 自动白平衡\n"
        f"    r     = 恢复默认阈值\n"
        f"    y     = 确认满意并保存生效\n"
        f"    q     = 退出不保存\n",
        flush=True,
    )

    try:
        while True:
            frame = _grab_frame()
            profiles[color] = dict(cfg)
            overlay, blobs = render_color_check_overlay(frame, color, profiles)
            if overlay is not None and args.snapshot_out:
                try:
                    Path(args.snapshot_out).parent.mkdir(parents=True, exist_ok=True)
                    overlay.save(args.snapshot_out, format="JPEG", quality=88)
                except Exception:
                    pass

            if blobs:
                b = blobs[0]
                status_line = (
                    f"LOCKED 中心=({b['cx']},{b['cy']}) 面积={b['area']}px "
                    f"连通块数={b.get('components', 1)} AWB增益={b.get('awb_gains')}"
                )
            else:
                status_line = "NOT FOUND (未检测到目标色块)"

            print(
                f"  [状态] {status_line}\n"
                f"  [参数] H={cfg['h_center']}±{cfg['h_tol']} | S>={cfg['s_min']} | V>={cfg['v_min']} | AWB={cfg.get('awb', True)}",
                flush=True,
            )

            try:
                cmd = input("输入指令 [s吸色 / Enter刷新 / +放宽 / -收紧 / w白平衡 / r重置 / y保存 / q退出]: ").strip().lower()
            except EOFError:
                break

            if cmd == "s":
                sampled = sample_center_color_hsv(frame, box_frac=0.10, awb=bool(cfg.get("awb", True)))
                cfg.update(sampled)
                profiles[color] = dict(cfg)
                _push_live_preview(profiles)
                print(f"  -> 已从正中青色框完成吸色采样！新参数: {cfg}", flush=True)
            elif cmd == "+":
                cfg["h_tol"] = round(min(50.0, float(cfg["h_tol"]) + 4.0), 1)
                cfg["s_min"] = round(max(0.12, float(cfg["s_min"]) - 0.04), 3)
                cfg["v_min"] = round(max(0.10, float(cfg["v_min"]) - 0.04), 3)
                cfg["calibrated"] = True
                profiles[color] = dict(cfg)
                _push_live_preview(profiles)
                print("  -> 已放宽阈值 (+)", flush=True)
            elif cmd == "-":
                cfg["h_tol"] = round(max(8.0, float(cfg["h_tol"]) - 4.0), 1)
                cfg["s_min"] = round(min(0.80, float(cfg["s_min"]) + 0.04), 3)
                cfg["v_min"] = round(min(0.75, float(cfg["v_min"]) + 0.04), 3)
                cfg["calibrated"] = True
                profiles[color] = dict(cfg)
                _push_live_preview(profiles)
                print("  -> 已收紧阈值 (-)", flush=True)
            elif cmd == "w":
                cfg["awb"] = not bool(cfg.get("awb", True))
                profiles[color] = dict(cfg)
                _push_live_preview(profiles)
                print(f"  -> 已切换自动白平衡 AWB = {cfg['awb']}", flush=True)
            elif cmd == "r":
                cfg = dict(DEFAULT_COLOR_PROFILES[color])
                profiles[color] = dict(cfg)
                _push_live_preview(profiles)
                print("  -> 已重置为默认阈值", flush=True)
            elif cmd == "y":
                profiles[color] = dict(cfg)
                saved = save_color_profiles(profiles, Path(args.out))
                _push_live_preview(profiles)
                print(f"[ColorCalib] 已保存并热同步颜色配置: {saved}", flush=True)
                return 0
            elif cmd == "q":
                print("[ColorCalib] 已退出（未修改磁盘配置）。", flush=True)
                return 0
    finally:
        if hal is not None:
            hal.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
