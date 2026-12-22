# Hiwonder MasterPi Hardware, Google Drive Inventory & Raspberry Pi Architecture Analysis

> **Scope & Provenance**: This document is the read-only analysis of the connected Google Drive folders for the Hiwonder MasterPi (`MasterPi` ID `19wOOF4T_N37y_SSklHbo7DnL76_P_NWb`, `MasterPi RPI 4B Version` ID `1STdmyZg2GLKkeopmGCxkbN_-OT0KOd0d`, and sibling `MasterPi RPi 5 Version` ID `1ITE36I92D72CQ20wkGrHpR-vIw0Ro8cy`). All findings below were verified directly from the Drive inventory, PDF manuals, code screenshots inside the official lessons, the expansion board schematic (`RaspberryPi-Adapter-4chMotorDrive_V3.x`), and the RPi 5 `ros_robot_controller_sdk.py` source files.

---

## 1. Google Drive Inventory

A complete machine-readable inventory of all **271 folders and 355 files** under `MasterPi` is saved locally in `/home/antigravity/masterpi-studio/refs/full_inventory.json` and `/home/antigravity/masterpi-studio/refs/full_inventory.txt` (with the `gdrive readonly tree` output in `/home/antigravity/masterpi-studio/refs/masterpi_tree.txt`).

### 1.1 High-Level Directory Tree & File Summary

```text
MasterPi (19wOOF4T_N37y_SSklHbo7DnL76_P_NWb)
├── MasterPi RPI 4B Version (1STdmyZg2GLKkeopmGCxkbN_-OT0KOd0d)
│   ├── 1. Getting Ready/
│   │   ├── Lesson 1 MasterPi Introduction/          [PDF 0.23 MB + Video Link.txt]
│   │   ├── Lesson 2 Assembly/                       [PDF 29.50 MB + Tutorial Video Link.txt]
│   │   ├── Lesson 3 Device Charging and Startup/    [PDF 0.80 MB]
│   │   ├── Lesson 4 Set Development Environment/    [PDF 0.36 MB, VNC Win 8.86 MB / Mac 7.26 MB]
│   │   └── Lesson 5 Deviation Adjustment/           [PDF 1.23 MB]
│   ├── 2. Quick User Experience/
│   │   ├── Lesson 1 App Installation and Connection/ [PDF 0.36 MB, WonderPi-V5.3.4.apk 33.13 MB]
│   │   ├── Lesson 2 Quick User Experience/          [PDF 0.62 MB]
│   │   └── Lesson 3 Color Threshold Setting/        [PDF 0.45 MB]
│   ├── 4. Linux Basic Lesson/                       [7 PDFs + VMware 619.26 MB + VirtualBox 106.33 MB]
│   ├── 5. Python Lesson/                            [13 PDFs + 2 tiny .py examples]
│   ├── 5. Raspberry Pi & Expansion Board Lesson/
│   │   ├── 1. Raspberry Pi Basic Lesson/            [4 PDFs + PuTTY installers]
│   │   └── 2. Raspberry Pi Expansion Board Basic Lesson/ [10 PDFs: Board, Servo, RGB, Buzzer, PWM, Motor]
│   ├── 6. Mecanum Wheel Car Control Lesson/         [6 PDFs: Motion, Forward, Turning, Move, Oblique, Drift]
│   ├── 7. Robotic Arm Inverse Kinematics Lesson/    [4 PDFs: Coord Sys, IK Math, Multi-Servo, Arm Move]
│   ├── 8. OpenCV Basic Lesson/                      [3 PDFs: Vision, OpenCV Intro, Color Space]
│   ├── 9. AI Vision Games Lesson/                   [8 PDFs: Single Color, Color Recog, Sorting, Localization,
│   │                                                 Target Tracking, Line Following, Face Recog, Avoidance]
│   ├── 10. MasterPi PC Software Learning/           [4 PDFs: Intro, Call/Program/Integrate Action Groups]
│   ├── 11. MasterPi Network Configuration/          [2 PDFs: LAN Connection, Modify Wi-Fi]
│   └── Appendix/
│       ├── 1.System Image/                          [Important Notice 25.pdf ONLY (56 KB)]
│       ├── 2.Source Code /                          [Important Notice 25.pdf ONLY (56 KB)]
│       ├── 3. App Installation Package/             [Android Play Store link + iOS.txt]
│       ├── 4. Tool/                                 [SD Formatter, Win32DiskImager, PuTTY, VNC, WinSCP]
│       ├── 5. Schematic Digram/                     [3 PDFs: RPi Schematic, 4chMotorDrive_V3.x, BCM/BOARD]
│       └── 6. Raspberry Pi User Manual/             [Raspberry Pi User Mannual.pdf 5.06 MB]
│
└── MasterPi RPi 5 Version (1ITE36I92D72CQ20wkGrHpR-vIw0Ro8cy)
    ├── Raspberry Pi Series Robot Network Configuration Instruction.pdf [1.10 MB]
    ├── 1. Getting Ready/                            [Intro, RPi 5 & Exp Board, Assembly, Charging, VNC,
    │                                                 Deviation, APP Control, Note !!!.txt]
    ├── 2. Basic Lesson/                             [Mecanum Chassis (7 PDFs incl. PID) + Arm IK (4 PDFs)]
    ├── 3. Advanced Lesson/                          [PC Software (4 PDFs) + AI Vision Games (5 PDFs)]
    ├── 4. Expanded Lesson/
    │   ├── 1. MasterPi Network Configuration/       [PDF 1.40 MB]
    │   ├── 2. Raspberry Pi 5 Basic Operation.../    [HW/OS PDFs, GPIO/UART/I2C, ML/MediaPipe/YOLOv5,
    │   │                                             Docker, ROS1 (14 PDFs), ROS2 (20 PDFs + src/)]
    │   ├── 3. Raspberry Pi Expansion Board/
    │   │   ├── 1.Raspberry Pi Expansion Board Introduction/ [Board A/B/C PDF 0.45 MB]
    │   │   └── 2.Expansion Board Control Lesson/    [12 PDFs + 12 .py demos + Appendix/board_demo/
    │   │                                             including FULL ros_robot_controller_sdk.py (24.5 KB)]
    │   ├── 4. Linux Basic Lesson/                   [7 PDFs + VMware 619.26 MB]
    │   ├── 5. Python Basic Lesson/                  [13 PDFs + 2 .py]
    │   ├── 6. OpenCV Computer Vision Lesson/        [15 PDFs + routine .py demos]
    │   └── 7. OpenClaw Robotics Integration Course  [shortcut -> 7 PDFs on agent/Telegram/email]
    └── 5. Appendix/
        ├── 1. System Image/                         [Important Notice 25.pdf ONLY (56 KB)]
        ├── 2. Source Code/                          [Important Notice 25.pdf ONLY (56 KB)]
        ├── 3. Schematic Diagram/                    [Dimension Diagram.pdf 0.17 MB, Official Manual.pdf 1.33 MB]
        ├── 4. APP Installation Package/             [WonderPi-V5.4.2.apk 23.35 MB + ios.txt]
        └── 5. Tool                                  [shortcut -> 4B Appendix/4. Tool]
```

