import React, { useEffect, useRef, useState } from 'react';
import { Play, Plus, Square, Trash2 } from 'lucide-react';
import { api } from '../api/client';
import {
  ARM_SERVOS,
  HOME_POSE,
  clampServoAngle,
  type ArmKeyframe,
  type ServoId,
} from '../types';

interface ArmControlPanelProps {
  servos: Record<string, number>;
  disabled?: boolean;
  onNotify: (msg: string, level?: 'info' | 'success' | 'warn' | 'error') => void;
}

const ARM_PRESETS: Array<{
  id: string;
  label: string;
  pose: Record<ServoId, number>;
}> = [
  { id: 'home', label: '复位 Home', pose: { ...HOME_POSE } },
  { id: 'ready', label: '待命', pose: { '1': -20, '3': 40, '4': -45, '5': 40, '6': 0 } },
  { id: 'look_down', label: '俯视', pose: { '1': -30, '3': -55, '4': -25, '5': 45, '6': 0 } },
  { id: 'grip', label: '抓取', pose: { '1': 4, '3': -15, '4': 35, '5': -25, '6': 0 } },
];

function filledTrackStyle(val: number, min: number, max: number): React.CSSProperties {
  const pct = Math.max(0, Math.min(100, ((val - min) / Math.max(1, max - min)) * 100));
  return {
    background: `linear-gradient(to right, #1A73E8 0%, #1A73E8 ${pct}%, #E0E3E7 ${pct}%, #E0E3E7 100%)`,
    height: '5px',
    borderRadius: '9999px',
  };
}

