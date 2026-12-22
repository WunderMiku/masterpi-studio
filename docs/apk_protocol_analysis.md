# WonderPi 6.0.4 APK — MasterPi Interoperability & Protocol Analysis

This document records the reverse-engineered local networking, discovery, streaming, and JSON-RPC protocol of **WonderPi v6.0.4** (`/home/antigravity/WonderPi_6.0.4.apk`) strictly for Hiwonder **MasterPi** interoperability and standalone custom controller design.

---

## 1. APK Structure & Tech Stack

| Property | Value |
|---|---|
| Package Name | `com.Wonder.Pi` |
| Version | `6.0.4` (`versionCode: 37`) |
| SDK Levels | `minSdkVersion: 21`, `targetSdkVersion: 36`, `compileSdkVersion: 36` |
| Build Toolchain | Android Gradle `8.1.2` (`Signflinger`) |
| Architecture / Stack | Native Android **Java** (single unobfuscated `classes.dex`, 8.05 MB) |
| HTTP / JSON Stack | `okhttp3`, `com.google.gson`, `org.json`, custom wrapper `com.deng.netlibrary.netLib.ZyNetHttps` |
| Native Libraries | Only `libpl_droidsonroids_gif.so` (`arm64-v8a`, `armeabi-v7a`, `armeabi`, `x86`, `x86_64`) — no native robotics/video SDK |
| Network Config | `android:usesCleartextTraffic="true"` (plaintext HTTP/TCP/UDP on local LAN/AP) |
| Key Permissions | `INTERNET`, `ACCESS_WIFI_STATE`, `CHANGE_WIFI_STATE`, `CHANGE_WIFI_MULTICAST_STATE`, `ACCESS_NETWORK_STATE`, `CHANGE_NETWORK_STATE`, `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION`, `WAKE_LOCK`, `VIBRATE` |

### Relevant Package Layout

MasterPi's internal codename in WonderPi is **`TruckPi`** (with a hardware-revision branch **`MasterPiControl2`** for `1.0` devices):

- `com.Wonder.Pi.GuidanceAtivity` — Launcher activity; selects robot kit (`Parameters.name = "MASTERPI"`).
- `com.Wonder.Pi.MainActivity` — Local UDP discovery list, AP/STA routing, Wi-Fi reset (`:9028`), and model dispatch (`"MASTERPI"` -> `TruckPiHomePageActivity`).
- `com.Wonder.Pi.Activity.DirectConnectionModeActivity` / `SetNetActivity` — AP-to-STA Wi-Fi provisioning (`:9026`).
- `com.Wonder.Pi.connect.Scanner` — UDP broadcast discovery (`:9025` <-> `:9027`).
- `com.Wonder.Pi.Activity.MasterPi.*` (8 activities):
  - `TruckPiHomePageActivity` — Mode selector + `HaveLABAdjust` capability probe.
  - `TruckPiControlActivity` — Manual teleoperation for standard/v2 MasterPi (`!deviceId.contains("1.0")`).
  - `MasterPiControl2` — Manual teleoperation for MasterPi v1.0 (`deviceId.contains("1.0")`).
  - `TruckPiColorRecognitionActivity` — Color recognition mode (`LoadFunc([2])`).
  - `TruckPiColorSortingActivity` — Color sorting mode (`LoadFunc([3])`).
  - `TruckPiObjectTrackingActivity` — Color/target tracking mode (`LoadFunc([4])`).
  - `TruckPiLineFollowActivity` — Visual patrol / line following mode (`LoadFunc([5])`).
  - `TruckPiAvoidActivity` — Ultrasonic obstacle avoidance mode (`LoadFunc([6])`).
- `com.Wonder.Pi.Activity.TonyPi.Tonypi_Set_Threshold_Activity` — Shared HTTP-RPC LAB color threshold calibrator (`LoadFunc([9])`) launched by MasterPi's Home, Color Recognition, and Color Sorting screens.
- `com.deng.netlibrary.netLib.*` — `ZyNetHttps`, `AESHelper`, `RPCRequestModel`, `ZyRpcCallback` (HTTP JSON-RPC 2.0 client).
- `com.Wonder.Pi.component.HandShakeX` — Polar omnidirectional joystick view producing `0..360` degree headings or `-1`/`-2` stop events.

> **Note:** `assets/PuppyPi.db`, `assets/SpiderPi.db`, `assets/SpiderPiPro.db`, `com.Wonder.Pi.connect.JWebSocketClient`, `com.Wonder.Pi.utils.JSONutils` (rosbridge), `TcpSocket`, and `UdpClient` belong to other Hiwonder robot families and are **not used** by MasterPi.

