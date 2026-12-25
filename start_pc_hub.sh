#!/usr/bin/env bash
# 一键启动 MasterPi PC 统一控制台 + 25 FPS 微调 YOLO 推理服务
# 用法: ./start_pc_hub.sh [树莓派IP，默认 10.244.105.110]

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PI_IP="${1:-10.244.105.110}"
PY_BIN="/home/misuzu/anaconda3/envs/masterpi-yolo/bin/python"

if [[ ! -x "$PY_BIN" ]]; then
  echo "未找到 conda 环境: $PY_BIN"
  exit 1
fi

PORT="${2:-8090}"
URL="http://localhost:$PORT"

echo "正在启动 MasterPi PC 控制台 (树莓派: $PI_IP)..."
echo "就绪后将自动打开浏览器: $URL"

if command -v xdg-open >/dev/null 2>&1 && [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then
  (
    for _ in $(seq 1 30); do
      if curl -sf -m 1 "$URL/pc/status" >/dev/null 2>&1; then
        xdg-open "$URL" >/dev/null 2>&1 || true
        exit 0
      fi
      sleep 0.5
    done
  ) &
fi

exec "$PY_BIN" "$SCRIPT_DIR/yolo_pc/pc_hub.py" --pi "$PI_IP" --port "$PORT"
