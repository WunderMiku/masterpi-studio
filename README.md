# MasterPi Studio

面向 Hiwonder **MasterPi**（树莓派 4B / 树莓派 5 · 麦轮全向底盘 + 5-DOF 机械臂 + USB 摄像头 + 超声波声光传感器）的开源桌面 / Web 控制、**PC 算力 YOLO 视觉追踪**与多传感器开发平台。

> 📘 完整技术说明、实测控制参数、微调工作流、API 清单与排障指南见 **[docs/GUIDE.md](docs/GUIDE.md)**。

## 视觉追踪与 Optical HUD 控制台（一键启动）

项目内置 **连 PC / 不连 PC 双模式** 的 **莱茵生命 / 瑞士国际主义风格 Optical HUD 控制台**（提供 **光学框线 `hud` / 羽化模糊 `hud_blur` / 工程台 `workbench` 三套主题**，Cookie + `localStorage` 三页同步、跨文档 View Transition 丝滑过渡、手机竖屏自适应与 `02 手动舵机` 专属分屏）：

- **视觉与追踪**：`16+ FPS` 共享 `:8080` 原始流直传 + 异步 Keep-Alive YOLO11n GPU 推理、**UDP `:9027` 自动发现小车 (`--pi auto`)**、**低压麦轮 / 高压 ID6 互斥切换**、**原地追随 / 恒距跟随**、**全色多块几何中心**、五段丢目标搜索（5 秒告警自动静音）、新方块爪子打招呼、手动舵机自动停止追踪互锁。
- **黑胶唱片与音频引擎**：宽屏右侧空白区自动浮现 **极简黑胶唱片播放器**（中心 `44%` 专辑封面随唱片 `14s/圈` 旋转 + 外围方块代表色光环与反向慢转虚线刻度环）、**边沿羽化 `.lrc` 逐句歌词**、**`LRC OFFSET` 分曲目偏移微调（`±15s`）**、**`SWITCH HOLD` 切歌防抖驻留阈值（`0.5s / 1.2s / 2.0s / 3.0s`）**、**分曲目断点续播**、**`HTTP 206` Range 流式播放**、7 首经典「麦轮唱曲」及 **「06 歌词与封面检索」**（iTunes `600px` 封面/元数据 + LRCLIB 同步歌词 + 勾选替换与本地音频上传）。
- **样本与训练工作台 (`/studio`)**：支持 **滚轮横向平移缩略图条**、**画面区滚轮左右非线性切图与首尾循环**、**保存后留在当前帧 + `已保存 ✓` 反馈**、选中缩略图反白编号与陶橙底条强标注、正/负样本连拍与 RTX 4060 一键微调。

```bash
# 树莓派开机自启 masterpi-bridge.service（:9040），电脑端只需一条命令：
cd /home/misuzu/masterPi/masterpi-studio
./start_pc_hub.sh                    # 默认 --pi auto 自动搜索小车 + 加载 best.pt + 自动打开浏览器
./start_pc_hub.sh 10.249.x.x 8090    # 需要手动指定树莓派 IP / 端口时使用
```

- **连接 PC（推荐）**：`http://localhost:8090`（`控制中心 /` + `样本与训练 /studio` + `抓举向导 /pi/wizard`）
- **不连 PC（独立树莓派）**：`http://<树莓派IP>:9040/track`（无 PC 时 `PC YOLO` 自动置灰并回退本机规则分割）
- **当前微调模型**：`yolo_pc/runs/masterpi_cubes/weights/best.pt`（5.3 MB，YOLO11n，`297` 张正/负样本训练，`/studio` 实测 `mAP50=0.9454`）

---

