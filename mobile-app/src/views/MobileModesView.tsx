import React, { useEffect, useState } from 'react';
import { Play, Save, Square } from 'lucide-react';
import { CameraStage } from '../components/CameraStage';
import { DEFAULT_LAB, robotClient, triggerHaptic } from '../engine/robotClient';
import { filledTrack, type LabConfig, type RobotState } from '../types';

interface MobileModesViewProps {
  state: RobotState;
  onNotify: (msg: string) => void;
}

const MODES = [
  { id: 2, name: '颜色识别', desc: '识别红/绿/蓝并点头反馈' },
  { id: 3, name: '智能颜色分拣', desc: '机械臂自动夹取分类' },
  { id: 4, name: '目标视觉追踪', desc: '支持开启麦轮车身跟随' },
  { id: 5, name: '视觉巡线', desc: '黑线或红线自动巡航' },
  { id: 6, name: '超声波避障', desc: '可调触发距离与速度' },
];

const LAB_COLORS = [
  { id: 'red', label: '红', dot: '#D93025' },
  { id: 'green', label: '绿', dot: '#188038' },
  { id: 'blue', label: '蓝', dot: '#1A73E8' },
  { id: 'black', label: '黑', dot: '#202124' },
  { id: 'white', label: '白', dot: '#DADCE0' },
];

