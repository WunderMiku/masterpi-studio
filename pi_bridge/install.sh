#!/usr/bin/env bash
# Idempotent installer for MasterPi Studio Companion Bridge on Raspberry Pi (4B & 5)
# Usage: sudo bash install.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="/opt/masterpi-bridge"
SERVICE_NAME="masterpi-bridge.service"
SERVICE_DEST="/etc/systemd/system/${SERVICE_NAME}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "[masterpi-bridge] Please run with sudo: sudo bash $0" >&2
  exit 1
fi

echo "[masterpi-bridge] Installing MasterPi Studio Companion Bridge into ${INSTALL_DIR}..."
mkdir -p "${INSTALL_DIR}/pi_bridge"

# Copy package files while preserving any existing user custom_programs/
if command -v rsync >/dev/null 2>&1; then
  rsync -a --exclude '__pycache__' --exclude '*.pyc' "${SCRIPT_DIR}/" "${INSTALL_DIR}/pi_bridge/"
else
  cp -r "${SCRIPT_DIR}/." "${INSTALL_DIR}/pi_bridge/"
  find "${INSTALL_DIR}/pi_bridge" -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true
fi

# Bundle pretrained 3D MuJoCo SAC arm policy so /wizard works out of the box!
PRETRAINED_SRC="${SCRIPT_DIR}/../rl_train/mujoco/pretrained/policy_arm_weights.json"
if [[ -f "${PRETRAINED_SRC}" ]]; then
  cp "${PRETRAINED_SRC}" "${INSTALL_DIR}/pi_bridge/pretrained_policy_arm.json"
fi

# Create virtualenv with --system-site-packages so HiwonderSDK / common / gpiod / rpi_ws281x stay visible
if [[ ! -d "${INSTALL_DIR}/.venv" ]]; then
  echo "[masterpi-bridge] Creating Python virtual environment (with system-site-packages)..."
  python3 -m venv --system-site-packages "${INSTALL_DIR}/.venv"
fi

echo "[masterpi-bridge] Installing Python dependencies..."
PY_VER="$("${INSTALL_DIR}/.venv/bin/python" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
echo "[masterpi-bridge] Detected Python ${PY_VER}"
if [[ "${PY_VER}" == "3.7" ]]; then
  "${INSTALL_DIR}/.venv/bin/pip" install --quiet --prefer-binary "pip<24.1" || true
else
  "${INSTALL_DIR}/.venv/bin/pip" install --upgrade --quiet pip || true
fi
"${INSTALL_DIR}/.venv/bin/pip" install --prefer-binary -r "${INSTALL_DIR}/pi_bridge/requirements.txt"

# Detect MasterPi SDK directories for PYTHONPATH
EXTRA_PATHS="/opt/masterpi-bridge"
for candidate in \
  "/home/pi/MasterPi" \
  "/home/pi/MasterPi/HiwonderSDK" \
  "/home/pi/MasterPi/ArmIK" \
  "/home/pi/MasterPi/masterpi_sdk/kinematics_sdk" \
  "/home/ubuntu/MasterPi"; do
  if [[ -d "${candidate}" ]]; then
    EXTRA_PATHS="${EXTRA_PATHS}:${candidate}"
  fi
done

echo "[masterpi-bridge] Installing systemd service (${SERVICE_DEST})..."
sed "s|^Environment=PYTHONPATH=.*|Environment=PYTHONPATH=${EXTRA_PATHS}|" \
  "${SCRIPT_DIR}/${SERVICE_NAME}" > "${SERVICE_DEST}"

systemctl daemon-reload
systemctl enable "${SERVICE_NAME}"
systemctl restart "${SERVICE_NAME}"

sleep 1
echo "[masterpi-bridge] Service status:"
systemctl --no-pager --full status "${SERVICE_NAME}" || true

IP_ADDR="$(hostname -I 2>/dev/null | awk '{print $1}')"
echo ""
echo "[masterpi-bridge] Installation complete!"
echo "  Wizard : http://${IP_ADDR:-127.0.0.1}:9040/wizard"
echo "  Health : http://${IP_ADDR:-127.0.0.1}:9040/api/health"
echo "  Stream : http://${IP_ADDR:-127.0.0.1}:9040/stream"
echo "  Logs   : sudo journalctl -u ${SERVICE_NAME} -f"
