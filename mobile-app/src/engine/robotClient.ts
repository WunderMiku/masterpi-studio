import {
  HOME_POSE,
  clampServo,
  type DiscoveredDevice,
  type HwRev,
  type LabConfig,
  type LogEntry,
  type PidSample,
  type ProgramItem,
  type RadarPoint,
  type RobotState,
  type ServoId,
  type TransportMode,
} from '../types';

export const BUILTIN_MOBILE_MISSIONS: ProgramItem[] = [
  {
    id: 'anti_jitter_pid_tracker',
    name: '防抖 PID 视觉追踪',
    description: 'EMA 低通滤波 + 滞回双死区 + 纯 PD 无双积分 + 单帧步长限幅 + 麦轮静摩擦脉冲点动。',
    builtin: true,
    category: 'mission',
    default_params: {
      target_color: 'red',
      kp: 0.055,
      kd: 0.012,
      ema_alpha: 0.35,
      deadband_in_px: 12,
      deadband_out_px: 22,
      max_step_deg: 2.0,
      servo_duration_ms: 65,
      enable_wheel: false,
      min_motor_duty: 32,
    },
    code: `"""防抖 PID 视觉追踪（手机热调参版）"""
state = {"ema_x": None, "locked": False, "pan": 0.0}

def setup(robot, params):
    state["params"] = params
    robot.set_pwm_servos({1: -18, 3: 30, 4: -48, 5: 50, 6: 0}, 550)
    robot.log("防抖 PID 视觉追踪已启动")

def step(robot, frame, sensors):
    p = sensors.get("params") or state["params"]
    blobs = detect_color_blobs(frame, colors=[p.get("target_color", "red")])
    if not blobs:
        robot.stop_motors()
        return frame
    alpha = float(p.get("ema_alpha", 0.35))
    cx = float(blobs[0]["cx"])
    state["ema_x"] = cx if state["ema_x"] is None else alpha * cx + (1 - alpha) * state["ema_x"]
    err = state["ema_x"] - 320.0
    db_in, db_out = float(p.get("deadband_in_px", 12)), float(p.get("deadband_out_px", 22))
    if state["locked"] and abs(err) > db_out:
        state["locked"] = False
    elif not state["locked"] and abs(err) < db_in:
        state["locked"] = True
    if not state["locked"]:
        step_lim = float(p.get("max_step_deg", 2.0))
        delta = max(-step_lim, min(step_lim, -float(p.get("kp", 0.055)) * err))
        state["pan"] = max(-85.0, min(85.0, state["pan"] + delta))
        robot.set_pwm_servos({6: round(state["pan"], 1)}, int(p.get("servo_duration_ms", 65)))
    return frame

def teardown(robot):
    robot.stop_motors()
    robot.home_arm(550)
`,
  },
  {
    id: 'rl_self_grasper',
    name: 'RL 自学抓取',
    description: '轻量 Q-Learning 强化学习：自主尝试安全抓取动作，通过视觉自监督奖励（+10抓到 / +2.5碰到 / -1.5未中）更新 Q 表并持久化记忆。',
    builtin: true,
    category: 'mission',
    default_params: { target_color: 'red', learning_rate: 0.45, epsilon: 0.6, reset_qtable: false },
    code: `# RL 自学抓取 (Q-Learning)\n# 状态: 5x2 目标位置离散网格 | 动作: 5云台角 x 2伸展深度 = 10个安全抓取动作\n# 奖励: +10 夹起命中 | +2.5 碰触目标 | -1.5 未命中\ndef step(robot, frame, sensors):\n    return frame\n`,
  },
  {
    id: 'autonomous_guardian_patrol',
    name: '全感官巡检抓取',
    description: '视觉巡线 + 超声波渐变灯效避障 + 颜色方块识别抓取 + 低电安全停机。',
    builtin: true,
    category: 'mission',
    default_params: { speed: 42, obstacle_cm: 26, target_color: 'red', low_battery_v: 7.0 },
    code: `# 全感官巡检抓取卫士 (需树莓派 pi_bridge 运行)\ndef step(robot, frame, sensors):\n    return frame\n`,
  },
  {
    id: 'radar_sentinel_sentry',
    name: '180° 雷达哨兵',
    description: '底座舵机往复扫描构建 180° 超声波雷达，锁定目标后声光警报并保持安全距离。',
    builtin: true,
    category: 'mission',
    default_params: { alert_distance_cm: 48, standoff_cm: 35, sweep_step_deg: 10, chassis_speed: 38 },
    code: `# 180° 声光视觉警戒哨兵 (需树莓派 pi_bridge 运行)\ndef step(robot, frame, sensors):\n    return frame\n`,
  },
  {
    id: 'teach_color_sorter',
    name: '示教连续多色分拣台',
    description: '基于 /calib 示教标定：ROI 工作区围栏 + 俯视消抖静止门控 + 先抬后转防扫飞 + 自遮挡豁免护盾 + 回看原位闭环验真。',
    builtin: true,
    category: 'mission',
    default_params: {
      target_colors: ['red', 'green', 'blue'],
      strict_order: false,
      dry_run: false,
      shield_cm: 15,
      red_bin_deg: -75,
      green_bin_deg: 75,
      blue_bin_deg: -52,
    },
    code: `# 示教定点连续多色分拣台 (需树莓派 pi_bridge 运行)\ndef step(robot, frame, sensors):\n    return frame\n`,
  },
  {
    id: 'smart_color_warehouse',
    name: '避障智能分拣',
    description: '红绿蓝色块分拣搬运，全程开启 <15cm 超声波安全护盾，遇人手自动暂停续行。',
    builtin: true,
    category: 'mission',
    default_params: { target_colors: ['red', 'green', 'blue'], shield_cm: 15 },
    code: `# 智能避障分拣搬运 (需树莓派 pi_bridge 运行)\ndef step(robot, frame, sensors):\n    return frame\n`,
  },
];