### 1.2 Important Finding on Missing System Images & Full Source Archives

- In **both** `MasterPi RPI 4B Version/Appendix/{1.System Image, 2.Source Code}` and `MasterPi RPi 5 Version/5. Appendix/{1. System Image, 2. Source Code}`, Hiwonder replaced the full OS image and full Python robot source archive on **2025-09-25** with a 1-page PDF (`Important Notice 25.pdf`):
  > *"The system image and source code provided with Hiwonder robots are exclusive resources for our customers. ... If you require access, please contact us at support@hiwonder.com with your order number, and we will provide you with the download link."*
- Consequently, raw `MasterPi.py`, `RPCServer.py`, `MjpgServer.py`, `HiwonderSDK/Board.py`, and `HiwonderSDK/Sonar.py` files are **not** directly stored in Google Drive.
- **However**, Drive *does* contain:
  1. The complete electrical schematic of the RPi 4B expansion board (`RaspberryPi-Adapter-4chMotorDrive_V3.x Schematic Diagram.pdf`).
  2. The complete Python source code of the RPi 5 expansion board SDK (`ros_robot_controller_sdk.py`, 605 lines) and all 12 hardware test scripts (`board_demo/*.py`).
  3. High-resolution code screenshots and API reference tables inside all 4B & RPi 5 AI Vision, Mecanum, Inverse Kinematics, and Expansion Board PDFs, which reveal exact file paths, imports, method signatures, plugin hooks, MJPEG URL, YAML config schemas, and `.d6a` action group structure.
- Large binary files (`VMware` 619 MB, `VirtualBox` 106 MB, APKs, installers) were **not** downloaded.

---

## 2. Exact Hardware & Sensor Inventory

