import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ChevronDown, ChevronUp, RotateCcw, RotateCw, Volume2 } from 'lucide-react';
import { api } from '../api/client';
import { ArmControlPanel } from '../components/ArmControlPanel';
import { MecanumJoystick } from '../components/MecanumJoystick';
import { SensorAudioPanel } from '../components/SensorAudioPanel';
import { VideoFeed } from '../components/VideoFeed';
import type { StatusPayload } from '../types';

interface TeleopViewProps {
  status: StatusPayload;
  ultrasonicHistory: number[];
  onNotify: (msg: string, level?: 'info' | 'success' | 'warn' | 'error') => void;
}

const QUICK_RGB: Array<{ name: string; rgb: [number, number, number]; hex: string }> = [
  { name: '谷歌蓝', rgb: [26, 115, 232], hex: '#1A73E8' },
  { name: '翠绿', rgb: [24, 128, 56], hex: '#188038' },
  { name: '警戒红', rgb: [217, 48, 37], hex: '#D93025' },
  { name: '琥珀', rgb: [217, 119, 6], hex: '#D97706' },
  { name: '关闭', rgb: [0, 0, 0], hex: '#FFFFFF' },
];

function filledTrackStyle(val: number, min: number, max: number): React.CSSProperties {
  const pct = Math.max(0, Math.min(100, ((val - min) / Math.max(1, max - min)) * 100));
  return {
    background: `linear-gradient(to right, #1A73E8 0%, #1A73E8 ${pct}%, #E0E3E7 ${pct}%, #E0E3E7 100%)`,
    height: '5px',
    borderRadius: '9999px',
  };
}

