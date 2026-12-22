"""One-Command Guided Launcher for MasterPi 4B Real-Robot RL Setup.

Run on Raspberry Pi:
  /opt/masterpi-bridge/.venv/bin/python -m pi_bridge.guide

Prints the exact clickable URL for the 4-Step Visual Web Wizard (`http://<Pi-IP>:9040/wizard`),
checks Bridge health & pretrained weights, and keeps everything effortless!
"""

from __future__ import annotations

import json
import socket
import sys
import urllib.request
from pathlib import Path


def _local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def main() -> int:
    ip = _local_ip()
    base = f"http://{ip}:9040"
    wizard_url = f"{base}/wizard"

    print("\n============================================================")
    print("  MasterPi 4B 实机抓举 4 步可视化引导向导")
    print("============================================================")
    try:
        with urllib.request.urlopen("http://127.0.0.1:9040/api/health", timeout=2.0) as resp:
            info = json.loads(resp.read().decode("utf-8", errors="replace"))
        print(f"  Bridge 状态 : 运行中 (hal={info.get('hal_mode')}, v{info.get('version')})")
    except Exception as exc:
        print(f"  Bridge 状态 : 未检测到运行中的 :9040 服务 ({exc})")
        print("  请先运行    : sudo bash ~/masterpi-studio/pi_bridge/install.sh")
        return 1

    pretrained = Path(__file__).resolve().parent.parent / "rl_train" / "mujoco" / "pretrained" / "policy_arm_weights.json"
    print(f"  成品 3D 权重: {'已就绪 (' + str(pretrained.name) + ')' if pretrained.exists() else '未找到（请 git pull）'}")
    print("")
    print(f"  >>> 请用手机或电脑浏览器直接打开下面这个地址：")
    print(f"      {wizard_url}")
    print("")
    print("  按页面顶部 1 -> 2 -> 3 -> 4 四个按钮顺着点即可：")
    print("    1. 复位看桌  -> 确认镜头朝下看到桌面")
    print("    2. 主观吸色  -> 把方块放青框里点吸色，看着绿框微调")
    print("    3. 桌面标定  -> 点 4 个位置（或跳过）")
    print("    4. 试跑开抓  -> 先干跑看黄准星，再一键真机抓取！")
    print("============================================================\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