### 2.1 MasterPi Mechanical & Sensor Subsystems

| Subsystem | Exact Hardware / Spec | Control / Interface | Notes & Limits |
|---|---|---|---|
| **Compute** | Raspberry Pi 4B (4GB) **or** Raspberry Pi 5 (4GB/8GB) | Wi-Fi AP/STA, Gigabit Ethernet, USB, 40-pin GPIO | Two distinct expansion boards & SDKs (see §2.2 & §2.3) |
| **Chassis Motors** | 4× TT DC geared motors (`M1–M4`) + ABAB Mecanum wheels | `M1` front-left, `M2` front-right, `M3` rear-left, `M4` rear-right | Duty/speed range: **`-100` to `+100`**; polar API: `set_velocity(velocity_mm_s, direction_deg, angular_rate)` |
| **5-DOF Robotic Arm** | 5× PWM Digital Servos (LFD-01 / high-torque shoulder+base) on 6-ch PWM ports | **ID 1**: Gripper (`close`/`release`)<br>**ID 2**: *Unused* (free PWM port)<br>**ID 3**: Wrist pitch (holds camera)<br>**ID 4**: Elbow pitch<br>**ID 5**: Shoulder pitch (`VBAT`, 1.5A fuse)<br>**ID 6**: Base pan/yaw (`VBAT`, 1.5A fuse) | Pulse width **`500–2500 µs`** (`0–180°`, center **`1500 µs`** = straight up); formula `pulse = 11.1 * angle + 500`. Software deviation trim: **`-150` to `+150`** (±13°). |
| **Camera** | HD USB camera mounted on arm wrist (ID 3 bracket) | Connected to any RPi USB port (`/dev/video0`), streamed by `MjpgServer` | Stream URL: **`http://<ip>:8080?action=stream`**. Processing size typically `640×480`; preview/tool `400×300` or `320×240`. |
| **Ultrasonic + RGB Sensor** | Front-mounted I2C Glowing Ultrasonic Module (`Sonar`) | Plugs into one of the 3× 4-pin **I2C** headers (`SDA/SCL/5V/GND`) | `HWSONAR.getDistance()` returns **millimeters** (divide by `10.0` for cm). Has 2 built-in controllable RGB LEDs (solid/breathing modes). |
| **Onboard RGB LEDs** | 2× addressable RGB LEDs (`RGB1`, `RGB2`) on expansion board | 4B: `GPIO12` (pin 32, WS2812/SK6812)<br>RPi 5: STM32 UART `PACKET_FUNC_RGB` | Index `0`/`1` (`Board.RGB` on 4B) or `1`/`2` (`board.set_rgb` on RPi 5); `R, G, B ∈ [0..255]`. |
| **Buzzer** | Active/PWM buzzer (`U7`) on expansion board | 4B: `GPIO6` (pin 31 via 8050 NPN `Q1`)<br>RPi 5: STM32 UART `PACKET_FUNC_BUZZER` | 4B: binary `setBuzzer(0/1)`. RPi 5: `set_buzzer(freq_hz, on_s, off_s, repeat)`. |
| **Buttons & Status LEDs** | `KEY1`, `KEY2`, `LED1` (power/comms), `LED2` (Wi-Fi), (+ `LED3` on RPi 5) | 4B: `KEY1=GPIO13`, `KEY2=GPIO23`, `LED1=GPIO16`, `LED2=GPIO26`<br>RPi 5: `gpiod` `gpiochip4` lines 13 & 23 (`hw_button_scan.service`) | `KEY1` short press: self-check (or switch LAN→AP on older 4B firmware). `KEY2` long press: soft shutdown. `LED2`: blinks 1–2s in AP mode, solid in LAN mode. |
| **Battery & Power** | 2× 18650 Li-ion in series (2S, 7.4V nom / 8.4V full), DC-DC 5V buck | 4B: 3×10K divider (`R3,R4,R5`) → `ADC_BAT` on `IC-8H` MCU<br>RPi 5: STM32 `PACKET_FUNC_SYS` (`0x04`, `<H` mV) | **Low-battery warning threshold: `< 7.0 V`**. Real-time voltage is overlaid on the live camera feed and polled via RPC. |
| **Expansion Ports** | 3× I2C (1 used by Sonar → **2 free**), 2× GPIO, 1× UART, 2× Bus Servo, 1× free PWM Servo (`ID 2`) | See exact pinouts in §2.2 | Ready for additional I2C sensors (IMU, ToF, OLED, color, line array), GPIO modules, or serial bus servos. |