---

## 2. Local Device Discovery, Provisioning & Connection

### 2.1 Network Modes & Well-Known Ports

| Mode / Service | Protocol & Port | Endpoint / Payload | Notes |
|---|---|---|---|
| Direct AP Mode | Wi-Fi AP | SSID prefix `HW-*`, robot IP `192.168.149.1` | Default hotspot created by MasterPi |
| LAN Discovery | UDP `:9027` (robot) <-> `:9025` (client) | Request: `LOBOT_NET_DISCOVER` | Works in both AP and STA modes |
| Wi-Fi Provisioning (AP -> STA) | TCP `:9026` | `{"setwifi":{"ssid":"...","passwd":"..."}}` | Raw UTF-8 JSON, no HTTP framing |
| Wi-Fi Reset (STA -> AP) | TCP `:9028` | `resetwifi` | Raw UTF-8 text; disabled when IP is `192.168.149.1` |
| Control & Mode RPC | HTTP POST `:9030` | `http://<ip>:9030/` | JSON-RPC 2.0 |
| Live Video (MJPEG) | HTTP GET `:8080` | `http://<ip>:8080/?action=stream` | MJPG-Streamer (640x480) |
| Still Snapshot (JPEG) | HTTP GET `:8080` | `http://<ip>:8080/?action=snapshot` | Single JPEG frame |

### 2.2 UDP Discovery Protocol (`Scanner.java`)

1. Client acquires Wi-Fi `MulticastLock`, binds a `DatagramSocket` with `SO_REUSEADDR=true` and `SO_BROADCAST=true` to local UDP port **`9025`** (explicitly bound to the Wi-Fi `Network` on Android API >= 22), with receive timeout `350 ms`.
2. Sends ASCII payload `"LOBOT_NET_DISCOVER"` (18 bytes) to UDP port **`9027`** on:
   - The Wi-Fi interface's directed subnet broadcast address (`(ip & netmask) | ~netmask`), and
   - Global broadcast `255.255.255.255`.
3. Sleeps `100 ms`, then reads up to 10 response datagrams (100-byte buffer), repeating for up to 10 rounds (`scanAll()`).
4. **Response format & parsing:**
   - The robot replies from its IP with an ASCII string of the form `<MODEL_TAG>:<8-char-ID>` (e.g., `MASTERPI:AABBCCDD` or `MASTERPI_1.0:AABBCCDD`).
   - `Scanner.copyOfRange()` locates the last `:` (byte `58`) and copies `[0 .. lastColon + 9)` (i.e., prefix + `:` + 8 ID characters).
5. **Model & revision dispatch (`MainActivity.java`, `TruckPiHomePageActivity.java`):**
   - `deviceId.toUpperCase().contains("MASTERPI")` routes to MasterPi (`TruckPiHomePageActivity`).
   - `deviceId.contains("1.0")` selects **v1.0** teleop protocol (`MasterPiControl2`); otherwise selects **standard/v2** teleop protocol (`TruckPiControlActivity`).
   - Display names strip `_1.0`, `_2.0`, `_3.0` (`HorizontalListViewAdapter.java`).

### 2.3 Wi-Fi Provisioning & Reset

- **Switch robot from AP to STA (`DirectConnectionModeActivity.java`, `SetNetActivity.java`):**
  - Connect TCP socket to `<deviceIp>:9026` (`192.168.149.1:9026` in AP mode).
  - Write UTF-8 JSON:
    ```json
    {"setwifi":{"ssid":"MyRouterSSID","passwd":"MyRouterPassword"}}
    ```
  - Close socket; robot reboots/switches to STA mode and reconnects to the router, where it can then be discovered via UDP `:9027`.
- **Reset robot from STA back to AP (`MainActivity.java`):**
  - Connect TCP socket to `<deviceIp>:9028`.
  - Write UTF-8 ASCII `"resetwifi"` and close socket.

### 2.4 Video Stream & Snapshot Endpoints

- **MJPEG stream:**
  - All MasterPi mode activities load `http://<ip>:8080/?action=stream?dummy=param.mjpg` into an Android `WebView` (aspect scaled against `640x480`).
  - `Tonypi_Set_Threshold_Activity` loads `http://<ip>:8080/?action=stream`.
  - *Interoperability note:* The `?dummy=param.mjpg` suffix in WonderPi has a second `?` (a legacy WebView/MJPEG quirk). Standard MJPG-Streamer accepts `http://<ip>:8080/?action=stream` directly.