## 平台双层传输架构 (Platform Architecture)
1. **Zero-Mod 原厂直连模式（Stock RPC `:9030`）**：无需修改树莓派 SD 卡，100% 兼容 WonderPi 6.0.4 协议，支持 v1.0 / v2 硬件自动适配、无级比例麦轮驾驶、5-DOF 机械臂关键帧编排、原厂模式 `2–6` 与修复版 `Mode 9` LAB 校准。
2. **Pi Bridge 增强伴侣模式（`:9040`）**：在树莓派一键部署轻量守护进程，与原厂 `MjpgServer (:8080)` 无缝共存，解锁 **10 Hz 实时遥测**（2S 电池电压、超声波测距、舵机/电机状态、CPU 温度）、扩展板 RGB 与蜂鸣器控制、**三大内置多传感器融合任务**，以及浏览器内 **自定义 Python 程序端口**。
3. **内置高拟真仿真模式（Simulator Mode）**：无实体机器人时开箱即用，内嵌 2D 物理场地、光线追踪超声波、5-DOF 运动学与 640×480 实时 MJPEG 合成视频流。

---

## 架构概览 (Architecture)

```text
Browser Cockpit (React + Vite + Tailwind, web/dist)
        │  REST /api/* + 10Hz WS /ws + MJPEG /api/video/stream
        ▼
MasterPi Studio Hub Server (FastAPI, server/, 默认端口 :8765)
   ├── SimulatorTransport  ──► 进程内 pi_bridge.hal.SimulatorHAL + ProgramRunner（默认启动）
   ├── StockRpcTransport   ──► 原厂 MasterPi :9030 JSON-RPC + :8080 MJPEG + :9027 UDP 发现
   └── BridgeTransport     ──► 树莓派伴侣服务 pi_bridge (:9040 REST/WS/MJPEG) + 可选 :9030 代理
```

### 目录结构

- `start_pc_hub.sh`：一键启动 PC 统一控制台（默认 `--pi auto` UDP 自动发现小车）+ 异步 YOLO 推理并自动打开浏览器。
- `scripts/search_music_meta.py`：合规音乐元数据、iTunes `600px` 封面 URL 与 LRCLIB 同步 `.lrc` 歌词检索 CLI（纯标准库，被 `/api/meta/search` 复用）。
- `yolo_pc/`：PC 端算力工作台（`pc_hub.py` 含 `HTTP 206` Range 代理与 `/api/meta/*` 接口、`label_backend.py`、`label_ui.py`、`live_yolo.py`；本地数据集/权重已加入 `.gitignore`）。
- `server/`：MasterPi Studio Hub Server（`:8765`）、WonderPi UDP 发现、Wi-Fi 配网、Stock JSON-RPC 2.0 客户端、Bridge 客户端、仿真传输层与静态前端托管。
- `pi_bridge/`：可部署到树莓派 4B / RPi 5 的伴侣服务（`:9040`），含 `console_design.py`（三主题 Optical HUD / 黑胶 / 色环 / 歌词与层叠动效样式）、`track_ui.py`（L0/L1/L2 多层视图栈）、`track_ui_workbench.py`（工程台主题）、`jukebox_ui.py`（断点续播、无低通直通合成、歌词与封面同步）、`audio_slots.py`（`HTTP 206` Range、ID3/FLAC 标签、`.lrc` 与封面存储，64 MB/槽位）、`motor_synth.py`、`wizard.py`、`vision.py`、统一安全限位 HAL、多传感器任务引擎与自定义程序运行器。
- `web/` / `mobile-app/` / `android/`：完整平台多端前端（旧版 React 驾驶舱与移动端工程）。
- `tests/`：全链路 `pytest` 自动化测试套件（协议报文、安全限位、服务端 E2E、自定义模板与实时 Bridge 联调）。
- `docs/`：[docs/GUIDE.md](docs/GUIDE.md) 完整技术与使用文档、WonderPi 6.0.4 APK 协议逆向文档与 MasterPi 4B / RPi 5 硬件原理分析。

---

## 快速开始（Simulator 模式，开箱即用）

```bash
cd /home/antigravity/masterpi-studio

# 1. 启动 Hub Server（默认监听 0.0.0.0:8765，自动托管已构建的 web/dist 前端并进入 Simulator 模式）
./start.sh
```

启动后在浏览器访问 `http://<server-ip>:8765` 即可直接体验全向摇杆、WASD/QE 驾驶、机械臂编排、原厂模式仿真、三大融合任务与自定义 Python 编程。