> **Important Note on IMU**: Per `Raspberry Pi Expansion Board Introduction.pdf` (RPi 5 folder), MasterPi uses **Expansion Board A**, which **does NOT include an onboard 6-axis IMU** (unlike Expansion Boards B & C used on TonyPi/SpiderPi/PuppyPi). An external I2C IMU (e.g., MPU6050/ICM20948) can easily be plugged into one of the two free I2C headers (`P7–P9`).

---

### 2.2 Exact RPi 4B Expansion Board Schematic Pinout (`RaspAdapter v3.5` / `4chMotorDrive_V3.x`)

Directly verified from `RaspberryPi-Adapter-4chMotorDrive_V3.x Schematic Diagram.pdf` (sheet dated 2022/01/10):

- **Onboard Co-Processor (`U3`: `IC-8H`, STC8H-series 20-pin MCU, 3.3V)**:
  - Connects to Raspberry Pi **I2C-1** (`SDA = GPIO2 / Pin 3`, `SCL = GPIO3 / Pin 5`).
  - Drives **4× `YX-4055AM` H-bridge DC motor drivers (`U4, U5, U6, U8`)** powered directly from `VBAT` with `220 µF/16V` bulk cap (`C1`):
    - `M1`: `Motor1_F` (`P1.1`), `Motor1_B` (`P1.2`)
    - `M2`: `Motor2_F` (`P1.4`), `Motor2_B` (`P1.3`)
    - `M3`: `Motor3_F` (`P1.5`), `Motor3_B` (`P1.6`)
    - `M4`: `Motor4_F` (`P1.7`), `Motor4_B` (`P5.4`)
  - Drives **6× PWM Servo signals** via `1 kΩ` series resistors (`R6–R12`):
    - `Servo1` (`P3.5`), `Servo2` (`P3.6`), `Servo3` (`P3.7`), `Servo4` (`P1.0`) — powered from **`5V`**, protected by 500 mA polyfuses (`F1` for 1+2, `F2` for 3+4).
    - `Servo5` (`P3.1`), `Servo6` (`P3.0`) — powered directly from **`VBAT`**, protected by **1.5 A** polyfuses (`F3`, `F4`) for high-torque shoulder/base joints.
  - Reads **Battery Voltage (`ADC_BAT` on `P3.4`)**: `VBAT` → `R3 (10K)` + `R4 (10K)` → `ADC_BAT` → `R5 (10K)` → `GND` (exact 1/3 voltage divider).
- **Direct Raspberry Pi 40-Pin Header (`P5`) Allocations**:
  - `GPIO2 / Pin 3` (`SDA`), `GPIO3 / Pin 5` (`SCL`): Shared I2C bus → `U3 (IC-8H)` + 3× external 4-pin I2C ports (`P7, P8, P9`, pin order `1:5V, 2:GND, 3:SDA, 4:SCL`).
  - `GPIO14 / Pin 8` (`TXD`), `GPIO15 / Pin 10` (`RXD`), `GPIO27 / Pin 13` (`TX_CON`), `GPIO4 / Pin 7` (`RX_CON`): Half-duplex **Serial Bus Servo** transceiver via `U2 (74HC126D)` quad tri-state buffer driving `SERVO_SIGNAL` on `P3, P4` (3-pin headers powered by `VBAT`), plus exposed on UART header `P12` (`1:5V, 2:TXD, 3:RXD, 4:GND`).
  - `GPIO12 / Pin 32`: Chained addressable RGB LEDs `RGB1` → `RGB2` (`5V`, WS2812/SK6812; requires `sudo` / `/dev/mem` via `rpi_ws281x` on RPi 4B).
  - `GPIO6 / Pin 31`: `Buzzer` via `R13 (1K)` + `R14 (10K)` pull-down + `Q1 (8050 NPN)` switching `5V` buzzer `U7`.
  - `GPIO13 / Pin 33`: `KEY1` (`S2`, active-low to `GND`).
  - `GPIO23 / Pin 16`: `KEY2` (`S3`, active-low to `GND`).
  - `GPIO16 / Pin 36`: `LED1` (sinking from `5V` via `R9 1K`).
  - `GPIO26 / Pin 37`: `LED2` (sinking from `5V` via `R9 1K`).
  - **Free GPIO Expansion Headers**:
    - `P10` (`Header 4`): `1:5V, 2:GND, 3:GPIO24 (Pin 18), 4:GPIO22 (Pin 15)`
    - `P11` (`Header 4`): `1:5V, 2:GND, 3:GPIO7 (Pin 26), 4:GPIO8 (Pin 24)`

