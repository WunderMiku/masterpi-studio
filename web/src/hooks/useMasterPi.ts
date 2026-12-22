import { useCallback, useEffect, useRef, useState } from 'react';
import { api, buildWsUrl } from '../api/client';
import {
  DEFAULT_STATUS,
  DEFAULT_TELEMETRY,
  type LogEntry,
  type StatusPayload,
} from '../types';

export interface ToastItem {
  id: string;
  level: 'info' | 'success' | 'warn' | 'error';
  message: string;
}

const MAX_LOGS = 250;
const MAX_HISTORY = 64;

function normalizeStatus(raw: Partial<StatusPayload> | null | undefined): StatusPayload {
  if (!raw) return DEFAULT_STATUS;
  return {
    ...DEFAULT_STATUS,
    ...raw,
    stock_mode: {
      ...DEFAULT_STATUS.stock_mode,
      ...(raw.stock_mode ?? {}),
    },
    telemetry: {
      ...DEFAULT_TELEMETRY,
      ...(raw.telemetry ?? {}),
      servos: {
        ...DEFAULT_TELEMETRY.servos,
        ...(raw.telemetry?.servos ?? {}),
      },
      motors:
        Array.isArray(raw.telemetry?.motors) && raw.telemetry.motors.length === 4
          ? (raw.telemetry.motors as [number, number, number, number])
          : DEFAULT_TELEMETRY.motors,
      sonar_rgb:
        Array.isArray(raw.telemetry?.sonar_rgb) && raw.telemetry.sonar_rgb.length === 3
          ? (raw.telemetry.sonar_rgb as [number, number, number])
          : DEFAULT_TELEMETRY.sonar_rgb,
      board_rgb:
        Array.isArray(raw.telemetry?.board_rgb) && raw.telemetry.board_rgb.length >= 2
          ? (raw.telemetry.board_rgb as [[number, number, number], [number, number, number]])
          : DEFAULT_TELEMETRY.board_rgb,
      mission_telemetry: raw.telemetry?.mission_telemetry ?? {},
    },
  };
}

export function useMasterPi() {
  const [status, setStatus] = useState<StatusPayload>(DEFAULT_STATUS);
  const [wsConnected, setWsConnected] = useState(false);
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [ultrasonicHistory, setUltrasonicHistory] = useState<number[]>([]);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const logCounterRef = useRef(0);
  const lastSampleTsRef = useRef(0);

  const pushToast = useCallback(
    (message: string, level: ToastItem['level'] = 'info') => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [...prev.slice(-3), { id, level, message }]);
      window.setTimeout(() => {
        setToasts((prev) => prev.filter((t) => t.id !== id));
      }, 3600);
    },
    []
  );

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const appendLog = useCallback((entry: { ts?: number; level?: string; msg: string }) => {
    logCounterRef.current += 1;
    const item: LogEntry = {
      id: `log-${logCounterRef.current}`,
      ts: entry.ts ?? Date.now() / 1000,
      level: entry.level ?? 'info',
      msg: entry.msg,
    };
    setLogs((prev) => {
      const next = [...prev, item];
      return next.length > MAX_LOGS ? next.slice(next.length - MAX_LOGS) : next;
    });
  }, []);

  const clearLogs = useCallback(() => setLogs([]), []);

  const applyStatus = useCallback((incoming: Partial<StatusPayload>) => {
    const normalized = normalizeStatus(incoming);
    setStatus(normalized);
    const now = performance.now();
    if (now - lastSampleTsRef.current >= 180) {
      lastSampleTsRef.current = now;
      const dist = Number(normalized.telemetry.ultrasonic_cm);
      if (Number.isFinite(dist)) {
        setUltrasonicHistory((prev) => {
          const next = [...prev, dist];
          return next.length > MAX_HISTORY ? next.slice(next.length - MAX_HISTORY) : next;
        });
      }
    }
  }, []);

  const refreshStatus = useCallback(async () => {
    try {
      const data = await api.getStatus();
      applyStatus(data);
    } catch {
      // Backend might still be starting up; WS loop will retry cleanly
    }
  }, [applyStatus]);

  // WebSocket subscription with exponential backoff
  useEffect(() => {
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let alive = true;
    let attempt = 0;

    refreshStatus();

    const connectWs = () => {
      if (!alive) return;
      try {
        ws = new WebSocket(buildWsUrl());
      } catch {
        scheduleReconnect();
        return;
      }

      ws.onopen = () => {
        if (!alive) return;
        attempt = 0;
        setWsConnected(true);
      };

      ws.onmessage = (event) => {
        if (!alive) return;
        try {
          const parsed = JSON.parse(event.data);
          if (parsed?.type === 'status' && parsed.data) {
            applyStatus(parsed.data);
          } else if (parsed?.type === 'log' && parsed.data) {
            appendLog({
              ts: parsed.data.ts,
              level: parsed.data.level,
              msg: parsed.data.msg ?? JSON.stringify(parsed.data),
            });
          } else if (parsed?.type === 'log' && typeof parsed.msg === 'string') {
            appendLog({
              ts: parsed.ts,
              level: parsed.level,
              msg: parsed.msg,
            });
          }
        } catch {
          // Ignore malformed frame
        }
      };

      ws.onerror = () => {
        ws?.close();
      };

      ws.onclose = () => {
        if (!alive) return;
        setWsConnected(false);
        scheduleReconnect();
      };
    };

    const scheduleReconnect = () => {
      if (!alive) return;
      attempt = Math.min(attempt + 1, 5);
      const delay = Math.min(1000 * attempt, 4000);
      reconnectTimer = window.setTimeout(connectWs, delay);
    };

    connectWs();

    return () => {
      alive = false;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      if (ws) {
        ws.onclose = null;
        ws.close();
      }
    };
  }, [applyStatus, appendLog, refreshStatus]);

  const triggerEstop = useCallback(async () => {
    try {
      await api.estop();
      setStatus((prev) => ({
        ...prev,
        telemetry: { ...prev.telemetry, estop: true, motors: [0, 0, 0, 0] },
      }));
      pushToast('已触发紧急急停 (E-STOP)，所有电机与程序已停止', 'error');
      appendLog({ level: 'error', msg: '[E-STOP] 用户触发紧急急停' });
    } catch (err) {
      pushToast(`急停发送失败: ${(err as Error).message}`, 'error');
    }
  }, [appendLog, pushToast]);

  const clearEstop = useCallback(async () => {
    try {
      await api.estopClear();
      setStatus((prev) => ({
        ...prev,
        telemetry: { ...prev.telemetry, estop: false },
      }));
      pushToast('急停锁定已解除，可恢复操控', 'success');
      appendLog({ level: 'info', msg: '[E-STOP] 急停锁定已解除' });
    } catch (err) {
      pushToast(`解除急停失败: ${(err as Error).message}`, 'error');
    }
  }, [appendLog, pushToast]);

  // Global Escape key -> immediate E-Stop
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        triggerEstop();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [triggerEstop]);

  return {
    status,
    wsConnected,
    logs,
    ultrasonicHistory,
    toasts,
    pushToast,
    dismissToast,
    appendLog,
    clearLogs,
    refreshStatus,
    triggerEstop,
    clearEstop,
  };
}