### 前端开发 / 重构与运行测试

```bash
# 重新构建前端到 web/dist/
cd web && npm install && npm run build

# 运行全量自动化测试（21 项单元测试 + E2E + Bridge 联调）
cd /home/antigravity/masterpi-studio
.venv/bin/pytest -v tests/
```

---

## 模式一：Zero-Mod 原厂直连 (Stock RPC)

无需对 MasterPi 树莓派做任何改动：

1. **连接网络**：
   - **AP 热点直连**：连接机器人发出的 `HW-*` 热点（默认密码 `hiwonder`），顶部连接面板点击 **AP 直连 `192.168.149.1`**。
   - **局域网发现 (UDP `:9027`)**：机器人与电脑处于同一局域网时，点击 **扫描局域网设备**，自动广播 `LOBOT_NET_DISCOVER` 解析 `<MODEL>:<8位ID>` 并识别 `v1.0` / `v2`。
   - **Wi-Fi 配网 / 重置**：点击顶部 **Wi-Fi 配网** 弹窗，通过原生 TCP `:9026` 下发路由器配置，或通过 TCP `:9028` 发送 `resetwifi` 切回 AP 模式。
2. **协议增强特性**：
   - 自动适配 `v1.0`（`SetPWMServo` 省略 `count` 字段、左轮反转极性）与 `v2` 线格式。
   - 2.0 s 后台 `Heartbeat` 保活看门狗与单槽状态机（`IDLE → LOADED → RUNNING → STOPPED → IDLE`）。
   - 修复 WonderPi APK 中 `SetLABValue` 的非法 JSON 序列化 Bug，发送标准 JSON-RPC 2.0 参数。

---

## 模式二：树莓派部署 Pi Bridge (`:9040`)

在树莓派 4B（`HiwonderSDK`）或树莓派 5（`common.ros_robot_controller_sdk`）上部署 `pi_bridge`，可自动识别硬件平台并与原厂 `:8080` 视频流共存（启动融合任务前自动向 `127.0.0.1:9030` 发送 `UnloadFunc` 释放控制权）：

```bash
# 1. 将 pi_bridge 上传至树莓派（默认账号 pi，密码 raspberrypi）
scp -r ./pi_bridge pi@192.168.149.1:/home/pi/masterpi_bridge

# 2. 执行一键幂等安装并注册 systemd 服务（自动创建 --system-site-packages venv）
ssh pi@192.168.149.1 "cd /home/pi/masterpi_bridge && sudo bash install.sh"

# 3. 验证服务健康状态
curl http://192.168.149.1:9040/api/health
sudo systemctl status masterpi-bridge.service
```

安装完成后，在 Studio 顶部连接面板选择 **自动优选 (Auto)** 或 **树莓派桥接 (Bridge)** 即可自动接入 `:9040`。

---

## 内置多传感器融合任务 (Omni-Sensor Missions)

打破原厂单模式互斥限制，在 `MissionsView` 中一键运行三大内置融合任务（同步联动摄像头、超声波、5-DOF 机械臂、麦轮底盘、双 RGB、蜂鸣器与电池保护）：

| 任务 ID | 名称 | 多传感器融合机制 |
|---|---|---|
| `autonomous_guardian_patrol` | 全感官巡检抓取卫士 | 3 段加权 ROI 视觉巡线 + 超声波实时避障（绿→黄→红 RGB 距离渐变 + 蜂鸣告警）+ 目标色块 5-DOF 自动抓取 + `<7.0V` 低电安全停靠 |
| `radar_sentinel_sentry` | 声光视觉警戒哨兵 | 底座 `ID 6` 在 `-75°..+75°` 扫描构建实时 180° 极坐标声呐雷达（推送 `mission_telemetry.radar_points` 与 `sweep_angle_deg`）+ 视觉/超声入侵红蓝爆闪告警 + 麦轮保持警戒距离 |
| `smart_color_warehouse` | 智能避障分拣搬运 | 红/绿/蓝多色识别 + 多步骤 5-DOF `ArmIK` 抓取分拣 + 超声波安全防护罩（`<15 cm` 立即暂停机械臂并琥珀色闪烁，移开障碍后自动续跑） |

