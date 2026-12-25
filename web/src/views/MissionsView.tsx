import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Activity,
  Box,
  ChevronDown,
  ChevronUp,
  Cpu,
  Play,
  Radar,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Square,
  Terminal,
} from 'lucide-react';
import { api } from '../api/client';
import { PidWaveform, type PidSample } from '../components/PidWaveform';
import { UltrasonicRadar, extractRadarPoints } from '../components/UltrasonicRadar';
import { VideoFeed } from '../components/VideoFeed';
import type { LogEntry, ProgramItem, StatusPayload } from '../types';

interface MissionsViewProps {
  status: StatusPayload;
  logs: LogEntry[];
  onClearLogs: () => void;
  onRefreshStatus: () => void;
  onNotify: (msg: string, level?: 'info' | 'success' | 'warn' | 'error') => void;
}

const MISSION_METADATA: Record<
  string,
  { zhTitle: string; shortLabel: string; summary: string; icon: typeof Radar }
> = {
  teach_color_sorter: {
    zhTitle: '示教定点连续多色分拣台',
    shortLabel: '示教连续多色分拣',
    summary: '可抓工作区 ROI 围栏 + 俯视消抖静止门控 + 先抬后转防扫飞 + 自遮挡豁免护盾 + 回看原位闭环验真。',
    icon: Box,
  },
  anti_jitter_pid_tracker: {
    zhTitle: '防抖 PID 在线热调参',
    shortLabel: '防抖 PID 视觉追踪',
    summary: 'EMA 低通滤波 + 滞回双死区 + 纯 PD 无双积分 + 单帧步长限幅 + 麦轮静摩擦脉冲点动。',
    icon: Activity,
  },
  autonomous_guardian_patrol: {
    zhTitle: '全感官巡检抓取卫士',
    shortLabel: '全感官巡检抓取',
    summary: '视觉巡线、超声波动态避障渐变灯效、色块抓取与低电安全停机一体化融合。',
    icon: ShieldAlert,
  },
  radar_sentinel_sentry: {
    zhTitle: '180° 声光视觉警戒哨兵',
    shortLabel: '180° 雷达警戒哨兵',
    summary: '底座舵机往复扫描构建 180° 超声波雷达，锁定目标后声光警戒并保持安全距离。',
    icon: Radar,
  },
  smart_color_warehouse: {
    zhTitle: '智能避障分拣搬运',
    shortLabel: '智能避障分拣',
    summary: '红绿蓝色块识别 + 机械臂分拣，同时开启 <15cm 超声波安全护盾遇人手自动暂停。',
    icon: Box,
  },
};

interface ParamSpec {
  label: string;
  min?: number;
  max?: number;
  step?: number;
  unit?: string;
}