- **Snapshot:** `http://<ip>:8080/?action=snapshot` returns a single JPEG frame.

### 2.5 Heartbeat & Connection State Management

- MasterPi uses **stateless HTTP POST requests** per RPC call (`OkHttpClient` with 30 s connect/read/write timeouts; no persistent TCP/WebSocket control session).
- **Keepalive (`Heartbeat`):**
  - All 6 MasterPi mode activities schedule a `50 ms` `TimerTask`, incrementing a counter every `500 ms` (`10 * 50 ms`) and firing `Heartbeat` when `Heartbeat > 5` — i.e., every **3.0 seconds** (`6 * 500 ms`).
  - `Tonypi_Set_Threshold_Activity` fires `Heartbeat` every **2.0 seconds** (`40 * 50 ms`).
  - On the Raspberry Pi server, missing heartbeats cause the robot to automatically stop/unload the active mode as a safety watchdog.
- **Connection health / responses:**
  - Only `TruckPiHomePageActivity` (`HaveLABAdjust`) and `Tonypi_Set_Threshold_Activity` (`GetLABValue`, `SaveLABValue`) register a response callback (`StrResponseHandler`).
  - All other MasterPi activities send fire-and-forget RPCs without checking HTTP errors or JSON-RPC responses.

---

## 3. MasterPi Communication Protocol & Complete RPC Catalog

### 3.1 Transport & Wire Format (`ZyNetHttps.java`, `AESHelper.java`)

Every MasterPi RPC is an **HTTP/1.1 POST** to `http://<ip>:9030/`:

```http
POST / HTTP/1.1
Host: <ip>:9030
Content-Type: text/x-markdown; charset=utf-8
deviceid: you device id
X-JSON-RPC: <MethodName>
er: false
dr: false

{"id":1734763800000,"jsonrpc":"2.0","method":"LoadFunc","params":[1]}
```

Key wire details:
- **`isInputDecryption` (`dr`) and `isOutputDecryption` (`er`) are always `false`** in every MasterPi call; payloads are plaintext JSON-RPC 2.0.
- `id` is `System.currentTimeMillis()` (64-bit integer).
- `Content-Type` in WonderPi is hardcoded to `text/x-markdown; charset=utf-8` (`ZyNetHttps.MEDIA_TYPE_MARKDOWN`), though the Python JSON-RPC server parses the raw request body regardless (a custom app should send `application/json`).
- **Parameter encoding by `ZyNetHttps.type`:**
  - `type = 1`: `int[]` -> `"params":[1,2,3]`
  - `type = 2`: `String[]` -> `"params":["red","green","blue"]`
  - `type = 3`: `float[]` -> `"params":[1.0,2.0]`
  - `type = 5`: `null` -> `"params"` key **omitted** (`{"id":...,"jsonrpc":"2.0","method":"Heartbeat"}`)
  - `type = 4`: `Map<String, Object>` passed through `ZyNetHttps.convertParam()`.
    > **APK Quirk / Bug Warning on `SetLABValue` (`type = 4`):** `ZyNetHttps.convertParam()` was written as a string-replacement hack for 1-entry maps (`{"key":val}` -> `["key",val]`, used by TonyPi's `RunAction`). When `Tonypi_Set_Threshold_Activity` passes a 3-entry `HashMap{"color": str, "min": [L,A,B], "max": [L,A,B]}` with `type(4)`, `convertParam()` replaces the opening `{` with `[`, only the *first* `:` with `,`, and the closing `}` with `]`, producing malformed JSON (e.g. `"params":["min",[...],"color":"red","max":[...]]`). A custom client must **not** replicate `convertParam()` and should send valid JSON-RPC 2.0 `params` (verify against MasterPi's Pi-side `RPCServer.py` whether `SetLABValue` expects positional `[{"color": ..., "min": [...], "max": [...]}]` or named kwargs `{"color": ..., "min": [...], "max": [...]}`).

- **JSON-RPC 2.0 Response Format** (observed in `TruckPiHomePageActivity` & `Tonypi_Set_Threshold_Activity`):
  ```json
  {
    "jsonrpc": "2.0",
    "id": 1734763800000,
    "result": [true, [ /* optional payload */ ], "<MethodName>"]
  }
  ```
  - `result[0]`: boolean success flag.
  - `result[1]`: payload (e.g., array containing the LAB thresholds dictionary for `GetLABValue`).
  - `result[2]`: echoed method name string (e.g., `"HaveLABAdjust"`, `"GetLABValue"`, `"SaveLABValue"`).

