# MasterPi 4B PC 端强化学习训练 → 树莓派零依赖部署指南（方案 A：连续桌面视觉抓取）

本目录用于 **PC 端（支持 NVIDIA GPU CUDA）训练强化学习策略模型**，并导出为一个 ~25 KB 的零依赖 `policy_weights.json`，直接部署到 **树莓派 4B（32 位 ARMv7 / Python 3.7）** 上以 `< 0.5 ms` 推理运行（树莓派**不需要**安装 PyTorch / ONNXRuntime / SB3）。

---

## 第一步：在树莓派上做一次 30 秒桌面相机标定（推荐）

先拉取最新代码并更新树莓派服务：
```bash
cd ~/masterpi-studio && git pull && sudo bash pi_bridge/install.sh
```

运行 4 点桌面标定（会把机械臂摆到 `-60°` 俯视姿态，按提示把红色色块放到 4 个位置按 Enter）：
```bash
/opt/masterpi-bridge/.venv/bin/python -m pi_bridge.calibrate_table --color red
```

标定完成后会生成 `pi_bridge/custom_programs/table_calibration.json`，可把它拷到 PC（或直接跳过此步，先用默认 MasterPi 4B 投影参数训练）。

---

## 第二步：在你的 N 卡 PC 上安装训练环境（Python 3.10+）

```bash
git clone https://github.com/WunderMiku/masterpi-studio.git
cd masterpi-studio
python -m venv .venv-rl
# Windows PowerShell: .venv-rl\Scripts\Activate.ps1
# Linux / macOS:      source .venv-rl/bin/activate

# 1) 先安装带 NVIDIA CUDA 支持的 PyTorch（按你的 CUDA 版本二选一，cu124 或 cu121）
pip install torch --index-url https://download.pytorch.org/whl/cu124

# 2) 安装 Gymnasium + Stable-Baselines3
pip install -r rl_train/requirements-pc.txt
```

验证 N 卡已识别：
```bash
python -c "import torch; print('CUDA:', torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU')"
```

---

## 第三步：PC 端训练连续抓取策略（约 1~2 分钟）

### 方式 1：SAC（推荐，连续动作样本效率最高）
```bash
python -m rl_train.train_policy \
  --algo sac \
  --device cuda \
  --steps 80000 \
  --export-out pi_bridge/custom_programs/policy_weights.json
```
*(如果你拷贝了树莓派的标定文件，加上 `--calib table_calibration.json`；如果树莓派跟电脑在同一局域网，直接加上 `--push-to-pi http://10.73.110.110:9040` 训练完自动热推送到树莓派！)*

### 方式 2：PPO（多核并行采样）
```bash
python -m rl_train.train_policy \
  --algo ppo \
  --device cuda \
  --n-envs 8 \
  --steps 120000 \
  --export-out pi_bridge/custom_programs/policy_weights.json
```

查看 TensorBoard 训练曲线：
```bash
tensorboard --logdir rl_train/runs/tb_logs
```

---

## 第四步：（可选）连着真机做 20~50 轮 Sim-to-Real 微调

如果仿真训完直接部署还有轻微机械回程误差，可以直接在 PC 上加载最优 `.zip` 权重，通过树莓派的 `:9040` Bridge 做真机在线微调并自动重导出：

```bash
python -m rl_train.train_policy \
  --algo sac \
  --device cuda \
  --resume rl_train/runs/best/best_model.zip \
  --finetune-pi http://10.73.110.110:9040 \
  --color red \
  --steps 30 \
  --push-to-pi http://10.73.110.110:9040
```

---

## 第五步：推送到树莓派 & 安全验收

如果在训练命令里还没传 `--push-to-pi`，随时可以一条命令热上传到树莓派：
```bash
python -m rl_train.export_policy \
  --model pi_bridge/custom_programs/policy_weights.json \
  --push-to-pi http://10.73.110.110:9040
```

然后在**树莓派终端**里直接运行（无需手机）：

1. **先做 Dry-Run 干跑（只预测落点，不落臂，最安全）**：
   ```bash
   /opt/masterpi-bridge/.venv/bin/python -m pi_bridge.run_policy --dry-run --color red
   ```
   确认终端打印的 `pred=(X, Y, Z)cm` 与你色块实际摆放位置一致（例如放正中间应约 `(0, 16.5, 2.0)`）。

2. **正式开启神经网络实机抓取**：
   ```bash
   /opt/masterpi-bridge/.venv/bin/python -m pi_bridge.run_policy --color red --episodes 10
   ```
   按 `Ctrl+C` 随时安全停止。
