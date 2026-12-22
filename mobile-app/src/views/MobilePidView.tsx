import React, { useEffect, useRef, useState } from 'react';
import { Play, RotateCcw, Square } from 'lucide-react';
import { CameraStage } from '../components/CameraStage';
import { BUILTIN_MOBILE_MISSIONS, robotClient, triggerHaptic } from '../engine/robotClient';
import { filledTrack, type PidSample, type RobotState } from '../types';

interface MobilePidViewProps {
  state: RobotState;
  pidSamples: PidSample[];
  onNotify: (msg: string) => void;
}

const MISSION_TABS = [
  { id: 'anti_jitter_pid_tracker', label: '防抖 PID' },
  { id: 'rl_self_grasper', label: 'RL 抓取' },
  { id: 'autonomous_guardian_patrol', label: '巡检' },
  { id: 'radar_sentinel_sentry', label: '雷达' },
  { id: 'smart_color_warehouse', label: '分拣' },
];

export const MobilePidView: React.FC<MobilePidViewProps> = ({
  state,
  pidSamples,
  onNotify,
}) => {
  const [selectedId, setSelectedId] = useState('anti_jitter_pid_tracker');
  const [paramsMap, setParamsMap] = useState<Record<string, Record<string, unknown>>>(() => {
    const map: Record<string, Record<string, unknown>> = {};
    for (const m of BUILTIN_MOBILE_MISSIONS) map[m.id] = { ...m.default_params };
    return map;
  });
  const timerRef = useRef<number | null>(null);

  const mission = BUILTIN_MOBILE_MISSIONS.find((m) => m.id === selectedId) ?? BUILTIN_MOBILE_MISSIONS[0];
  const params = paramsMap[mission.id] ?? mission.default_params;
  const isRunning = state.activeProgram === mission.id;
  const isPid = mission.id === 'anti_jitter_pid_tracker';
  const isRl = mission.id === 'rl_self_grasper';
  const mt = state.missionTelemetry;

  useEffect(() => {
    return () => {
      if (timerRef.current) window.clearTimeout(timerRef.current);
    };
  }, []);

  const updateParam = (key: string, val: unknown) => {
    const merged = { ...params, [key]: val };
    setParamsMap((prev) => ({ ...prev, [mission.id]: merged }));
    if (isRunning) {
      if (timerRef.current) window.clearTimeout(timerRef.current);
      timerRef.current = window.setTimeout(() => {
        void robotClient.updateProgramParams(merged);
      }, 55);
    }
  };

  const toggleRun = async () => {
    try {
      if (isRunning) {
        await robotClient.stopProgram();
        onNotify('任务已停止');
      } else {
        await robotClient.startProgram(mission.id, params);
        onNotify(`已启动：${mission.name}`);
      }
    } catch (err) {
      onNotify((err as Error).message);
    }
  };

  // Build SVG waveform paths (matching Stitch mobile_pid.png)
  const w = 340;
  const h = 112;
  const midY = h / 2;
  const maxE = 90;
  const yOf = (v: number) => midY - (Math.max(-maxE, Math.min(maxE, v)) / maxE) * (h / 2 - 10);
  const dbIn = Number(params.deadband_in_px ?? 12);
  const dbOut = Number(params.deadband_out_px ?? 22);
  const dbH = (Math.min(maxE, dbIn) / maxE) * (h / 2 - 10);

  const pathFor = (key: 'raw' | 'filtered') => {
    if (pidSamples.length < 2) return '';
    return pidSamples
      .map((s, idx) => `${idx === 0 ? 'M' : 'L'} ${((idx / (pidSamples.length - 1)) * w).toFixed(1)} ${yOf(s[key]).toFixed(1)}`)
      .join(' ');
  };

  const radarRaw = Array.isArray(mt.radar_points) ? (mt.radar_points as Array<{ angle_deg: number; distance_cm: number }>) : [];
  const rlRewards = Array.isArray(mt.reward_history) ? (mt.reward_history as number[]) : [];

  return (
    <div className="space-y-3.5">
      {/* 5-Chip Mission Selector Row — fits cleanly in 1 row on 390px with zero clipping */}
      <div className="grid grid-cols-5 gap-1">
        {MISSION_TABS.map((tab) => {
          const active = selectedId === tab.id;
          const run = state.activeProgram === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => {
                triggerHaptic('light');
                setSelectedId(tab.id);
              }}
              className={`flex items-center justify-center gap-1 whitespace-nowrap rounded-full px-1.5 py-2 text-[12px] font-medium transition-colors ${
                active
                  ? 'bg-[#E8F0FE] text-[#1A73E8]'
                  : 'bg-[#FFFFFF] border border-[#E0E3E7] text-[#5F6368]'
              }`}
            >
              <span>{tab.label}</span>
              {run && <span className="h-1.5 w-1.5 rounded-full bg-[#188038] animate-g-breathe shrink-0" />}
            </button>
          );
        })}
      </div>

      {/* Mission Status + Primary Start/Stop Action Bar */}
      <div className="m3-card rounded-2xl px-3.5 py-2.5 flex items-center justify-between gap-2.5">
        <div className="min-w-0 flex-1">
          <div className="text-[14px] font-semibold text-[#202124] truncate">{mission.name}</div>
          <div className="text-[11px] text-[#5F6368] truncate">
            {isRunning ? `运行中 · ${String(mt.phase ?? '实时闭环')}` : mission.description}
          </div>
        </div>

        <button
          type="button"
          disabled={state.estop}
          onClick={() => void toggleRun()}
          className={`flex items-center gap-1.5 rounded-full px-4 py-2 text-[13px] font-medium text-white shrink-0 active:scale-95 transition-transform disabled:opacity-45 ${
            isRunning ? 'bg-[#D93025]' : 'bg-[#1A73E8]'
          }`}
        >
          {isRunning ? <Square className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
          <span>{isRunning ? '停止' : '启动'}</span>
        </button>
      </div>

      {/* 16:9 Live Camera with Deadband Reticle & Floating Lock Badge */}
      <CameraStage
        state={state}
        aspect="16/9"
        showDeadbandReticle={isPid}
        deadbandInPx={dbIn}
        deadbandOutPx={dbOut}
        statusBadge={
          isPid && isRunning
            ? mt.locked
              ? { label: '死区锁定', tone: 'green' }
              : { label: '平滑追踪', tone: 'blue' }
            : isRl && isRunning
              ? {
                  label:
                    mt.last_outcome === 'grasp_success'
                      ? `EP#${Number(mt.episode ?? 0)} 抓到了!`
                      : `EP#${Number(mt.episode ?? 0)} · ${String(mt.phase ?? '学习中')}`,
                  tone: mt.last_outcome === 'grasp_success' ? 'green' : 'blue',
                }
              : undefined
        }
        onNotify={onNotify}
      />

      {/* Telemetry Card: Error Stability Waveform OR RL Q-Learning Stats OR 180° Radar */}
      <div className="m3-card rounded-2xl p-4 space-y-2.5">
        {isPid ? (
          <>
            <div className="flex items-center justify-between gap-2">
              <span className="text-[15px] font-semibold text-[#202124]">误差稳定性</span>
              <div className="flex items-center gap-1.5 text-[12px] tabular-nums">
                <span className="rounded-full bg-[#F1F3F4] px-2.5 py-0.5 text-[#5F6368]">
                  原始 {Number(mt.raw_rms_px ?? 0).toFixed(1)}px
                </span>
                <span className="rounded-full bg-[#E8F0FE] px-2.5 py-0.5 font-medium text-[#1A73E8]">
                  滤波 {Number(mt.filtered_rms_px ?? 0).toFixed(1)}px
                </span>
              </div>
            </div>

            <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-28">
              <rect x={0} y={midY - dbH} width={w} height={dbH * 2} rx={6} fill="#E8F0FE" opacity="0.7" />
              <line x1={0} y1={midY} x2={w} y2={midY} stroke="#DADCE0" strokeWidth="1" strokeDasharray="3 3" />
              {pidSamples.length < 2 ? (
                <g>
                  <rect x={28} y={midY - 12} width={w - 56} height={24} rx={12} fill="#FFFFFF" opacity="0.92" />
                  <text x={w / 2} y={midY + 4} textAnchor="middle" fill="#5F6368" fontSize="11">
                    点击「启动」观察原始抖动与 EMA 滤波收敛曲线
                  </text>
                </g>
              ) : (
                <>
                  <path d={pathFor('raw')} fill="none" stroke="#9AA0A6" strokeWidth="1.3" />
                  <path d={pathFor('filtered')} fill="none" stroke="#1A73E8" strokeWidth="2.4" strokeLinecap="round" />
                </>
              )}
            </svg>

            <div className="flex items-center justify-between text-[11px] text-[#80868B] tabular-nums">
              <span>-6.0s</span>
              <span>死区 ±{dbIn}px</span>
              <span>实时</span>
            </div>
          </>
        ) : isRl ? (
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-[15px] font-semibold text-[#202124]">Q-Learning 自学进度</span>
              <span className="rounded-full bg-[#E8F0FE] px-2.5 py-0.5 text-[12px] font-medium text-[#1A73E8] tabular-nums">
                最佳 Q = {Number(mt.best_q ?? 0).toFixed(2)}
              </span>
            </div>

            <div className="grid grid-cols-4 gap-2 text-center tabular-nums">
              <div className="rounded-xl bg-[#F8F9FA] py-2">
                <div className="text-[15px] font-semibold text-[#202124]">{Number(mt.episode ?? 0)}</div>
                <div className="text-[11px] text-[#5F6368]">训练轮数</div>
              </div>
              <div className="rounded-xl bg-[#E6F4EA] py-2">
                <div className="text-[15px] font-semibold text-[#137333]">
                  {Number(mt.success_rate_pct ?? 0).toFixed(0)}%
                </div>
                <div className="text-[11px] text-[#137333]">抓取胜率</div>
              </div>
              <div className="rounded-xl bg-[#F8F9FA] py-2">
                <div className="text-[15px] font-semibold text-[#1A73E8]">
                  {Number(mt.epsilon ?? params.epsilon ?? 0.6).toFixed(2)}
                </div>
                <div className="text-[11px] text-[#5F6368]">探索率 ε</div>
              </div>
              <div className="rounded-xl bg-[#F8F9FA] py-2">
                <div className="text-[15px] font-semibold text-[#202124]">
                  {Number(mt.last_reward ?? 0) >= 0 ? `+${Number(mt.last_reward ?? 0).toFixed(1)}` : Number(mt.last_reward ?? 0).toFixed(1)}
                </div>
                <div className="text-[11px] text-[#5F6368]">上次奖励</div>
              </div>
            </div>

            {rlRewards.length > 0 ? (
              <div className="flex items-end gap-1 h-12 pt-1">
                {rlRewards.map((r, i) => {
                  const color = r >= 8 ? '#188038' : r > 0 ? '#F59E0B' : '#D93025';
                  const pct = r >= 8 ? 100 : r > 0 ? 50 : 22;
                  return (
                    <div key={i} className="flex-1 flex flex-col items-center justify-end h-full">
                      <div
                        className="w-full rounded-t-md transition-all"
                        style={{ height: `${pct}%`, backgroundColor: color }}
                      />
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="text-[12px] text-[#5F6368] leading-relaxed">
                把色块放在机械臂前方桌面上，点击「启动」让它通过视觉奖励（+10 夹起 / +2.5 碰到 / -1.5 未中）自己摸索抓取动作，约 10–20 轮后自动收敛并记住经验。
              </p>
            )}
          </div>
        ) : (
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-[15px] font-semibold text-[#202124]">
                {mission.id === 'radar_sentinel_sentry' ? '180° 超声波雷达' : mission.name}
              </span>
              <span className="text-[12px] text-[#1A73E8] tabular-nums">
                {String(mt.phase ?? (isRunning ? '运行中' : '待机'))}
              </span>
            </div>
            {mission.id === 'radar_sentinel_sentry' ? (
              <svg viewBox="0 0 300 165" className="w-full max-w-[320px] mx-auto block">
                <path d="M 20 148 A 130 130 0 0 1 280 148 Z" fill="#F8F9FA" stroke="#E0E3E7" />
                {[45, 90, 130].map((r) => (
                  <path key={r} d={`M ${150 - r} 148 A ${r} ${r} 0 0 1 ${150 + r} 148`} fill="none" stroke="#E0E3E7" />
                ))}
                {radarRaw.map((pt, i) => {
                  const rad = ((90 - pt.angle_deg) * Math.PI) / 180;
                  const r = (Math.min(120, pt.distance_cm) / 120) * 130;
                  const x = 150 + r * Math.cos(rad);
                  const y = 148 - r * Math.sin(rad);
                  return <circle key={i} cx={x} cy={y} r="3.5" fill={pt.distance_cm < 45 ? '#D93025' : '#1A73E8'} />;
                })}
                <circle cx="150" cy="148" r="4.5" fill="#1A73E8" />
              </svg>
            ) : (
              <p className="text-[13px] text-[#5F6368] leading-relaxed">{mission.description}</p>
            )}
          </div>
        )}
      </div>

      {/* Live Hot-Tuning Sliders Card matching Stitch mobile_pid.png */}
      <div className="m3-card rounded-2xl p-4">
        <div className="flex items-center justify-between pb-3 border-b border-[#E0E3E7]">
          <span className="text-[15px] font-semibold text-[#202124]">实时热调参</span>
          <div className="flex items-center gap-2">
            <span className="text-[12px] text-[#1A73E8] font-medium">
              {isRunning ? '实时生效' : '就绪'}
            </span>
            <button
              type="button"
              aria-label="重置参数"
              onClick={() => {
                triggerHaptic('light');
                setParamsMap((prev) => ({ ...prev, [mission.id]: { ...mission.default_params } }));
                if (isRunning) void robotClient.updateProgramParams({ ...mission.default_params });
                onNotify('已恢复推荐参数');
              }}
              className="rounded-full p-1 text-[#5F6368]"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        <div className="divide-y divide-[#F1F3F4]">
          {isPid ? (
            <>
              <SliderRow label="Kp 比例增益" value={Number(params.kp ?? 0.055)} min={0.005} max={0.25} step={0.005} fmt={(v) => v.toFixed(3)} onChange={(v) => updateParam('kp', v)} />
              <SliderRow label="Kd 微分阻尼" value={Number(params.kd ?? 0.012)} min={0} max={0.1} step={0.002} fmt={(v) => v.toFixed(3)} onChange={(v) => updateParam('kd', v)} />
              <SliderRow label="EMA 滤波 α" value={Number(params.ema_alpha ?? 0.35)} min={0.05} max={1.0} step={0.05} fmt={(v) => v.toFixed(2)} onChange={(v) => updateParam('ema_alpha', v)} />
              <SliderRow label="锁入死区" value={dbIn} min={2} max={45} step={1} fmt={(v) => `${v}/${dbOut}px`} onChange={(v) => { updateParam('deadband_in_px', v); if (dbOut <= v + 4) updateParam('deadband_out_px', v + 10); }} />
              <SliderRow label="步长限幅" value={Number(params.max_step_deg ?? 2.0)} min={0.5} max={10} step={0.5} fmt={(v) => `${v.toFixed(1)}°`} onChange={(v) => updateParam('max_step_deg', v)} />
              <SliderRow label="平滑插值" value={Number(params.servo_duration_ms ?? 65)} min={30} max={150} step={5} fmt={(v) => `${Math.round(v)}ms`} onChange={(v) => updateParam('servo_duration_ms', v)} />

              <div className="flex items-center justify-between py-3.5">
                <div>
                  <div className="text-[14px] font-medium text-[#202124]">麦轮跟随</div>
                  <div className="text-[12px] text-[#5F6368]">云台偏转超限自动联动底盘</div>
                </div>
                <button
                  type="button"
                  role="switch"
                  aria-checked={Boolean(params.enable_wheel)}
                  onClick={() => {
                    triggerHaptic('light');
                    updateParam('enable_wheel', !params.enable_wheel);
                  }}
                  className={`relative inline-flex h-7 w-12 rounded-full transition-colors ${
                    params.enable_wheel ? 'bg-[#1A73E8]' : 'bg-[#DADCE0]'
                  }`}
                >
                  <span
                    className={`inline-block h-6 w-6 rounded-full bg-white shadow transition-transform mt-0.5 ${
                      params.enable_wheel ? 'translate-x-[22px]' : 'translate-x-0.5'
                    }`}
                  />
                </button>
              </div>
              {Boolean(params.enable_wheel) && (
                <SliderRow label="起转占空比补偿" value={Number(params.min_motor_duty ?? 32)} min={20} max={60} step={2} fmt={(v) => `${Math.round(v)}%`} onChange={(v) => updateParam('min_motor_duty', v)} />
              )}
            </>
          ) : isRl ? (
            <>
              <div className="py-3 flex items-center justify-between">
                <span className="text-[14px] font-medium text-[#202124]">抓取目标颜色</span>
                <div className="flex items-center gap-1.5">
                  {[
                    { id: 'red', label: '红', hex: '#D93025' },
                    { id: 'green', label: '绿', hex: '#188038' },
                    { id: 'blue', label: '蓝', hex: '#1A73E8' },
                  ].map((c) => {
                    const active = String(params.target_color ?? 'red') === c.id;
                    return (
                      <button
                        key={c.id}
                        type="button"
                        onClick={() => {
                          triggerHaptic('light');
                          updateParam('target_color', c.id);
                        }}
                        className={`rounded-full px-3 py-1 text-[12px] font-medium border ${
                          active ? 'text-white border-transparent' : 'bg-[#F8F9FA] text-[#5F6368] border-[#E0E3E7]'
                        }`}
                        style={active ? { backgroundColor: c.hex } : undefined}
                      >
                        {c.label}
                      </button>
                    );
                  })}
                </div>
              </div>
              <SliderRow label="学习率 α (Q 更新步长)" value={Number(params.learning_rate ?? 0.45)} min={0.1} max={0.9} step={0.05} fmt={(v) => v.toFixed(2)} onChange={(v) => updateParam('learning_rate', v)} />
              <SliderRow label="探索率 ε (随机试探概率)" value={Number(params.epsilon ?? 0.6)} min={0.05} max={0.95} step={0.05} fmt={(v) => v.toFixed(2)} onChange={(v) => updateParam('epsilon', v)} />
              <div className="pt-3 flex items-center justify-between">
                <div>
                  <div className="text-[14px] font-medium text-[#202124]">清空已学经验</div>
                  <div className="text-[11px] text-[#5F6368]">重置 Q-Table，从零开始重新摸索</div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    triggerHaptic('medium');
                    updateParam('reset_qtable', true);
                    window.setTimeout(() => updateParam('reset_qtable', false), 350);
                    onNotify('已发送清空 Q-Table 指令');
                  }}
                  className="rounded-full bg-[#FCE8E6] px-3.5 py-1.5 text-[12px] font-medium text-[#D93025] active:scale-95 transition-transform"
                >
                  重置 Q 表
                </button>
              </div>
            </>
          ) : (
            Object.entries(params)
              .filter(([, v]) => typeof v === 'number')
              .map(([k, v]) => (
                <SliderRow
                  key={k}
                  label={k}
                  value={Number(v)}
                  min={k.includes('battery') ? 6.0 : 5}
                  max={k.includes('battery') ? 8.4 : 100}
                  step={k.includes('battery') ? 0.1 : 1}
                  fmt={(val) => (k.includes('battery') ? `${val.toFixed(1)}V` : String(Math.round(val)))}
                  onChange={(val) => updateParam(k, val)}
                />
              ))
          )}
        </div>
      </div>
    </div>
  );
};

const SliderRow: React.FC<{
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  fmt: (v: number) => string;
  onChange: (v: number) => void;
}> = ({ label, value, min, max, step, fmt, onChange }) => (
  <div className="py-3.5 space-y-2.5">
    <div className="flex items-center justify-between text-[14px]">
      <span className="font-medium text-[#202124]">{label}</span>
      <span className="tabular-nums font-semibold text-[#202124]">{fmt(value)}</span>
    </div>
    <input
      type="range"
      min={min}
      max={max}
      step={step}
      value={value}
      style={filledTrack(value, min, max)}
      onChange={(e) => onChange(Number(e.target.value))}
      className="m3-slider w-full"
    />
  </div>
);
