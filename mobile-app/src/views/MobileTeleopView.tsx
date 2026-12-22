import React, { useRef, useState } from 'react';
import { Play, Plus, Radio, RotateCcw, RotateCw, Trash2, Volume2 } from 'lucide-react';
import { CameraStage } from '../components/CameraStage';
import { robotClient, triggerHaptic } from '../engine/robotClient';
import {
  ARM_SERVOS,
  HOME_POSE,
  clampServo,
  filledTrack,
  type RobotState,
  type ServoId,
} from '../types';

interface MobileTeleopViewProps {
  state: RobotState;
  onNotify: (msg: string) => void;
}

const RGB_DOTS: Array<{ name: string; rgb: [number, number, number]; hex: string }> = [
  { name: '蓝', rgb: [26, 115, 232], hex: '#1A73E8' },
  { name: '绿', rgb: [24, 128, 56], hex: '#188038' },
  { name: '红', rgb: [217, 48, 37], hex: '#D93025' },
  { name: '黄', rgb: [245, 158, 11], hex: '#F59E0B' },
  { name: '关', rgb: [0, 0, 0], hex: '#FFFFFF' },
];

const ARM_PRESETS: Array<{ id: string; label: string; pose: Record<ServoId, number> }> = [
  { id: 'home', label: '复位', pose: { ...HOME_POSE } },
  { id: 'ready', label: '待命', pose: { '1': -20, '3': 40, '4': -45, '5': 40, '6': 0 } },
  { id: 'look', label: '俯视', pose: { '1': -30, '3': -55, '4': -25, '5': 45, '6': 0 } },
  { id: 'grip', label: '抓取', pose: { '1': 4, '3': -15, '4': 35, '5': -25, '6': 0 } },
];