### 3.2 Complete MasterPi RPC Method Catalog

Every JSON-RPC method invoked across `com.Wonder.Pi.Activity.MasterPi.*` and its launched `Tonypi_Set_Threshold_Activity`:

| Method | `ZyNetHttps` Type | Exact `params` Format & Ranges | Return Format (used by APK) | Used In | Semantics |
|---|---|---|---|---|---|
| `HaveLABAdjust` | `5` | *(omitted / `[]`)* | `result: [true, _, "HaveLABAdjust"]` | `TruckPiHomePageActivity` | Probes whether firmware supports remote LAB color calibration; reveals threshold settings button if `result[0]==true`. |
| `LoadFunc` | `1` | `[func_id]` (`int`: `1`, `2`, `3`, `4`, `5`, `6`, `9`) | Ignored | All modes + LAB threshold | Loads & initializes a built-in MasterPi function module (single active slot). |
| `UnloadFunc` | `5` (or `1` with `[]`) | *(omitted or `[]`)* | Ignored | All modes + LAB threshold | Stops and unloads the currently active function module. |
| `StartFunc` | `5` | *(omitted / `[]`)* | Ignored | Modes `2`, `3`, `4`, `5`, `6`, `9` | Starts execution loop of the currently loaded function module. |
| `StopFunc` | `5` | *(omitted / `[]`)* | Ignored | Modes `2`, `3`, `4`, `5`, `6` | Pauses/stops execution loop while keeping the function loaded. |
| `Heartbeat` | `5` | *(omitted / `[]`)* | Ignored | All modes (3.0 s), LAB (2.0 s) | Keepalive watchdog to prevent Pi-side auto-stop timeout. |
| `SetMovementAngle` | `1` | `[angle]` (`int`: `0..360` degrees, or `-1` to stop) | Ignored | `TruckPiControlActivity`, `MasterPiControl2` | Omnidirectional mecanum translation at heading `angle` (CCW polar: `0`/`360`=right, `90`=forward, `180`=left, `270`=back; `-1`=stop). |
| `SetBrushMotor` | `1` | `[1, m1, 2, m2, 3, m3, 4, m4]` (`int`, motor IDs `1..4`, duty `-100..100`) | Ignored | `TruckPiControlActivity`, `MasterPiControl2` | Direct 4-wheel brushed DC motor control (used for in-place rotation, drift, and stop `[1,0,2,0,3,0,4,0]`). Motor sign polarity differs between v1.0 and v2 (see §4.1). |
| `SetPWMServo` *(v2 / standard)* | `1` | `[duration_ms, count, id1, deg1, ...]` (`duration_ms`: `50` or `1000`; `count`: `1` or `5`; `id`: `1,3,4,5,6`; `deg`: `-90..90`, ID1 `-90..6`) | Ignored | `TruckPiControlActivity` | Moves 1 or more robotic arm PWM servos to target signed-degree angles over `duration_ms`. |
| `SetPWMServo` *(v1.0)* | `1` | `[duration_ms, id1, deg1, ...]` (**no `count` field**; same ranges) | Ignored | `MasterPiControl2` (`deviceId.contains("1.0")`) | MasterPi v1.0 variant of `SetPWMServo` omitting the servo count argument. |
| `SetSonarRGB` | `1` | `[index, r, g, b]` (`index`: `0` = all LEDs; `r,g,b`: `0..255`; `[0,0,0,0]` = off) | Ignored | `TruckPiControlActivity`, `MasterPiControl2`, `TruckPiAvoidActivity` | Sets RGB LED color on the ultrasonic sensor module. |
| `SetSonarDistanceThreshold` | `1` | `[cm]` (`int`: `10..50`, default `30`) | Ignored | `TruckPiAvoidActivity` | Sets obstacle detection trigger distance in centimeters. |
| `SetAvoidanceSpeed` | `1` | `[speed]` (`int`: `40..100`, default `40`) | Ignored | `TruckPiAvoidActivity` | Sets chassis travel speed during autonomous obstacle avoidance. |
| `ColorSorting` | `2` | `["red", "green", "blue"]` (array of color name strings) | Ignored | `TruckPiColorSortingActivity` | Sets target colors to sort after `StartFunc` in mode `3`. |
| `ColorTracking` | `2` | `[color]` (`"red"`, `"green"`, or `"blue"`) | Ignored | `TruckPiObjectTrackingActivity` | Selects single target color to track in mode `4`. |
| `ColorTrackingWheel` | `1` | `[enable]` (`0` = arm/pan-tilt only, `1` = enable chassis following) | Ignored | `TruckPiObjectTrackingActivity` | Toggles whether the mecanum chassis drives to follow the tracked target in mode `4`. |
| `VisualPatrol` | `2` | `[color]` (`"black"` or `"red"`) | Ignored | `TruckPiLineFollowActivity` | Selects line color for camera-based visual line following in mode `5`. |
| `GetLABValue` | `5` | *(omitted / `[]`)* | `result: [true, [{color: {min:[L,A,B], max:[L,A,B]}, ...}], "GetLABValue"]` | `Tonypi_Set_Threshold_Activity` | Reads current OpenCV LAB color thresholds (supported keys checked: `blue`, `black`, `white`, `green`, `red`; values `0..255`). |
| `SetLABValue` | `4` *(see quirk above)* | Map with `color` (`String`), `min` (`int[3]`), `max` (`int[3]`) (`0..255` each) | Ignored | `Tonypi_Set_Threshold_Activity` | Live-updates LAB threshold range for one color while in mode `9`. |
| `SaveLABValue` | `5` | *(omitted / `[]`)* | `result: [true, _, "SaveLABValue"]` | `Tonypi_Set_Threshold_Activity` | Persists modified LAB thresholds to disk on the Raspberry Pi. |

