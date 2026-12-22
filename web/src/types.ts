export type TransportMode = 'simulator' | 'stock_rpc' | 'bridge';
export type ConnectMode = 'simulator' | 'auto' | 'stock_rpc' | 'bridge';
export type HwRev = 'v1.0' | 'v2';
export type HwRevSetting = 'auto' | HwRev;
export type HalMode = 'rpi4b' | 'rpi5' | 'simulator';

export type ServoId = '1' | '3' | '4' | '5' | '6';

export interface ServoSpec {
  id: ServoId;
  numId: number;
  labelZh: string;
  labelEn: string;
  min: number;
  max: number;
  home: number;
  negLabel: string;
  posLabel: string;
}

export const ARM_SERVOS: ServoSpec[] = [
  {
    id: '1',
    numId: 1,
    labelZh: '夹爪',
    labelEn: 'Gripper',
    min: -90,
    max: 6,
    home: 4,
    negLabel: '张开',
    posLabel: '闭合',
  },
  {
    id: '3',
    numId: 3,
    labelZh: '腕部俯仰',
    labelEn: 'Wrist Pitch',
    min: -90,
    max: 90,
    home: 74,
    negLabel: '下俯',
    posLabel: '上仰',
  },
  {
    id: '4',
    numId: 4,
    labelZh: '肘部俯仰',
    labelEn: 'Elbow Pitch',
    min: -90,
    max: 90,
    home: -80,
    negLabel: '后收',
    posLabel: '前伸',
  },
  {
    id: '5',
    numId: 5,
    labelZh: '肩部俯仰',
    labelEn: 'Shoulder Pitch',
    min: -90,
    max: 90,
    home: 66,
    negLabel: '前倾',
    posLabel: '后抬',
  },
  {
    id: '6',
    numId: 6,
    labelZh: '底座旋转',
    labelEn: 'Base Pan',
    min: -90,
    max: 90,
    home: 0,
    negLabel: '左转',
    posLabel: '右转',
  },
];

export const HOME_POSE: Record<ServoId, number> = {
  '1': 4,
  '3': 74,
  '4': -80,
  '5': 66,
  '6': 0,
};

export function clampServoAngle(id: ServoId, deg: number): number {
  const spec = ARM_SERVOS.find((s) => s.id === id);
  if (!spec) return Math.max(-90, Math.min(90, Math.round(deg)));
  return Math.max(spec.min, Math.min(spec.max, Math.round(deg)));
}

export function degToPulse(deg: number): number {
  const pulse = Math.round(1500 + (deg / 90.0) * 1000);
  return Math.max(500, Math.min(2500, pulse));
}

export interface TelemetrySnapshot {
  ts: number;
  hal_mode: HalMode | string;
  battery_v: number;
  battery_low: boolean;
  ultrasonic_cm: number;
  sonar_rgb: [number, number, number];
  board_rgb: [[number, number, number], [number, number, number]];
  buzzer_active: boolean;
  servos: Record<string, number>;
  motors: [number, number, number, number];
  cpu_temp_c: number;
  active_program: string | null;
  program_state: string;
  mission_telemetry: Record<string, unknown>;
  estop: boolean;
}

export interface StockModeStatus {
  func_id: number | null;
  running: boolean;
}

export interface StatusPayload {
  connected: boolean;
  transport: TransportMode;
  host: string;
  device_id: string;
  hw_rev: HwRev;
  bridge_available: boolean;
  heartbeat_ok: boolean;
  latency_ms: number;
  stock_mode: StockModeStatus;
  telemetry: TelemetrySnapshot;
}

export interface LogEntry {
  id: string;
  ts: number;
  level: 'info' | 'warn' | 'error' | string;
  msg: string;
}

export interface DiscoveredDevice {
  ip: string;
  device_id: string;
  model: string;
  hw_rev: HwRev;
  bridge_available: boolean;
}

export interface ArmKeyframe {
  id: string;
  name: string;
  duration_ms: number;
  hold_ms: number;
  servos: Record<ServoId, number>;
}

export interface LabRange {
  min: [number, number, number];
  max: [number, number, number];
}

export type LabConfig = Record<string, LabRange>;

export interface ProgramItem {
  id: string;
  name: string;
  description: string;
  builtin: boolean;
  category: 'mission' | 'custom' | string;
  default_params: Record<string, unknown>;
  code: string;
}

export interface ValidateResult {
  valid: boolean;
  errors: string[];
  has_setup: boolean;
  has_step: boolean;
}

export type WorkspaceTab = 'teleop' | 'stock' | 'missions' | 'programs' | 'docs';

export const DEFAULT_TELEMETRY: TelemetrySnapshot = {
  ts: 0,
  hal_mode: 'simulator',
  battery_v: 7.9,
  battery_low: false,
  ultrasonic_cm: 45.0,
  sonar_rgb: [0, 229, 160],
  board_rgb: [
    [0, 180, 255],
    [0, 180, 255],
  ],
  buzzer_active: false,
  servos: { ...HOME_POSE },
  motors: [0, 0, 0, 0],
  cpu_temp_c: 45.0,
  active_program: null,
  program_state: 'idle',
  mission_telemetry: {},
  estop: false,
};

export const DEFAULT_STATUS: StatusPayload = {
  connected: false,
  transport: 'simulator',
  host: '127.0.0.1',
  device_id: 'MASTERPI_SIM:00000001',
  hw_rev: 'v2',
  bridge_available: true,
  heartbeat_ok: false,
  latency_ms: 0,
  stock_mode: { func_id: null, running: false },
  telemetry: DEFAULT_TELEMETRY,
};
