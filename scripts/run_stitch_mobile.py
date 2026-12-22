#!/usr/bin/env python3
"""Generate MOBILE portrait Android app screens in Google Stitch project 1843396834995525440."""

from __future__ import annotations

import base64
import json
import pathlib
import sys
import time
from typing import Any, Dict

from stitch_mcp import StitchMCPClient, _get_api_key

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / ".stitch" / "mobile"
OUT_DIR.mkdir(parents=True, exist_ok=True)

PROJECT_ID = "1843396834995525440"
DESIGN_SYSTEM = "assets/8300494799610513311"


def extract_tool_payload(res: Dict[str, Any]) -> Dict[str, Any]:
    result = res.get("result", res)
    if isinstance(result, dict):
        if "structuredContent" in result and isinstance(result["structuredContent"], dict):
            return result["structuredContent"]
        content = result.get("content")
        if isinstance(content, list):
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text":
                    txt = item.get("text", "").strip()
                    if txt.startswith("{") or txt.startswith("["):
                        try:
                            return json.loads(txt)
                        except json.JSONDecodeError:
                            return {"text": txt}
                    return {"text": txt}
    return result if isinstance(result, dict) else {"raw": result}


def find_screen_objects(obj: Any, found: list) -> None:
    if isinstance(obj, dict):
        if "htmlCode" in obj or "html_code" in obj or ("name" in obj and "/screens/" in str(obj.get("name", ""))):
            found.append(obj)
        for v in obj.values():
            find_screen_objects(v, found)
    elif isinstance(obj, list):
        for v in obj:
            find_screen_objects(v, found)


