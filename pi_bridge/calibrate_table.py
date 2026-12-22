"""30-Second Guided Tabletop Camera Calibration for MasterPi 4B Sim2Real.

Fits a 2D affine mapping between camera pixel centroids (cx, cy) and MasterPi ArmIK
tabletop coordinates (x_cm, y_cm) while the arm holds the standard downward tabletop
observation pose `(0, 7, 11), pitch=-60 deg`.

Saves `pi_bridge/custom_programs/table_calibration.json` which is shared by:
  - PC Simulator (`rl_train/masterpi_env.py --calib table_calibration.json`)
  - Raspberry Pi Policy Runtime (`pi_bridge/missions.py` / `pi_bridge/run_policy.py`)

Usage on Raspberry Pi (SSH or VNC terminal):
  /opt/masterpi-bridge/.venv/bin/python -m pi_bridge.calibrate_table --color red
"""

from __future__ import annotations

import argparse
import io
import json
import math
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image

from .hal import create_hal
from .missions import _move_tabletop_observe, detect_color_blobs
from .policy_runtime import (
    DEFAULT_CALIB_PATH,
    DEFAULT_PIXEL_TO_TABLE,
    DEFAULT_TABLE_TO_PIXEL,
    apply_affine_2d,
    fit_affine_2d,
)

DEFAULT_CAL_POINTS: Tuple[Tuple[float, float], ...] = (
    (-5.0, 14.0),  # Front-Left (near)
    (5.0, 14.0),   # Front-Right (near)
    (-5.0, 18.0),  # Far-Left
    (5.0, 18.0),   # Far-Right
)


def _http_json(url: str, payload: Optional[Dict[str, Any]] = None, timeout: float = 3.0) -> Dict[str, Any]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw) if raw else {}


def _http_snapshot(base_url: str, timeout: float = 3.0) -> Image.Image:
    req = urllib.request.Request(f"{base_url.rstrip('/')}/snapshot")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return Image.open(io.BytesIO(resp.read())).convert("RGB")