> **Sibling-kit port-9030 RPCs present elsewhere in WonderPi 6.0.4 (NOT called by MasterPi):**
> `RunAction`, `StopActionGroup`, `SetBusServoPulse`, `SetPoint`, `SetArmHeight`, `ColorPalletizing`, `Transport`, `Move`, `Stand`, `StandUp`, `PostureDetect`, `SingAndDance`, `SetBallColor`, `SetTargetTrackingColor`, `SetVisualPatrolColor`, `SetFaceTrackingWheel`, `GetRGBValue`, `SetThreshold`, `FinishFunc`, `NetWorkTest`, `GetAPIKey`, `SetLLMKey`, `SetVLLMKey`. Do not assume MasterPi's stock firmware implements these unless verified on the robot's Python `RPCServer.py`.

---

## 4. Hardware Modules, Actuators & Sensors Exposed

### 4.1 Mecanum Wheel Chassis

Exposed via two RPCs in Mode `1` (`LoadFunc([1])`):

1. **Polar Translation — `SetMovementAngle([angle])`:**
   - Driven by `HandShakeX` joystick.
   - Coordinate frame (derived from `HandShakeX.getRotationBetweenLines()`):
     - `90°` = Forward (snapped for `80°..100°`)
     - `270°` = Backward (snapped for `260°..290°`)
     - `0°` / `360°` = Strafe Right (snapped for `<10°` -> `0`, `>350°` -> `360`)
     - `180°` = Strafe Left (snapped for `170°..190°`)
     - Diagonal headings `0..360` continuously supported; `-1` stops all motors.
   - WonderPi deadzone & throttling: triggers only when thumb radius exceeds `radius - ballRadius/2`; emits a new RPC only when `|newAngle - prevAngle| > 15°`; emits `[-1]` once on release (and on `onPause()`).
   - **Limitation:** `SetMovementAngle` exposes **direction only** — no speed or simultaneous yaw parameter.

2. **Direct 4-Motor Control — `SetBrushMotor([1, m1, 2, m2, 3, m3, 4, m4])`:**
   - Motor IDs `1..4`, signed integer duty cycle `-100..100` (`0` = stop).
   - Used for hold-to-move buttons (`ACTION_DOWN` sends speeds; `ACTION_UP` sends `[1, 0, 2, 0, 3, 0, 4, 0]`):

   | Action | Standard / v2 (`TruckPiControlActivity`) | v1.0 (`MasterPiControl2`) | Layout Visibility |
   |---|---|---|---|
   | Rotate Left (`left_slide`) | `[1,-100, 2,100, 3,-100, 4,100]` | `[1,100, 2,100, 3,100, 4,100]` | Visible |
   | Rotate Right (`right_slide`) | `[1,100, 2,-100, 3,100, 4,-100]` | `[1,-100, 2,-100, 3,-100, 4,-100]` | Visible |
   | Left Drift (`left_drift`) | `[1,0, 2,100, 3,100, 4,-100]` | `[1,100, 2,100, 3,100, 4,100]` | `visibility="gone"` |
   | Right Drift (`right_drift`) | `[1,100, 2,0, 3,-100, 4,100]` | `[1,-100, 2,-100, 3,-100, 4,-100]` | `visibility="gone"` |
   | Stop (`ACTION_UP`) | `[1,0, 2,0, 3,0, 4,0]` | `[1,0, 2,0, 3,0, 4,0]` | — |