def main() -> None:
    client = StitchMCPClient("https://stitch.googleapis.com/mcp", _get_api_key(), timeout=300.0)
    client.initialize()

    prompt_m1 = (
        "Design a native Android portrait mobile app screen (390x844) for 'MasterPi Studio', "
        "following Google Material 3 airy light minimalism on porcelain background (#F8F9FA) with pure white cards (#FFFFFF) and Google Blue (#1A73E8) accent.\n"
        "Layout top-to-bottom optimized for one-handed portrait thumb control:\n"
        "1. Compact Mobile Top App Bar (56px): Left has blue geometric robot icon + 'MasterPi'; Center-right has a compact clickable status pill ('● 虚拟仿真 · 8.0V'); Far-right has a bold crimson rounded-full '急停' pill.\n"
        "2. Clean 16:10 rounded-2xl Live Robot Camera Viewport with two whisper-light floating corner pills ('● 640×480' top-left, camera Snapshot icon pill top-right).\n"
        "3. Compact Single-Line Sensor Strip directly under video: Ultrasonic distance '42 cm' with slim blue progress bar, 5 circular RGB color dots, and a tiny Beep button.\n"
        "4. Thumb-Zone Control Card (white rounded-2xl): Top has a 2-option segmented toggle ('麦轮底盘' active | '5轴机械臂'). Below shows a generous circular 2D Mecanum Joystick pad centered in the thumb zone flanked by rounded-full '左旋' and '右旋' hold pills, plus a smooth Google Blue speed slider ('底盘速度 65%') at the bottom of the card.\n"
        "5. Fixed Material 3 Bottom Navigation Bar (4 items with rounded pill active indicator): '遥控' (active), 'PID 调参', '模式', '程序'.\n"
        "Generous whitespace, crisp 44px+ touch targets, zero desktop sidebars, zero neon glow."
    )

    prompt_m2 = (
        "Design the second portrait Android mobile app screen (390x844) for 'MasterPi Studio' with the exact same Google Material 3 airy light theme, Top App Bar, and 4-item Bottom Navigation Bar ('PID 调参' active).\n"
        "Layout top-to-bottom:\n"
        "1. Horizontal scrollable Mission Selector pills ('防抖 PID' active, '巡检抓取', '180° 雷达', '避障分拣') with a crisp Google Blue '启动' pill button on the right.\n"
        "2. Compact 16:9 Live Camera Viewport showing the color tracking deadband reticle and floating green '● 死区锁定' badge.\n"
        "3. White rounded-2xl '误差稳定性' Card: header has inline '原始 14.8px' and blue '滤波 2.1px' pills above a clean dual-line SVG error chart (gray Raw vs Google Blue EMA Filtered inside a soft shaded deadband).\n"
        "4. White rounded-2xl '实时热调参' Card with thumb-friendly Material 3 Google Blue filled sliders separated by whisper hairlines: Kp (0.055), Kd (0.012), EMA 滤波 α (0.35), 锁入/解锁死区 (12/22px), 步长限幅 (2.0°), 平滑插值 (65ms), and a Material toggle switch for '麦轮跟随'.\n"
        "5. Fixed Material 3 Bottom Navigation Bar ('PID 调参' active)."
    )

    print("[1/2] Generating Mobile Screen 1 (Portrait Teleop) in Stitch...", flush=True)
    r1 = extract_tool_payload(client.call_tool("generate_screen_from_text", {
        "projectId": PROJECT_ID,
        "designSystem": DESIGN_SYSTEM,
        "deviceType": "MOBILE",
        "prompt": prompt_m1,
    }))
    (OUT_DIR / "mobile_teleop_raw.json").write_text(json.dumps(r1, indent=2, ensure_ascii=False), encoding="utf-8")

    print("[2/2] Generating Mobile Screen 2 (Portrait PID Tuner) in Stitch...", flush=True)
    r2 = extract_tool_payload(client.call_tool("generate_screen_from_text", {
        "projectId": PROJECT_ID,
        "designSystem": DESIGN_SYSTEM,
        "deviceType": "MOBILE",
        "prompt": prompt_m2,
    }))
    (OUT_DIR / "mobile_pid_raw.json").write_text(json.dumps(r2, indent=2, ensure_ascii=False), encoding="utf-8")

    screens = []
    for slug, raw in [("mobile_teleop", r1), ("mobile_pid", r2)]:
        found = []
        find_screen_objects(raw, found)
        seen = set()
        for sc in found:
            html_ref = (sc.get("htmlCode") or sc.get("html_code") or {}).get("name")
            img_ref = (sc.get("screenshot") or {}).get("name")
            sc_name = sc.get("name", "")
            key = html_ref or sc_name
            if not key or key in seen:
                continue
            seen.add(key)
            if not html_ref and sc_name:
                sc_full = extract_tool_payload(client.call_tool("get_screen", {"name": sc_name}))
                html_ref = (sc_full.get("htmlCode") or sc_full.get("html_code") or {}).get("name")
                img_ref = (sc_full.get("screenshot") or {}).get("name")
            entry = {"slug": slug, "name": sc_name, "html_ref": html_ref, "img_ref": img_ref}
            if html_ref:
                dl = extract_tool_payload(client.call_tool("download_file", {"name": html_ref}))
                html_text = dl.get("html") or dl.get("content") or dl.get("text") or ""
                if html_text:
                    (OUT_DIR / f"{slug}.html").write_text(html_text, encoding="utf-8")
                    entry["html_file"] = str(OUT_DIR / f"{slug}.html")
            if img_ref:
                dl_img = extract_tool_payload(client.call_tool("download_file", {"name": img_ref}))
                b64_img = dl_img.get("image") or dl_img.get("data") or ""
                if b64_img:
                    (OUT_DIR / f"{slug}.png").write_bytes(base64.b64decode(b64_img))
                    entry["png_file"] = str(OUT_DIR / f"{slug}.png")
            screens.append(entry)

    meta = {
        "project_id": PROJECT_ID,
        "project_url": f"https://stitch.withgoogle.com/projects/{PROJECT_ID}",
        "screens": screens,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    (OUT_DIR / "metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print("MOBILE STITCH SCREENS DONE:\n" + json.dumps(meta, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
