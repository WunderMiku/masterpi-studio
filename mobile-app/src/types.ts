export type TransportMode = 'simulator' | 'stock_rpc' | 'bridge';
export type HwRev = 'v1.0' | 'v2';
export type ServoId = '1' | '3' | '4' | '5' | '6';
export type MobileTab = 'teleop' | 'pid' | 'modes' | 'programs';

export interface ServoSpec {
  id: ServoId;
  numId: number;
  label: string;
  min: number;
  max: number;
  home: number;
}

export const ARM_SERVOS: ServoSpec[] = [
  { id: '1', numId: 1, label: 'ID1 夹爪', min: -90, max: 6, home: 4 },
  { id: '3', numId: 3, label: 'ID3 腕部', min: -90, max: 90, home: 74 },
  { id: '4', numId: 4, label: 'ID4 肘部', min: -90, max: 90, home: -80 },
  { id: '5', numId: 5, label: 'ID5 肩部', min: -90, max: 90, home: 66 },
  { id: '6', numId: 6, label: 'ID6 底座', min: -90, max: 90, home: 0 },
];

export const HOME_POSE: Record<ServoId, number> = {
  '1': 4,
  '3': 74,
  '4': -80,
  '5': 66,
  '6': 0,
};

export function clampServo(id: ServoId, deg: number): number {
  const s = ARM_SERVOS.find((x) => x.id === id);
  if (!s) return Math.max(-90, Math.min(90, Math.round(deg)));
  return Math.max(s.min, Math.min(s.max, Math.round(deg)));
}

export interface DiscoveredDevice {
  ip: string;
  device_id: string;
  model: string;
  hw_rev: HwRev;
  bridge_available: boolean;
}

export interface RadarPoint {
  angleDeg: number;
  distanceCm: number;
}

export interface PidSample {
  raw: number;
  filtered: number;
}

export interface ProgramItem {
  id: string;
  name: string;
  description: string;
  builtin: boolean;
  category: 'mission' | 'custom';
  default_params: Record<string, unknown>;
  code: string;
}

export interface LogEntry {
  id: string;
  ts: number;
  level: 'info' | 'warn' | 'error';
  msg: string;
}

export interface LabRange {
  min: [number, number, number];
  max: [number, number, number];
}

export type LabConfig = Record<string, LabRange>;

export interface RobotState {
  connected: boolean;
  transport: TransportMode;
  host: string;
  deviceId: string;
  hwRev: HwRev;
  bridgeAvailable: boolean;
  latencyMs: number;
  batteryV: number;
  batteryLow: boolean;
  ultrasonicCm: number;
  sonarRgb: [number, number, number];
  boardRgb: [[number, number, number], [number, number, number]];
  servos: Record<ServoId, number>;
  motors: [number, number, number, number];
  estop: boolean;
  stockFuncId: number | null;
  stockRunning: boolean;
  activeProgram: string | null;
  programState: string;
  missionTelemetry: Record<string, unknown>;
  videoUrl: string | null;
  isAndroidNative: boolean;
}

export interface MasterPiAndroidInterface {
  getAppInfo(): string;
  haptic(kind: 'light' | 'medium' | 'heavy'): void;
  discoverLan(): string;
  provisionWifi(host: string, ssid: string, password: string): string;
  resetWifi(host: string): string;
  httpRequest(method: string, url: string, headersJson: string, body: string, timeoutMs: number): string;
  callAsync?(callId: string, action: string, payloadJson: string): void;
  openHotspotSettings?(): void;
  bindRouteForHost?(host: string): void;
  startCameraRelay?(url: string): void;
  stopCameraRelay?(): void;
  getCameraRelayStatus?(): string;
}

declare global {
  interface Window {
    MasterPiAndroid?: MasterPiAndroidInterface;
    __masterpiResolve?: (callId: string, resultJson: string) => void;
  }
}

export function filledTrack(val: number, min: number, max: number): React.CSSProperties {
  const pct = Math.max(0, Math.min(100, ((val - min) / Math.max(0.0001, max - min)) * 100));
  return {
    background: `linear-gradient(to right, #1A73E8 0%, #1A73E8 ${pct}%, #E0E3E7 ${pct}%, #E0E3E7 100%)`,
  };
}
