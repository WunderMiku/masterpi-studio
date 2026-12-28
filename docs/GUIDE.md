# MasterPi Studio 完整技术与使用文档

本文档记录当前项目的系统架构、一键启动流程、控制界面说明、YOLO 微调工作流、实测标定参数、接口规范与常见排障方法。

---

## 1. 系统架构（双模式：连接 PC / 独立树莓派）

```mermaid
flowchart LR
    U["浏览器控制台"] -->|"连 PC: http://localhost:8090"| HUB["PC Hub (:8090)\nyolo_pc/pc_hub.py"]
    U -->|"不连 PC: http://10.244.105.110:9040/track"| PI["Pi Bridge (:9040)\nmasterpi-bridge.service"]
    MJPG["MjpgServer (:8080)\n纯净 640x480 原始流"] -->|"MJPEG 长连接"| HUB
    HUB -->|"GPU 推理 25 FPS\nPOST /api/vision/detections"| PI
    HUB -->|"/pi/* 反向代理控制与视频"| PI
    PI -->|"PWM / 电机 / 超声波 / RGB / 蜂鸣器"| HW["MasterPi 4B 硬件"]
```

- **不连 PC（独立树莓派模式）**：访问 `http://<树莓派IP>:9040/track`。前端探测不到 PC 推流时自动将 `PC YOLO` 置灰禁用，回退至树莓派本机规则分割（`RobustBlockDetector`）。
- **连接 PC（统一算力工作台）**：运行 `./start_pc_hub.sh`（默认 `--pi auto` 通过 UDP `:9027` 自动发现小车）启动 [pc_hub.py](file:///home/misuzu/masterPi/masterpi-studio/yolo_pc/pc_hub.py) 并打开 `http://localhost:8090`（同 Wi-Fi 手机可直接访问 `http://<PC-IP>:8090`），整合 **控制中心 (`/`)**、**共享 `:8080` 原始流直传 + 异步 Keep-Alive GPU 推理**、**样本与训练 (`/studio`)** 与 **抓举向导 (`/pi/wizard`)**。
- **三主题 Optical HUD 与跨页过渡**：支持 **`光学框线 (hud)`**、**`羽化模糊 (hud_blur)`** 与 **`工程台 (workbench)`**（保留双栏工作台），主题通过 Cookie + `localStorage` 在三页间同步，并具备跨文档 View Transition（`MASTERPI LAB` 徽标锚定、副标题左滑、`optical-stage` 平滑变形）。移动端竖屏自动适配，`02 手动舵机` 采用「顶栏 + 中部视口 + 底部滑块」分屏布局。
- **黑胶播放器、逐句歌词与跨设备共享音频槽位**：MP3/WAV/OGG/M4A/AAC/FLAC/WebM、`.lrc` 歌词与专辑封面统一存于树莓派 `/opt/masterpi-bridge/audio_slots/`（单槽位音频上限 **`64 MB`**，封面上限 `5 MB`，`HTTP 206` Range 流式直传，免全文件缓冲）。支持宽屏右侧黑胶唱片（`44%` 中心封面旋转 + 外围方块代表色光环与反向慢转虚线刻度环）、边沿羽化 `.lrc` 同步歌词、`LRC OFFSET` 分曲目偏移（`±15.0s`）、`SWITCH HOLD` 切歌防抖阈值（`0.5s / 1.2s / 2.0s / 3.0s`）、`JB_POS` 分曲目断点续播、无低通直通 Web Audio 合成总线，以及 `06 歌词与封面检索`（iTunes `600px` 封面/元数据 + LRCLIB 同步歌词，按勾选替换树莓派槽位）。

---

## 2. 目录与核心模块

| 路径 | 职责说明 |
|---|---|
| `start_pc_hub.sh` | 电脑端一键启动脚本：默认 `--pi auto` 自动搜索小车，启动 `pc_hub.py` 并自动打开浏览器 |
| `scripts/search_music_meta.py` | 合规音乐检索 CLI（纯标准库）：iTunes `600px` 封面/元数据 + LRCLIB 同步 `.lrc` 歌词 + 官方直达链接 |
| `start.sh` | 原 Hub Server（`:8765`，默认 Simulator 仿真模式）启动脚本 |
| `yolo_pc/pc_hub.py` | 统一 PC 算力中心：UDP 自动发现、共享 `:8080` 原始流直传、异步 Keep-Alive YOLO 线程、`HTTP 206` Range 代理、`/api/meta/*` 与 `/studio` 接口 |
| `yolo_pc/label_backend.py` | 原始 MJPEG 拉流、HSV 自动预标注、`DatasetStore` 与 `CubeTrainer`（RTX 4060 微调） |
| `yolo_pc/label_ui.py` | 样本采集与标注前端（滚轮横向缩略图条、画面滚轮左右非线性切图、保存留原地、选中反白编号与陶橙底条强标注） |
| `yolo_pc/live_yolo.py` | 独立命令行 YOLO 推理推送脚本（已被 `pc_hub.py` 内置线程替代，保留作备用） |
| `yolo_pc/runs/masterpi_cubes/weights/best.pt` | 当前微调最优权重（5.3 MB，YOLO11n，3 类：`red / green / blue`，`mAP50=0.9454`） |
| `yolo_pc/dataset/` | 采集数据集（297 张，含正/负样本，实时统计见 `/studio`） |
| `pi_bridge/bridge.py` | 树莓派 FastAPI 服务（`:9040`），含 `/track`、`/wizard`、`/api/vision/detections` 与 `/api/audio_slots/{mask}/{lyrics,cover,meta}` |
| `pi_bridge/console_design.py` | Optical HUD 三主题共享样式（`CONSOLE_CSS` / `CONSOLE_BLUR_CSS`、黑胶封面色环、歌词滚动、L1/L2 层叠动画与跨文档 View Transition） |
| `pi_bridge/track_ui.py` | 统一控制台 L0/L1/L2 视图栈模板（含 `06 歌词与封面检索`、状态持久化与手动舵机停追踪互锁） |
| `pi_bridge/track_ui_workbench.py` | 保留的 `工程台 (workbench)` 双栏工作台主题 |
| `pi_bridge/wizard.py` | 四步抓举向导（已适配 `/pi/*` 代理前缀与 Optical HUD 主题） |
| `pi_bridge/jukebox_ui.py` | 无低通直通 Web Audio 合成、断点续播 (`JB_POS`)、树莓派共享槽位与歌词/封面同步 |
| `pi_bridge/audio_slots.py` | 树莓派音频槽位存储（`HTTP 206` Range、ID3v2/FLAC 标签解析、`.lrc` 与封面读写，64 MB/槽位） |
| `pi_bridge/motor_synth.py` | 麦轮电机线圈 I2C 经典曲目合成器（寄存器 `31` @ `0x7A`，相位锁定 `t_next += half`，防限流安全占空比） |
| `pi_bridge/vision.py` | 树莓派本机 `RobustBlockDetector` 及线程安全外部检测槽位 |
| `pi_bridge/custom_programs/sonar_retreat_alert.py` | 主视觉追踪任务（几何中心、平滑滑行+超前制动、恒距跟随、3-bit 编码与节奏线程） |
| `pi_bridge/hal.py` | 统一硬件抽象层与安全限幅（`RPi4BHAL` / `RPi5HAL` / `SimulatorHAL`） |
| `server/` & `web/` & `mobile-app/` & `android/` | 完整平台工程（`:8765` Hub Server、React 驾驶舱、移动端与 Android 客户端） |
| `docs/` | APK 协议逆向、硬件分析与本文档 |

> **Python 3.7 兼容要求**：树莓派 4B 运行 **Python 3.7.3**，`pi_bridge/` 下所有文件不得使用海象运算符 `:=`、`match/case`、`posonlyargs` 或 `Path.unlink(missing_ok=True)`。

---

## 3. 日常启动与使用指南

### 3.1 树莓派端
`masterpi-bridge.service` 已设为 `enabled`（开机自启），通电联网后无需手动 SSH 启动。如更新代码后需要重启：

```bash
sudo systemctl restart masterpi-bridge.service
systemctl is-active masterpi-bridge.service
```

### 3.2 电脑端一键启动
```bash
cd /home/misuzu/masterPi/masterpi-studio
./start_pc_hub.sh
```
- 换了热点导致 IP 变化时：默认 `./start_pc_hub.sh` 已通过 UDP `:9027` 自动发现小车，也可手动 `./start_pc_hub.sh 10.249.x.x 8090` 或在「系统与算力」点击 **`自动搜索小车`** / 直接改 IP。
- 停止服务：在启动终端按 `Ctrl + C`。
- 依赖环境：Conda `/home/misuzu/anaconda3/envs/masterpi-yolo`（Python 3.11、`torch 2.16.0+cu132`、`ultralytics 8.4.255`、`opencv-python 5.1.0`）。

### 3.3 控制台功能说明
- **任务控制**：`开启追踪` / `停止`，顶栏右侧常驻 `急停`。
- **追踪目标**：
  - `原地追随` 模式提供 `全部 | 红 | 绿 | 蓝`；选 `全部` 时自动计算所有可见方块的**几何质心中心**（画面标注 `CENTER(N)`）。
  - `恒距跟随` 模式自动隐藏 `全部`，仅保留单色 `红 | 绿 | 蓝`（防止多块互抢前进/后退指令）。
- **追踪方式（同栏互斥）**：
  - `原地追随`（默认）：云台俯仰 + 水平对准。
  - `恒距跟随`：在水平对准基础上按目标尺寸 $\sqrt{\text{area}}$（默认 `92 px` ≈ 22 cm）边转边前进/后退，并受超声波硬防撞保护（`<14.5 cm` 禁前进、`<11.5 cm` 退让）。
- **供电模式（同栏互斥，云台俯仰默认启用）**：
  - `低压 · 麦轮`（默认）：使用四轮麦轮转向/跟随，不驱动脆弱底座舵机。
  - `高压 · ID6`：使用 `ID 6` 底座慢速小幅左右跟随（`±22°`），适合满电电池供电场景。
- **丢目标五段搜索与告警**：`hold (0.45s)` → `pursuit` → `scan_pitch`（上下扫视一周）→ 复位俯视 `{3:74, 4:-80}` 并进入 `scan_yaw`（麦轮旋转一圈 `9.5s` / 高压模式 `ID 6` 往返扫视）→ 仍未找到则进入 `not_found_alert`（停下所有动作 + 蜂鸣器告警 + 双红灯闪烁 **5 秒**后自动静音进入 `not_found_idle` 暗红待机；目标重现后自动恢复追踪）。
- **新方块爪子打招呼（`grip_greet`）**：每当有新颜色方块稳定入镜（`≥ 0.45s` 上升沿，防单帧闪烁、冷却 `0.7s`），`ID 1` 轻快开合一次（`-38°` → `0.24s` 后 `-2°`）。
- **清爽视频叠加层**：仅保留方块检测框、`CENTER(N)` 几何中心准星与左上角状态条（已移除 4 条中心参考线）。
- **超声波白光补光**：纯视觉追踪及告警期间，前方超声波灯常亮纯白 `(255, 255, 255)` 用于暗光补光，避免彩光投射干扰识别；混色状态与告警红灯仅在扩展板 RGB 显示。
- **视觉引擎**：`PC YOLO` | `本机规则`。PC 未连接或推理停止时 `PC YOLO` 自动置灰禁用。
- **右侧 L1/L2 多层视图栈**（支持 `ESC` 逐级返回、严格自上而下波浪进出场）：
  - `01 追踪控制`、`02 手动舵机`（拖动自动停止追踪互锁，手机竖屏分屏展示）。
  - `03 互动与音频`：`01 点唱机`、`02 挥手切色`、`03 距离变调`、`04 麦轮唱曲`（7 首经典旋律）、`05 共享音频槽位管理`（含 `+ LRC` 绑定）、`06 歌词与封面检索`（iTunes + LRCLIB，勾选按需替换至树莓派，未选本地音频时「替换音频文件」自动置灰）与底部 `SWITCH HOLD` 切歌防抖阈值（`0.5s / 1.2s / 2.0s / 3.0s`）。
  - `04 训练与任务`：`01 样本与训练 (/studio)`、`02 向导与任务 (/pi/wizard)`、`03 界面主题`（光学框线 / 羽化模糊 / 工程台）。
  - 顶栏右上角 `PC ONLINE` → `系统与算力`（模型选择、启停、IP 切换与 **`自动搜索小车`**）。

---

## 4. 3 位二进制 8 曲点唱机编码表

编码公式：`mask = (红 ? 4 : 0) | (绿 ? 2 : 0) | (蓝 ? 1 : 0)`，带可调驻留防抖（默认 `1.2s`，可选 `0.5s / 1.2s / 2.0s / 3.0s`；期间回到原色或切换新色立即重新计时）与 `JB_POS` 分曲目断点续播：

| 二进制 | 十进制 | 可见颜色 | 内置多声部曲目 |
|---|---|---|---|
| `000` | 0 | 空台 | 静默待机 |
| `001` | 1 | 仅蓝 | 小星星 |
| `010` | 2 | 仅绿 | 欢乐颂 |
| `011` | 3 | 绿 + 蓝 | 铃儿响叮当 |
| `100` | 4 | 仅红 | 帝国进行曲 |
| `101` | 5 | 红 + 蓝 | 生日快乐 |
| `110` | 6 | 红 + 绿 | 两只老虎 |
| `111` | 7 | 红 + 绿 + 蓝 | 超级马里奥 |

> 说明：MasterPi 4B 板载蜂鸣器（`GPIO 31`）为**有源单音高**（仅支持通断，无法变音），控制台已将原 `蜂鸣器` 按钮替换为 **`麦轮唱曲`**（直接驱动 `0x7A` 寄存器 `31` 让麦轮线圈发声）。复杂人声/流行歌因单通道音色与频宽限制已放弃转谱，统一保留上述 7 首辨识度最高的经典纯旋律。

### 4.1 麦轮唱曲实测参数与安全说明
实测 `/boot/config.txt` 默认 `dtparam=i2c1_baudrate=40000`（未改动，避免影响 `0x77` 超声波 MCU），不同驱动轮数下的 I2C 写入耗时与实测上限如下：

| 模式 | 单次 I2C 写入 | 实测频率上限 | 安全占空比 | 分配曲目 |
|---|---|---|---|---|
| `quad`（4 轮） | `~1.63 ms` | `~307 Hz` | `≤60`（`±80` 会触发低电限流跌至 `122 Hz`） | 小星星、欢乐颂、铃儿响叮当、生日快乐、两只老虎 |
| `dual`（2 轮） | `~1.12 ms` | `~448 Hz` | `76→52` | 帝国进行曲 |
| `solo`（`M1` 单轮） | `~0.87 ms` | `~576 Hz` | `84→62` | 超级马里奥 |

- **音准修复**：使用相位锁定 `t_next += half`（避免将 I2C 写入耗时叠加进半周期），实测平均频率误差约 `2.3%–3.1%`。
- **安全与发热**：追踪运行中调用返回 `409` 互锁拒绝；急停、底盘控制与启动任务时自动停曲；`finally` 必归零 `[31,0,0,0,0]`。默认单曲不循环（`loop=false`），适合偶尔演示，**避免长时间连续循环播放**以防堵转 `I²R` 发热。

---

## 5. 样本采集、负样本与 YOLO11n 微调流程

1. 打开 `http://localhost:8090` 点击顶栏 **「样本与训练」**（`/studio`）。
2. **正样本采集**：点击 **「正样本连拍 (0.45s)」**，变换方块位置、距离、角度与手部遮挡；也可按 `Space` 单帧抓拍后**拖拽框体移动、拖拽四角缩放、空白处画新框、`1/2/3` 改色、`Del` 删除、`Enter` 保存**。
3. **负样本采集（防误检关键）**：移走方块后点击 **「负样本连拍 (强制 0 框)」**，对着容易误检的教室蓝门、黑板、桌椅、充电宝、空手连拍 35～50 张空标注图。
4. **一键微调**：点击 **「开始训练 (40 轮)」**，后端自动暂停推理释放显存、按 85/15 切分 `train/val` 并在 RTX 4060 上微调 `yolo11n.pt`，产物保存于 `yolo_pc/runs/masterpi_cubes/weights/best.pt`。
5. **一键上线**：训练完成后点击 **「部署并回控制」** 即自动以新 `best.pt` 恢复 25 FPS 推理。

**当前模型实测表现**：
- v1（161 正样本）：`mAP50 = 0.9559`，桌面三块识别稳定，但抬头易将蓝色讲台门误检为 `blue (0.89)`。
- **当前线上模型**：`297` 张正/负样本（实时统计见 `/studio`），`mAP50 = 0.9454`（`v1`: 161 张 `0.9559` 误检蓝门；`v2`: 207 张 `0.9238` 蓝门零误检；持续补充负样本微调至当前 `0.9454`）。

---

## 6. 实测硬件安全约束与控制参数

| 项目 | 参数 / 实测值 | 设计决策 |
|---|---|---|
| 禁用/限用执行器 | `ID 5`（肩部欠压禁用）、`ID 1`（仅新方块入镜时轻快开合打招呼） | 追踪模式下绝不向 `ID 5` 发指令；`grip_greet` 不执行持续夹持 |
| `ID 3` 腕俯仰 | 镜头增益 `K ≈ 8.9～11.4 px/deg`，回路纯延迟 `τ ≈ 0.25～0.30s` | 重叠平滑控制：`ctrl_dt=0.14s, dur=190ms, Kp=0.020, cap=3.8°`，无 D 项、死区 `±18/28 px` |
| `ID 4` 肘接力 | 安全范围 `[-86°, -15°]` | 仅在 `ID 3` 接近上下限（`<=32°` / `>=74°`）时自动接力俯仰 |
| `ID 6` 底座 | 弱供电下扭矩不足，仅适合高压满电 | 仅在「高压 · ID6」模式下启用，`±22°`、节流 `>=0.22s`、慢速 `260ms` |
| 麦轮起转与防异响 | 实测 `duty<=39` 堵转嗡鸣，弱供电 `duty>=62` 干脆起转 | 死区 `lock=52px / min_err_x=78px`；禁止 `vy+omega` 半额混控（避免弱侧轮 `duty=20`），纯转向/纯直行满额等幅 **`duty=62`**，近偏差 `68～95ms` 轻点 + `0.30s` 等帧 |
| YOLO 面积放宽 | 近景贴镜方块可达 `36000 px+` | `yolo_pc` 模式下自动放宽有效面积为 `600～160000 px`（保留 `robust` 原上限） |
| 电源监控 | `raw_battery_mv` 约 `4.3V` 时为外接弱供电读数 | 低电压场景建议保持「低压 · 麦轮」并留意桌面边缘安全 |

---

## 7. 核心接口速查

### Pi Bridge (`http://<树莓派IP>:9040`)
- 页面：`GET /track`（统一控制台）、`GET /calib`（示教抓取标定）、`GET /wizard`（向导）
- 视频流：`GET /stream`（叠加 HUD 框的 MJPEG）、`GET /snapshot`（单帧 JPEG）；纯净原始帧位于 **`http://<树莓派IP>:8080/?action=stream`** 与 `?action=snapshot`
- 状态与控制：`GET /api/health`、`GET /api/telemetry`、`POST /api/estop`、`POST /api/estop/clear`
- 任务管理：`POST /api/programs/sonar_retreat_alert/start`、`POST /api/programs/params`、`POST /api/programs/stop`
- 外部检测：`POST /api/vision/detections`、`GET /api/vision/detections`（返回 `source`, `age_s`, `boxes`）
- 麦轮唱曲：`GET /api/motor_songs`、`POST /api/motor_songs/play`（`{song_id: 1..7, loop: false}`，追踪运行中返回 `409`）、`POST /api/motor_songs/stop`
- 共享音频槽位：`GET /api/audio_slots`、`POST /api/audio_slots/{mask}?name=...`（上限 `64 MB`）、`GET /api/audio_slots/{mask}`（支持 `HTTP 206` Range）、`DELETE /api/audio_slots/{mask}`（`0` 清空全部）
- 歌词 / 封面 / 元数据：`GET/POST/DELETE /api/audio_slots/{mask}/lyrics`、`GET/POST /api/audio_slots/{mask}/cover`（上限 `5 MB`）、`POST /api/audio_slots/{mask}/meta`
- 硬件直控：`POST /api/arm/servos`、`POST /api/chassis/velocity`、`POST /api/chassis/motors`、`POST /api/sonar/rgb`、`POST /api/board/rgb`、`POST /api/buzzer`
- 颜色配置：`GET/POST /api/color/profile`（持久化在 `/opt/masterpi-bridge/pi_bridge/custom_programs/color_profile.json`）

### PC Hub (`http://localhost:8090`)
- 页面：`GET /`（控制中心）、`GET /studio`（样本采集与微调训练）、`GET /pi/wizard`（四步抓举向导代理）
- 代理：`GET/POST /pi/*` 透明转发至 `http://<pi_ip>:9040/*`（`/pi/raw_stream` 直传 `:8080` 共享流；`/pi/api/audio_slots/{mask}` 流式透传 `HTTP 206` Range）
- PC 算力：`GET /pc/status`、`POST /pc/yolo/start`、`POST /pc/yolo/stop`、`POST /pc/config`（动态改 IP）、`POST /pc/discover`（UDP `:9027` 自动搜索小车）
- 歌词与封面检索：`GET /api/meta/search?q=...&country=JP|CN|US`、`POST /api/meta/apply_to_pi`（按勾选写入标题/作者、`.lrc` 歌词与 `*.mzstatic.com` 封面）
- 数据与训练：`GET /api/autolabel`、`POST /api/capture`、`GET /api/samples`、`GET/PUT/DELETE /api/samples/<stem>`、`POST /api/train`、`GET /api/train/status`

---

## 8. 树莓派部署与常见排障

### 同步更新到树莓派
```bash
PI=10.244.105.110
scp pi_bridge/audio_slots.py pi_bridge/motor_synth.py pi_bridge/console_design.py pi_bridge/jukebox_ui.py pi_bridge/track_ui.py pi@$PI:/opt/masterpi-bridge/pi_bridge/
scp pi_bridge/custom_programs/sonar_retreat_alert.py pi@$PI:/opt/masterpi-bridge/pi_bridge/custom_programs/
ssh pi@$PI "sudo systemctl restart masterpi-bridge.service"
```
> **注意事项**：
> - **切勿覆盖**树莓派校准文件：`/opt/masterpi-bridge/pi_bridge/custom_programs/{color_profile.json,policy_weights.json,rl_grasp_qtable.json}` 以及已上传音频目录 `/opt/masterpi-bridge/audio_slots/`。
> - **当前微调权重与部署**：`PI=10.249.94.110`（热点重启后前缀可能变化），同时同步 `audio_slots.py` / `console_design.py` / `jukebox_ui.py` / `track_ui.py` / `wizard.py`；如更新 `bridge.py`，请注意树莓派无 `teach_grasp.py`，需合入精简版。

### 常见问题
- **「PC YOLO」按钮是灰色的**：确认电脑端已运行 `./start_pc_hub.sh` 且右上角推理状态为运行中；树莓派收到 `1.2s` 内的检测帧后自动亮起可选。
- **画面把背景误识别成方块**：到 `/studio` 用「负样本连拍」补拍该背景 30～50 张，重新点击「开始训练 (40 轮)」。
- **切到恒距跟随后找不到「全部」**：有意设计——恒距跟需要单目标尺寸参考，避免多方块互抢前进/后退指令。
- **板载 RGB 不亮**：若 `raw_battery_mv` 在 `4300 mV` 左右（欠压/仅 USB 供电），硬件灯条可能无法点亮；切回满电 2S 电池即可恢复。
- **树莓派提示语法报错**：检查 `pi_bridge/` 下文件是否误用了 Python 3.8+ 语法（可通过 `ast.parse(src, feature_version=(3, 7))` 自检）。
- **音频上传失败或看不到进度条**：先确认电脑端 `./start_pc_hub.sh` 已重启以加载最新前端；单槽位上限为 `64 MB`（注意给树莓派 `6.9 GB` 根分区留出至少 `500 MB` 可用空间），失败原因会常驻显示在抽屉顶部状态栏。
