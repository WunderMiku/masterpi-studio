import React, { useState } from 'react';
import { Volume2 } from 'lucide-react';
import { api } from '../api/client';
import type { TelemetrySnapshot, TransportMode } from '../types';

interface SensorAudioPanelProps {
  telemetry: TelemetrySnapshot;
  transport: TransportMode;
  ultrasonicHistory: number[];
  onNotify: (msg: string, level?: 'info' | 'success' | 'warn' | 'error') => void;
}

const RGB_SWATCHES: Array<{ name: string; rgb: [number, number, number]; hex: string }> = [
  { name: '关闭', rgb: [0, 0, 0], hex: '#E0E3E7' },
  { name: '谷歌蓝', rgb: [26, 115, 232], hex: '#1A73E8' },
  { name: '翠绿', rgb: [24, 128, 56], hex: '#188038' },
  { name: '琥珀', rgb: [245, 158, 11], hex: '#F59E0B' },
  { name: '警戒红', rgb: [217, 48, 37], hex: '#D93025' },
  { name: '柔白', rgb: [255, 255, 255], hex: '#FFFFFF' },
];

function hexToRgb(hex: string): [number, number, number] {
  const clean = hex.replace('#', '');
  const n = parseInt(clean, 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export const SensorAudioPanel: React.FC<SensorAudioPanelProps> = ({
  telemetry,
  transport,
  ultrasonicHistory,
  onNotify,
}) => {
  const [boardIndex, setBoardIndex] = useState<-1 | 0 | 1>(-1);
  const [sonarHex, setSonarHex] = useState('#1A73E8');
  const [boardHex, setBoardHex] = useState('#188038');

  const bridgeOnly = transport === 'stock_rpc';
  const distCm = Number(telemetry.ultrasonic_cm ?? 0);
  const distPct = Math.max(0, Math.min(100, (distCm / 120) * 100));

  const sparklinePoints = (() => {
    const data = ultrasonicHistory.length >= 2 ? ultrasonicHistory : [distCm, distCm];
    const w = 260;
    const h = 44;
    return data
      .map((val, idx) => {
        const x = (idx / Math.max(1, data.length - 1)) * w;
        const y = h - (Math.max(0, Math.min(120, val)) / 120) * (h - 8) - 4;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');
  })();

  const applySonarRgb = async (rgb: [number, number, number], hex?: string) => {
    if (hex) setSonarHex(hex);
    try {
      await api.teleopSonarRgb({ r: rgb[0], g: rgb[1], b: rgb[2] });
    } catch (err) {
      onNotify(`超声波 RGB 设置失败: ${(err as Error).message}`, 'error');
    }
  };

  const applyBoardRgb = async (rgb: [number, number, number], hex?: string) => {
    if (hex) setBoardHex(hex);
    try {
      await api.teleopBoardRgb({ index: boardIndex, r: rgb[0], g: rgb[1], b: rgb[2] });
    } catch (err) {
      onNotify(`主板 RGB 设置失败: ${(err as Error).message}`, 'error');
    }
  };

  const triggerBuzzer = async (pattern: 'beep' | 'double' | 'alert' | 'victory') => {
    try {
      await api.teleopBuzzer({ pattern });
    } catch (err) {
      onNotify(`蜂鸣器控制失败: ${(err as Error).message}`, 'error');
    }
  };

  const motors = telemetry.motors ?? [0, 0, 0, 0];

  return (
    <div className="g-surface rounded-2xl p-5 sm:p-6 space-y-6">
      {/* Ultrasonic Telemetry + Sparkline */}
      <div className="space-y-2.5">
        <div className="flex items-baseline justify-between">
          <h3 className="text-[14px] font-semibold text-[#202124]">超声波测距与四轮输出</h3>
          <span
            className={`text-[20px] font-semibold tabular-nums ${
              distCm > 0 && distCm < 20
                ? 'text-[#D93025]'
                : distCm > 0 && distCm < 40
                  ? 'text-[#B06000]'
                  : 'text-[#1A73E8]'
            }`}
          >
            {distCm.toFixed(1)} <span className="text-[13px] font-normal text-[#5F6368]">cm</span>
          </span>
        </div>

        <div className="h-2 w-full rounded-full bg-[#F1F3F4] overflow-hidden">
          <div
            className={`h-full rounded-full transition-[width] duration-150 ${
              distCm < 20 ? 'bg-[#D93025]' : distCm < 40 ? 'bg-[#F59E0B]' : 'bg-[#1A73E8]'
            }`}
            style={{ width: `${distPct}%` }}
          />
        </div>

        <svg viewBox="0 0 260 44" className="w-full h-11 rounded-xl bg-[#F8F9FA]">
          <polyline
            fill="none"
            stroke="#1A73E8"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            points={sparklinePoints}
          />
        </svg>

        {/* Quiet 4-Motor Bar Readout */}
        <div className="grid grid-cols-4 gap-3 pt-1">
          {motors.map((m, idx) => {
            const pct = Math.min(100, Math.abs(m));
            return (
              <div key={idx} className="space-y-1">
                <div className="flex items-center justify-between text-[12px] tabular-nums">
                  <span className="text-[#5F6368]">M{idx + 1}</span>
                  <span className="font-medium text-[#202124]">{m}</span>
                </div>
                <div className="h-1.5 rounded-full bg-[#F1F3F4] overflow-hidden">
                  <div
                    className={`h-full rounded-full ${m >= 0 ? 'bg-[#1A73E8]' : 'bg-[#B06000]'}`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Sonar RGB & Board RGB */}
      <div className="pt-5 border-t border-[#E0E3E7] grid grid-cols-1 sm:grid-cols-2 gap-6">
        <div className="space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-[13px] font-medium text-[#202124]">超声波模块 RGB</span>
            <input
              type="color"
              value={sonarHex}
              onChange={(e) => applySonarRgb(hexToRgb(e.target.value), e.target.value)}
              className="h-6 w-7 cursor-pointer rounded border border-[#E0E3E7] bg-transparent"
            />
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            {RGB_SWATCHES.map((sw) => (
              <button
                key={sw.name}
                type="button"
                title={sw.name}
                onClick={() => applySonarRgb(sw.rgb, sw.hex)}
                className="h-7 w-7 rounded-full border border-[#DADCE0] hover:scale-110 transition-transform"
                style={{ backgroundColor: sw.hex }}
              />
            ))}
          </div>
        </div>

        <div className={`space-y-2.5 ${bridgeOnly ? 'opacity-50' : ''}`}>
          <div className="flex items-center justify-between gap-2">
            <span className="text-[13px] font-medium text-[#202124]">主板双 RGB</span>
            <div className="flex items-center gap-1.5">
              <select
                value={boardIndex}
                disabled={bridgeOnly}
                onChange={(e) => setBoardIndex(Number(e.target.value) as -1 | 0 | 1)}
                className="rounded-lg border border-[#E0E3E7] bg-[#F8F9FA] px-2 py-0.5 text-[12px] text-[#202124]"
              >
                <option value={-1}>全部</option>
                <option value={0}>RGB 1</option>
                <option value={1}>RGB 2</option>
              </select>
              <input
                type="color"
                disabled={bridgeOnly}
                value={boardHex}
                onChange={(e) => applyBoardRgb(hexToRgb(e.target.value), e.target.value)}
                className="h-6 w-7 cursor-pointer rounded border border-[#E0E3E7] bg-transparent"
              />
            </div>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            {RGB_SWATCHES.map((sw) => (
              <button
                key={sw.name}
                type="button"
                disabled={bridgeOnly}
                title={sw.name}
                onClick={() => applyBoardRgb(sw.rgb, sw.hex)}
                className="h-7 w-7 rounded-full border border-[#DADCE0] hover:scale-110 transition-transform disabled:cursor-not-allowed"
                style={{ backgroundColor: sw.hex }}
              />
            ))}
          </div>
        </div>
      </div>

      {/* Buzzer Tone Row */}
      <div className={`pt-5 border-t border-[#E0E3E7] flex flex-wrap items-center justify-between gap-3 ${bridgeOnly ? 'opacity-50' : ''}`}>
        <div className="flex items-center gap-2 text-[13px] font-medium text-[#202124]">
          <Volume2 className="h-4 w-4 text-[#5F6368]" />
          <span>蜂鸣器提示音</span>
        </div>
        <div className="flex items-center rounded-full bg-[#F1F3F4] p-1 gap-0.5">
          {[
            { id: 'beep' as const, label: '单音' },
            { id: 'double' as const, label: '双音' },
            { id: 'alert' as const, label: '告警' },
            { id: 'victory' as const, label: '成功' },
          ].map((b) => (
            <button
              key={b.id}
              type="button"
              disabled={bridgeOnly}
              onClick={() => triggerBuzzer(b.id)}
              className="rounded-full px-3 py-1 text-[12px] font-medium text-[#5F6368] hover:bg-[#FFFFFF] hover:text-[#202124] hover:shadow-[0_1px_2px_rgba(60,64,67,0.1)] transition-colors disabled:cursor-not-allowed"
            >
              {b.label}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
};