---

## 自定义 Python 程序端口 API (Custom Program Port)

在 **自定义程序端口** 工作台中可在线编写、AST 语法校验、保存（持久化至 `pi_bridge/custom_programs/`）并热运行 Python 脚本，遵循三段生命周期契约：

```python
def setup(robot, params):
    """启动时调用一次，接收前端传入的 JSON 参数字典。"""
    robot.home_arm(600)
    robot.log("Custom program ready")

def step(robot, frame, sensors):
    """主循环钩子（约 12 Hz）。可返回叠画 HUD 后的 PIL Image。"""
    dist_cm = float(sensors.get("distance_cm", 100.0))
    batt_v = float(sensors.get("battery_v", 7.9))
    if dist_cm < 20.0:
        robot.stop_motors()
        robot.set_sonar_rgb(239, 68, 68)
        robot.set_buzzer("alert", 2200, 140)
    else:
        robot.set_velocity(vx=0.0, vy=0.4, omega=0.0, speed=45)
        robot.set_sonar_rgb(0, 229, 160)
    robot.set_telemetry({"phase": "active", "distance_cm": dist_cm, "battery_v": batt_v})
    return frame

def teardown(robot):
    """停止或触发急停 (E-STOP) 时保证调用，确保安全停机。"""
    robot.stop_motors()
    robot.home_arm(600)
```

### `RobotContext` 常用接口与 `sensors` 字典

- **底盘控制**：`robot.set_velocity(vx, vy, omega=0.0, speed=60)`（`vx` 左右平移 `+右/-左`、`vy` 前后移动 `+前/-后`、`omega` 自旋 `+右/-左`，范围 `[-1.0, 1.0]`）、`robot.set_motors(m1, m2, m3, m4)`、`robot.stop_motors()`
- **5-DOF 机械臂**：`robot.set_pwm_servos({1: deg, 3: deg, ...}, duration_ms=300)`、`robot.set_servo(id, deg, duration_ms)`、`robot.home_arm(duration_ms=1000)`、`robot.move_arm_ik(x, y, z, pitch=0.0, duration_ms=500)`、`robot.open_gripper()` / `robot.close_gripper()`
- **声光与遥测**：`robot.set_sonar_rgb(r, g, b)`、`robot.set_board_rgb(index, r, g, b)`（`index: 0 | 1 | -1`）、`robot.set_buzzer(pattern, freq_hz, duration_ms)`、`robot.log(msg, level="info")`、`robot.set_telemetry(dict)` / `robot.update_telemetry(dict)`
- **`sensors` 字段**：`distance_cm`、`distance_mm`、`battery_v`、`battery_low`、`servos`、`motors`、`cpu_temp_c`、`ts`
- **内置视觉辅助函数**（可直接调用）：`detect_color_blobs(frame, colors)`、`detect_line_offset(frame)`、`distance_to_rgb(dist_cm)`、`ensure_pil_rgb(frame)`、`draw_hud_badge(img, text)`

### 硬件安全保护常数（HAL 强制限位）

- **舵机角度**：`ID 1 (Gripper) ∈ [-90°, +6°]`，`ID 3..6 ∈ [-90°, +90°]`（`ID 2` 预留禁用）；Home 姿态 `{1: 4, 3: 74, 4: -80, 5: 66, 6: 0}`；脉宽换算 `pulse = round(1500 + (deg / 90) * 1000)` 限幅 `[500, 2500] µs`。
- **电机与逆运动学**：占空比 `[-100, 100]`；`ArmIK` 限位 `y >= 0 cm`、`z >= -3 cm`。
- **电源与急停**：2S 锂电池 `< 7.0 V` 低电警告、`< 6.6 V` 自动禁止驱动；任意界面按 `ESC` 或点击 **紧急急停 (E-STOP)** 立即刹停电机、中止活动任务并锁定，需人工确认解除。