### 4.2 5-DOF Robotic Arm (`SetPWMServo`)

MasterPi uses **5 PWM servos** on channels **`1`, `3`, `4`, `5`, `6`** (channel `2` is unused):

| UI Index | Servo ID | Joint Role | Angle Range (deg) | Home / Reset Pose (deg) | Left Drag / Left Button Direction | Right Drag / Right Button Direction |
|---|---|---|---|---|---|---|
| `0` | **1** | Gripper (`ID1(Gripper)`) | `-90` to `+6` | `4` | Close (`+2°`) | Release (`-2°`) |
| `1` | **3** | Wrist pitch (`ID3`) | `-90` to `+90` | `74` | Backward (`-2°`) | Forward (`+2°`) |
| `2` | **4** | Elbow pitch (`ID4`) | `-90` to `+90` | `-80` | Backward (`+2°`) | Forward (`-2°`) |
| `3` | **5** | Shoulder pitch (`ID5`) | `-90` to `+90` | `66` | Backward (`+2°`) | Forward (`-2°`) |
| `4` | **6** | Base pan (`ID6(Base)`) | `-90` to `+90` | `0` | Turn Left (`-2°`) | Turn Right (`+2°`) |

- **Units:** Signed **integer degrees** (not 500–2500 µs pulse widths).
- **Wire format difference by revision:**
  - **Standard / v2:** Home = `[1000, 5, 1, 4, 3, 74, 4, -80, 5, 66, 6, 0]`; single-servo jog = `[50, 1, id, deg]`.
  - **v1.0 (`deviceId.contains("1.0")`):** Home = `[1000, 1, 4, 3, 74, 4, -80, 5, 66, 6, 0]`; single-servo jog = `[50, id, deg]`.
- **Control cadence in WonderPi:** Dragging a `HorizontalController` steps `±2°` every `50 ms` (**20 Hz**) with `duration = 50 ms`; holding `+/-` steps `±2°` every `250 ms` (**4 Hz**) after a `~400 ms` hold delay.
- **No kinematics RPC:** WonderPi does **not** expose Cartesian XYZ inverse kinematics or bus-servo readback for MasterPi.

### 4.3 Ultrasonic Sensor & Sonar RGB LEDs

- **RGB LEDs on the ultrasonic module:** `SetSonarRGB([0, r, g, b])` (`r,g,b ∈ 0..255`). Index `0` addresses both LEDs together; `[0, 0, 0, 0]` turns them off. On entering Remote Control, WonderPi initializes the LEDs to pure red `[0, 255, 0, 0]`.
- **Obstacle avoidance parameters (`LoadFunc([6])`):**
  - `SetSonarDistanceThreshold([cm])`: `10..50 cm` (default `30 cm`).
  - `SetAvoidanceSpeed([speed])`: `40..100` (default `40`).
- **Distance telemetry:** **Not exposed as an RPC.** Live ultrasonic distance is overlaid onto the MJPEG video stream on the Raspberry Pi during mode `6`.

### 4.4 Camera / Vision Modes & LAB Calibration

- **Color Recognition (`LoadFunc([2])`):** Toggle `StartFunc` / `StopFunc`; detection results and bounding boxes are rendered on the `:8080` MJPEG stream (robot reacts physically on Pi).
- **Color Sorting (`LoadFunc([3])`):** Sends `StartFunc` followed immediately by `ColorSorting(["red", "green", "blue"])`.
- **Target / Color Tracking (`LoadFunc([4])`):** Sends `StartFunc`, selects single color via `ColorTracking(["red"|"green"|"blue"])`, optionally enables chassis pursuit via `ColorTrackingWheel([1])` / disables via `ColorTrackingWheel([0])`.
- **Line Following / Visual Patrol (`LoadFunc([5])`):** Sends `StartFunc`, selects line color via `VisualPatrol(["black"|"red"])`.
- **LAB Color Threshold Calibration (`LoadFunc([9])`):** `LoadFunc([9])` -> 200 ms -> `StartFunc` -> `GetLABValue` -> live preview updates via `SetLABValue` (channels `L, A, B` min/max in `0..255` for `blue`, `black`, `white`, `green`, `red`) -> `SaveLABValue` -> `UnloadFunc`.

### 4.5 Hardware Modules NOT Exposed in WonderPi 6.0.4 (MasterPi)