export const ArmControlPanel: React.FC<ArmControlPanelProps> = ({
  servos,
  disabled = false,
  onNotify,
}) => {
  const [localAngles, setLocalAngles] = useState<Record<ServoId, number>>({ ...HOME_POSE });
  const [activePreset, setActivePreset] = useState<string>('home');
  const [durationMs] = useState(250);
  const [keyframes, setKeyframes] = useState<ArmKeyframe[]>([
    { id: 'kf-1', name: 'KF 01', duration_ms: 600, hold_ms: 300, servos: { '1': -25, '3': 40, '4': -45, '5': 40, '6': 0 } },
    { id: 'kf-2', name: 'KF 02', duration_ms: 700, hold_ms: 350, servos: { '1': 4, '3': -10, '4': 30, '5': -20, '6': 0 } },
  ]);
  const [playingSeq, setPlayingSeq] = useState(false);

  const draggingIdRef = useRef<ServoId | null>(null);
  const lastSendRef = useRef<number>(0);

  useEffect(() => {
    setLocalAngles((prev) => {
      const next = { ...prev };
      for (const spec of ARM_SERVOS) {
        if (draggingIdRef.current === spec.id) continue;
        const val = servos[spec.id];
        if (typeof val === 'number' && Number.isFinite(val)) {
          next[spec.id] = clampServoAngle(spec.id, val);
        }
      }
      return next;
    });
  }, [servos]);

  const sendServoUpdate = async (target: Record<string, number>, dur = durationMs) => {
    try {
      await api.teleopArm({ duration_ms: dur, servos: target });
    } catch (err) {
      onNotify(`舵机指令失败: ${(err as Error).message}`, 'error');
    }
  };

  const handleSliderChange = (id: ServoId, rawVal: number) => {
    setActivePreset('');
    const clamped = clampServoAngle(id, rawVal);
    setLocalAngles((prev) => ({ ...prev, [id]: clamped }));
    const now = performance.now();
    if (now - lastSendRef.current >= 55) {
      lastSendRef.current = now;
      void sendServoUpdate({ [id]: clamped }, Math.min(durationMs, 120));
    }
  };

  const handleSliderCommit = (id: ServoId, rawVal: number) => {
    draggingIdRef.current = null;
    const clamped = clampServoAngle(id, rawVal);
    setLocalAngles((prev) => ({ ...prev, [id]: clamped }));
    void sendServoUpdate({ [id]: clamped }, Math.max(80, durationMs));
  };

  const handlePreset = async (preset: (typeof ARM_PRESETS)[number]) => {
    setActivePreset(preset.id);
    setLocalAngles({ ...preset.pose });
    try {
      if (preset.id === 'home') {
        await api.teleopArmHome();
        onNotify('机械臂已复位至 Home 姿态', 'success');
      } else {
        await api.teleopArm({ duration_ms: 650, servos: preset.pose });
        onNotify(`已切换姿态：${preset.label}`, 'info');
      }
    } catch (err) {
      onNotify(`姿态切换失败: ${(err as Error).message}`, 'error');
    }
  };

  const captureKeyframe = () => {
    setKeyframes((prev) => [
      ...prev,
      {
        id: `kf-${Date.now()}`,
        name: `KF ${String(prev.length + 1).padStart(2, '0')}`,
        duration_ms: 650,
        hold_ms: 300,
        servos: { ...localAngles },
      },
    ]);
    onNotify('已采集当前 5 轴姿态为关键帧', 'success');
  };

  const playSequence = async () => {
    if (keyframes.length === 0) return;
    setPlayingSeq(true);
    try {
      await api.teleopArmSequence({
        keyframes: keyframes.map((k) => ({
          duration_ms: k.duration_ms,
          hold_ms: k.hold_ms,
          servos: k.servos,
        })),
        loop: false,
      });
      onNotify(`开始回放 ${keyframes.length} 帧动作序列`, 'success');
      window.setTimeout(() => setPlayingSeq(false), keyframes.length * 1000);
    } catch (err) {
      setPlayingSeq(false);
      onNotify(`序列播放失败: ${(err as Error).message}`, 'error');
    }
  };

  const stopSequence = async () => {
    try {
      await api.teleopArmSequenceStop();
      setPlayingSeq(false);
      onNotify('已停止动作序列', 'info');
    } catch (err) {
      onNotify(`停止序列失败: ${(err as Error).message}`, 'error');
    }
  };

  return (
    <div className="g-surface rounded-2xl p-6 space-y-6">
      {/* Header matching Stitch teleop.png */}
      <div className="flex items-baseline justify-between">
        <h2 className="text-[16px] font-semibold text-[#202124]">5-DOF 机械臂控制</h2>
        <span className="text-[12px] tabular-nums text-[#5F6368]">PWM · 限位保护</span>
      </div>

      {/* 5 Clean Google-Blue Filled Sliders */}
      <div className="space-y-4">
        {ARM_SERVOS.map((spec) => {
          const val = localAngles[spec.id] ?? spec.home;
          return (
            <div key={spec.id} className="space-y-2">
              <div className="flex items-center justify-between text-[13px]">
                <span className="font-medium text-[#202124]">
                  ID{spec.numId} {spec.labelZh}
                </span>
                <span className="tabular-nums font-semibold text-[#1A73E8]">
                  {val > 0 ? `+${val}°` : `${val}°`}
                </span>
              </div>
              <input
                type="range"
                min={spec.min}
                max={spec.max}
                step={1}
                disabled={disabled}
                value={val}
                style={filledTrackStyle(val, spec.min, spec.max)}
                onPointerDown={() => {
                  draggingIdRef.current = spec.id;
                }}
                onChange={(e) => handleSliderChange(spec.id, Number(e.target.value))}
                onPointerUp={(e) =>
                  handleSliderCommit(spec.id, Number((e.target as HTMLInputElement).value))
                }
                className="cockpit-slider w-full disabled:opacity-45"
              />
            </div>
          );
        })}
      </div>

      {/* Stitch-matched Connected Tonal Quick Poses */}
      <div className="grid grid-cols-4 rounded-full bg-[#F1F3F4] p-1 gap-0.5">
        {ARM_PRESETS.map((preset) => {
          const isAct = activePreset === preset.id;
          return (
            <button
              key={preset.id}
              type="button"
              disabled={disabled}
              onClick={() => handlePreset(preset)}
              className={`rounded-full py-1.5 text-[12px] font-medium transition-colors disabled:opacity-45 ${
                isAct
                  ? 'bg-[#FFFFFF] text-[#1A73E8] shadow-[0_1px_2px_rgba(60,64,67,0.12)]'
                  : 'text-[#5F6368] hover:text-[#202124]'
              }`}
            >
              {preset.label}
            </button>
          );
        })}
      </div>

      {/* Stitch-matched Keyframe Sequencer */}
      <div className="pt-5 border-t border-[#E0E3E7] space-y-3.5">
        <div className="flex items-center justify-between text-[13px]">
          <span className="font-semibold text-[#202124]">关键帧序列 Sequencer</span>
          <span className="tabular-nums text-[#5F6368]">{keyframes.length} 帧</span>
        </div>

        {keyframes.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {keyframes.map((kf) => (
              <span
                key={kf.id}
                className="inline-flex items-center gap-1.5 rounded-full bg-[#F1F3F4] px-3 py-1 text-[12px] tabular-nums text-[#202124]"
              >
                <span>
                  {kf.name} · {kf.servos['3']}/{kf.servos['4']}/{kf.servos['6']}°
                </span>
                <button
                  type="button"
                  onClick={() => setKeyframes((prev) => prev.filter((x) => x.id !== kf.id))}
                  aria-label="删除关键帧"
                  className="text-[#80868B] hover:text-[#D93025]"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </span>
            ))}
          </div>
        )}

        <div className="grid grid-cols-2 gap-3 pt-1">
          <button
            type="button"
            disabled={disabled}
            onClick={captureKeyframe}
            className="flex items-center justify-center gap-1.5 rounded-full bg-[#F1F3F4] py-2.5 text-[13px] font-medium text-[#202124] hover:bg-[#E8EAED] active:scale-[0.98] transition-colors disabled:opacity-45"
          >
            <Plus className="h-4 w-4" />
            Capture
          </button>

          {playingSeq ? (
            <button
              type="button"
              onClick={stopSequence}
              className="flex items-center justify-center gap-1.5 rounded-full bg-[#FCE8E6] py-2.5 text-[13px] font-medium text-[#D93025] hover:bg-[#FAD2CF] transition-colors"
            >
              <Square className="h-3.5 w-3.5" />
              Stop
            </button>
          ) : (
            <button
              type="button"
              disabled={disabled || keyframes.length === 0}
              onClick={playSequence}
              className="flex items-center justify-center gap-1.5 rounded-full bg-[#1A73E8] py-2.5 text-[13px] font-medium text-white hover:bg-[#1557B0] active:scale-[0.98] transition-colors disabled:opacity-45"
            >
              <Play className="h-3.5 w-3.5" />
              Play
            </button>
          )}
        </div>
      </div>
    </div>
  );
};