export const TeleopView: React.FC<TeleopViewProps> = ({
  status,
  ultrasonicHistory,
  onNotify,
}) => {
  const [speed, setSpeed] = useState(65);
  const [activeRgbHex, setActiveRgbHex] = useState('#1A73E8');
  const [showAdvancedSensors, setShowAdvancedSensors] = useState(false);
  const speedRef = useRef(speed);
  speedRef.current = speed;

  const disabled = status.telemetry.estop;
  const distCm = Number(status.telemetry.ultrasonic_cm ?? 0);
  const distPct = Math.max(0, Math.min(100, (distCm / 120) * 100));

  const sendChassis = useCallback(
    async (vx: number, vy: number, omega: number, customSpeed?: number) => {
      try {
        await api.teleopChassis({
          vx,
          vy,
          omega,
          speed: customSpeed ?? speedRef.current,
        });
      } catch (err) {
        onNotify(`底盘控制失败: ${(err as Error).message}`, 'error');
      }
    },
    [onNotify]
  );

  const stopChassis = useCallback(async () => {
    try {
      await api.teleopChassis({ vx: 0, vy: 0, omega: 0, speed: 0 });
    } catch {
      // ignore
    }
  }, []);

  // WASD + Q/E keyboard driving (verified MasterPi axes: vx = strafe right+, vy = forward+)
  useEffect(() => {
    const pressed = new Set<string>();
    const DRIVE_KEYS = new Set(['w', 'a', 's', 'd', 'q', 'e']);

    const recomputeAndSend = () => {
      let vx = 0;
      let vy = 0;
      let omega = 0;
      if (pressed.has('w')) vy += 1;
      if (pressed.has('s')) vy -= 1;
      if (pressed.has('d')) vx += 1;
      if (pressed.has('a')) vx -= 1;
      if (pressed.has('q')) omega -= 1;
      if (pressed.has('e')) omega += 1;
      if (vx === 0 && vy === 0 && omega === 0) {
        void stopChassis();
      } else {
        void sendChassis(vx, vy, omega);
      }
    };

    const isInputFocused = (el: EventTarget | null) => {
      if (!(el instanceof HTMLElement)) return false;
      const tag = el.tagName;
      return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || el.isContentEditable;
    };

    const onKeyDown = (e: KeyboardEvent) => {
      if (disabled || isInputFocused(e.target) || e.metaKey || e.ctrlKey || e.altKey) return;
      const key = e.key.toLowerCase();
      if (!DRIVE_KEYS.has(key) || pressed.has(key)) return;
      e.preventDefault();
      pressed.add(key);
      recomputeAndSend();
    };

    const onKeyUp = (e: KeyboardEvent) => {
      const key = e.key.toLowerCase();
      if (!DRIVE_KEYS.has(key) || !pressed.has(key)) return;
      pressed.delete(key);
      recomputeAndSend();
    };

    const onBlur = () => {
      if (pressed.size > 0) {
        pressed.clear();
        void stopChassis();
      }
    };

    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('keyup', onKeyUp);
    window.addEventListener('blur', onBlur);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('keyup', onKeyUp);
      window.removeEventListener('blur', onBlur);
    };
  }, [disabled, sendChassis, stopChassis]);

  const handleQuickRgb = async (sw: (typeof QUICK_RGB)[number]) => {
    setActiveRgbHex(sw.hex);
    try {
      await api.teleopSonarRgb({ r: sw.rgb[0], g: sw.rgb[1], b: sw.rgb[2] });
    } catch (err) {
      onNotify(`RGB 设置失败: ${(err as Error).message}`, 'error');
    }
  };

  const handleQuickBeep = async () => {
    try {
      await api.teleopBuzzer({ pattern: 'beep' });
    } catch (err) {
      onNotify(`蜂鸣器调用失败: ${(err as Error).message}`, 'error');
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
      {/* Left Primary Stage (8 cols matching Stitch 65/35 ratio) */}
      <div className="lg:col-span-8 space-y-6">
        <VideoFeed status={status} onNotify={onNotify} />

        {/* Stitch-matched Unified Horizontal Drive & Sensor Deck */}
        <div className="g-surface rounded-2xl p-6">
          <div className="flex flex-col sm:flex-row items-center gap-7">
            <div className="shrink-0">
              <MecanumJoystick
                disabled={disabled}
                onMove={(vx, vy) => sendChassis(vx, vy, 0)}
                onStop={stopChassis}
              />
            </div>

            <div className="flex-1 w-full space-y-5">
              {/* Row 1: Left/Right Rotate Pills + Speed Slider */}
              <div className="flex flex-col md:flex-row md:items-center gap-4">
                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    disabled={disabled}
                    onPointerDown={() => sendChassis(0, 0, -1)}
                    onPointerUp={stopChassis}
                    onPointerLeave={stopChassis}
                    className="flex items-center gap-1.5 rounded-full bg-[#F1F3F4] px-4 py-2 text-[13px] font-medium text-[#202124] hover:bg-[#E8F0FE] hover:text-[#1A73E8] active:scale-[0.98] transition-colors disabled:opacity-45"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    左旋
                  </button>
                  <button
                    type="button"
                    disabled={disabled}
                    onPointerDown={() => sendChassis(0, 0, 1)}
                    onPointerUp={stopChassis}
                    onPointerLeave={stopChassis}
                    className="flex items-center gap-1.5 rounded-full bg-[#F1F3F4] px-4 py-2 text-[13px] font-medium text-[#202124] hover:bg-[#E8F0FE] hover:text-[#1A73E8] active:scale-[0.98] transition-colors disabled:opacity-45"
                  >
                    右旋
                    <RotateCw className="h-3.5 w-3.5" />
                  </button>
                </div>

                <div className="flex-1 space-y-1.5">
                  <div className="flex items-center justify-between text-[13px]">
                    <span className="text-[#5F6368]">底盘速度 (WASD / QE)</span>
                    <span className="tabular-nums font-semibold text-[#202124]">{speed}%</span>
                  </div>
                  <input
                    type="range"
                    min={20}
                    max={100}
                    step={5}
                    value={speed}
                    style={filledTrackStyle(speed, 20, 100)}
                    onChange={(e) => setSpeed(Number(e.target.value))}
                    className="cockpit-slider w-full"
                  />
                </div>
              </div>

              {/* Row 2: Ultrasonic Progress + RGB Swatches + Buzzer Pill */}
              <div className="flex flex-col md:flex-row md:items-center gap-4 pt-4 border-t border-[#F1F3F4]">
                <div className="flex-1 space-y-1.5 min-w-[140px]">
                  <div className="flex items-center justify-between text-[13px]">
                    <span className="text-[#5F6368]">超声波测距</span>
                    <span className="tabular-nums font-semibold text-[#202124]">
                      {distCm.toFixed(0)} cm
                    </span>
                  </div>
                  <div className="h-1.5 w-full rounded-full bg-[#E0E3E7] overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-[width] duration-150 ${
                        distCm < 20 ? 'bg-[#D93025]' : distCm < 40 ? 'bg-[#D97706]' : 'bg-[#1A73E8]'
                      }`}
                      style={{ width: `${distPct}%` }}
                    />
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  {QUICK_RGB.map((sw) => {
                    const selected = activeRgbHex === sw.hex;
                    return (
                      <button
                        key={sw.name}
                        type="button"
                        title={sw.name}
                        onClick={() => void handleQuickRgb(sw)}
                        className={`h-6 w-6 rounded-full border transition-transform hover:scale-110 ${
                          selected
                            ? 'ring-2 ring-[#1A73E8] ring-offset-2 border-transparent'
                            : 'border-[#DADCE0]'
                        }`}
                        style={{ backgroundColor: sw.hex }}
                      />
                    );
                  })}
                </div>

                <button
                  type="button"
                  disabled={status.transport === 'stock_rpc'}
                  onClick={() => void handleQuickBeep()}
                  className="flex items-center justify-center gap-1.5 rounded-full border border-[#E0E3E7] bg-[#FFFFFF] px-3.5 py-1.5 text-[12px] font-medium text-[#202124] hover:bg-[#F1F3F4] transition-colors disabled:opacity-45 shrink-0"
                >
                  <Volume2 className="h-3.5 w-3.5 text-[#5F6368]" />
                  蜂鸣器 Beep
                </button>
              </div>
            </div>
          </div>

          {/* Quiet Expandable Advanced Telemetry (4-Motor / Board RGB / Sparkline) */}
          <div className="mt-4 pt-3 border-t border-[#F1F3F4] flex justify-end">
            <button
              type="button"
              onClick={() => setShowAdvancedSensors((v) => !v)}
              className="flex items-center gap-1 text-[12px] text-[#5F6368] hover:text-[#1A73E8] transition-colors"
            >
              <span>{showAdvancedSensors ? '收起详细电机与主板灯效' : '展开四轮输出与主板灯效'}</span>
              {showAdvancedSensors ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </button>
          </div>
        </div>

        {showAdvancedSensors && (
          <SensorAudioPanel
            telemetry={status.telemetry}
            transport={status.transport}
            ultrasonicHistory={ultrasonicHistory}
            onNotify={onNotify}
          />
        )}
      </div>

      {/* Right Rail (4 cols matching Stitch 65/35 ratio) */}
      <div className="lg:col-span-4">
        <ArmControlPanel
          servos={status.telemetry.servos}
          disabled={disabled}
          onNotify={onNotify}
        />
      </div>
    </div>
  );
};