The following MasterPi/Raspberry Pi expansion-board capabilities have **no RPC calls** in WonderPi's MasterPi activities:
- **Ultrasonic numeric distance getter** (no `GetSonarDistance` RPC)
- **Battery voltage / power telemetry** (no `GetBattery` / `GetVoltage` RPC)
- **Buzzer control** (no `SetBuzzer` RPC)
- **Expansion-board RGB LEDs** (only ultrasonic module `SetSonarRGB` is called)
- **4-channel IR line follower** (MasterPi line following in WonderPi is camera-based `VisualPatrol`)
- **Inverse kinematics (XYZ arm positioning)** or servo position readback
- **Action groups / custom program upload or execution** (`RunAction` / `StopActionGroup` are only used by bipedal/hexapod/quadruped activities, not MasterPi)

---

## 5. Built-In Program / Mode Lifecycle Mechanics

### 5.1 Function ID Table (`LoadFunc([id])`)

| `func_id` | Built-in Mode | Activity | Requires `StartFunc`? | Mode-Specific RPCs |
|---:|---|---|:---:|---|
| `1` | Remote Control (Chassis + Arm + Sonar RGB) | `TruckPiControlActivity` / `MasterPiControl2` | **No** | `SetMovementAngle`, `SetBrushMotor`, `SetPWMServo`, `SetSonarRGB` |
| `2` | Color Recognition | `TruckPiColorRecognitionActivity` | Yes | *(none beyond Start/Stop)* |
| `3` | Color Sorting | `TruckPiColorSortingActivity` | Yes | `ColorSorting(["red","green","blue"])` |
| `4` | Color / Target Tracking | `TruckPiObjectTrackingActivity` | Yes | `ColorTracking([color])`, `ColorTrackingWheel([0\|1])` |
| `5` | Visual Patrol (Line Following) | `TruckPiLineFollowActivity` | Yes | `VisualPatrol(["black"\|"red"])` |
| `6` | Ultrasonic Obstacle Avoidance | `TruckPiAvoidActivity` | Yes | `SetSonarDistanceThreshold([cm])`, `SetAvoidanceSpeed([spd])`, `SetSonarRGB([0,r,g,b])` |
| `9` | LAB Color Threshold Calibration | `Tonypi_Set_Threshold_Activity` | Yes | `GetLABValue`, `SetLABValue`, `SaveLABValue` |

*(IDs `7` and `8` are unused by MasterPi in WonderPi 6.0.4.)*

### 5.2 Exact Lifecycle RPC Sequences

**Teleoperation (Mode `1`):**
```text
Enter   : LoadFunc([1])
        -> SetPWMServo(home pose, 1000 ms)
        -> SetSonarRGB([0, 255, 0, 0])
Active  : SetMovementAngle / SetBrushMotor / SetPWMServo / SetSonarRGB
        + Heartbeat() every 3.0 s
Pause   : SetMovementAngle([-1])
Exit    : UnloadFunc()
```

**Autonomous Vision / Ultrasonic Modes (Modes `2`–`6`):**
```text
Enter   : LoadFunc([id])
Active  : Heartbeat() every 3.0 s
Start   : StartFunc()
        -> [Mode parameters: ColorSorting / ColorTracking+ColorTrackingWheel / VisualPatrol / Threshold+Speed]
Stop    : StopFunc()
Exit    : UnloadFunc()
```

**Switching to LAB Calibration (`9`) and Returning (`TruckPiColorRecognitionActivity` / `TruckPiColorSortingActivity`):**
1. Current activity's `onPause()` sends `UnloadFunc()`.
2. `Tonypi_Set_Threshold_Activity` sends `LoadFunc([9])`, waits `200 ms`, sends `StartFunc()`, then `GetLABValue()`, with `Heartbeat()` every `2.0 s`.
3. Leaving calibration sends `UnloadFunc()`.
4. Returning activity's `onResume()` sets `delaySendLoad = true`, waits **1.05 s** (`21 * 50 ms`), then re-sends `LoadFunc([id])` (and if the toggle was left on, re-sends `StartFunc()` and mode parameters).

**Custom Programs / Action Groups:**
WonderPi 6.0.4 has **no** built-in action-group runner, sequence editor, or custom script upload/execution protocol for MasterPi. The stock Pi RPC server exposes only the single active slot managed by `LoadFunc` / `StartFunc` / `StopFunc` / `UnloadFunc`.

---

## 6. Design Notes for a Standalone Custom MasterPi Controller App

### 6.1 Reproducing & Improving Stock Compatibility ("Zero-Mod Mode")