---

### 2.3 Critical Platform Difference: RPi 4B (`HiwonderSDK`) vs RPi 5 (`ros_robot_controller_sdk`)

MasterPi ships in **two hardware/SDK generations** that share the same mechanical robot, WonderPi app protocol, and MJPEG stream, but differ completely in the low-level Python HAL:

| Aspect | MasterPi RPi 4B (`RaspAdapter v3.5`) | MasterPi RPi 5 (`RasAdapter5` / Board A) |
|---|---|---|
| **Co-processor Link** | I2C (`IC-8H` MCU) + direct RPi GPIO | UART **`/dev/ttyAMA0` @ 1,000,000 baud** (STM32/MM32, binary frames `0xAA 0x55 func len data crc8`) |
| **Root Requirement** | **`sudo python3`** required (for `rpi_ws281x` RGB on GPIO12) | **No `sudo` needed** (UART + `libgpiod` `gpiochip4`) |
| **Directory Layout** | `/home/pi/MasterPi/Functions/` (capital `F`)<br>`HiwonderSDK/`, `ArmIK/` | `/home/pi/MasterPi/functions/` (lowercase `f`)<br>`common/`, `masterpi_sdk/kinematics_sdk/kinematics/` |
| **Board Import** | `import HiwonderSDK.Board as Board` | `from common.ros_robot_controller_sdk import Board; board = Board()` |
| **PWM Servo API** | `Board.setPWMServoPulse(id, pulse, ms)`<br>`Board.setPWMServosPulse([ms, count, id1, p1, ...])` | `board.pwm_servo_set_position(sec, [[id1, p1], [id2, p2]])`<br>`board.pwm_servo_set_offset(id, off)` / `pwm_servo_read_position(id)` |
| **DC Motor API** | `Board.setMotor(motor_id, speed)` (`-100..100`) | `board.set_motor_duty([[1, d1], [2, d2], ...])`<br>`board.set_motor_speed([[1, rps], ...])` |
| **Mecanum API** | `import HiwonderSDK.mecanum as mecanum`<br>`chassis = mecanum.MecanumChassis()`<br>`chassis.set_velocity(vel, dir_deg, yaw)` | `import common.mecanum as mecanum`<br>`car = mecanum.MecanumChassis()`<br>`car.set_velocity(vel, dir_deg, yaw)` |
| **Arm IK API** | `from ArmIK.ArmMoveIK import *`<br>`AK = ArmIK()`<br>`AK.setPitchRangeMoving((x,y,z), a, a1, a2, ms)` | `from kinematics.arm_move_ik import *`<br>`AK = ArmIK()`<br>`AK.setPitchRangeMoving((x,y,z), a, a1, a2, ms)` |
| **Ultrasonic API** | `import HiwonderSDK.Sonar as Sonar`<br>`s = Sonar.Sonar(); s.getDistance()` (mm) | `import common.sonar as Sonar`<br>`s = Sonar.Sonar(); s.getDistance()` (mm) |
| **RGB LEDs API** | `Board.RGB.setPixelColor(0\|1, Board.PixelColor(r,g,b))`<br>`Board.RGB.show()` | `board.set_rgb([[1, r, g, b], [2, r, g, b]])` |
| **Buzzer API** | `Board.setBuzzer(0 \| 1)` | `board.set_buzzer(freq_hz, on_s, off_s, repeat)` |
| **Battery Read** | I2C ADC register via `Board` | `board.enable_reception(); board.get_battery()` → mV (`uint16`) |
| **Buttons / GPIO** | `RPi.GPIO` on BCM 13, 23, 7, 8, 22, 24 | `gpiod.Chip("gpiochip4")` lines 13, 23 (owned by `hw_button_scan.service`), lines 7, 8, 22, 24 |
| **Wi-Fi Config** | `/boot/hiwonder_wifi_conf.py` + `sudo systemctl restart hw-wifi.service` | `~/hiwonder-toolbox/hiwonder_wifi_conf.py` + `hw_wifi.py` + `sudo systemctl restart hw_wifi.service` |

---

## 3. Raspberry Pi Server Architecture & Runtime Contracts

### 3.1 Networking, Ports & Video Pipeline