export const MobileTeleopView: React.FC<MobileTeleopViewProps> = ({ state, onNotify }) => {
  const [subMode, setSubMode] = useState<'chassis' | 'arm'>('chassis');
  const [speed, setSpeed] = useState(65);
  const [activeRgb, setActiveRgb] = useState('#1A73E8');
  const [knob, setKnob] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const [keyframes, setKeyframes] = useState<Array<{ id: string; name: string; servos: Record<ServoId, number> }>>([
    { id: 'k1', name: 'KF 01', servos: { '1': -25, '3': 40, '4': -45, '5': 40, '6': 0 } },
    { id: 'k2', name: 'KF 02', servos: { '1': 4, '3': -10, '4': 30, '5': -20, '6': 0 } },
  ]);

  const svgRef = useRef<SVGSVGElement | null>(null);
  const ptrRef = useRef<number | null>(null);
  const emitTsRef = useRef<number>(0);

  const disabled = state.estop;
  const distPct = Math.max(0, Math.min(100, (state.ultrasonicCm / 120) * 100));

  const SIZE = 176;
  const CENTER = SIZE / 2;
  const MAX_R = 56;

  const updateStick = (clientX: number, clientY: number, force = false) => {
    const svg = svgRef.current;
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    const dx = ((clientX - rect.left) / rect.width) * SIZE - CENTER;
    const dy = ((clientY - rect.top) / rect.height) * SIZE - CENTER;
    const d = Math.min(Math.hypot(dx, dy), MAX_R);
    const a = Math.atan2(dy, dx);
    const cx = d * Math.cos(a);
    const cy = d * Math.sin(a);
    setKnob({ x: cx, y: cy });

    const now = performance.now();
    if (!force && now - emitTsRef.current < 55) return;
    emitTsRef.current = now;

    const nx = cx / MAX_R;
    const ny = cy / MAX_R;
    if (Math.hypot(nx, ny) < 0.08) {
      void robotClient.setChassis(0, 0, 0, 0);
      return;
    }
    void robotClient.setChassis(Number(nx.toFixed(2)), Number((-ny).toFixed(2)), 0, speed);
  };

  const onStickDown = (e: React.PointerEvent<SVGSVGElement>) => {
    if (disabled) return;
    e.preventDefault();
    triggerHaptic('light');
    ptrRef.current = e.pointerId;
    e.currentTarget.setPointerCapture(e.pointerId);
    setDragging(true);
    updateStick(e.clientX, e.clientY, true);
  };

  const onStickMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!dragging || ptrRef.current !== e.pointerId) return;
    updateStick(e.clientX, e.clientY, false);
  };

  const onStickUp = (e: React.PointerEvent<SVGSVGElement>) => {
    if (ptrRef.current !== e.pointerId) return;
    ptrRef.current = null;
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
    setDragging(false);
    setKnob({ x: 0, y: 0 });
    void robotClient.setChassis(0, 0, 0, 0);
  };

  const playKeyframes = async () => {
    if (disabled || keyframes.length === 0) return;
    triggerHaptic('medium');
    onNotify(`开始回放 ${keyframes.length} 帧机械臂动作`);
    for (const kf of keyframes) {
      if (robotClient.getState().estop) break;
      await robotClient.setArm(kf.servos, 600);
      await new Promise((r) => setTimeout(r, 750));
    }
  };

  return (
    <div className="space-y-3.5">
      {/* 16:10 Clean Camera Viewport matching Stitch mobile_teleop.png */}
      <CameraStage state={state} aspect="16/10" onNotify={onNotify} />

      {/* Compact Single-Line Sensor Strip matching Stitch mobile_teleop.png */}
      <div className="m3-card rounded-2xl px-3.5 py-2.5 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 min-w-0 flex-1 pr-1">
          <Radio className="h-4 w-4 text-[#5F6368] shrink-0" />
          <div className="flex-1 min-w-[56px]">
            <div className="text-[13px] font-semibold tabular-nums text-[#202124] leading-tight">
              {state.ultrasonicCm.toFixed(0)} cm
            </div>
            <div className="mt-1 h-1.5 w-full rounded-full bg-[#E0E3E7] overflow-hidden">
              <div
                className={`h-full rounded-full ${
                  state.ultrasonicCm < 20 ? 'bg-[#D93025]' : 'bg-[#1A73E8]'
                }`}
                style={{ width: `${distPct}%` }}
              />
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1.5 shrink-0 pl-1 border-l border-[#F1F3F4]">
          {RGB_DOTS.map((d) => {
            const active = activeRgb === d.hex;
            return (
              <button
                key={d.name}
                type="button"
                aria-label={`灯效 ${d.name}`}
                onClick={() => {
                  triggerHaptic('light');
                  setActiveRgb(d.hex);
                  void robotClient.setSonarRgb(d.rgb[0], d.rgb[1], d.rgb[2]);
                }}
                className={`h-5 w-5 rounded-full border transition-transform active:scale-90 ${
                  active ? 'ring-2 ring-[#1A73E8] ring-offset-1 border-transparent' : 'border-[#DADCE0]'
                }`}
                style={{ backgroundColor: d.hex }}
              />
            );
          })}
        </div>

        <button
          type="button"
          onClick={() => void robotClient.setBuzzer('beep')}
          className="flex items-center gap-1 rounded-full bg-[#F1F3F4] px-3 py-1.5 text-[12px] font-medium text-[#202124] active:scale-95 transition-transform shrink-0"
        >
          <Volume2 className="h-3.5 w-3.5 text-[#5F6368]" />
          <span>Beep</span>
        </button>
      </div>

      {/* Thumb-Zone Control Card matching Stitch mobile_teleop.png */}
      <div className="m3-card rounded-3xl p-4 space-y-4">
        {/* 2-Option Segmented Toggle: 麦轮底盘 | 5轴机械臂 */}
        <div className="grid grid-cols-2 rounded-full bg-[#F1F3F4] p-1">
          <button
            type="button"
            onClick={() => {
              triggerHaptic('light');
              setSubMode('chassis');
            }}
            className={`rounded-full py-2.5 text-[14px] font-semibold transition-colors ${
              subMode === 'chassis'
                ? 'bg-[#FFFFFF] text-[#202124] shadow-[0_1px_3px_rgba(60,64,67,0.14)]'
                : 'text-[#5F6368]'
            }`}
          >
            麦轮底盘
          </button>
          <button
            type="button"
            onClick={() => {
              triggerHaptic('light');
              setSubMode('arm');
            }}
            className={`rounded-full py-2.5 text-[14px] font-semibold transition-colors ${
              subMode === 'arm'
                ? 'bg-[#FFFFFF] text-[#202124] shadow-[0_1px_3px_rgba(60,64,67,0.14)]'
                : 'text-[#5F6368]'
            }`}
          >
            5轴机械臂
          </button>
        </div>

        {subMode === 'chassis' ? (
          <div className="space-y-3 pt-0.5">
            {/* Compact Live Motion & 4-Wheel Motor Feedback Strip */}
            <div className="flex items-center justify-between rounded-xl bg-[#F8F9FA] px-3 py-1.5 text-[11px] tabular-nums">
              <span className="font-medium text-[#1A73E8]">
                {state.motors.every((m) => m === 0)
                  ? '底盘待机'
                  : knob.x !== 0 || knob.y !== 0
                    ? `全向移动 · ${speed}%`
                    : state.motors[0] < 0
                      ? `原地左旋 · ${speed}%`
                      : `原地右旋 · ${speed}%`}
              </span>
              <div className="flex items-center gap-1.5 font-mono text-[#5F6368]">
                {state.motors.map((m, idx) => (
                  <span
                    key={idx}
                    className={`rounded px-1 py-0.5 ${
                      m !== 0 ? 'bg-[#E8F0FE] text-[#1A73E8] font-semibold' : 'bg-[#FFFFFF] text-[#80868B]'
                    }`}
                  >
                    M{idx + 1}:{m}
                  </span>
                ))}
              </div>
            </div>

            {/* Joystick flanked by circular 左旋 / 右旋 buttons */}
            <div className="flex items-center justify-between gap-2 px-1">
              <button
                type="button"
                disabled={disabled}
                onPointerDown={(e) => {
                  if (disabled) return;
                  e.preventDefault();
                  e.currentTarget.setPointerCapture(e.pointerId);
                  triggerHaptic('light');
                  void robotClient.setChassis(0, 0, -1, speed);
                }}
                onPointerUp={(e) => {
                  if (e.currentTarget.hasPointerCapture(e.pointerId)) {
                    e.currentTarget.releasePointerCapture(e.pointerId);
                  }
                  void robotClient.setChassis(0, 0, 0, 0);
                }}
                onPointerCancel={() => void robotClient.setChassis(0, 0, 0, 0)}
                className="touch-none select-none flex h-16 w-16 flex-col items-center justify-center gap-0.5 rounded-full bg-[#F1F3F4] text-[#202124] active:bg-[#E8F0FE] active:text-[#1A73E8] active:scale-95 transition-transform disabled:opacity-45 shrink-0"
              >
                <RotateCcw className="h-4 w-4" />
                <span className="text-[12px] font-medium">左旋</span>
              </button>

              <svg
                ref={svgRef}
                width={SIZE}
                height={SIZE}
                viewBox={`0 0 ${SIZE} ${SIZE}`}
                onPointerDown={onStickDown}
                onPointerMove={onStickMove}
                onPointerUp={onStickUp}
                onPointerCancel={onStickUp}
                className={`touch-none select-none shrink-0 ${disabled ? 'opacity-45' : ''}`}
                aria-label="全向麦轮摇杆"
              >
                <defs>
                  <filter id="mob-puck-sh" x="-30%" y="-30%" width="160%" height="160%">
                    <feDropShadow dx="0" dy="3" stdDeviation="4" floodColor="#1A73E8" floodOpacity="0.3" />
                  </filter>
                </defs>
                <circle cx={CENTER} cy={CENTER} r={82} fill="#F1F3F4" stroke="#E0E3E7" strokeWidth="1" />
                <circle cx={CENTER} cy={CENTER} r={52} fill="none" stroke="#DADCE0" strokeWidth="1" strokeDasharray="3 3" />
                <circle cx={CENTER} cy={CENTER} r={26} fill="none" stroke="#E0E3E7" strokeWidth="1" />
                {(knob.x !== 0 || knob.y !== 0) && (
                  <line
                    x1={CENTER}
                    y1={CENTER}
                    x2={CENTER + knob.x}
                    y2={CENTER + knob.y}
                    stroke="#1A73E8"
                    strokeWidth="2.5"
                    strokeLinecap="round"
                    opacity="0.55"
                  />
                )}
                <g transform={`translate(${CENTER + knob.x}, ${CENTER + knob.y})`} filter="url(#mob-puck-sh)">
                  <circle r={dragging ? 27 : 25} fill="#1A73E8" stroke="#FFFFFF" strokeWidth="3.5" />
                  <circle r="5" fill="#FFFFFF" />
                </g>
              </svg>

              <button
                type="button"
                disabled={disabled}
                onPointerDown={(e) => {
                  if (disabled) return;
                  e.preventDefault();
                  e.currentTarget.setPointerCapture(e.pointerId);
                  triggerHaptic('light');
                  void robotClient.setChassis(0, 0, 1, speed);
                }}
                onPointerUp={(e) => {
                  if (e.currentTarget.hasPointerCapture(e.pointerId)) {
                    e.currentTarget.releasePointerCapture(e.pointerId);
                  }
                  void robotClient.setChassis(0, 0, 0, 0);
                }}
                onPointerCancel={() => void robotClient.setChassis(0, 0, 0, 0)}
                className="touch-none select-none flex h-16 w-16 flex-col items-center justify-center gap-0.5 rounded-full bg-[#F1F3F4] text-[#202124] active:bg-[#E8F0FE] active:text-[#1A73E8] active:scale-95 transition-transform disabled:opacity-45 shrink-0"
              >
                <RotateCw className="h-4 w-4" />
                <span className="text-[12px] font-medium">右旋</span>
              </button>
            </div>

            {/* Bottom Speed Slider */}
            <div className="space-y-2 pt-1">
              <div className="flex items-center justify-between text-[13px]">
                <span className="font-medium text-[#5F6368]">底盘速度</span>
                <span className="font-semibold tabular-nums text-[#1A73E8]">{speed}%</span>
              </div>
              <input
                type="range"
                min={20}
                max={100}
                step={5}
                value={speed}
                style={filledTrack(speed, 20, 100)}
                onChange={(e) => setSpeed(Number(e.target.value))}
                className="m3-slider w-full"
              />
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            {/* 4 Quick Poses */}
            <div className="grid grid-cols-4 gap-1.5 rounded-full bg-[#F1F3F4] p-1">
              {ARM_PRESETS.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  disabled={disabled}
                  onClick={() => {
                    triggerHaptic('light');
                    if (p.id === 'home') void robotClient.homeArm();
                    else void robotClient.setArm(p.pose, 650);
                  }}
                  className="rounded-full py-1.5 text-[12px] font-medium text-[#202124] bg-[#FFFFFF]/80 active:bg-[#E8F0FE] active:text-[#1A73E8]"
                >
                  {p.label}
                </button>
              ))}
            </div>

            {/* 5 Clamped Servo Sliders */}
            <div className="space-y-3.5">
              {ARM_SERVOS.map((s) => {
                const val = state.servos[s.id] ?? s.home;
                return (
                  <div key={s.id} className="space-y-1.5">
                    <div className="flex items-center justify-between text-[13px]">
                      <span className="font-medium text-[#202124]">{s.label}</span>
                      <span className="tabular-nums font-semibold text-[#1A73E8]">
                        {val > 0 ? `+${val}°` : `${val}°`}
                      </span>
                    </div>
                    <input
                      type="range"
                      min={s.min}
                      max={s.max}
                      step={1}
                      disabled={disabled}
                      value={val}
                      style={filledTrack(val, s.min, s.max)}
                      onChange={(e) =>
                        void robotClient.setArm({ [s.id]: clampServo(s.id, Number(e.target.value)) }, 90)
                      }
                      className="m3-slider w-full disabled:opacity-45"
                    />
                  </div>
                );
              })}
            </div>

            {/* Compact Keyframe Sequencer */}
            <div className="pt-3 border-t border-[#E0E3E7] space-y-2.5">
              <div className="flex flex-wrap gap-1.5">
                {keyframes.map((kf) => (
                  <span
                    key={kf.id}
                    className="inline-flex items-center gap-1 rounded-full bg-[#F1F3F4] px-2.5 py-1 text-[11px] tabular-nums text-[#202124]"
                  >
                    {kf.name} · {kf.servos['3']}/{kf.servos['6']}°
                    <button
                      type="button"
                      onClick={() => setKeyframes((prev) => prev.filter((x) => x.id !== kf.id))}
                      aria-label="删除"
                      className="text-[#80868B]"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </span>
                ))}
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                <button
                  type="button"
                  disabled={disabled}
                  onClick={() => {
                    triggerHaptic('light');
                    setKeyframes((prev) => [
                      ...prev,
                      { id: `k-${Date.now()}`, name: `KF 0${prev.length + 1}`, servos: { ...state.servos } },
                    ]);
                    onNotify('已采集当前姿态');
                  }}
                  className="flex items-center justify-center gap-1.5 rounded-full bg-[#F1F3F4] py-2.5 text-[13px] font-medium text-[#202124] active:scale-95 transition-transform"
                >
                  <Plus className="h-4 w-4" />
                  采集姿态
                </button>
                <button
                  type="button"
                  disabled={disabled || keyframes.length === 0}
                  onClick={() => void playKeyframes()}
                  className="flex items-center justify-center gap-1.5 rounded-full bg-[#1A73E8] py-2.5 text-[13px] font-medium text-white active:scale-95 transition-transform disabled:opacity-45"
                >
                  <Play className="h-3.5 w-3.5" />
                  回放序列
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