const PARAM_SPECS: Record<string, ParamSpec> = {
  kp: { label: 'Proportional Kp · 比例增益', min: 0.005, max: 0.25, step: 0.005 },
  kd: { label: 'Derivative Kd · 微分阻尼', min: 0.0, max: 0.1, step: 0.002 },
  ema_alpha: { label: 'EMA Low-pass Alpha · 滤波系数', min: 0.05, max: 1.0, step: 0.05 },
  deadband_in_px: { label: '锁入死区 Lock Deadband', min: 2, max: 50, step: 1, unit: 'px' },
  deadband_out_px: { label: '解锁死区 Unlock Deadband', min: 6, max: 80, step: 1, unit: 'px' },
  max_step_deg: { label: 'Max Step Limit · 单帧步长限幅', min: 0.5, max: 10.0, step: 0.5, unit: '°/帧' },
  servo_duration_ms: { label: 'Smooth Servo Duration · 平滑插值', min: 30, max: 150, step: 5, unit: 'ms' },
  enable_wheel: { label: '麦克纳姆轮跟随 (Mecanum Wheel Follow)' },
  chassis_deadband_px: { label: '底盘硬死区 Chassis Deadband', min: 10, max: 80, step: 2, unit: 'px' },
  min_motor_duty: { label: '最小电机占空比补偿 (Min Motor Duty)', min: 20, max: 60, step: 2, unit: '%' },
  target_color: { label: '目标追踪颜色' },
  target_colors: { label: '分拣颜色列表' },
  speed: { label: '行驶速度', min: 20, max: 100, step: 2, unit: '%' },
  chassis_speed: { label: '底盘速度', min: 20, max: 100, step: 2, unit: '%' },
  obstacle_cm: { label: '避障触发距离', min: 10, max: 80, step: 2, unit: 'cm' },
  alert_distance_cm: { label: '声呐警戒距离', min: 15, max: 100, step: 2, unit: 'cm' },
  standoff_cm: { label: '安全保持距离', min: 15, max: 80, step: 2, unit: 'cm' },
  shield_cm: { label: '安全护盾暂停距离', min: 8, max: 40, step: 1, unit: 'cm' },
  strict_order: { label: '严格按颜色列表顺序分拣 (Strict Order)' },
  dry_run: { label: '仅张爪悬停对准试跑 (Dry-Run)' },
  red_bin_deg: { label: '红色外侧料区底座角', min: -90, max: 90, step: 1, unit: '°' },
  green_bin_deg: { label: '绿色外侧料区底座角', min: -90, max: 90, step: 1, unit: '°' },
  blue_bin_deg: { label: '蓝色外侧料区底座角', min: -90, max: 90, step: 1, unit: '°' },
  roi_margin_px: { label: '示教工作区外扩余量', min: 15, max: 120, step: 5, unit: 'px' },
  settle_ms: { label: '回俯视位消抖等待', min: 200, max: 1200, step: 40, unit: 'ms' },
  max_retries: { label: '原位未抓起最大重试次数', min: 0, max: 3, step: 1, unit: '次' },
  sweep_step_deg: { label: '雷达扫描步进角', min: 4, max: 45, step: 1, unit: '°' },
  low_battery_v: { label: '低电安全停机阈值', min: 6.0, max: 8.4, step: 0.1, unit: 'V' },
};

const COLOR_CHOICES = [
  { id: 'red', label: '红', dot: '#D93025' },
  { id: 'green', label: '绿', dot: '#188038' },
  { id: 'blue', label: '蓝', dot: '#1A73E8' },
];

function filledTrackStyle(val: number, min: number, max: number): React.CSSProperties {
  const pct = Math.max(0, Math.min(100, ((val - min) / Math.max(0.0001, max - min)) * 100));
  return {
    background: `linear-gradient(to right, #1A73E8 0%, #1A73E8 ${pct}%, #E0E3E7 ${pct}%, #E0E3E7 100%)`,
    height: '5px',
    borderRadius: '9999px',
  };
}

function formatTs(ts: number): string {
  const d = new Date(ts > 1e12 ? ts : ts * 1000);
  return d.toTimeString().slice(0, 8);
}

