import React, { useEffect, useState } from 'react';
import { Copy, Play, Plus, Save, Square, Trash2 } from 'lucide-react';
import { BUILTIN_MOBILE_MISSIONS, robotClient, triggerHaptic } from '../engine/robotClient';
import type { LogEntry, ProgramItem, RobotState } from '../types';

interface MobileProgramsViewProps {
  state: RobotState;
  logs: LogEntry[];
  onClearLogs: () => void;
  onNotify: (msg: string) => void;
}

const STARTER_CODE = `"""自定义多传感器联动脚本"""
def setup(robot, params):
    robot.home_arm(600)
    robot.log("自定义脚本已启动")

def step(robot, frame, sensors):
    dist = float(sensors.get("distance_cm", 50.0))
    if dist < 22:
        robot.stop_motors()
        robot.set_sonar_rgb(217, 48, 37)
        robot.set_buzzer("alert", 2200, 120)
    else:
        robot.set_sonar_rgb(24, 128, 56)
    return frame

def teardown(robot):
    robot.stop_motors()
`;

export const MobileProgramsView: React.FC<MobileProgramsViewProps> = ({
  state,
  logs,
  onClearLogs,
  onNotify,
}) => {
  const [programs, setPrograms] = useState<ProgramItem[]>([]);
  const [progId, setProgId] = useState('custom_anti_jitter_demo');
  const [progName, setProgName] = useState('我的防抖 PID 追踪');
  const [code, setCode] = useState(BUILTIN_MOBILE_MISSIONS[0].code);

  const reload = async () => {
    const all = await robotClient.listPrograms();
    setPrograms(all.filter((p) => !p.builtin));
  };

  useEffect(() => {
    void reload();
  }, [state.transport]);

  const isRunning = state.activeProgram === progId;

  const handleSave = async () => {
    triggerHaptic('light');
    const cleanId = progId.trim().replace(/[^a-zA-Z0-9_-]/g, '_');
    if (!cleanId) {
      onNotify('请输入程序 ID');
      return;
    }
    try {
      await robotClient.saveCustomProgram({
        id: cleanId,
        name: progName.trim() || cleanId,
        description: '手机端自定义脚本',
        default_params: {},
        code,
      });
      setProgId(cleanId);
      await reload();
      onNotify(`已保存 ${cleanId}`);
    } catch (err) {
      onNotify(`保存失败: ${(err as Error).message}`);
    }
  };

  const handleRunToggle = async () => {
    try {
      if (isRunning) {
        await robotClient.stopProgram();
        onNotify('已停止运行');
      } else {
        await handleSave();
        await robotClient.startProgram(progId.trim(), {});
        onNotify(`已启动 ${progId}`);
      }
    } catch (err) {
      onNotify((err as Error).message);
    }
  };

  const deployCmd = 'cd ~/masterpi_bridge && sudo bash install.sh';

  return (
    <div className="space-y-3.5">
      {/* Saved Custom Programs Strip */}
      <div className="m3-card rounded-2xl p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-[15px] font-semibold text-[#202124]">自定义程序端口</h2>
          <button
            type="button"
            onClick={() => {
              triggerHaptic('light');
              setProgId(`my_script_${Math.floor(Date.now() % 1000)}`);
              setProgName('新建联动程序');
              setCode(STARTER_CODE);
            }}
            className="flex items-center gap-1 rounded-full bg-[#E8F0FE] px-3 py-1 text-[12px] font-medium text-[#1A73E8]"
          >
            <Plus className="h-3.5 w-3.5" />
            新建
          </button>
        </div>

        <div className="flex items-center gap-2 overflow-x-auto no-scrollbar pb-0.5">
          {programs.map((p) => {
            const active = progId === p.id;
            return (
              <div
                key={p.id}
                className={`flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[12px] font-medium shrink-0 ${
                  active ? 'bg-[#E8F0FE] text-[#1A73E8]' : 'bg-[#F1F3F4] text-[#202124]'
                }`}
              >
                <button
                  type="button"
                  onClick={() => {
                    setProgId(p.id);
                    setProgName(p.name);
                    setCode(p.code);
                  }}
                >
                  {p.name}
                </button>
                <button
                  type="button"
                  aria-label="删除"
                  onClick={async () => {
                    await robotClient.deleteCustomProgram(p.id);
                    await reload();
                  }}
                  className="text-[#80868B]"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            );
          })}
        </div>

        {/* Name & ID Inputs (16px to prevent Android auto-zoom, stacked for 390px readability) */}
        <div className="space-y-2">
          <input
            type="text"
            value={progName}
            onChange={(e) => setProgName(e.target.value)}
            placeholder="程序名称（如：我的防抖 PID 追踪）"
            className="w-full rounded-xl border border-[#DADCE0] bg-[#F8F9FA] px-3 py-2 text-[#202124] focus:bg-[#FFFFFF] focus:border-[#1A73E8] focus:outline-none"
          />
          <input
            type="text"
            value={progId}
            onChange={(e) => setProgId(e.target.value)}
            placeholder="program_id（英文标识符）"
            className="w-full rounded-xl border border-[#DADCE0] bg-[#F8F9FA] px-3 py-2 font-mono text-[#5F6368] focus:bg-[#FFFFFF] focus:border-[#1A73E8] focus:outline-none"
          />
        </div>

        {/* Code Editor */}
        <textarea
          value={code}
          onChange={(e) => setCode(e.target.value)}
          rows={11}
          spellCheck={false}
          className="w-full rounded-xl border border-[#E0E3E7] bg-[#F8F9FA] p-3 font-mono leading-relaxed text-[#202124] focus:bg-[#FFFFFF] focus:border-[#1A73E8] focus:outline-none"
        />

        {/* Save & Run Buttons */}
        <div className="grid grid-cols-2 gap-2.5">
          <button
            type="button"
            onClick={() => void handleSave()}
            className="flex items-center justify-center gap-1.5 rounded-full bg-[#F1F3F4] py-2.5 text-[14px] font-medium text-[#202124] active:scale-95 transition-transform"
          >
            <Save className="h-4 w-4" />
            保存脚本
          </button>
          <button
            type="button"
            disabled={state.estop}
            onClick={() => void handleRunToggle()}
            className={`flex items-center justify-center gap-1.5 rounded-full py-2.5 text-[14px] font-medium text-white active:scale-95 transition-transform disabled:opacity-45 ${
              isRunning ? 'bg-[#D93025]' : 'bg-[#1A73E8]'
            }`}
          >
            {isRunning ? <Square className="h-4 w-4" /> : <Play className="h-4 w-4" />}
            {isRunning ? '停止运行' : '运行脚本'}
          </button>
        </div>
      </div>

      {/* Live Output Log */}
      <div className="m3-card rounded-2xl p-4 space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-[14px] font-semibold text-[#202124]">实时日志</span>
          <button type="button" onClick={onClearLogs} className="text-[12px] text-[#5F6368]">
            清空
          </button>
        </div>
        <div className="rounded-xl bg-[#F8F9FA] border border-[#E0E3E7] p-3 font-mono text-[12px] max-h-36 overflow-y-auto space-y-1">
          {logs.length === 0 ? (
            <div className="text-[#80868B]">暂无日志…</div>
          ) : (
            logs.slice(-12).map((l) => (
              <div
                key={l.id}
                className={
                  l.level === 'error'
                    ? 'text-[#D93025]'
                    : l.level === 'warn'
                      ? 'text-[#B06000]'
                      : 'text-[#3C4043]'
                }
              >
                {l.msg}
              </div>
            ))
          )}
        </div>
      </div>

      {/* Pi Bridge Deploy Hint */}
      <div className="m3-card rounded-2xl p-4 space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-[13px] font-semibold text-[#202124]">树莓派解锁全传感器命令</span>
          <button
            type="button"
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(deployCmd);
                onNotify('部署命令已复制');
              } catch {
                onNotify(deployCmd);
              }
            }}
            className="flex items-center gap-1 rounded-full bg-[#F1F3F4] px-2.5 py-1 text-[12px] text-[#202124]"
          >
            <Copy className="h-3 w-3" />
            复制
          </button>
        </div>
        <code className="block rounded-xl bg-[#F8F9FA] border border-[#E0E3E7] px-3 py-2 font-mono text-[12px] text-[#1A73E8] overflow-x-auto">
          {deployCmd}
        </code>
      </div>
    </div>
  );
};