export const DEFAULT_LAB: LabConfig = {
  red: { min: [0, 148, 65], max: [255, 255, 255] },
  green: { min: [47, 0, 135], max: [255, 110, 255] },
  blue: { min: [0, 0, 0], max: [255, 255, 110] },
  black: { min: [0, 0, 0], max: [56, 255, 255] },
  white: { min: [193, 0, 0], max: [255, 255, 255] },
};

const CUSTOM_STORAGE_KEY = 'masterpi_mobile_custom_programs_v1';

interface HttpResp {
  ok: boolean;
  status: number;
  body?: string;
  error?: string;
  latencyMs?: number;
}

function nativeBridge() {
  return typeof window !== 'undefined' ? window.MasterPiAndroid : undefined;
}

let nativeCallSeq = 0;
const pendingNativeCalls = new Map<string, (json: string) => void>();

if (typeof window !== 'undefined') {
  window.__masterpiResolve = (callId: string, resultJson: string) => {
    const resolver = pendingNativeCalls.get(callId);
    if (resolver) {
      pendingNativeCalls.delete(callId);
      resolver(resultJson);
    }
  };
}

function callNativeAsync(action: string, payload: Record<string, unknown>, fallback: () => string): Promise<string> {
  const android = nativeBridge();
  if (android && typeof android.callAsync === 'function') {
    return new Promise<string>((resolve) => {
      const id = `c_${++nativeCallSeq}_${Date.now()}`;
      pendingNativeCalls.set(id, resolve);
      android.callAsync!(id, action, JSON.stringify(payload));
    });
  }
  return Promise.resolve(fallback());
}

export function triggerHaptic(kind: 'light' | 'medium' | 'heavy' = 'light') {
  try {
    nativeBridge()?.haptic(kind);
  } catch {
    // ignore on desktop browser
  }
}

async function rawHttp(
  method: string,
  url: string,
  body?: unknown,
  headers: Record<string, string> = {},
  timeoutMs = 4000
): Promise<HttpResp> {
  const android = nativeBridge();
  const bodyStr = body !== undefined ? (typeof body === 'string' ? body : JSON.stringify(body)) : '';
  const mergedHeaders: Record<string, string> = {
    'Content-Type': 'application/json',
    ...headers,
  };

  if (android) {
    const raw = await callNativeAsync(
      'httpRequest',
      { method, url, headersJson: JSON.stringify(mergedHeaders), body: bodyStr, timeoutMs },
      () => android.httpRequest(method, url, JSON.stringify(mergedHeaders), bodyStr, timeoutMs)
    );
    return JSON.parse(raw) as HttpResp;
  }

  // Fallback for browser preview testing
  const t0 = performance.now();
  try {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), timeoutMs);
    const res = await fetch(url, {
      method,
      headers: mergedHeaders,
      body: method !== 'GET' && method !== 'HEAD' && bodyStr ? bodyStr : undefined,
      signal: controller.signal,
    });
    window.clearTimeout(timer);
    const text = await res.text();
    return {
      ok: res.ok,
      status: res.status,
      body: text,
      latencyMs: Math.round(performance.now() - t0),
    };
  } catch (err) {
    return {
      ok: false,
      status: 0,
      error: (err as Error).message,
      latencyMs: Math.round(performance.now() - t0),
    };
  }
}

/**
 * Standalone mobile robot controller supporting:
 * 1) Built-in zero-hardware Simulator (works offline right after APK install!)
 * 2) Direct Stock WonderPi 6.0.4 JSON-RPC 2.0 (:9030) + MJPEG (:8080) over phone Wi-Fi
 * 3) Direct Pi Companion Bridge (:9040) REST + WS over phone Wi-Fi
 */
export class MobileRobotClient {
  private state: RobotState;
  private listeners = new Set<(s: RobotState) => void>();
  private logListeners = new Set<(l: LogEntry[]) => void>();
  private pidListeners = new Set<(samples: PidSample[]) => void>();

  private logs: LogEntry[] = [];
  private pidSamples: PidSample[] = [];
  private simTimer: number | null = null;
  private heartbeatTimer: number | null = null;
  private bridgeWs: WebSocket | null = null;
  private labCache: LabConfig = JSON.parse(JSON.stringify(DEFAULT_LAB));
  private customPrograms: ProgramItem[] = [];

  // Simulator physics & PID state
  private simTick = 0;
  private simVel = { vx: 0, vy: 0, omega: 0, speed: 0 };
  private simPose = { x: 0, y: 0, heading: 0 }; // cm, cm, radians (0 = +Y forward, +heading = clockwise/right)
  private simLastPerfMs = typeof performance !== 'undefined' ? performance.now() : 0;
  private simParams: Record<string, unknown> = { ...BUILTIN_MOBILE_MISSIONS[0].default_params };
  private simEmaX = 0;
  private simLocked = false;
  private simRawHist: number[] = [];
  private simFiltHist: number[] = [];
  private simRadar: RadarPoint[] = [];
  private simSweep = -60;
  private simSweepDir = 1;

  constructor() {
    this.customPrograms = this.loadLocalCustomPrograms();
    this.state = {
      connected: true,
      transport: 'simulator',
      host: '127.0.0.1',
      deviceId: 'MASTERPI_SIM:MOBILE',
      hwRev: 'v2',
      bridgeAvailable: true,
      latencyMs: 1,
      batteryV: 7.98,
      batteryLow: false,
      ultrasonicCm: 42.0,
      sonarRgb: [26, 115, 232],
      boardRgb: [[26, 115, 232], [26, 115, 232]],
      servos: { ...HOME_POSE },
      motors: [0, 0, 0, 0],
      estop: false,
      stockFuncId: null,
      stockRunning: false,
      activeProgram: null,
      programState: 'idle',
      missionTelemetry: {},
      videoUrl: null,
      isAndroidNative: Boolean(nativeBridge()),
    };
    this.pushLog('info', this.state.isAndroidNative ? 'Android 原生引擎就绪（当前为离线仿真模式，可随时扫码/直连真车）' : '移动端仿真引擎就绪');
    this.startSimLoop();
  }