export const MissionsView: React.FC<MissionsViewProps> = ({
  status,
  logs,
  onClearLogs,
  onRefreshStatus,
  onNotify,
}) => {
  const [missions, setMissions] = useState<ProgramItem[]>([]);
  const [selectedId, setSelectedId] = useState<string>('');
  const [paramValues, setParamValues] = useState<Record<string, Record<string, unknown>>>({});
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [pidSamples, setPidSamples] = useState<PidSample[]>([]);
  const [logOpen, setLogOpen] = useState(true);
  const hotUpdateTimer = useRef<number | null>(null);

  const loadMissions = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getPrograms();
      const list = (res.programs ?? []).filter((p) => p.category === 'mission');
      setMissions(list);
      setParamValues((prev) => {
        const next = { ...prev };
        for (const m of list) {
          if (!next[m.id]) {
            next[m.id] = { ...(m.default_params ?? {}) };
          }
        }
        return next;
      });
      if (list.length > 0 && !selectedId) {
        setSelectedId(list[0].id);
      }
    } catch (err) {
      onNotify(`获取融合任务列表失败: ${(err as Error).message}`, 'error');
    } finally {
      setLoading(false);
    }
  }, [onNotify, selectedId]);

  useEffect(() => {
    loadMissions();
  }, [loadMissions]);

  const { telemetry } = status;
  const activeProgram = telemetry.active_program;
  const selectedMission =
    missions.find((m) => m.id === selectedId) ?? missions[0] ?? null;
  const isSelectedRunning =
    Boolean(selectedMission) && activeProgram === selectedMission?.id;
  const isPidMission = selectedMission?.id === 'anti_jitter_pid_tracker';

  const currentParams = selectedMission
    ? paramValues[selectedMission.id] ?? selectedMission.default_params ?? {}
    : {};

  const mt = telemetry.mission_telemetry ?? {};

  useEffect(() => {
    if (activeProgram !== 'anti_jitter_pid_tracker') return;
    const raw = Number(mt.raw_err_x);
    const filtered = Number(mt.filtered_err_x);
    if (!Number.isFinite(raw) || !Number.isFinite(filtered)) return;
    setPidSamples((prev) => {
      const next = [...prev, { raw, filtered }];
      return next.length > 64 ? next.slice(next.length - 64) : next;
    });
  }, [activeProgram, telemetry.ts, mt.raw_err_x, mt.filtered_err_x]);

  const pushLiveParams = useCallback(
    (merged: Record<string, unknown>) => {
      if (!isSelectedRunning) return;
      if (hotUpdateTimer.current) window.clearTimeout(hotUpdateTimer.current);
      hotUpdateTimer.current = window.setTimeout(() => {
        void api.updateProgramParams(merged).catch(() => {});
      }, 60);
    },
    [isSelectedRunning]
  );

  const updateParam = (key: string, val: unknown) => {
    if (!selectedMission) return;
    const merged = {
      ...(paramValues[selectedMission.id] ?? selectedMission.default_params ?? {}),
      [key]: val,
    };
    setParamValues((prev) => ({
      ...prev,
      [selectedMission.id]: merged,
    }));
    pushLiveParams(merged);
  };

  const resetDefaults = () => {
    if (!selectedMission) return;
    const defaults = { ...(selectedMission.default_params ?? {}) };
    setParamValues((prev) => ({
      ...prev,
      [selectedMission.id]: defaults,
    }));
    pushLiveParams(defaults);
    onNotify('已恢复默认推荐参数', 'info');
  };

  const handleStart = async () => {
    if (!selectedMission) return;
    setBusy(true);
    try {
      if (selectedMission.id === 'anti_jitter_pid_tracker') {
        setPidSamples([]);
      }
      await api.startProgram(selectedMission.id, currentParams);
      await onRefreshStatus();
      onNotify(`已启动：${MISSION_METADATA[selectedMission.id]?.shortLabel ?? selectedMission.name}`, 'success');
    } catch (err) {
      onNotify(`启动失败: ${(err as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleStop = async () => {
    setBusy(true);
    try {
      await api.stopProgram();
      await onRefreshStatus();
      onNotify('任务已停止', 'info');
    } catch (err) {
      onNotify(`停止失败: ${(err as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const radarPoints = extractRadarPoints(mt);
  const scanAngle = Number(
    mt.sweep_angle_deg ?? mt.scan_angle ?? mt.angle_deg ?? mt.pan_deg ?? telemetry.servos['6'] ?? 0
  );
  const dangerThreshold = Number(
    currentParams.alert_distance_cm ??
      currentParams.shield_cm ??
      currentParams.obstacle_cm ??
      28
  );

  const stockOnlyWarn = status.transport === 'stock_rpc';
  const meta = selectedMission ? MISSION_METADATA[selectedMission.id] : undefined;
  const recentLogs = logs.slice(-8);

  return (
    <div className="space-y-6">
      {stockOnlyWarn && (
        <div className="rounded-2xl border border-[#F9AB00]/40 bg-[#FEF7E0] px-5 py-3.5 text-[13px] text-[#7A4100]">
          当前处于原厂 Zero-Mod 协议（端口 9030）。防抖 PID 与多传感器融合任务需连接已部署 <code className="font-mono">pi_bridge (:9040)</code> 的树莓派或切至虚拟仿真模式运行。
        </div>
      )}

      {/* Stitch-matched Top Mission Pill Strip + Single Primary Blue CTA */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        {missions.length > 0 ? (
          <div className="flex items-center gap-1 rounded-full bg-[#F1F3F4] p-1 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden max-w-full">
            {missions.map((m) => {
              const mMeta = MISSION_METADATA[m.id];
              const Icon = mMeta?.icon ?? Cpu;
              const selected = selectedMission?.id === m.id;
              const running = activeProgram === m.id;
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setSelectedId(m.id)}
                  className={`flex items-center gap-1.5 whitespace-nowrap rounded-full px-4 py-2 text-[13px] font-medium transition-colors ${
                    selected
                      ? 'bg-[#FFFFFF] text-[#1A73E8] shadow-[0_1px_2px_rgba(60,64,67,0.12)]'
                      : 'text-[#5F6368] hover:text-[#202124]'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5 shrink-0" />
                  <span>{mMeta?.shortLabel ?? m.name}</span>
                  {running && (
                    <span className="h-2 w-2 rounded-full bg-[#188038] animate-g-breathe" />
                  )}
                </button>
              );
            })}
          </div>
        ) : (
          <div className="text-[13px] text-[#5F6368]">
            {loading ? '正在加载任务列表…' : '暂无可用任务，请点击刷新'}
          </div>
        )}

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={loading}
            onClick={loadMissions}
            aria-label="刷新任务列表"
            className="rounded-full bg-[#FFFFFF] border border-[#E0E3E7] p-2.5 text-[#5F6368] hover:bg-[#F1F3F4] transition-colors"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
          </button>

          {isSelectedRunning ? (
            <button
              type="button"
              disabled={busy}
              onClick={handleStop}
              className="flex items-center gap-2 rounded-full bg-[#FCE8E6] px-5 py-2.5 text-[13px] font-medium text-[#D93025] hover:bg-[#FAD2CF] active:scale-[0.98] transition-colors"
            >
              <Square className="h-3.5 w-3.5" />
              停止任务 Stop
            </button>
          ) : (
            <button
              type="button"
              disabled={busy || !selectedMission || telemetry.estop || stockOnlyWarn}
              onClick={handleStart}
              className="flex items-center gap-2 rounded-full bg-[#1A73E8] px-6 py-2.5 text-[13px] font-medium text-white hover:bg-[#1557B0] active:scale-[0.98] transition-colors disabled:opacity-45"
            >
              <Play className="h-3.5 w-3.5" />
              启动任务 Start
            </button>
          )}
        </div>
      </div>

      {/* Stitch-matched Asymmetric 7:5 Split */}
      {selectedMission && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Primary Visuals (7 cols) */}
          <div className="lg:col-span-7 space-y-6">
            <VideoFeed
              status={status}
              subtitle={meta?.shortLabel ?? selectedMission.name}
              statusPill={
                isPidMission && isSelectedRunning
                  ? mt.locked
                    ? { label: '死区锁定 Locked', tone: 'green' }
                    : { label: '平滑追踪中', tone: 'blue' }
                  : undefined
              }
              onNotify={onNotify}
            />

            {/* Stitch-matched Unified Stability / Radar + Collapsible Live Log Card */}
            <div className="g-surface rounded-2xl p-6 space-y-5">
              {isPidMission ? (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-[15px] font-semibold text-[#202124]">
                      误差稳定性波形 (Error Stability)
                    </h3>
                    <div className="flex flex-wrap items-center gap-2 text-[12px] tabular-nums">
                      <span
                        className={`rounded-full px-2.5 py-0.5 font-medium ${
                          mt.locked
                            ? 'bg-[#E6F4EA] text-[#137333]'
                            : 'bg-[#F1F3F4] text-[#5F6368]'
                        }`}
                      >
                        {mt.locked ? '锁定状态 Locked' : '平滑追踪 Tracking'}
                      </span>
                      <span className="rounded-full bg-[#F1F3F4] px-2.5 py-0.5 text-[#5F6368]">
                        原始抖动 RMS {Number(mt.raw_rms_px ?? 0).toFixed(1)} px
                      </span>
                      <span className="rounded-full bg-[#E8F0FE] px-2.5 py-0.5 font-medium text-[#1A73E8]">
                        滤波后 RMS {Number(mt.filtered_rms_px ?? 0).toFixed(1)} px
                      </span>
                    </div>
                  </div>

                  <PidWaveform
                    samples={pidSamples}
                    deadbandInPx={Number(currentParams.deadband_in_px ?? 12)}
                    deadbandOutPx={Number(currentParams.deadband_out_px ?? 22)}
                  />
                </>
              ) : (
                <>
                  <div className="flex items-center justify-between">
                    <h3 className="text-[15px] font-semibold text-[#202124]">
                      180° 超声波雷达与状态
                    </h3>
                    <span className="rounded-full bg-[#F1F3F4] px-2.5 py-0.5 text-[12px] tabular-nums text-[#5F6368]">
                      {String(mt.phase ?? mt.state ?? (isSelectedRunning ? 'running' : 'standby'))} · {radarPoints.length} 点
                    </span>
                  </div>
                  <UltrasonicRadar
                    points={radarPoints}
                    currentAngleDeg={scanAngle}
                    currentDistanceCm={Number(telemetry.ultrasonic_cm ?? 0)}
                    dangerThresholdCm={dangerThreshold}
                  />
                </>
              )}

              {/* Integrated Collapsible Live Log matching Stitch pid_missions.png */}
              <div className="pt-4 border-t border-[#E0E3E7] space-y-2.5">
                <div className="flex items-center justify-between">
                  <button
                    type="button"
                    onClick={() => setLogOpen((v) => !v)}
                    className="flex items-center gap-2 text-[13px] font-medium text-[#202124] hover:text-[#1A73E8] transition-colors"
                  >
                    <Terminal className="h-3.5 w-3.5 text-[#5F6368]" />
                    <span>实时任务日志 Live Log</span>
                    {logOpen ? <ChevronUp className="h-3.5 w-3.5 text-[#5F6368]" /> : <ChevronDown className="h-3.5 w-3.5 text-[#5F6368]" />}
                  </button>
                  {logOpen && logs.length > 0 && (
                    <button
                      type="button"
                      onClick={onClearLogs}
                      className="text-[12px] text-[#5F6368] hover:text-[#202124]"
                    >
                      清空
                    </button>
                  )}
                </div>

                {logOpen && (
                  <div className="rounded-xl bg-[#F8F9FA] border border-[#E0E3E7] px-3.5 py-2.5 font-mono text-[12px] leading-relaxed max-h-32 overflow-y-auto space-y-1">
                    {recentLogs.length === 0 ? (
                      <div className="text-[#80868B]">等待任务运行日志…</div>
                    ) : (
                      recentLogs.map((entry) => (
                        <div key={entry.id} className="flex items-start gap-2">
                          <span className="text-[#80868B] shrink-0 tabular-nums">[{formatTs(entry.ts)}]</span>
                          <span
                            className={
                              entry.level === 'error'
                                ? 'text-[#D93025]'
                                : entry.level === 'warn'
                                  ? 'text-[#B06000]'
                                  : 'text-[#3C4043]'
                            }
                          >
                            {entry.msg}
                          </span>
                        </div>
                      ))
                    )}
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Right Live Hot-Tuning Rail (5 cols matching Stitch pid_missions.png) */}
          <div className="lg:col-span-5 g-surface rounded-2xl p-6 space-y-5">
            <div className="flex items-center justify-between gap-2 pb-4 border-b border-[#E0E3E7]">
              <h2 className="text-[16px] font-semibold text-[#202124]">
                {meta?.zhTitle ?? selectedMission.name}
              </h2>
              <div className="flex items-center gap-2 shrink-0">
                <span className="text-[12px] font-medium text-[#1A73E8]">
                  {isSelectedRunning ? '实时生效' : '就绪'}
                </span>
                <button
                  type="button"
                  onClick={resetDefaults}
                  title="恢复默认推荐参数"
                  className="rounded-full p-1.5 text-[#5F6368] hover:bg-[#F1F3F4] hover:text-[#202124] transition-colors"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            <div className="divide-y divide-[#F1F3F4]">
              {Object.entries(currentParams).map(([key, value]) => {
                const spec = PARAM_SPECS[key];
                const label = spec?.label ?? key;

                if (typeof value === 'boolean') {
                  return (
                    <div key={key} className="flex items-center justify-between gap-3 py-3.5">
                      <span className="text-[13px] font-medium text-[#202124]">{label}</span>
                      <button
                        type="button"
                        role="switch"
                        aria-checked={value}
                        onClick={() => updateParam(key, !value)}
                        className={`relative inline-flex h-6 w-11 shrink-0 rounded-full transition-colors duration-150 ${
                          value ? 'bg-[#1A73E8]' : 'bg-[#DADCE0]'
                        }`}
                      >
                        <span
                          className={`inline-block h-5 w-5 transform rounded-full bg-white shadow transition-transform duration-150 mt-0.5 ${
                            value ? 'translate-x-5.5' : 'translate-x-0.5'
                          }`}
                        />
                      </button>
                    </div>
                  );
                }

                if (key === 'target_color' && typeof value === 'string') {
                  return (
                    <div key={key} className="py-3.5 space-y-2">
                      <div className="text-[13px] font-medium text-[#202124]">{label}</div>
                      <div className="grid grid-cols-3 rounded-full bg-[#F1F3F4] p-1 gap-1">
                        {COLOR_CHOICES.map((c) => {
                          const active = value === c.id;
                          return (
                            <button
                              key={c.id}
                              type="button"
                              onClick={() => updateParam(key, c.id)}
                              className={`flex items-center justify-center gap-1.5 rounded-full py-1.5 text-[13px] font-medium transition-colors ${
                                active
                                  ? 'bg-[#FFFFFF] text-[#202124] shadow-[0_1px_2px_rgba(60,64,67,0.12)]'
                                  : 'text-[#5F6368] hover:text-[#202124]'
                              }`}
                            >
                              <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: c.dot }} />
                              {c.label}色
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  );
                }

                if (typeof value === 'number') {
                  const min = spec?.min ?? 0;
                  const max = spec?.max ?? 100;
                  const step = spec?.step ?? 1;
                  const displayVal =
                    step < 0.01
                      ? value.toFixed(3)
                      : step < 1
                        ? value.toFixed(2)
                        : String(Math.round(value));
                  return (
                    <div key={key} className="py-3.5 space-y-2">
                      <div className="flex items-center justify-between gap-2 text-[13px]">
                        <span className="font-medium text-[#202124]">{label}</span>
                        <span className="tabular-nums font-semibold text-[#1A73E8] shrink-0">
                          {displayVal}
                          {spec?.unit ? ` ${spec.unit}` : ''}
                        </span>
                      </div>
                      <input
                        type="range"
                        min={min}
                        max={max}
                        step={step}
                        value={value}
                        style={filledTrackStyle(value, min, max)}
                        onChange={(e) => updateParam(key, Number(e.target.value))}
                        className="cockpit-slider w-full"
                      />
                    </div>
                  );
                }

                if (Array.isArray(value)) {
                  return (
                    <div key={key} className="py-3.5 space-y-1.5">
                      <label className="block text-[13px] font-medium text-[#202124]">{label}</label>
                      <input
                        type="text"
                        value={value.join(', ')}
                        onChange={(e) =>
                          updateParam(
                            key,
                            e.target.value
                              .split(',')
                              .map((s) => s.trim())
                              .filter(Boolean)
                          )
                        }
                        className="w-full rounded-xl border border-[#DADCE0] bg-[#FFFFFF] px-3 py-2 text-[13px] text-[#202124] focus:border-[#1A73E8] focus:outline-none"
                      />
                    </div>
                  );
                }

                return (
                  <div key={key} className="py-3.5 space-y-1.5">
                    <label className="block text-[13px] font-medium text-[#202124]">{label}</label>
                    <input
                      type="text"
                      value={String(value ?? '')}
                      onChange={(e) => updateParam(key, e.target.value)}
                      className="w-full rounded-xl border border-[#DADCE0] bg-[#FFFFFF] px-3 py-2 text-[13px] text-[#202124] focus:border-[#1A73E8] focus:outline-none"
                    />
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
