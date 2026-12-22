import type {
  ConnectMode,
  DiscoveredDevice,
  HwRevSetting,
  LabConfig,
  ProgramItem,
  StatusPayload,
  ValidateResult,
} from '../types';

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: {
      'Content-Type': 'application/json',
      ...(options?.headers ?? {}),
    },
    ...options,
  });

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      detail = data.detail || data.error || data.message || JSON.stringify(data);
    } catch {
      const txt = await res.text().catch(() => '');
      if (txt) detail = txt;
    }
    throw new Error(detail);
  }

  const contentType = res.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    return (await res.json()) as T;
  }
  return {} as T;
}

export const api = {
  // Connection & Discovery
  getStatus: () => request<StatusPayload>('/api/status'),

  discover: () =>
    request<{ devices: DiscoveredDevice[] }>('/api/discover', { method: 'POST' }),

  connect: (payload: {
    mode: ConnectMode;
    host: string;
    hw_rev?: HwRevSetting;
    rpc_port?: number;
    bridge_port?: number;
    video_port?: number;
  }) =>
    request<StatusPayload | { ok: boolean; status?: StatusPayload }>('/api/connect', {
      method: 'POST',
      body: JSON.stringify({
        hw_rev: 'auto',
        rpc_port: 9030,
        bridge_port: 9040,
        video_port: 8080,
        ...payload,
      }),
    }),

  disconnect: () => request<{ ok: boolean }>('/api/disconnect', { method: 'POST' }),

  wifiProvision: (payload: { host: string; ssid: string; password: string }) =>
    request<{ ok: boolean; message?: string }>('/api/wifi/provision', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  wifiReset: (payload: { host: string }) =>
    request<{ ok: boolean; message?: string }>('/api/wifi/reset', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // E-Stop
  estop: () => request<{ ok: boolean }>('/api/estop', { method: 'POST' }),
  estopClear: () => request<{ ok: boolean }>('/api/estop/clear', { method: 'POST' }),

  // Teleop
  teleopChassis: (payload: { vx: number; vy: number; omega: number; speed: number }) =>
    request<{ ok: boolean }>('/api/teleop/chassis', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  teleopMotors: (payload: { m1: number; m2: number; m3: number; m4: number }) =>
    request<{ ok: boolean }>('/api/teleop/motors', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  teleopArm: (payload: { duration_ms: number; servos: Record<string, number> }) =>
    request<{ ok: boolean }>('/api/teleop/arm', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  teleopArmHome: () => request<{ ok: boolean }>('/api/teleop/arm/home', { method: 'POST' }),

  teleopArmSequence: (payload: {
    keyframes: Array<{ duration_ms: number; hold_ms: number; servos: Record<string, number> }>;
    loop: boolean;
  }) =>
    request<{ ok: boolean }>('/api/teleop/arm/sequence', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  teleopArmSequenceStop: () =>
    request<{ ok: boolean }>('/api/teleop/arm/sequence/stop', { method: 'POST' }),

  teleopSonarRgb: (payload: { r: number; g: number; b: number }) =>
    request<{ ok: boolean }>('/api/teleop/sonar_rgb', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  teleopBoardRgb: (payload: { index: -1 | 0 | 1; r: number; g: number; b: number }) =>
    request<{ ok: boolean }>('/api/teleop/board_rgb', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  teleopBuzzer: (payload: {
    pattern: 'beep' | 'double' | 'alert' | 'victory' | 'custom';
    freq_hz?: number;
    duration_ms?: number;
  }) =>
    request<{ ok: boolean }>('/api/teleop/buzzer', {
      method: 'POST',
      body: JSON.stringify({ freq_hz: 1900, duration_ms: 150, ...payload }),
    }),

  // Stock MasterPi Modes
  stockModeLoad: (func_id: number) =>
    request<{ ok: boolean }>('/api/stock/mode/load', {
      method: 'POST',
      body: JSON.stringify({ func_id }),
    }),

  stockModeStart: (params: Record<string, unknown> = {}) =>
    request<{ ok: boolean }>('/api/stock/mode/start', {
      method: 'POST',
      body: JSON.stringify({ params }),
    }),

  stockModeStop: () => request<{ ok: boolean }>('/api/stock/mode/stop', { method: 'POST' }),

  stockModeUnload: () =>
    request<{ ok: boolean }>('/api/stock/mode/unload', { method: 'POST' }),

  getStockLab: () => request<LabConfig | { lab?: LabConfig; data?: LabConfig }>('/api/stock/lab'),

  setStockLab: (payload: {
    color: string;
    min: [number, number, number];
    max: [number, number, number];
  }) =>
    request<{ ok: boolean }>('/api/stock/lab/set', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  saveStockLab: () => request<{ ok: boolean }>('/api/stock/lab/save', { method: 'POST' }),

  // Programs & Missions
  getPrograms: () => request<{ programs: ProgramItem[] }>('/api/programs'),

  saveProgram: (payload: {
    id: string;
    name: string;
    description: string;
    code: string;
    default_params: Record<string, unknown>;
  }) =>
    request<{ ok: boolean; program?: ProgramItem }>('/api/programs', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  deleteProgram: (id: string) =>
    request<{ ok: boolean }>(`/api/programs/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    }),

  validateProgram: (code: string) =>
    request<ValidateResult>('/api/programs/validate', {
      method: 'POST',
      body: JSON.stringify({ code }),
    }),

  startProgram: (id: string, params: Record<string, unknown> = {}) =>
    request<{ ok: boolean }>(`/api/programs/${encodeURIComponent(id)}/start`, {
      method: 'POST',
      body: JSON.stringify({ params }),
    }),

  stopProgram: () => request<{ ok: boolean }>('/api/programs/stop', { method: 'POST' }),

  updateProgramParams: (params: Record<string, unknown>) =>
    request<{ ok: boolean; params?: Record<string, unknown> }>('/api/programs/params', {
      method: 'POST',
      body: JSON.stringify({ params }),
    }),
};

export function buildWsUrl(): string {
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${window.location.host}/ws`;
}