  private loadLocalCustomPrograms(): ProgramItem[] {
    try {
      const raw = localStorage.getItem(CUSTOM_STORAGE_KEY);
      if (raw) return JSON.parse(raw) as ProgramItem[];
    } catch {
      // ignore
    }
    return [
      {
        id: 'custom_anti_jitter_demo',
        name: '我的防抖 PID 追踪',
        description: '可直接上传到树莓派 pi_bridge 运行的防抖 PID 模板',
        builtin: false,
        category: 'custom',
        default_params: { kp: 0.055, ema_alpha: 0.35, deadband_in_px: 12, deadband_out_px: 22 },
        code: BUILTIN_MOBILE_MISSIONS[0].code,
      },
    ];
  }

  private persistLocalCustomPrograms() {
    try {
      localStorage.setItem(CUSTOM_STORAGE_KEY, JSON.stringify(this.customPrograms));
    } catch {
      // ignore
    }
  }

  getState(): RobotState {
    return this.state;
  }

  getLogs(): LogEntry[] {
    return this.logs;
  }

  getPidSamples(): PidSample[] {
    return this.pidSamples;
  }

  subscribe(fn: (s: RobotState) => void): () => void {
    this.listeners.add(fn);
    fn(this.state);
    return () => this.listeners.delete(fn);
  }

  subscribeLogs(fn: (l: LogEntry[]) => void): () => void {
    this.logListeners.add(fn);
    fn(this.logs);
    return () => this.logListeners.delete(fn);
  }

  subscribePid(fn: (samples: PidSample[]) => void): () => void {
    this.pidListeners.add(fn);
    fn(this.pidSamples);
    return () => this.pidListeners.delete(fn);
  }

  private emit() {
    this.state = { ...this.state };
    for (const fn of this.listeners) fn(this.state);
  }