- **Default AP Mode**: Robot creates Wi-Fi hotspot `HW-...` (password `hiwonder`) with gateway/robot IP **`192.168.149.1`**.
- **STA / LAN Mode**: Robot joins the user's router Wi-Fi (configured via WonderPi app or `hiwonder_wifi_conf.py`); WonderPi discovers the robot's LAN IP and device ID on the local subnet.
- **SSH / VNC Credentials**: Default username `pi`, password `raspberrypi`.
- **MJPEG Video Stream (`MjpgServer`) — Port `8080`**:
  - Confirmed directly from standalone code screenshots in `Avoidance.py` (L182) and `VisualPatrol.py` (L251):
    ```python
    cap = cv2.VideoCapture('http://127.0.0.1:8080?action=stream')
    ```
  - The background MasterPi service owns the USB camera (`/dev/video0`), passes each captured frame through the active function's `run(img)` callback (when a function is loaded/running) + overlays battery voltage, and publishes the resulting JPEG frames over HTTP MJPEG on **port `8080`**.
  - **Key architectural advantage**: Because the MJPEG HTTP stream is multi-client, external apps (phone/desktop) *and* local custom Python scripts (`cv2.VideoCapture('http://127.0.0.1:8080?action=stream')`) can read frames concurrently without fighting for exclusive ownership of `/dev/video0`.
- **JSON-RPC Server (`RPCServer`)**:
  - Because `RPCServer.py` and `MasterPi.py` source code are gated behind Hiwonder's `Important Notice 25.pdf`, the exact TCP port (standard Hiwonder WonderPi JSON-RPC HTTP port **`9030`**) and exact JSON-RPC method catalog (`LoadFunc`, `StartFunc`, `StopFunc`, `UnloadFunc`, `Heartbeat`, `GetBatteryVoltage`, `SetVelocity`, `SetPWMServo`, `SetBusServoPulse`, `RunAction`, etc.) should be cross-referenced against the WonderPi APK decompilation from `@apk-analyst`.

### 3.2 `Functions/` Plugin Architecture & Lifecycle Contract

Inspecting the official lesson code screenshots across `Avoidance.py`, `ColorSorting.py`, `ColorTracking.py`, `VisualPatrol.py`, `color_recognition.py`, `face_recognition.py`, and RPi 5 `avoidance.py` / `color_detect.py` reveals the exact module contract expected by the MasterPi host daemon (`MasterPi.py` / `RPCServer.py`):

1. **Module Registry & Built-in Scripts (`/home/pi/MasterPi/Functions/` on 4B)**:
   - `ColorDetect.py` / `color_recognition.py` — LAB color recognition (nod/shake + RGB + buzzer)
   - `ColorSorting.py` — LAB color recognition + ArmIK pick-and-place sorting (`red: (-15,14,2)`, `green: (-18,9,3)`, `blue: (-18,0,2)`, `capture: (0,16.5,2)`)
   - `ColorTracking.py` — Dual-mode PID tracking: arm tracking (`--Wheel 0`, controls Servo 3 & Servo 6 via `Board.setPWMServosPulse([20, 2, 3, y_dis, 6, x_dis])`) or chassis following (`--Wheel 1`, controls `Board.setMotor(1..4, ...)`)
   - `VisualPatrol.py` — 3-band weighted ROI (`y=[240..280] w=0.1`, `[340..380] w=0.3`, `[430..460] w=0.6`) LAB line following with PID motor steering
   - `Avoidance.py` — Ultrasonic obstacle avoidance (`Threshold = 30.0` cm, `speed = 40`, 5-sample mean/std outlier filter using `pandas`, drives via `chassis.set_velocity`)
   - `face_recognition.py` — Face detection + greeting arm motion
2. **Standard Plugin Module Interface**:
   - **Lifecycle hooks**: `init()`, `start()`, `stop()`, `exit()`, `reset()`
   - **Frame hook**: `run(img) -> img` — called by the host loop for every camera frame when the module is active; returns the annotated OpenCV BGR frame to be streamed out by `MjpgServer`.
   - **Shared hardware injection**: Host server assigns shared peripherals (e.g. `Avoidance.HWSONAR = hwsonar`) before calling `init()`/`start()`, while standalone `if __name__ == '__main__':` instantiates `Sonar.Sonar()` itself.
   - **RPC parameter handlers**: Exposed module functions accept an `args` tuple/list and return **`(True, (value,))`** or **`(True, ())`**, e.g.:
     - `Avoidance.setSpeed(args)` → `(True, ())`
     - `Avoidance.setThreshold(args)` → `(True, (Threshold,))`
     - `Avoidance.getThreshold(args)` → `(True, (Threshold,))`
     - `ColorSorting.setTargetColor(target_color)` / `ColorTracking.setTargetColor(target_color)` / `VisualPatrol.setTargetColor(target_color)` → `(True, ())`
   - **Background worker thread**: Long-running blocking sequences (arm pick-and-place in `ColorSorting`, motor steering loop in `VisualPatrol`) run in a separate daemon `threading.Thread` guarded by `__isRunning` so `run(img)` never blocks the MJPEG frame pipeline!
