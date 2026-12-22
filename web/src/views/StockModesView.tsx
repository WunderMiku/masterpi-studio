import React, { useCallback, useEffect, useState } from 'react';
import { Play, RefreshCw, Save, Sliders, Square, Upload } from 'lucide-react';
import { api } from '../api/client';
import { VideoFeed } from '../components/VideoFeed';
import type { LabConfig, StatusPayload } from '../types';

interface StockModesViewProps {
  status: StatusPayload;
  onRefreshStatus: () => void;
  onNotify: (msg: string, level?: 'info' | 'success' | 'warn' | 'error') => void;
}

const STOCK_MODES = [
  { id: 2, name: '颜色识别', desc: '识别红/绿/蓝目标并在画面标注，机械臂点头反馈。' },
  { id: 3, name: '智能颜色分拣', desc: '自动识别选定颜色方块，机械臂抓取并分类放置。' },
  { id: 4, name: '目标视觉追踪', desc: '机械臂或麦轮底盘实时追踪选定颜色目标。' },
  { id: 5, name: '视觉巡线', desc: '腕部摄像头检测黑色或红色引导线并自动巡航。' },
  { id: 6, name: '超声波避障', desc: '实时测距避障，支持设置触发距离与行驶速度。' },
];

const LAB_COLORS = [
  { id: 'red', label: '红', dot: '#D93025' },
  { id: 'green', label: '绿', dot: '#188038' },
  { id: 'blue', label: '蓝', dot: '#1A73E8' },
  { id: 'black', label: '黑', dot: '#202124' },
  { id: 'white', label: '白', dot: '#DADCE0' },
];

const DEFAULT_LAB: LabConfig = {
  red: { min: [0, 148, 65], max: [255, 255, 255] },
  green: { min: [47, 0, 135], max: [255, 110, 255] },
  blue: { min: [0, 0, 0], max: [255, 255, 110] },
  black: { min: [0, 0, 0], max: [56, 255, 255] },
  white: { min: [193, 0, 0], max: [255, 255, 255] },
};