  pushLog(level: 'info' | 'warn' | 'error', msg: string) {
    const entry: LogEntry = { id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`, ts: Date.now(), level, msg };
    this.logs = [...this.logs.slice(-79), entry];
    for (const fn of this.logListeners) fn(this.logs);
  }

  clearLogs() {
    this.logs = [];
    for (const fn of this.logListeners) fn(this.logs);
  }

  private stopBackgroundLoops() {
    if (this.simTimer !== null) {
      window.clearInterval(this.simTimer);
      this.simTimer = null;
    }
    if (this.heartbeatTimer !== null) {
      window.clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
    if (this.bridgeWs) {
      try {
        this.bridgeWs.close();
      } catch {
        // ignore
      }
      this.bridgeWs = null;
    }
  }

  // ---- Offline In-App Simulator Loop (10 Hz) ----
  private startSimLoop() {
    this.stopBackgroundLoops();
    this.simTimer = window.setInterval(() => {
      if (this.state.transport !== 'simulator') return;
      this.simTick += 1;
      const t = this.simTick * 0.1;

      if (!this.state.estop) {
        this.stepSimKinematics();
        // Real-time ultrasonic raycast against workbench blocks & 120cm arena walls
        this.state.ultrasonicCm = this.computeSimUltrasonicCm();
        this.state.batteryV = Number((7.96 - 0.02 * Math.sin(t * 0.1)).toFixed(2));

        // Active simulated missions
        if (this.state.activeProgram === 'anti_jitter_pid_tracker') {
          const p = this.simParams;
          const kp = Number(p.kp ?? 0.055);
          const alpha = Math.max(0.05, Math.min(1, Number(p.ema_alpha ?? 0.35)));
          const dbIn = Number(p.deadband_in_px ?? 12);
          const dbOut = Number(p.deadband_out_px ?? 22);
          const maxStep = Number(p.max_step_deg ?? 2.0);

          // Target sways gently + realistic 10px camera centroid noise
          const trueTargetErr = 55 * Math.sin(t * 0.55) * Math.exp(-((this.simTick % 70) * 0.045));
          const rawNoise = (Math.sin(t * 17.3) + Math.cos(t * 29.1)) * 6.5;
          const rawErr = trueTargetErr + rawNoise;
          this.simEmaX = alpha * rawErr + (1 - alpha) * this.simEmaX;

          if (this.simLocked && Math.abs(this.simEmaX) > dbOut) this.simLocked = false;
          else if (!this.simLocked && Math.abs(this.simEmaX) < dbIn) this.simLocked = true;

          let deltaPan = 0;
          if (!this.simLocked) {
            deltaPan = Math.max(-maxStep, Math.min(maxStep, -kp * this.simEmaX));
            this.state.servos['6'] = clampServo('6', this.state.servos['6'] + deltaPan);
          }

          this.simRawHist = [...this.simRawHist.slice(-23), rawErr];
          this.simFiltHist = [...this.simFiltHist.slice(-23), this.simEmaX];
          const rms = (arr: number[]) =>
            arr.length ? Number(Math.sqrt(arr.reduce((a, b) => a + b * b, 0) / arr.length).toFixed(1)) : 0;

          this.pidSamples = [...this.pidSamples.slice(-59), { raw: Number(rawErr.toFixed(1)), filtered: Number(this.simEmaX.toFixed(1)) }];
          for (const fn of this.pidListeners) fn(this.pidSamples);

          this.state.sonarRgb = this.simLocked ? [24, 128, 56] : [26, 115, 232];
          this.state.missionTelemetry = {
            phase: this.simLocked ? 'locked_stable' : 'tracking_smooth',
            locked: this.simLocked,
            raw_err_x: Number(rawErr.toFixed(1)),
            filtered_err_x: Number(this.simEmaX.toFixed(1)),
            raw_rms_px: rms(this.simRawHist),
            filtered_rms_px: rms(this.simFiltHist),
            delta_pan_deg: Number(deltaPan.toFixed(2)),
            wheel_action: p.enable_wheel ? (this.simLocked ? 'deadband_zero' : 'pulse_jog') : 'idle',
          };
        } else if (this.state.activeProgram === 'radar_sentinel_sentry') {
          const stepDeg = Math.max(4, Math.min(30, Number(this.simParams.sweep_step_deg ?? 10)));
          this.simSweep += this.simSweepDir * stepDeg;
          if (this.simSweep >= 75) {
            this.simSweep = 75;
            this.simSweepDir = -1;
          } else if (this.simSweep <= -75) {
            this.simSweep = -75;
            this.simSweepDir = 1;
          }
          const d = Number((58 + 24 * Math.cos((this.simSweep * Math.PI) / 180) + 10 * Math.sin(t)).toFixed(1));
          this.state.ultrasonicCm = d;
          this.state.servos['6'] = clampServo('6', this.simSweep);
          this.simRadar = [
            ...this.simRadar.filter((pt) => Math.abs(pt.angleDeg - this.simSweep) >= stepDeg * 0.6),
            { angleDeg: this.simSweep, distanceCm: d },
          ].sort((a, b) => a.angleDeg - b.angleDeg);
          this.state.missionTelemetry = {
            phase: d < Number(this.simParams.alert_distance_cm ?? 48) ? 'intruder_alert' : 'sweeping',
            sweep_angle_deg: this.simSweep,
            radar_points: this.simRadar.map((pt) => ({ angle_deg: pt.angleDeg, distance_cm: pt.distanceCm })),
          };
        } else if (this.state.activeProgram === 'rl_self_grasper') {
          if (this.simTick % 12 === 0) {
            const mt = this.state.missionTelemetry;
            const prevEp = Number(mt.episode ?? 0);
            const ep = prevEp + 1;
            const prevEps = Number(mt.epsilon ?? this.simParams.epsilon ?? 0.6);
            const eps = Math.max(0.12, Number((prevEps * 0.92).toFixed(3)));
            const hitProb = Math.min(0.88, 0.2 + ep * 0.055);
            const roll = Math.random();
            const reward = roll < hitProb ? 10.0 : roll < hitProb + 0.2 ? 2.5 : -1.5;
            const prevSucc = Number(mt.success_count ?? 0);
            const succ = prevSucc + (reward >= 8 ? 1 : 0);
            const prevHist = Array.isArray(mt.reward_history) ? (mt.reward_history as number[]) : [];
            const hist = [...prevHist, reward].slice(-12);
            const prevQ = Number(mt.best_q ?? 0);
            const alpha = Number(this.simParams.learning_rate ?? 0.45);
            const bestQ = Number((prevQ + alpha * (Math.max(0, reward) - prevQ)).toFixed(2));
            this.state.servos['6'] = clampServo('6', reward >= 8 ? 0 : Math.round((Math.random() - 0.5) * 40));
            this.state.servos['1'] = reward >= 8 ? 4 : -38;
            this.state.sonarRgb = reward >= 8 ? [24, 128, 56] : reward > 0 ? [245, 158, 11] : [217, 48, 37];
            this.state.missionTelemetry = {
              phase: reward >= 8 ? 'release' : 'observe',
              episode: ep,
              success_count: succ,
              success_rate_pct: Number(((succ / ep) * 100).toFixed(1)),
              epsilon: eps,
              last_reward: reward,
              last_outcome: reward >= 8 ? 'grasp_success' : reward > 0 ? 'touched_block' : 'missed',
              best_q: bestQ,
              reward_history: hist,
            };
          }
        } else if (this.state.activeProgram) {
          this.state.missionTelemetry = {
            phase: this.state.ultrasonicCm < 24 ? 'avoiding_obstacle' : 'patrolling',
            distance_cm: this.state.ultrasonicCm,
          };
        }
      }
      this.emit();
    }, 100);
  }

  // ---- Discovery & Wi-Fi Provisioning (Native Android Sockets) ----
  async discoverLan(): Promise<DiscoveredDevice[]> {
    const android = nativeBridge();
    if (!android) {
      this.pushLog('warn', '当前在浏览器预览中运行；安装 APK 到手机后可使用原生 UDP :9027 局域网扫描');
      return [];
    }
    this.pushLog('info', '正在通过 UDP :9027 广播 LOBOT_NET_DISCOVER...');
    const raw = await callNativeAsync('discoverLan', {}, () => android.discoverLan());
    const parsed = JSON.parse(raw) as { ok: boolean; devices?: DiscoveredDevice[]; error?: string };
    const list = parsed.devices ?? [];
    if (list.length > 0) {
      this.pushLog('info', `发现 ${list.length} 台 MasterPi: ${list.map((d) => `${d.ip}(${d.hw_rev})`).join(', ')}`);
    } else {
      this.pushLog('warn', '未扫描到 MasterPi，请确认手机已连接 HW-* 热点或同一局域网');
    }
    return list;
  }

  async provisionWifi(host: string, ssid: string, password: string): Promise<string> {
    const android = nativeBridge();
    if (!android) throw new Error('Wi-Fi TCP :9026 配网需在手机 APK 中执行');
    const raw = await callNativeAsync(
      'provisionWifi',
      { host, ssid, password },
      () => android.provisionWifi(host, ssid, password)
    );
    const res = JSON.parse(raw) as { ok: boolean; message?: string; error?: string };
    if (!res.ok) throw new Error(res.error || '配网失败');
    this.pushLog('info', res.message || '配网指令已发送');
    return res.message || '配网成功';
  }

  async resetWifi(host: string): Promise<string> {
    const android = nativeBridge();
    if (!android) throw new Error('Wi-Fi TCP :9028 重置需在手机 APK 中执行');
    const raw = await callNativeAsync('resetWifi', { host }, () => android.resetWifi(host));
    const res = JSON.parse(raw) as { ok: boolean; message?: string; error?: string };
    if (!res.ok) throw new Error(res.error || '重置失败');
    this.pushLog('info', res.message || '已发送 resetwifi');
    return res.message || '已发送 resetwifi';
  }

  openHotspotSettings(): boolean {
    const android = nativeBridge();
    if (android && typeof android.openHotspotSettings === 'function') {
      android.openHotspotSettings();
      return true;
    }
    return false;
  }

  startCameraRelay(url: string): boolean {
    const android = nativeBridge();
    if (android && typeof android.startCameraRelay === 'function') {
      android.startCameraRelay(url);
      return true;
    }
    return false;
  }

  stopCameraRelay() {
    try {
      nativeBridge()?.stopCameraRelay?.();
    } catch {
      // ignore
    }
  }

  getCameraRelayStatus(): { running: boolean; url: string; seq: number; hasFrame: boolean; error: string } | null {
    const android = nativeBridge();
    if (android && typeof android.getCameraRelayStatus === 'function') {
      try {
        return JSON.parse(android.getCameraRelayStatus()) as {
          running: boolean;
          url: string;
          seq: number;
          hasFrame: boolean;
          error: string;
        };
      } catch {
        return null;
      }
    }
    return null;
  }

  // ---- Connection Switching ----
  async connect(mode: 'simulator' | 'auto' | 'stock_rpc' | 'bridge', host: string, hwRev: HwRev = 'v2') {
    if (mode === 'simulator') {
      this.stopBackgroundLoops();
      this.stopCameraRelay();
      try {
        nativeBridge()?.bindRouteForHost?.('');
      } catch {
        // ignore
      }
      this.state = {
        ...this.state,
        connected: true,
        transport: 'simulator',
        host: '127.0.0.1',
        deviceId: 'MASTERPI_SIM:MOBILE',
        hwRev: 'v2',
        bridgeAvailable: true,
        latencyMs: 1,
        videoUrl: null,
        estop: false,
      };
      this.startSimLoop();
      this.pushLog('info', '已切换至手机离线虚拟仿真模式');
      this.emit();
      return;
    }

    // Bind WebView process network to Wi-Fi only when targeting an offline AP/Wi-Fi subnet (e.g. 192.168.149.1),
    // and unbind when targeting Phone Personal Hotspot so both MJPEG :8080 and WS :9040 work with 5G active!
    try {
      nativeBridge()?.bindRouteForHost?.(host);
    } catch {
      // ignore
    }

    let resolved: TransportMode = mode === 'bridge' ? 'bridge' : 'stock_rpc';
    let bridgeOk = false;

    // Auto-probe :9040 Pi Bridge first
    if (mode === 'auto' || mode === 'bridge') {
      const h = await rawHttp('GET', `http://${host}:9040/api/health`, undefined, {}, 1200);
      if (h.ok) {
        bridgeOk = true;
        resolved = 'bridge';
        this.state.latencyMs = h.latencyMs ?? 5;
      } else if (mode === 'bridge') {
        throw new Error(`无法连接树莓派桥接服务 http://${host}:9040 (${h.error || h.status})`);
      }
    }

    if (resolved === 'stock_rpc') {
      let probe = await this.stockRpcRaw(host, 'HaveLABAdjust');
      if (!probe.ok) {
        // Retry once with Heartbeat in case firmware dropped first socket or omits HaveLABAdjust
        await new Promise((r) => setTimeout(r, 150));
        probe = await this.stockRpcRaw(host, 'Heartbeat');
      }
      if (!probe.ok) {
        throw new Error(`无法连接 MasterPi 原厂服务 http://${host}:9030 (${probe.error || 'HTTP ' + probe.status})`);
      }
      this.state.latencyMs = probe.latencyMs ?? 12;
      await this.stockRpcRaw(host, 'LoadFunc', [1]);
    }

    this.stopBackgroundLoops();
    this.state = {
      ...this.state,
      connected: true,
      transport: resolved,
      host,
      deviceId: resolved === 'bridge' ? `MASTERPI_BRIDGE:${host}` : `MASTERPI:${host}`,
      hwRev,
      bridgeAvailable: bridgeOk,
      estop: false,
      videoUrl:
        resolved === 'bridge'
          ? `http://${host}:9040/stream`
          : `http://${host}:8080/?action=stream`,
    };

    if (resolved === 'stock_rpc') {
      this.startStockHeartbeat();
      this.pushLog('info', `已直连 MasterPi 原厂协议 (${host}:9030 · ${hwRev})`);
    } else {
      this.connectBridgeWs(host);
      this.pushLog('info', `已连接树莓派桥接增强服务 (${host}:9040)`);
    }
    this.emit();
  }