export const MobileModesView: React.FC<MobileModesViewProps> = ({ state, onNotify }) => {
  const [sub, setSub] = useState<'modes' | 'lab'>('modes');
  const [selectedId, setSelectedId] = useState(2);
  const [trackColor, setTrackColor] = useState<'red' | 'green' | 'blue'>('red');
  const [trackWheel, setTrackWheel] = useState(false);
  const [patrolColor, setPatrolColor] = useState<'black' | 'red'>('black');
  const [avoidDist, setAvoidDist] = useState(30);
  const [avoidSpeed, setAvoidSpeed] = useState(40);

  const [lab, setLab] = useState<LabConfig>(DEFAULT_LAB);
  const [labColor, setLabColor] = useState('red');

  useEffect(() => {
    void robotClient.getLabConfig().then(setLab).catch(() => {});
  }, []);

  const isRunning = state.stockRunning && state.stockFuncId === selectedId;

  const toggleMode = async () => {
    try {
      if (isRunning) {
        await robotClient.stopStockMode();
        onNotify('已停止原厂模式');
      } else {
        const params: Record<string, unknown> =
          selectedId === 3
            ? { colors: ['red', 'green', 'blue'] }
            : selectedId === 4
              ? { color: trackColor, wheel: trackWheel }
              : selectedId === 5
                ? { color: patrolColor }
                : selectedId === 6
                  ? { threshold_cm: avoidDist, speed: avoidSpeed }
                  : {};
        await robotClient.startStockMode(selectedId, params);
        onNotify(`已运行原厂模式 #${selectedId}`);
      }
    } catch (err) {
      onNotify((err as Error).message);
    }
  };

  const curLab = lab[labColor] ?? { min: [0, 0, 0], max: [255, 255, 255] };

  const setLabCh = (bound: 'min' | 'max', idx: 0 | 1 | 2, val: number) => {
    const next = {
      min: [...curLab.min] as [number, number, number],
      max: [...curLab.max] as [number, number, number],
    };
    next[bound][idx] = val;
    setLab((prev) => ({ ...prev, [labColor]: next }));
    void robotClient.setLabValue(labColor, next.min, next.max);
  };

  return (
    <div className="space-y-3.5">
      {/* Segmented Switch: 原厂模式 | LAB 阈值校准 */}
      <div className="grid grid-cols-2 rounded-full bg-[#F1F3F4] p-1">
        <button
          type="button"
          onClick={() => {
            triggerHaptic('light');
            setSub('modes');
          }}
          className={`rounded-full py-2 text-[14px] font-semibold transition-colors ${
            sub === 'modes'
              ? 'bg-[#FFFFFF] text-[#202124] shadow-[0_1px_2px_rgba(60,64,67,0.12)]'
              : 'text-[#5F6368]'
          }`}
        >
          原厂玩法 (2–6)
        </button>
        <button
          type="button"
          onClick={() => {
            triggerHaptic('light');
            setSub('lab');
          }}
          className={`rounded-full py-2 text-[14px] font-semibold transition-colors ${
            sub === 'lab'
              ? 'bg-[#FFFFFF] text-[#202124] shadow-[0_1px_2px_rgba(60,64,67,0.12)]'
              : 'text-[#5F6368]'
          }`}
        >
          LAB 颜色校准
        </button>
      </div>

      <CameraStage state={state} aspect="16/9" onNotify={onNotify} />

      {sub === 'modes' ? (
        <div className="m3-card rounded-2xl p-4 space-y-4">
          <div className="space-y-2">
            {MODES.map((m) => {
              const sel = selectedId === m.id;
              const run = state.stockRunning && state.stockFuncId === m.id;
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => {
                    triggerHaptic('light');
                    setSelectedId(m.id);
                  }}
                  className={`w-full flex items-center justify-between rounded-2xl px-4 py-3 text-left transition-colors ${
                    sel
                      ? 'bg-[#E8F0FE] text-[#1A73E8]'
                      : 'bg-[#F8F9FA] text-[#202124]'
                  }`}
                >
                  <div>
                    <div className="text-[14px] font-semibold">{m.name}</div>
                    <div className="text-[12px] text-[#5F6368] mt-0.5">{m.desc}</div>
                  </div>
                  <span className="text-[12px] font-medium tabular-nums shrink-0">
                    {run ? '运行中' : `#${m.id}`}
                  </span>
                </button>
              );
            })}
          </div>

          {selectedId === 4 && (
            <div className="pt-3 border-t border-[#E0E3E7] space-y-3">
              <div className="grid grid-cols-3 rounded-full bg-[#F1F3F4] p-1 gap-1">
                {(['red', 'green', 'blue'] as const).map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setTrackColor(c)}
                    className={`rounded-full py-1.5 text-[13px] font-medium ${
                      trackColor === c ? 'bg-[#FFFFFF] text-[#1A73E8] shadow-sm' : 'text-[#5F6368]'
                    }`}
                  >
                    {c === 'red' ? '红' : c === 'green' ? '绿' : '蓝'}色
                  </button>
                ))}
              </div>
              <label className="flex items-center justify-between text-[14px] text-[#202124]">
                <span>启用麦轮车身跟随</span>
                <input
                  type="checkbox"
                  checked={trackWheel}
                  onChange={(e) => setTrackWheel(e.target.checked)}
                  className="h-5 w-5 accent-[#1A73E8]"
                />
              </label>
            </div>
          )}

          {selectedId === 5 && (
            <div className="pt-3 border-t border-[#E0E3E7] grid grid-cols-2 rounded-full bg-[#F1F3F4] p-1 gap-1">
              {(['black', 'red'] as const).map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setPatrolColor(c)}
                  className={`rounded-full py-1.5 text-[13px] font-medium ${
                    patrolColor === c ? 'bg-[#FFFFFF] text-[#1A73E8] shadow-sm' : 'text-[#5F6368]'
                  }`}
                >
                  {c === 'black' ? '黑线巡航' : '红线巡航'}
                </button>
              ))}
            </div>
          )}

          {selectedId === 6 && (
            <div className="pt-3 border-t border-[#E0E3E7] space-y-3">
              <div className="space-y-1.5">
                <div className="flex justify-between text-[13px]">
                  <span>避障触发距离</span>
                  <span className="font-semibold tabular-nums text-[#1A73E8]">{avoidDist} cm</span>
                </div>
                <input
                  type="range"
                  min={10}
                  max={50}
                  value={avoidDist}
                  style={filledTrack(avoidDist, 10, 50)}
                  onChange={(e) => setAvoidDist(Number(e.target.value))}
                  className="m3-slider w-full"
                />
              </div>
              <div className="space-y-1.5">
                <div className="flex justify-between text-[13px]">
                  <span>避障速度</span>
                  <span className="font-semibold tabular-nums text-[#1A73E8]">{avoidSpeed}</span>
                </div>
                <input
                  type="range"
                  min={40}
                  max={100}
                  value={avoidSpeed}
                  style={filledTrack(avoidSpeed, 40, 100)}
                  onChange={(e) => setAvoidSpeed(Number(e.target.value))}
                  className="m3-slider w-full"
                />
              </div>
            </div>
          )}

          <button
            type="button"
            disabled={state.estop}
            onClick={() => void toggleMode()}
            className={`w-full flex items-center justify-center gap-2 rounded-full py-3 text-[14px] font-medium text-white active:scale-[0.98] transition-transform disabled:opacity-45 ${
              isRunning ? 'bg-[#D93025]' : 'bg-[#1A73E8]'
            }`}
          >
            {isRunning ? <Square className="h-4 w-4" /> : <Play className="h-4 w-4" />}
            {isRunning ? '停止并卸载模式' : '加载并启动'}
          </button>
        </div>
      ) : (
        <div className="m3-card rounded-2xl p-4 space-y-4">
          <div className="grid grid-cols-5 rounded-full bg-[#F1F3F4] p-1 gap-0.5">
            {LAB_COLORS.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => setLabColor(c.id)}
                className={`flex items-center justify-center gap-1 rounded-full py-1.5 text-[12px] font-medium ${
                  labColor === c.id ? 'bg-[#FFFFFF] text-[#202124] shadow-sm' : 'text-[#5F6368]'
                }`}
              >
                <span className="h-2.5 w-2.5 rounded-full border border-black/10" style={{ backgroundColor: c.dot }} />
                {c.label}
              </button>
            ))}
          </div>

          <div className="divide-y divide-[#F1F3F4]">
            {(['L 亮度', 'A 绿↔红', 'B 蓝↔黄'] as const).map((label, idx) => {
              const ch = idx as 0 | 1 | 2;
              return (
                <div key={label} className="py-3 space-y-2">
                  <div className="flex justify-between text-[13px]">
                    <span className="font-medium text-[#202124]">{label}</span>
                    <span className="tabular-nums text-[#5F6368]">
                      {curLab.min[ch]} – {curLab.max[ch]}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <input
                      type="range"
                      min={0}
                      max={255}
                      value={curLab.min[ch]}
                      style={filledTrack(curLab.min[ch], 0, 255)}
                      onChange={(e) => setLabCh('min', ch, Number(e.target.value))}
                      className="m3-slider w-full"
                    />
                    <input
                      type="range"
                      min={0}
                      max={255}
                      value={curLab.max[ch]}
                      style={filledTrack(curLab.max[ch], 0, 255)}
                      onChange={(e) => setLabCh('max', ch, Number(e.target.value))}
                      className="m3-slider w-full"
                    />
                  </div>
                </div>
              );
            })}
          </div>

          <button
            type="button"
            onClick={async () => {
              await robotClient.saveLabValue();
              onNotify(`已保存 ${labColor} 阈值`);
            }}
            className="w-full flex items-center justify-center gap-2 rounded-full bg-[#1A73E8] py-3 text-[14px] font-medium text-white active:scale-[0.98]"
          >
            <Save className="h-4 w-4" />
            保存 LAB 阈值
          </button>
        </div>
      )}
    </div>
  );
};