export const StockModesView: React.FC<StockModesViewProps> = ({
  status,
  onRefreshStatus,
  onNotify,
}) => {
  const [selectedMode, setSelectedMode] = useState<number>(2);
  const [sortColors, setSortColors] = useState<string[]>(['red', 'green', 'blue']);
  const [trackColor, setTrackColor] = useState<'red' | 'green' | 'blue'>('red');
  const [trackWheel, setTrackWheel] = useState(false);
  const [patrolColor, setPatrolColor] = useState<'black' | 'red'>('black');
  const [avoidDistance, setAvoidDistance] = useState(30);
  const [avoidSpeed, setAvoidSpeed] = useState(40);
  const [busy, setBusy] = useState(false);

  const [labConfig, setLabConfig] = useState<LabConfig>(DEFAULT_LAB);
  const [labColor, setLabColor] = useState('red');
  const [labLoading, setLabLoading] = useState(false);

  const activeFuncId = status.stock_mode.func_id;
  const isRunning = status.stock_mode.running;
  const estop = status.telemetry.estop;

  const buildParams = (fid: number): Record<string, unknown> => {
    if (fid === 3) return { colors: sortColors.length ? sortColors : ['red'] };
    if (fid === 4) return { color: trackColor, wheel: trackWheel };
    if (fid === 5) return { color: patrolColor };
    if (fid === 6) return { threshold_cm: avoidDistance, speed: avoidSpeed };
    return {};
  };

  const handleLoadAndStart = async () => {
    setBusy(true);
    try {
      await api.stockModeLoad(selectedMode);
      await api.stockModeStart(buildParams(selectedMode));
      await onRefreshStatus();
      onNotify(`已启动原厂模式 #${selectedMode}`, 'success');
    } catch (err) {
      onNotify(`启动失败: ${(err as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleStopUnload = async () => {
    setBusy(true);
    try {
      await api.stockModeStop();
      await api.stockModeUnload();
      await onRefreshStatus();
      onNotify('已停止并卸载原厂模式', 'info');
    } catch (err) {
      onNotify(`停止失败: ${(err as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const fetchLab = useCallback(async () => {
    setLabLoading(true);
    try {
      const res = await api.getStockLab();
      const raw = (res as { lab?: LabConfig; data?: LabConfig }).lab ??
        (res as { data?: LabConfig }).data ??
        (res as LabConfig);
      if (raw && typeof raw === 'object' && Object.keys(raw).length > 0) {
        setLabConfig({ ...DEFAULT_LAB, ...raw });
      }
    } catch (err) {
      onNotify(`读取 LAB 阈值失败: ${(err as Error).message}`, 'error');
    } finally {
      setLabLoading(false);
    }
  }, [onNotify]);

  useEffect(() => {
    void fetchLab();
  }, [fetchLab]);

  const currentLab = labConfig[labColor] ?? { min: [0, 0, 0], max: [255, 255, 255] };

  const updateLabChannel = (bound: 'min' | 'max', chIdx: 0 | 1 | 2, val: number) => {
    const nextRange = {
      min: [...currentLab.min] as [number, number, number],
      max: [...currentLab.max] as [number, number, number],
    };
    nextRange[bound][chIdx] = val;
    setLabConfig((prev) => ({ ...prev, [labColor]: nextRange }));
    void api.setStockLab({ color: labColor, min: nextRange.min, max: nextRange.max }).catch(() => {});
  };

  const handleEnterLabMode = async () => {
    try {
      await api.stockModeLoad(9);
      await fetchLab();
      await onRefreshStatus();
      onNotify('已进入 LAB 阈值校准模式 (#9)', 'success');
    } catch (err) {
      onNotify(`进入 LAB 模式失败: ${(err as Error).message}`, 'error');
    }
  };

  const handleSaveLab = async () => {
    try {
      await api.setStockLab({ color: labColor, min: currentLab.min, max: currentLab.max });
      await api.saveStockLab();
      onNotify(`已保存 ${labColor} LAB 阈值至树莓派`, 'success');
    } catch (err) {
      onNotify(`保存阈值失败: ${(err as Error).message}`, 'error');
    }
  };

  const activeModeObj = STOCK_MODES.find((m) => m.id === selectedMode) ?? STOCK_MODES[0];

  return (
    <div className="space-y-6">
      {/* Segmented Stock Mode Selector + Action */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-1 rounded-full bg-[#F1F3F4] p-1 overflow-x-auto max-w-full">
          {STOCK_MODES.map((m) => {
            const selected = selectedMode === m.id;
            const running = activeFuncId === m.id && isRunning;
            return (
              <button
                key={m.id}
                type="button"
                onClick={() => setSelectedMode(m.id)}
                className={`flex items-center gap-1.5 whitespace-nowrap rounded-full px-4 py-2 text-[13px] font-medium transition-colors ${
                  selected
                    ? 'bg-[#FFFFFF] text-[#1A73E8] shadow-[0_1px_2px_rgba(60,64,67,0.12)]'
                    : 'text-[#5F6368] hover:text-[#202124]'
                }`}
              >
                <span>{m.name}</span>
                {running && <span className="h-2 w-2 rounded-full bg-[#188038] animate-g-breathe" />}
              </button>
            );
          })}
        </div>

        <div className="flex items-center gap-2.5">
          {activeFuncId === selectedMode && isRunning ? (
            <button
              type="button"
              disabled={busy}
              onClick={handleStopUnload}
              className="flex items-center gap-1.5 rounded-full bg-[#FCE8E6] px-5 py-2.5 text-[14px] font-medium text-[#D93025] hover:bg-[#FAD2CF] transition-colors"
            >
              <Square className="h-4 w-4" />
              停止并卸载
            </button>
          ) : (
            <button
              type="button"
              disabled={busy || estop}
              onClick={handleLoadAndStart}
              className="flex items-center gap-1.5 rounded-full bg-[#1A73E8] px-6 py-2.5 text-[14px] font-medium text-white hover:bg-[#1557B0] active:scale-[0.98] transition-colors disabled:opacity-45"
            >
              <Play className="h-4 w-4" />
              加载并运行
            </button>
          )}
        </div>
      </div>

      {/* Main 2-Column Split */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-7 space-y-6">
          <VideoFeed
            status={status}
            subtitle={`原厂 #${selectedMode} · ${activeModeObj.name}`}
            onNotify={onNotify}
          />

          {/* Selected Stock Mode Parameters */}
          <div className="g-surface rounded-2xl p-5 sm:p-6 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-[16px] font-semibold text-[#202124]">
                  {activeModeObj.name}
                </h2>
                <p className="text-[13px] text-[#5F6368] mt-0.5">{activeModeObj.desc}</p>
              </div>
              <span className="text-[12px] tabular-nums text-[#5F6368]">
                LoadFunc([{selectedMode}])
              </span>
            </div>

            {selectedMode === 3 && (
              <div className="flex items-center gap-3 pt-2">
                {(['red', 'green', 'blue'] as const).map((c) => {
                  const checked = sortColors.includes(c);
                  return (
                    <label
                      key={c}
                      className={`flex items-center gap-2 rounded-full px-4 py-1.5 text-[13px] font-medium cursor-pointer transition-colors ${
                        checked ? 'bg-[#E8F0FE] text-[#1A73E8]' : 'bg-[#F1F3F4] text-[#5F6368]'
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={(e) => {
                          setSortColors((prev) =>
                            e.target.checked ? [...prev, c] : prev.filter((x) => x !== c)
                          );
                        }}
                        className="accent-[#1A73E8]"
                      />
                      {c === 'red' ? '红色' : c === 'green' ? '绿色' : '蓝色'}
                    </label>
                  );
                })}
              </div>
            )}

            {selectedMode === 4 && (
              <div className="flex flex-wrap items-center justify-between gap-4 pt-2">
                <div className="flex items-center rounded-full bg-[#F1F3F4] p-1 gap-1">
                  {(['red', 'green', 'blue'] as const).map((c) => (
                    <button
                      key={c}
                      type="button"
                      onClick={() => setTrackColor(c)}
                      className={`rounded-full px-4 py-1.5 text-[13px] font-medium transition-colors ${
                        trackColor === c
                          ? 'bg-[#FFFFFF] text-[#1A73E8] shadow-sm'
                          : 'text-[#5F6368]'
                      }`}
                    >
                      {c === 'red' ? '红色' : c === 'green' ? '绿色' : '蓝色'}
                    </button>
                  ))}
                </div>
                <label className="flex items-center gap-2 text-[13px] text-[#202124] cursor-pointer">
                  <input
                    type="checkbox"
                    checked={trackWheel}
                    onChange={(e) => setTrackWheel(e.target.checked)}
                    className="accent-[#1A73E8]"
                  />
                  启用麦轮车身跟随 (ColorTrackingWheel)
                </label>
              </div>
            )}

            {selectedMode === 5 && (
              <div className="flex items-center gap-2 pt-2">
                <div className="inline-flex rounded-full bg-[#F1F3F4] p-1 gap-1">
                  {(['black', 'red'] as const).map((c) => (
                    <button
                      key={c}
                      type="button"
                      onClick={() => setPatrolColor(c)}
                      className={`rounded-full px-4 py-1.5 text-[13px] font-medium transition-colors ${
                        patrolColor === c
                          ? 'bg-[#FFFFFF] text-[#1A73E8] shadow-sm'
                          : 'text-[#5F6368]'
                      }`}
                    >
                      {c === 'black' ? '黑线巡航' : '红线巡航'}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {selectedMode === 6 && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-5 pt-2">
                <div className="space-y-1">
                  <div className="flex justify-between text-[13px]">
                    <span className="text-[#202124]">避障触发距离</span>
                    <span className="tabular-nums font-semibold text-[#1A73E8]">{avoidDistance} cm</span>
                  </div>
                  <input
                    type="range"
                    min={10}
                    max={50}
                    value={avoidDistance}
                    onChange={(e) => setAvoidDistance(Number(e.target.value))}
                    className="cockpit-slider w-full"
                  />
                </div>
                <div className="space-y-1">
                  <div className="flex justify-between text-[13px]">
                    <span className="text-[#202124]">避障行驶速度</span>
                    <span className="tabular-nums font-semibold text-[#1A73E8]">{avoidSpeed}</span>
                  </div>
                  <input
                    type="range"
                    min={40}
                    max={100}
                    value={avoidSpeed}
                    onChange={(e) => setAvoidSpeed(Number(e.target.value))}
                    className="cockpit-slider w-full"
                  />
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Right Rail (5 cols): OpenCV LAB Color Calibrator (Mode 9) */}
        <div className="lg:col-span-5 g-surface rounded-2xl p-5 sm:p-6 space-y-5">
          <div className="flex items-start justify-between gap-2 pb-4 border-b border-[#E0E3E7]">
            <div>
              <h2 className="text-[16px] font-semibold text-[#202124] flex items-center gap-2">
                <Sliders className="h-4 w-4 text-[#1A73E8]" />
                LAB 颜色阈值校准
              </h2>
              <p className="text-[13px] text-[#5F6368] mt-0.5">
                已修复原厂 SetLABValue JSON 序列化缺陷
              </p>
            </div>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={handleEnterLabMode}
                className="flex items-center gap-1 rounded-full bg-[#F1F3F4] px-3 py-1.5 text-[12px] font-medium text-[#202124] hover:bg-[#E8EAED] transition-colors"
              >
                <Upload className="h-3.5 w-3.5" />
                进入校准
              </button>
              <button
                type="button"
                disabled={labLoading}
                onClick={fetchLab}
                aria-label="刷新阈值"
                className="rounded-full p-1.5 text-[#5F6368] hover:bg-[#F1F3F4]"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${labLoading ? 'animate-spin' : ''}`} />
              </button>
            </div>
          </div>

          {/* Color Tabs */}
          <div className="grid grid-cols-5 rounded-full bg-[#F1F3F4] p-1 gap-0.5">
            {LAB_COLORS.map((c) => {
              const active = labColor === c.id;
              return (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => setLabColor(c.id)}
                  className={`flex items-center justify-center gap-1.5 rounded-full py-1.5 text-[12px] font-medium transition-colors ${
                    active
                      ? 'bg-[#FFFFFF] text-[#202124] shadow-[0_1px_2px_rgba(60,64,67,0.12)]'
                      : 'text-[#5F6368] hover:text-[#202124]'
                  }`}
                >
                  <span
                    className="h-2.5 w-2.5 rounded-full border border-black/10"
                    style={{ backgroundColor: c.dot }}
                  />
                  {c.label}
                </button>
              );
            })}
          </div>

          {/* 6 LAB Sliders */}
          <div className="space-y-3.5">
            {(['L (亮度)', 'A (绿↔红)', 'B (蓝↔黄)'] as const).map((chLabel, idx) => {
              const chIdx = idx as 0 | 1 | 2;
              return (
                <div key={chLabel} className="space-y-2 pt-2 first:pt-0 border-t first:border-t-0 border-[#F1F3F4]">
                  <div className="flex items-center justify-between text-[13px]">
                    <span className="font-medium text-[#202124]">{chLabel}</span>
                    <span className="tabular-nums text-[#5F6368]">
                      {currentLab.min[chIdx]} – {currentLab.max[chIdx]}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div className="space-y-0.5">
                      <span className="text-[11px] text-[#80868B]">下限 Min</span>
                      <input
                        type="range"
                        min={0}
                        max={255}
                        value={currentLab.min[chIdx]}
                        onChange={(e) => updateLabChannel('min', chIdx, Number(e.target.value))}
                        className="cockpit-slider w-full"
                      />
                    </div>
                    <div className="space-y-0.5">
                      <span className="text-[11px] text-[#80868B]">上限 Max</span>
                      <input
                        type="range"
                        min={0}
                        max={255}
                        value={currentLab.max[chIdx]}
                        onChange={(e) => updateLabChannel('max', chIdx, Number(e.target.value))}
                        className="cockpit-slider w-full"
                      />
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          <button
            type="button"
            onClick={handleSaveLab}
            className="w-full flex items-center justify-center gap-2 rounded-full bg-[#1A73E8] py-2.5 text-[14px] font-medium text-white hover:bg-[#1557B0] active:scale-[0.98] transition-colors"
          >
            <Save className="h-4 w-4" />
            保存阈值到树莓派
          </button>
        </div>
      </div>
    </div>
  );
};