3. **Configuration & Action Group Persistence**:
   - **LAB Color Thresholds**: `/home/pi/MasterPi/lab_config.yaml` (loaded via `yaml_handle.get_yaml_data(yaml_handle.lab_file_path)`):
     ```yaml
     purple:
       max: [255, 255, 114]
       min: [0, 145, 36]
     red:
       max: [255, 255, 255]
       min: [0, 148, 65]
     ```
   - **Action Groups**: `/home/pi/MasterPi/ActionGroups/*.d6a` (SQLite action tables storing `Index, Time, ID1, ID3, ID4, ID5, ID6`, editable via `/home/pi/MasterPi_PC_Software/Arm.py` or created programmatically).

### 3.3 Inverse Kinematics Workspace & Mecanum Coordinate Conventions

- **Arm Coordinate System** (`ArmIK` / `kinematics.arm_move_ik`):
  - Origin at arm base center: `+X` = right, `-X` = left, `+Y` = forward (**`y < 0` is invalid**), `+Z` = up (**`z < -3` is invalid**), units in **cm**.
  - Default home/ready poses observed in official code: `(0, 6, 18)` pitch `0` (`[-90, 90]`) for Avoidance/Sorting pickup; `(0, 7, 11)` pitch `-60` (`[-90, 0]`) for VisualPatrol downward line view; `(0, 8, 18)` pitch `0` for ColorTracking.
- **Mecanum Polar Convention** (`MecanumChassis.set_velocity(velocity, direction, angular_rate)`):
  - `velocity`: linear speed (`-100..100` mm/s scale)
  - `direction`: `0–360°` where **`90°` = forward**, **`270°` = backward**, **`0°` = right**, **`180°` = left**
  - `angular_rate`: `-2.0..2.0` (`> 0` clockwise, `< 0` counter-clockwise)

---

## 4. Extension Points & Architecture for Custom App + Multi-Sensor / Custom-Program Runner

To give the user both **immediate zero-setup compatibility** with their stock MasterPi *and* **full multi-sensor + custom Python program execution**, we recommend a **two-tier architecture**:

### Tier 1 — Stock RPC + MJPEG Client Mode (Zero Pi Modifications Required)