def _move_observe_bridge(base_url: str, pitch: float) -> None:
    pitch_c = max(-80.0, min(-25.0, float(pitch)))
    _http_json(f"{base_url}/api/arm/servos", payload={"servos": {"1": -65}, "duration_ms": 350})
    ik_ok = False
    try:
        r = _http_json(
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
        ik_ok = bool(r.get("ok", False))
    except Exception:
        ik_ok = False
    if not ik_ok:
        delta = round(pitch_c - (-55.0))
        sh = max(-10, min(45, 20 + delta))
        _http_json(
            f"{base_url}/api/arm/servos",
            payload={"servos": {"1": -65, "3": 85, "4": -80, "5": sh, "6": 0}, "duration_ms": 700},
        )


def _sample_blob_center(
    get_frame_fn: Any,
    color: str,
    samples: int = 5,
    timeout_s: float = 5.0,
) -> Tuple[float, float, Tuple[int, int]]:
    xs: List[float] = []
    ys: List[float] = []
    frame_size = (640, 480)
    deadline = time.time() + timeout_s
    while len(xs) < samples and time.time() < deadline:
        img = get_frame_fn()
        if img is not None:
            frame_size = (img.size[0], img.size[1])
            blobs = detect_color_blobs(img, colors=[color], min_pixels=10)
            if blobs:
                xs.append(float(blobs[0]["cx"]))
                ys.append(float(blobs[0]["cy"]))
        time.sleep(0.12)
    if not xs:
        raise RuntimeError(f"未能检测到 {color} 色块，请检查光线并确保色块在机械臂正前方桌面视野内。")
    return (sum(xs) / len(xs), sum(ys) / len(ys), frame_size)


def save_calibration(
    pixel_pts: List[Tuple[float, float]],
    table_pts: List[Tuple[float, float]],
    obs_pitch: float,
    frame_size: Tuple[int, int],
    out_path: Path,
) -> Dict[str, Any]:
    p2t = fit_affine_2d(pixel_pts, table_pts)
    t2p = fit_affine_2d(table_pts, pixel_pts)

    sq_errs: List[float] = []
    point_records: List[Dict[str, Any]] = []
    for (u, v), (tx, ty) in zip(pixel_pts, table_pts):
        px, py = apply_affine_2d(p2t, u, v)
        err = math.hypot(px - tx, py - ty)
        sq_errs.append(err * err)
        point_records.append({
            "pixel": [round(u, 1), round(v, 1)],
            "table_cm": [round(tx, 2), round(ty, 2)],
            "pred_cm": [round(px, 2), round(py, 2)],
            "err_cm": round(err, 3),
        })
    rmse_cm = round(math.sqrt(sum(sq_errs) / max(1, len(sq_errs))), 3)

    payload: Dict[str, Any] = {
        "calibrated": True,
        "obs_pitch": round(float(obs_pitch), 1),
        "frame_size": [int(frame_size[0]), int(frame_size[1])],
        "pixel_to_table": p2t,
        "table_to_pixel": t2p,
        "rmse_cm": rmse_cm,
        "points": point_records,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="MasterPi 4B 30-Second Tabletop Camera Calibration")
    parser.add_argument("--color", default="red", choices=("red", "green", "blue"), help="Calibration block color")
    parser.add_argument("--pitch", type=float, default=-60.0, help="Observation pitch angle (-80..-25 deg)")
    parser.add_argument("--bridge-url", default="http://127.0.0.1:9040", help="Local bridge URL")
    parser.add_argument("--direct", action="store_true", help="Talk directly to HAL instead of :9040 bridge")
    parser.add_argument("--mode", default="auto", choices=("auto", "rpi4b", "rpi5", "simulator"))
    parser.add_argument("--out", default=str(DEFAULT_CALIB_PATH), help="Output JSON path")
    parser.add_argument(
        "--write-default",
        action="store_true",
        help="Non-interactive: write default MasterPi 4B affine calibration for quick smoke tests",
    )
    args = parser.parse_args(argv)
    out_path = Path(args.out)

    if args.write_default:
        pts_table = list(DEFAULT_CAL_POINTS)
        pts_pixel = [apply_affine_2d(DEFAULT_TABLE_TO_PIXEL, x, y) for x, y in pts_table]
        res = save_calibration(pts_pixel, pts_table, args.pitch, (640, 480), out_path)
        print(f"[Calib] 已写入默认标定文件: {out_path} (rmse={res['rmse_cm']} cm)", flush=True)
        return 0

    use_bridge = False
    if not args.direct:
        try:
            _http_json(f"{args.bridge_url.rstrip('/')}/api/health", timeout=1.5)
            use_bridge = True
        except Exception:
            use_bridge = False

    hal = None
    try:
        if use_bridge:
            print(f"[Calib] 使用本机 Bridge ({args.bridge_url}) 摆出俯视桌面姿态...", flush=True)
            _move_observe_bridge(args.bridge_url, args.pitch)
            get_frame = lambda: _http_snapshot(args.bridge_url)
        else:
            hal = create_hal(mode=args.mode)
            print(f"[Calib] 使用 Direct HAL ({hal.mode}) 摆出俯视桌面姿态...", flush=True)

            class _MiniRob:
                def __init__(self, h: Any) -> None:
                    self.hal = h
                def set_pwm_servos(self, s: Dict[int, int], duration_ms: int = 300) -> bool:
                    return self.hal.set_pwm_servos(s, duration_ms=duration_ms)
                def move_arm_ik(self, x: float, y: float, z: float, pitch: float = 0.0,
                                pitch_min: float = -90.0, pitch_max: float = 90.0, duration_ms: int = 500) -> bool:
                    return self.hal.move_arm_ik(x, y, z, pitch, pitch_min, pitch_max, duration_ms)

            _move_tabletop_observe(_MiniRob(hal), duration_ms=700, obs_pitch=args.pitch)
            get_frame = hal.get_frame

        time.sleep(0.9)
        print("\n=== MasterPi 4B 4 点桌面相机标定 ===", flush=True)
        print("说明：车头正前方为 +Y，机械臂右侧为 +X、左侧为 -X（单位：厘米）。", flush=True)
        print(f"请使用 [{args.color}] 色块，按提示依次摆放后按 Enter 采样：\n", flush=True)

        pixel_pts: List[Tuple[float, float]] = []
        table_pts: List[Tuple[float, float]] = []
        frame_size = (640, 480)

        for idx, (tx, ty) in enumerate(DEFAULT_CAL_POINTS, start=1):
            side = "左前" if tx < 0 else "右前"
            dist_lbl = "近处" if ty < 16.0 else "稍远"
            while True:
                input(f"  [{idx}/4] 请把 {args.color} 色块放在 ({tx:+.0f} cm, {ty:.0f} cm) [{side}·{dist_lbl}]，放好后按 Enter...")
                try:
                    cx, cy, frame_size = _sample_blob_center(get_frame, args.color, samples=5)
                    print(f"       -> 采样成功: pixel=({cx:.1f}, {cy:.1f}) <-> table=({tx:+.1f}, {ty:.1f}) cm", flush=True)
                    pixel_pts.append((cx, cy))
                    table_pts.append((tx, ty))
                    break
                except Exception as exc:
                    print(f"       !! 采样失败: {exc}，请微调位置后重试。", flush=True)

        res = save_calibration(pixel_pts, table_pts, args.pitch, frame_size, out_path)
        print(f"\n[Calib] 标定完成！已保存到: {out_path}", flush=True)
        print(f"[Calib] 4 点重投影 RMSE 误差 = {res['rmse_cm']:.3f} cm（< 1.0 cm 即为优秀）", flush=True)
        print("[Calib] 把这个 JSON 文件拷贝到 PC 的 rl_train/ 目录，即可用于高一致度仿真训练！", flush=True)
        return 0
    finally:
        if hal is not None:
            hal.close()


if __name__ == "__main__":
    sys.exit(main())