A standalone app can control any unmodified stock MasterPi out-of-the-box over local Wi-Fi by implementing:

1. **Auto-Discovery & Revision Detection:**
   - Send UDP `"LOBOT_NET_DISCOVER"` to `<subnet_bcast>:9027` and `255.255.255.255:9027` (listening on `:9025`, or fallback ephemeral port if `:9025` is occupied, while allowing manual IP entry including default AP `192.168.149.1`).
   - Parse `<MODEL>:<ID>`, filter `MASTERPI`, and auto-select `v1.0` vs `v2` protocol profiles based on `deviceId.contains("1.0")` (with manual override in settings).
   - Optionally expose Wi-Fi STA provisioning (`TCP :9026`) and AP reset (`TCP :9028`).
2. **Clean JSON-RPC 2.0 Client (`http://<ip>:9030/`):**
   - Use standard `Content-Type: application/json` and always inspect HTTP status + JSON-RPC `result` / `error`.
   - Maintain a **2.0 s `Heartbeat` loop** while a mode is loaded, tracking round-trip latency and marking the robot disconnected after 2–3 consecutive failures.
   - Enforce a **single-owner mode state machine** (`IDLE -> LOADED -> RUNNING -> STOPPED -> IDLE`) that always sends `StopFunc` + `UnloadFunc` before loading a new `func_id`, avoiding WonderPi's race conditions.
   - Fix WonderPi's `SetLABValue` serialization bug (send valid JSON rather than `convertParam`'s malformed string hack) and use the clean MJPEG URL `http://<ip>:8080/?action=stream`.
3. **Superior Mecanum & Arm Teleop over Stock RPCs:**
   - **Proportional omnidirectional + yaw mixing:** Instead of WonderPi's fixed-speed `SetMovementAngle` (which cannot vary speed or turn while translating), compute mecanum inverse kinematics client-side from dual-stick `(vx, vy, omega)` into 4 wheel duties `[-100..100]` and stream `SetBrushMotor([1,m1, 2,m2, 3,m3, 4,m4])` at 15–20 Hz (respecting v1.0 vs v2 motor polarity), sending `[1,0,2,0,3,0,4,0]` on release/deadman timeout.
   - **Multi-joint arm poses & macros:** Because `SetPWMServo` accepts all 5 servos in a single atomic RPC (`[dur, 5, 1,a1, 3,a3, 4,a4, 5,a5, 6,a6]` on v2), the app can support named arm presets, smooth keyframe choreography, and client-side 5-DOF IK/sliders without any firmware changes — enforcing the software safety clamp `ID1 ∈ [-90, 6]` and `ID3..6 ∈ [-90, 90]`.

### 6.2 Enabling Simultaneous Multi-Sensor Control & Custom Programs ("Enhanced Companion Mode")

Because the stock MasterPi port-9030 server enforces **one exclusive `LoadFunc(id)` at a time** and **returns no numeric sensor telemetry** (ultrasonic distance, battery voltage, detected object coordinates, line centroid), full multi-sensor fusion and custom program loading require an optional lightweight Pi-side companion daemon (e.g., Python FastAPI/WebSocket service on the Raspberry Pi alongside or replacing `MasterPi.py`):

- **Concurrent Hardware Abstraction:** Expose independent hardware endpoints (mecanum velocity/motors, 5-DOF PWM servos + optional IK, ultrasonic continuous distance polling + RGB LEDs, board RGB LEDs, buzzer, battery voltage, and camera frames) without mutually exclusive mode locks.
- **Structured Telemetry Stream (WebSocket / SSE):** Publish 10–20 Hz JSON telemetry (`ultrasonic_cm`, `battery_v`, `servo_angles`, `motor_speeds`, `vision_detections`, `active_program_state`) so the app can graph live sensors and run reactive rules simultaneously (e.g., manual driving + live ultrasonic auto-brake + arm color tracking).
- **Custom Program / Behavior Engine:** Support uploading, validating, starting, pausing, and stopping user-defined behavior scripts or state-machine JSON recipes on the Pi (with hardware emergency-stop overriding all running scripts via a dedicated high-priority stop command).
- **Dual-Backend App Architecture:** Abstract the controller behind a `MasterPiTransport` interface with two implementations:
  1. `StockRpcTransport` — 100% compatible with factory MasterPi (`:9030` JSON-RPC + `:8080` MJPEG + `:9027` UDP discovery).
  2. `StudioCompanionTransport` — auto-detected when the custom Pi companion service is present, unlocking live telemetry, simultaneous multi-sensor pipelines, and custom program loading.