Works immediately against the factory MasterPi SD card image (both RPi 4B and RPi 5):
- Connect over Wi-Fi (AP `192.168.149.1` or LAN IP) to:
  - **JSON-RPC endpoint** (exact methods/port from `@apk-analyst`) for teleop (`SetVelocity`), individual PWM servo sliders (`ID 1, 3, 4, 5, 6`), ArmIK poses, action group execution, RGB/buzzer, battery polling, and switching built-in `Functions/` modes (`LoadFunc` / `StartFunc` / `StopFunc` / `UnloadFunc` + `Heartbeat`).
  - **MJPEG stream** (`http://<ip>:8080?action=stream`) for live video display and optional **client-side computer vision** (e.g., running custom vision/ML detectors on the user's phone/desktop and sending back motor/arm RPC commands).
- **Limitation of Stock RPC**: Built-in `Functions/` modes are mutually exclusive (`RunningFunc` runs only one mode at a time), raw ultrasonic distance is only exposed inside `Avoidance` (or overlaid as text on video), extra I2C/GPIO expansion sensors are not exposed, and arbitrary custom Python loops cannot be uploaded/run on the Pi.

### Tier 2 — Optional Lightweight "MasterPi Studio Bridge" Daemon on the Raspberry Pi

A single self-contained Python companion service (e.g., `/home/pi/masterpi_bridge/bridge.py`, systemd unit `masterpi-bridge.service`, HTTP REST + WebSocket on port **`9040`**) that **coexists cleanly** with stock `MasterPi.py` (`9030`) and `MjpgServer` (`8080`):

1. **Auto-Detecting Hardware Abstraction Layer (HAL)**:
   - Supports **both RPi 4B (`HiwonderSDK`) and RPi 5 (`common.ros_robot_controller_sdk`)** behind one unified Python `MasterPiHAL` object (`set_velocity`, `set_motors`, `set_pwm_servos`, `move_arm_ik`, `set_rgb`, `set_buzzer`, `get_distance_mm`, `set_sonar_rgb`, `get_battery_mv`, `read_i2c_sensor`, `read_gpio`, `run_action_group`).
   - Detection order: attempt `from common.ros_robot_controller_sdk import Board` (RPi 5) → fallback to `import HiwonderSDK.Board as Board` (RPi 4B).
2. **Conflict-Free Camera & Control Handover**:
   - Before activating a custom program or multi-sensor routine, the bridge calls stock RPC `UnloadFunc` on `127.0.0.1:9030` (if running) so stock `Functions/` releases the motors, arm, and `HWSONAR` I2C bus cleanly.
   - Reads frames from `http://127.0.0.1:8080?action=stream` (so stock `MjpgServer` stays live with zero `/dev/video0` conflict), and optionally exposes an annotated custom-program MJPEG endpoint (`http://<ip>:9040/stream`) for overlaid debug visuals!
3. **Unified Real-Time Telemetry WebSocket (`ws://<ip>:9040/ws/telemetry`)**:
   - Streams structured JSON at 5–10 Hz: `{ battery_mv, distance_mm, servos: {1,3,4,5,6}, motors: [m1..m4], cpu_temp_c, active_program, custom_sensors: {...} }`.
4. **Integrated Multi-Sensor & Custom-Program Runner**:
   - Stores user programs in `/home/pi/MasterPi/custom_programs/*.py` (editable/uploadable from the custom app, or compiled from a visual block/pipeline editor!).
   - Each custom program implements a clean contract (mirroring Hiwonder's own `Functions/` pattern, but with full multi-sensor access):
     ```python
     # Example custom program API provided by MasterPi Studio Bridge
     def setup(robot, params): ...
     def step(robot, frame, sensors):
         # sensors = {"distance_cm": 42.3, "battery_v": 7.9, "lab_config": ..., "gpio": ...}
         # Can combine camera + ultrasonic + ArmIK + Mecanum + RGB + Buzzer simultaneously!
         return annotated_frame
     def teardown(robot): ...
     ```
   - Supports **concurrent multi-sensor fusion** impossible in stock WonderPi — e.g.:
     - *Visual Line Following + Ultrasonic Emergency Brake + Buzzer/RGB Alert*
     - *Ultrasonic Patrol + Color Block Detection + ArmIK Pick-and-Place*
     - *Custom I2C/GPIO expansion sensor triggers* (on free I2C `P7–P9` or GPIO `P10–P11`: `GPIO22/24`, `GPIO7/8`)
5. **Mandatory Hardware Safety Guardrails**:
   - **Hard clamps**: motor speed `[-100, 100]`, PWM servo pulse `[500, 2500]`, ArmIK `y >= 0`, `z >= -3`.
   - **Emergency Stop (`POST /api/estop`) & Heartbeat Watchdog**: Immediately halts all 4 motors (`set_velocity(0, 0, 0)`), cancels active custom program thread/subprocess, and returns status.
   - **Low-Voltage Guard**: Emits warning event when `battery < 7.0 V` (and optionally inhibits high-current motor/shoulder-servo motion below a configurable cutoff such as `6.6 V`).
   - **GPIO/Button Awareness**: On RPi 5, warns or yields if `hw_button_scan.service` owns `KEY1`/`KEY2` (`gpiochip4` lines 13 & 23) rather than crashing.

---

## 5. Local Reference Files Saved (`refs/`)

All read-only artifacts cached during this analysis are organized under `/home/antigravity/masterpi-studio/refs/`:
- `full_inventory.json` / `full_inventory.txt` / `masterpi_tree.txt`: Complete Drive tree with IDs and byte sizes.
- `Important_Notice_25.pdf`: Hiwonder's 2025 notice on system images & source code distribution.
- `RaspberryPi-Adapter-4chMotorDrive_V3.x_Schematic.pdf` & `RPi_BCM_and_BOARD.pdf`: Official 4B expansion board schematic and GPIO map.
- `py_demos/board_demo/ros_robot_controller_sdk.py` (+ 12 demo `.py` scripts): Official RPi 5 STM32 expansion board SDK and examples.
- `pdfs/4b/` (31 PDFs), `pdfs/5/` (9 PDFs + `Note.txt`), `pdfs/arm_L1..L4.pdf`, `pdfs/network_config_instruction.pdf`, and extracted text in `txt/` (50 `.txt` files).
