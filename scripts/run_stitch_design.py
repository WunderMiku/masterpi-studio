#!/usr/bin/env python3
"""Run the Google Stitch design workflow for MasterPi Studio and save assets to .stitch/designs/."""

from __future__ import annotations

import base64
import json
import os
import pathlib
import sys
import time
from typing import Any, Dict

from stitch_mcp import StitchMCPClient, _get_api_key

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / ".stitch" / "designs"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def extract_tool_payload(res: Dict[str, Any]) -> Dict[str, Any]:
    """Extract structured JSON from MCP tools/call response."""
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

    # 1. Create project
    print("[1/5] Creating Stitch project...", flush=True)
    proj_res = extract_tool_payload(client.call_tool("create_project", {"title": "MasterPi Studio — Google Minimalist"}))
    proj_name = proj_res.get("name", "")
    project_id = proj_name.removeprefix("projects/")
    if not project_id:
        print("Failed to create project:", json.dumps(proj_res, indent=2), file=sys.stderr)
        sys.exit(1)
    print(f"Created project: {proj_name} (ID: {project_id})", flush=True)

    # 2. Upload DESIGN.md
    print("[2/5] Uploading DESIGN.md...", flush=True)
    design_md_bytes = (ROOT / "DESIGN.md").read_bytes()
    b64_md = base64.b64encode(design_md_bytes).decode("ascii")
    up_res = extract_tool_payload(client.call_tool("upload_design_md", {
        "projectId": project_id,
        "designMdBase64": b64_md,
    }))
    print("Uploaded DESIGN.md:", str(up_res)[:240], flush=True)

    # 3. Create Google Minimalist Light Design System
    print("[3/5] Creating Google Minimalist Design System...", flush=True)
    ds_res = extract_tool_payload(client.call_tool("create_design_system", {
        "projectId": project_id,
        "designSystem": {
            "displayName": "MasterPi Google Airy Light",
            "theme": {
                "colorMode": "LIGHT",
                "headlineFont": "GOOGLE_SANS",
                "bodyFont": "GOOGLE_SANS_TEXT",
                "labelFont": "GOOGLE_SANS_TEXT",
                "roundness": "ROUND_TWELVE",
                "customColor": "#1A73E8",
                "overridePrimaryColor": "#1A73E8",
                "overrideNeutralColor": "#F8F9FA",
                "colorVariant": "FIDELITY",
                "designMd": design_md_bytes.decode("utf-8"),
            },
        },
    }))
    ds_name = ds_res.get("name", "") or ds_res.get("assetId", "")
    print("Design System response:", str(ds_res)[:260], flush=True)

    design_system_arg = ds_name if ds_name.startswith("assets/") else None

    # 4. Generate Screen 1: Teleop Cockpit & 5-DOF Arm
    prompt_teleop = (
        "Design a calm, minimalist, breathing modern desktop web application for 'MasterPi Studio', "
        "a Raspberry Pi robotics control studio inspired by Google Labs and Material 3 light design. "
        "Structure:\n"
        "1. Top Navigation Bar (60px white surface with hairline bottom border): left side has a subtle blue geometric robot icon and 'MasterPi Studio' wordmark; center has a clean segmented pill navigation bar with 5 tabs ('驾驶舱 Teleop', 'PID 与融合任务', '原厂模式 & LAB', '自定义程序', '部署文档'); right side has a clean connection status pill ('虚拟仿真 · 1.2ms'), subtle battery '8.0V' and ultrasonic '42cm' tabular readouts, and a crisp red rounded-full '急停 E-STOP' button.\n"
        "2. Main Asymmetric 2-Column Workspace on a soft porcelain light background (#F8F9FA) with generous 24px spacing and pure white rounded-2xl panels:\n"
        "   - Left column (65% width): A large, clean 4:3 live robot camera viewport with rounded corners and minimal floating pills in the corner (Snapshot button and status dot), followed directly below by a spacious horizontal control bar combining a tactile light-gray circular 2D Mecanum joystick pad with a Google Blue thumb puck, clean Rotate Left/Right controls, a speed slider, and an ultrasonic distance bar with soft RGB color swatches and buzzer pills.\n"
        "   - Right column (35% width): A serene 5-DOF Robotic Arm panel with 5 crisp Material 3 sliders (ID1 夹爪, ID3 腕部, ID4 肘部, ID5 肩部, ID6 底座) with right-aligned tabular degree numbers, a segmented row of quick poses (复位 Home, 待命, 俯视, 抓取), and a clean divider separating a compact Arm Keyframe Sequencer with Capture and Play controls.\n"
        "Keep generous breathing room, zero neon glow, zero nested card boxes, zero decorative badges, and crisp Google typography."
    )

    print("[4/5] Generating Screen 1 (Teleop Cockpit) in Stitch...", flush=True)
    args1: Dict[str, Any] = {
        "projectId": project_id,
        "deviceType": "DESKTOP",
        "prompt": prompt_teleop,
    }
    if design_system_arg:
        args1["designSystem"] = design_system_arg
    s1_raw = extract_tool_payload(client.call_tool("generate_screen_from_text", args1))
    (OUT_DIR / "screen1_raw.json").write_text(json.dumps(s1_raw, indent=2, ensure_ascii=False), encoding="utf-8")

    # Extract designSystem from screen 1 if we didn't have an asset ID
    if not design_system_arg:
        for k in ("designSystem", "designSystemName", "assetId"):
            v = s1_raw.get(k)
            if isinstance(v, str) and v.startswith("assets/"):
                design_system_arg = v

    # 5. Generate Screen 2: Anti-Jitter PID Live Tuner & Multi-Sensor Missions
    prompt_pid = (
        "Design the second workspace screen of 'MasterPi Studio' sharing the exact same calm Google Labs / Material 3 light top navigation bar ('PID 与融合任务' active) and airy porcelain (#F8F9FA) visual language.\n"
        "Structure:\n"
        "1. Top Mission Selector Strip: 4 clean selectable pill tabs for '防抖 PID 视觉追踪', '全感官巡检抓取', '180° 雷达警戒哨兵', and '智能避障分拣', paired with a single Google Blue '启动任务 Start' pill CTA on the right.\n"
        "2. Asymmetric 2-Column Workspace:\n"
        "   - Left column (60% width): Live annotated robot camera viewport showing inner/outer deadband tracking reticle, followed below by a clean white card containing a real-time dual-line SVG error stability chart comparing Raw Error (soft gray) vs EMA Filtered Error (Google Blue) alongside 3 crisp numeric stats (锁定状态 Locked, 原始抖动 RMS, 滤波后 RMS) and a clean collapsible live log stream.\n"
        "   - Right column (40% width): A spacious '防抖 PID 在线热调参' panel with clean grouped sliders separated by subtle 1px hairlines — Proportional Kp, Derivative Kd, EMA Low-pass Alpha, Lock/Unlock Hysteresis Deadband (px), Max Step Limit (deg/frame), Smooth Servo Duration (ms), and a clean toggle switch for Mecanum Wheel Follow with Minimum Motor Duty compensation. Every slider updates live with tabular numeric values.\n"
        "Maintain generous whitespace, calm Google precision, zero dark clutter, and zero nested boxes."
    )

    print("[5/5] Generating Screen 2 (Anti-Jitter PID & Missions) in Stitch...", flush=True)
    args2: Dict[str, Any] = {
        "projectId": project_id,
        "deviceType": "DESKTOP",
        "prompt": prompt_pid,
    }
    if design_system_arg:
        args2["designSystem"] = design_system_arg
    s2_raw = extract_tool_payload(client.call_tool("generate_screen_from_text", args2))
    (OUT_DIR / "screen2_raw.json").write_text(json.dumps(s2_raw, indent=2, ensure_ascii=False), encoding="utf-8")

    # Download HTML & screenshots for discovered screens
    all_screens = []
    for slug, raw in [("teleop", s1_raw), ("pid_missions", s2_raw)]:
        found = []
        find_screen_objects(raw, found)
        # Deduplicate by screen name or htmlCode.name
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
                print(f"Downloading HTML for {slug}: {html_ref}", flush=True)
                dl = extract_tool_payload(client.call_tool("download_file", {"name": html_ref}))
                html_text = dl.get("html") or dl.get("content") or dl.get("text") or ""
                if html_text:
                    (OUT_DIR / f"{slug}.html").write_text(html_text, encoding="utf-8")
                    entry["html_file"] = str(OUT_DIR / f"{slug}.html")
            if img_ref:
                print(f"Downloading PNG for {slug}: {img_ref}", flush=True)
                dl_img = extract_tool_payload(client.call_tool("download_file", {"name": img_ref}))
                b64_img = dl_img.get("image") or dl_img.get("data") or ""
                if b64_img:
                    (OUT_DIR / f"{slug}.png").write_bytes(base64.b64decode(b64_img))
                    entry["png_file"] = str(OUT_DIR / f"{slug}.png")
            all_screens.append(entry)

    meta = {
        "project_id": project_id,
        "project_url": f"https://stitch.withgoogle.com/projects/{project_id}",
        "design_system": design_system_arg,
        "screens": all_screens,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    (ROOT / ".stitch" / "metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nDONE! Metadata saved to .stitch/metadata.json")
    print(json.dumps(meta, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