  // ---- Direct Stock JSON-RPC 2.0 (WonderPi 6.0.4 exact wire format) ----
  private async stockRpcRaw(host: string, method: string, params?: unknown): Promise<HttpResp> {
    const payload: Record<string, unknown> = {
      id: Date.now(),
      jsonrpc: '2.0',
      method,
    };
    if (params !== undefined) payload.params = params;
    const res = await rawHttp(
      'POST',
      `http://${host}:9030/`,
      payload,
      {
        'Content-Type': 'application/json',
        deviceid: 'masterpi-studio',
        'X-JSON-RPC': method,
        er: 'false',
        dr: 'false',
      },
      3500
    );
    if (res.latencyMs !== undefined) this.state.latencyMs = res.latencyMs;
    return res;
  }

  private startStockHeartbeat() {
    this.heartbeatTimer = window.setInterval(async () => {
      if (this.state.transport !== 'stock_rpc' || !this.state.connected) return;
      const r = await this.stockRpcRaw(this.state.host, 'Heartbeat');
      if (!r.ok) {
        this.pushLog('warn', `心跳超时 (${this.state.host}:9030)`);
      }
      this.emit();
    }, 2000);
  }

  private connectBridgeWs(host: string) {
    try {
      const ws = new WebSocket(`ws://${host}:9040/ws/telemetry`);
      this.bridgeWs = ws;
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data as string) as Record<string, unknown>;
          if (msg.type === 'log') {
            this.pushLog((msg.level as 'info' | 'warn' | 'error') || 'info', String(msg.msg ?? ''));
            return;
          }
          if (typeof msg.battery_v === 'number') this.state.batteryV = msg.battery_v;
          if (typeof msg.battery_low === 'boolean') this.state.batteryLow = msg.battery_low;
          if (typeof msg.ultrasonic_cm === 'number') this.state.ultrasonicCm = msg.ultrasonic_cm;
          if (Array.isArray(msg.motors) && msg.motors.length === 4) {
            this.state.motors = msg.motors as [number, number, number, number];
          }
          if (msg.servos && typeof msg.servos === 'object') {
            const sv = msg.servos as Record<string, number>;
            for (const id of ['1', '3', '4', '5', '6'] as ServoId[]) {
              if (typeof sv[id] === 'number') this.state.servos[id] = clampServo(id, sv[id]);
            }
          }
          if (typeof msg.estop === 'boolean') this.state.estop = msg.estop;
          this.state.activeProgram = (msg.active_program as string | null) ?? null;
          this.state.programState = String(msg.program_state ?? 'idle');
          if (msg.mission_telemetry && typeof msg.mission_telemetry === 'object') {
            const mt = msg.mission_telemetry as Record<string, unknown>;
            this.state.missionTelemetry = mt;
            if (this.state.activeProgram === 'anti_jitter_pid_tracker') {
              const raw = Number(mt.raw_err_x);
              const filt = Number(mt.filtered_err_x);
              if (Number.isFinite(raw) && Number.isFinite(filt)) {
                this.pidSamples = [...this.pidSamples.slice(-59), { raw, filtered: filt }];
                for (const fn of this.pidListeners) fn(this.pidSamples);
              }
            }
          }
          this.emit();
        } catch {
          // ignore
        }
      };
    } catch {
      // ignore
    }
  }

  // ---- E-STOP ----
  async triggerEstop() {
    triggerHaptic('heavy');
    this.state.estop = true;
    this.state.motors = [0, 0, 0, 0];
    this.state.activeProgram = null;
    this.state.programState = 'idle';
    if (this.state.transport === 'stock_rpc') {
      await this.stockRpcRaw(this.state.host, 'SetBrushMotor', [1, 0, 2, 0, 3, 0, 4, 0]);
      await this.stockRpcRaw(this.state.host, 'StopFunc');
    } else if (this.state.transport === 'bridge') {
      await rawHttp('POST', `http://${this.state.host}:9040/api/estop`);
    }
    this.pushLog('warn', '已触发紧急急停（E-STOP）：电机已刹停');
    this.emit();
  }

  async clearEstop() {
    triggerHaptic('medium');
    this.state.estop = false;
    if (this.state.transport === 'bridge') {
      await rawHttp('POST', `http://${this.state.host}:9040/api/estop/clear`);
    }
    this.pushLog('info', '已解除急停锁存');
    this.emit();
  }

  // ---- Teleop Chassis (Proportional Mecanum Mixer) ----
  async setChassis(vx: number, vy: number, omega: number, speed: number) {
    if (this.state.estop) return;
    const s = Math.max(0, Math.min(100, Math.round(speed)));
    const isV1 = this.state.hwRev === 'v1.0';
    // Mix vx (right+), vy (fwd+), omega (cw+)
    let m1 = vy + vx + omega;
    let m2 = vy - vx - omega;
    let m3 = vy - vx + omega;
    let m4 = vy + vx - omega;
    const peak = Math.max(1, Math.abs(m1), Math.abs(m2), Math.abs(m3), Math.abs(m4));
    m1 = Math.round((m1 / peak) * s);
    m2 = Math.round((m2 / peak) * s);
    m3 = Math.round((m3 / peak) * s);
    m4 = Math.round((m4 / peak) * s);
    if (isV1 && vx === 0 && vy === 0 && omega !== 0) {
      // Exact WonderPi MasterPi v1.0 rotation polarity
      const d = omega > 0 ? -s : s;
      m1 = d; m2 = d; m3 = d; m4 = d;
    }

    this.state.motors = [m1, m2, m3, m4];
    this.simVel = { vx, vy, omega, speed: s };

    if (this.state.transport === 'stock_rpc') {
      await this.stockRpcRaw(this.state.host, 'SetBrushMotor', [1, m1, 2, m2, 3, m3, 4, m4]);
    } else if (this.state.transport === 'bridge') {
      await rawHttp('POST', `http://${this.state.host}:9040/api/chassis/velocity`, { vx, vy, omega, speed: s });
    }
    this.emit();
  }

  // ---- 5-DOF Robotic Arm ----
  async setArm(servos: Partial<Record<ServoId, number>>, durationMs = 250) {
    if (this.state.estop) return;
    const clamped: Record<string, number> = {};
    for (const [k, v] of Object.entries(servos)) {
      if (typeof v !== 'number') continue;
      const id = k as ServoId;
      const c = clampServo(id, v);
      this.state.servos[id] = c;
      clamped[id] = c;
    }
    const entries = Object.entries(clamped);
    if (entries.length === 0) return;

    if (this.state.transport === 'stock_rpc') {
      const dur = Math.max(50, Math.min(3000, Math.round(durationMs)));
      const params: number[] = [dur];
      if (this.state.hwRev !== 'v1.0') params.push(entries.length);
      for (const [id, deg] of entries) {
        params.push(Number(id), deg);
      }
      await this.stockRpcRaw(this.state.host, 'SetPWMServo', params);
    } else if (this.state.transport === 'bridge') {
      await rawHttp('POST', `http://${this.state.host}:9040/api/arm/servos`, {
        duration_ms: Math.max(20, Math.min(5000, Math.round(durationMs))),
        servos: clamped,
      });
    }
    this.emit();
  }

  async homeArm() {
    triggerHaptic('light');
    await this.setArm({ ...HOME_POSE }, 900);
    this.pushLog('info', '机械臂已复位至 Home 姿态');
  }

  // ---- RGB & Buzzer ----
  async setSonarRgb(r: number, g: number, b: number) {
    this.state.sonarRgb = [r, g, b];
    if (this.state.transport === 'stock_rpc') {
      await this.stockRpcRaw(this.state.host, 'SetSonarRGB', [0, r, g, b]);
    } else if (this.state.transport === 'bridge') {
      await rawHttp('POST', `http://${this.state.host}:9040/api/sonar/rgb`, { r, g, b });
    }
    this.emit();
  }

  async setBuzzer(pattern: 'beep' | 'double' | 'alert' | 'victory' = 'beep') {
    triggerHaptic('light');
    if (this.state.transport === 'bridge') {
      await rawHttp('POST', `http://${this.state.host}:9040/api/buzzer`, { pattern, freq_hz: 1900, duration_ms: 140 });
    } else {
      this.pushLog('info', `蜂鸣器提示音: ${pattern}`);
    }
  }

  // ---- Stock Modes (WonderPi 2..6 & 9 LAB) ----
  async startStockMode(funcId: number, params: Record<string, unknown> = {}) {
    if (this.state.estop) throw new Error('急停状态下无法启动模式');
    triggerHaptic('medium');
    this.state.activeProgram = null;
    this.state.stockFuncId = funcId;
    this.state.stockRunning = true;

    if (this.state.transport === 'stock_rpc') {
      await this.stockRpcRaw(this.state.host, 'LoadFunc', [funcId]);
      await this.stockRpcRaw(this.state.host, 'StartFunc');
      if (funcId === 3 && Array.isArray(params.colors)) {
        await this.stockRpcRaw(this.state.host, 'ColorSorting', params.colors);
      } else if (funcId === 4) {
        await this.stockRpcRaw(this.state.host, 'ColorTracking', [params.color || 'red']);
        await this.stockRpcRaw(this.state.host, 'ColorTrackingWheel', [params.wheel ? 1 : 0]);
      } else if (funcId === 5) {
        await this.stockRpcRaw(this.state.host, 'VisualPatrol', [params.color || 'black']);
      } else if (funcId === 6) {
        await this.stockRpcRaw(this.state.host, 'SetSonarDistanceThreshold', [Number(params.threshold_cm ?? 30)]);
        await this.stockRpcRaw(this.state.host, 'SetAvoidanceSpeed', [Number(params.speed ?? 40)]);
      }
    }
    this.pushLog('info', `已启动原厂模式 #${funcId}`);
    this.emit();
  }

  async stopStockMode() {
    this.state.stockRunning = false;
    this.state.stockFuncId = null;
    if (this.state.transport === 'stock_rpc') {
      await this.stockRpcRaw(this.state.host, 'StopFunc');
      await this.stockRpcRaw(this.state.host, 'UnloadFunc');
    }
    this.pushLog('info', '已停止并卸载原厂模式');
    this.emit();
  }

  async getLabConfig(): Promise<LabConfig> {
    if (this.state.transport === 'stock_rpc') {
      const r = await this.stockRpcRaw(this.state.host, 'GetLABValue');
      if (r.ok && r.body) {
        try {
          const parsed = JSON.parse(r.body);
          const payload = parsed?.result?.[1]?.[0];
          if (payload && typeof payload === 'object') {
            this.labCache = { ...DEFAULT_LAB, ...payload };
          }
        } catch {
          // ignore
        }
      }
    }
    return JSON.parse(JSON.stringify(this.labCache));
  }

  async setLabValue(color: string, min: [number, number, number], max: [number, number, number]) {
    this.labCache[color] = { min, max };
    if (this.state.transport === 'stock_rpc') {
      await this.stockRpcRaw(this.state.host, 'SetLABValue', [{ color, min, max }]);
    }
  }

  async saveLabValue() {
    if (this.state.transport === 'stock_rpc') {
      await this.stockRpcRaw(this.state.host, 'SaveLABValue');
    }
    this.pushLog('info', '已保存 LAB 颜色阈值');
  }

  // ---- Missions & Custom Programs + Live Hot Params ----
  async listPrograms(): Promise<ProgramItem[]> {
    if (this.state.transport === 'bridge') {
      const r = await rawHttp('GET', `http://${this.state.host}:9040/api/programs`);
      if (r.ok && r.body) {
        const parsed = JSON.parse(r.body) as { programs?: ProgramItem[] };
        if (parsed.programs) return parsed.programs;
      }
    }
    return [...BUILTIN_MOBILE_MISSIONS, ...this.customPrograms];
  }

  async saveCustomProgram(item: Omit<ProgramItem, 'builtin' | 'category'>) {
    if (this.state.transport === 'bridge') {
      const r = await rawHttp('POST', `http://${this.state.host}:9040/api/programs`, item);
      if (!r.ok) throw new Error(r.body || r.error || '保存失败');
      this.pushLog('info', `已上传自定义程序至树莓派: ${item.id}`);
      return;
    }
    const next: ProgramItem = { ...item, builtin: false, category: 'custom' };
    this.customPrograms = [...this.customPrograms.filter((p) => p.id !== item.id), next];
    this.persistLocalCustomPrograms();
    this.pushLog('info', `已保存本地脚本: ${item.id}`);
  }

  async deleteCustomProgram(id: string) {
    if (this.state.transport === 'bridge') {
      await rawHttp('DELETE', `http://${this.state.host}:9040/api/programs/${encodeURIComponent(id)}`);
    } else {
      this.customPrograms = this.customPrograms.filter((p) => p.id !== id);
      this.persistLocalCustomPrograms();
    }
    this.pushLog('info', `已删除程序: ${id}`);
  }

  async startProgram(id: string, params: Record<string, unknown>) {
    if (this.state.estop) throw new Error('急停已锁定，请先解除急停');
    triggerHaptic('medium');
    if (this.state.transport === 'stock_rpc') {
      throw new Error('自定义程序与防抖 PID 需在「虚拟仿真」或「树莓派桥接 (:9040)」模式下运行');
    }
    if (this.state.transport === 'bridge') {
      const r = await rawHttp('POST', `http://${this.state.host}:9040/api/programs/${encodeURIComponent(id)}/start`, { params });
      if (!r.ok) throw new Error(r.body || r.error || '启动失败');
    } else {
      this.simParams = { ...params };
      this.simEmaX = 0;
      this.simLocked = false;
      this.simRawHist = [];
      this.simFiltHist = [];
      this.pidSamples = [];
      for (const fn of this.pidListeners) fn([]);
    }
    this.state.activeProgram = id;
    this.state.programState = 'running';
    this.pushLog('info', `已启动任务: ${id}`);
    this.emit();
  }

  async updateProgramParams(params: Record<string, unknown>) {
    this.simParams = { ...this.simParams, ...params };
    if (this.state.transport === 'bridge') {
      await rawHttp('POST', `http://${this.state.host}:9040/api/programs/params`, { params });
    }
  }

  async stopProgram() {
    triggerHaptic('light');
    if (this.state.transport === 'bridge') {
      await rawHttp('POST', `http://${this.state.host}:9040/api/programs/stop`);
    }
    this.state.activeProgram = null;
    this.state.programState = 'idle';
    this.state.motors = [0, 0, 0, 0];
    this.pushLog('info', '已停止运行中的任务');
    this.emit();
  }

  private stepSimKinematics() {
    const now = typeof performance !== 'undefined' ? performance.now() : Date.now();
    const dt = Math.min(0.12, Math.max(0, (now - this.simLastPerfMs) / 1000));
    this.simLastPerfMs = now;
    if (this.state.transport !== 'simulator' || this.state.estop || dt <= 0) return;

    const { vx, vy, omega, speed } = this.simVel;
    if (speed <= 0) return;

    const speedFactor = speed / 100;
    const linScale = 68 * speedFactor; // cm/s at full stick
    const angScale = 1.9 * speedFactor; // rad/s at full rotate

    if (Math.abs(omega) > 0.01) {
      this.simPose.heading += omega * angScale * dt;
    }
    if (Math.abs(vx) > 0.01 || Math.abs(vy) > 0.01) {
      const cosH = Math.cos(this.simPose.heading);
      const sinH = Math.sin(this.simPose.heading);
      // Local forward = (sinH, cosH), local right = (cosH, -sinH)
      const worldDx = (vx * cosH + vy * sinH) * linScale * dt;
      const worldDy = (-vx * sinH + vy * cosH) * linScale * dt;
      this.simPose.x = Math.max(-108, Math.min(108, this.simPose.x + worldDx));
      this.simPose.y = Math.max(-108, Math.min(108, this.simPose.y + worldDy));
    }
  }

  private computeSimUltrasonicCm(): number {
    const panRad = ((this.state.servos['6'] ?? 0) * Math.PI) / 180;
    const yaw = this.simPose.heading + panRad * 0.65;
    const dx = Math.sin(yaw);
    const dy = Math.cos(yaw);
    let minD = 120;

    // Distance to 120cm square arena walls
    if (Math.abs(dx) > 1e-4) {
      const tx = ((dx > 0 ? 120 : -120) - this.simPose.x) / dx;
      if (tx > 0 && tx < minD) minD = tx;
    }
    if (Math.abs(dy) > 1e-4) {
      const ty = ((dy > 0 ? 120 : -120) - this.simPose.y) / dy;
      if (ty > 0 && ty < minD) minD = ty;
    }

    // Distance to the 3 workbench cubes (approximated as cylinders of radius 9.5cm)
    const blocks = [
      { x: -38, y: 82, r: 9.5 },
      { x: 40, y: 78, r: 9.5 },
      { x: 0, y: 68, r: 10.5 },
    ];
    for (const b of blocks) {
      const ox = b.x - this.simPose.x;
      const oy = b.y - this.simPose.y;
      const proj = ox * dx + oy * dy;
      if (proj > 0) {
        const perpSq = ox * ox + oy * oy - proj * proj;
        if (perpSq < b.r * b.r) {
          const hit = proj - Math.sqrt(b.r * b.r - perpSq);
          if (hit > 4 && hit < minD) minD = hit;
        }
      }
    }
    return Number(Math.max(6, Math.min(120, minD)).toFixed(1));
  }

  resetSimPose() {
    this.simPose = { x: 0, y: 0, heading: 0 };
    this.simVel = { vx: 0, vy: 0, omega: 0, speed: 0 };
    this.state.motors = [0, 0, 0, 0];
    this.state.ultrasonicCm = this.computeSimUltrasonicCm();
    this.emit();
  }

  getSimMotion() {
    this.stepSimKinematics();
    return { tick: this.simTick, vel: this.simVel, pose: this.simPose, params: this.simParams };
  }
}

export const robotClient = new MobileRobotClient();
