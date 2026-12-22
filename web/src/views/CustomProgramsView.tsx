import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  BookOpen,
  CheckCircle2,
  Copy,
  FilePlus2,
  Play,
  Save,
  ShieldCheck,
  Square,
  Trash2,
  X,
  XCircle,
} from 'lucide-react';
import { api } from '../api/client';
import { LogConsole } from '../components/LogConsole';
import type { LogEntry, ProgramItem, StatusPayload, ValidateResult } from '../types';

interface CustomProgramsViewProps {
  status: StatusPayload;
  logs: LogEntry[];
  onClearLogs: () => void;
  onRefreshStatus: () => void;
  onNotify: (msg: string, level?: 'info' | 'success' | 'warn' | 'error') => void;
}

interface TemplatePreset {
  id: string;
  label: string;
  name: string;
  description: string;
  default_params: Record<string, unknown>;
  code: string;
}

const PROGRAM_TEMPLATES: TemplatePreset[] = [
  {
    id: 'anti_jitter_pid_demo',
    label: '防抖 PID 追踪模板',
    name: '自定义防抖 PID 追踪',
    description: '带 EMA 滤波、滞回死区与单帧步长限幅的机械臂防抖追踪脚本',
    default_params: { kp: 0.055, ema_alpha: 0.35, deadband_in_px: 12, deadband_out_px: 22 },
    code: `"""防抖 PID 视觉追踪自定义模板"""

_st = {"ema_x": None, "locked": False, "pan": 0.0}

def setup(robot, params):
    _st["params"] = params
    robot.set_pwm_servos({1: -18, 3: 30, 4: -48, 5: 50, 6: 0}, duration_ms=550)
    robot.log("防抖 PID 追踪模板已启动")

def step(robot, frame, sensors):
    p = sensors.get("params") or _st["params"]
    blobs = detect_color_blobs(frame, colors=["red"])
    if not blobs:
        robot.stop_motors()
        return frame
    cx = float(blobs[0]["cx"])
    alpha = float(p.get("ema_alpha", 0.35))
    _st["ema_x"] = cx if _st["ema_x"] is None else alpha * cx + (1.0 - alpha) * _st["ema_x"]
    err = _st["ema_x"] - 320.0
    db_in = float(p.get("deadband_in_px", 12))
    db_out = float(p.get("deadband_out_px", 22))
    if _st["locked"] and abs(err) > db_out:
        _st["locked"] = False
    elif not _st["locked"] and abs(err) < db_in:
        _st["locked"] = True
    if not _st["locked"]:
        delta = max(-2.0, min(2.0, -float(p.get("kp", 0.055)) * err))
        _st["pan"] = max(-85.0, min(85.0, _st["pan"] + delta))
        robot.set_pwm_servos({6: round(_st["pan"], 1)}, duration_ms=65)
    robot.set_telemetry({"locked": _st["locked"], "filtered_err_x": round(err, 1)})
    return frame

def teardown(robot):
    robot.stop_motors()
    robot.home_arm(550)
`,
  },
  {
    id: 'sonar_guardian_demo',
    label: '超声波声光哨兵',
    name: '超声波声光警戒哨兵',
    description: '实时读取超声波距离，靠近障碍物时自动变红报警并驱动机械臂抬起警示',
    default_params: { alert_cm: 25, patrol_speed: 40 },
    code: `"""MasterPi Studio 自定义多传感器程序示例"""

_cfg = {"alert_cm": 25.0}

def setup(robot, params):
    _cfg["alert_cm"] = float(params.get("alert_cm", 25.0))
    robot.home_arm(600)
    robot.set_sonar_rgb(24, 128, 56)
    robot.set_board_rgb(-1, 26, 115, 232)
    robot.log(f"哨兵程序已初始化，告警阈值: {_cfg['alert_cm']} cm")

def step(robot, frame, sensors):
    dist = float(sensors.get("distance_cm", 100.0))
    alert_cm = _cfg["alert_cm"]

    if dist < alert_cm:
        robot.stop_motors()
        robot.set_sonar_rgb(217, 48, 37)
        robot.set_board_rgb(-1, 217, 48, 37)
        robot.set_buzzer("alert", 2200, 140)
        robot.set_pwm_servos({1: -40, 3: 30, 6: 0}, duration_ms=300)
        robot.set_telemetry({"phase": "ALERT", "distance_cm": round(dist, 1)})
    else:
        robot.set_sonar_rgb(24, 128, 56)
        robot.set_board_rgb(-1, 26, 115, 232)
        robot.set_telemetry({"phase": "CLEAR", "distance_cm": round(dist, 1)})
    return frame

def teardown(robot):
    robot.stop_motors()
    robot.set_sonar_rgb(26, 115, 232)
    robot.log("哨兵程序已安全退出")
`,
  },
  {
    id: 'patrol_choreography',
    label: '全向巡航 + 机械臂招手',
    name: '麦轮巡航与机械臂编舞',
    description: '结合麦轮横向平移与 5-DOF 机械臂挥手节奏展示',
    default_params: { speed: 45 },
    code: `import math
import time

_state = {"t0": 0.0, "speed": 45}

def setup(robot, params):
    _state["t0"] = time.time()
    _state["speed"] = int(params.get("speed", 45))
    robot.home_arm(600)
    robot.set_buzzer("double", 1900, 120)
    robot.log("开始麦轮与机械臂协同编舞")

def step(robot, frame, sensors):
    t = time.time() - _state["t0"]
    phase = int(t // 2.0) % 4
    pan = int(40 * math.sin(t * 2.5))
    robot.set_pwm_servos({1: -30, 3: 35, 4: -45, 5: 35, 6: pan}, duration_ms=150)

    spd = _state["speed"]
    if phase == 0:
        robot.set_velocity(0.5, 0.0, 0.0, speed=spd)
        robot.set_sonar_rgb(26, 115, 232)
    elif phase == 2:
        robot.set_velocity(-0.5, 0.0, 0.0, speed=spd)
        robot.set_sonar_rgb(24, 128, 56)
    else:
        robot.stop_motors()

    robot.set_telemetry({"phase": f"PHASE_{phase}", "sweep_angle_deg": pan})
    return frame

def teardown(robot):
    robot.stop_motors()
    robot.home_arm(600)
`,
  },
  {
    id: 'blank_skeleton',
    label: '空白标准模板',
    name: '新建自定义程序',
    description: '标准 setup / step / teardown 生命周期模板',
    default_params: {},
    code: `def setup(robot, params):
    robot.home_arm(600)
    robot.log("Program started")

def step(robot, frame, sensors):
    dist = float(sensors.get("distance_cm", 99.0))
    batt = float(sensors.get("battery_v", 7.8))
    robot.set_telemetry({"distance_cm": round(dist, 1), "battery_v": round(batt, 2)})
    return frame

def teardown(robot):
    robot.stop_motors()
`,
  },
];

const API_REFERENCE_ITEMS = [
  { sig: 'setup(robot, params)', desc: '程序启动时调用一次，用于初始化状态与机械臂姿态。' },
  { sig: 'step(robot, frame, sensors) -> frame', desc: '主循环钩子（约 12 Hz），接收相机帧、传感器字典与实时热参数 sensors["params"]。' },
  { sig: 'teardown(robot)', desc: '停止或急停时保证调用，用于刹停电机与复位。' },
  { sig: 'robot.set_velocity(vx, vy, omega=0.0, speed=60)', desc: '全向麦轮：vx 左右平移、vy 前后移动、omega 自旋 [-1..1]，speed 0..100。' },
  { sig: 'robot.set_pwm_servos({1: deg, 3: deg, ...}, duration_ms=300)', desc: '多舵机原子控制，自动限位（ID1: -90..6°，ID3..6: -90..90°）。' },
  { sig: 'robot.home_arm(duration_ms=1000) / robot.move_arm_ik(x, y, z)', desc: '机械臂归位或笛卡尔坐标逆运动学移动 (cm)。' },
  { sig: 'robot.set_sonar_rgb(r, g, b) / robot.set_board_rgb(idx, r, g, b)', desc: '控制超声波模块与主板双 RGB 灯珠 (0..255)。' },
  { sig: 'robot.set_buzzer(pattern, freq_hz, duration_ms)', desc: '蜂鸣器发声（beep / double / alert / victory / custom）。' },
  { sig: 'sensors["distance_cm"] / sensors["battery_v"] / sensors["params"]', desc: '实时超声波距离 (cm)、电池电压 (V) 与在线热更新参数字典。' },
];

export const CustomProgramsView: React.FC<CustomProgramsViewProps> = ({
  status,
  logs,
  onClearLogs,
  onRefreshStatus,
  onNotify,
}) => {
  const [programs, setPrograms] = useState<ProgramItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [progId, setProgId] = useState('my_masterpi_program');
  const [progName, setProgName] = useState('自定义防抖 PID 追踪');
  const [progDesc, setProgDesc] = useState(PROGRAM_TEMPLATES[0].description);
  const [code, setCode] = useState(PROGRAM_TEMPLATES[0].code);
  const [paramsText, setParamsText] = useState(
    JSON.stringify(PROGRAM_TEMPLATES[0].default_params, null, 2)
  );
  const [isBuiltin, setIsBuiltin] = useState(false);
  const [validation, setValidation] = useState<ValidateResult | null>(null);
  const [apiDrawerOpen, setApiDrawerOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const activeProgram = status.telemetry.active_program;
  const stockOnlyWarn = status.transport === 'stock_rpc';

  const loadPrograms = useCallback(async () => {
    try {
      const res = await api.getPrograms();
      setPrograms(res.programs ?? []);
    } catch (err) {
      onNotify(`加载程序列表失败: ${(err as Error).message}`, 'error');
    }
  }, [onNotify]);

  useEffect(() => {
    void loadPrograms();
  }, [loadPrograms]);

  const selectProgram = (item: ProgramItem) => {
    setSelectedId(item.id);
    setProgId(item.id);
    setProgName(item.name);
    setProgDesc(item.description);
    setCode(item.code);
    setParamsText(JSON.stringify(item.default_params ?? {}, null, 2));
    setIsBuiltin(Boolean(item.builtin));
    setValidation(null);
  };

  const applyTemplate = (tpl: TemplatePreset) => {
    setSelectedId(null);
    setProgId(`${tpl.id}_${Math.floor(Date.now() % 1000)}`);
    setProgName(tpl.name);
    setProgDesc(tpl.description);
    setCode(tpl.code);
    setParamsText(JSON.stringify(tpl.default_params, null, 2));
    setIsBuiltin(false);
    setValidation(null);
  };

  const cloneCurrentAsCustom = () => {
    const cleanBase = progId.replace(/[^a-zA-Z0-9_-]/g, '_');
    setSelectedId(null);
    setProgId(`${cleanBase}_custom`);
    setProgName(`${progName} (副本)`);
    setIsBuiltin(false);
    setValidation(null);
    onNotify('已复制为可编辑的自定义程序', 'info');
  };

  const parseParams = (): Record<string, unknown> | null => {
    try {
      const trimmed = paramsText.trim();
      if (!trimmed) return {};
      const parsed = JSON.parse(trimmed);
      if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
        throw new Error('参数 JSON 必须是对象格式 {}');
      }
      return parsed as Record<string, unknown>;
    } catch (err) {
      onNotify(`参数 JSON 解析失败: ${(err as Error).message}`, 'error');
      return null;
    }
  };

  const handleValidate = async (): Promise<boolean> => {
    setBusy(true);
    try {
      const res = await api.validateProgram(code);
      setValidation(res);
      if (res.valid) {
        onNotify('AST 语法检查通过', 'success');
      } else {
        onNotify(`语法检查发现 ${res.errors.length} 个问题`, 'warn');
      }
      return res.valid;
    } catch (err) {
      onNotify(`校验失败: ${(err as Error).message}`, 'error');
      return false;
    } finally {
      setBusy(false);
    }
  };

  const handleSave = async (): Promise<string | null> => {
    if (isBuiltin) {
      onNotify('内置任务只读，请点击「另存副本」后再编辑保存', 'warn');
      return null;
    }
    const cleanId = progId.trim().replace(/[^a-zA-Z0-9_-]/g, '_');
    if (!cleanId) {
      onNotify('程序 ID 不能为空', 'warn');
      return null;
    }
    const parsedParams = parseParams();
    if (parsedParams === null) return null;

    setBusy(true);
    try {
      await api.saveProgram({
        id: cleanId,
        name: progName.trim() || cleanId,
        description: progDesc.trim(),
        code,
        default_params: parsedParams,
      });
      setProgId(cleanId);
      setSelectedId(cleanId);
      await loadPrograms();
      onNotify(`程序已保存：${cleanId}`, 'success');
      return cleanId;
    } catch (err) {
      onNotify(`保存失败: ${(err as Error).message}`, 'error');
      return null;
    } finally {
      setBusy(false);
    }
  };

  const handleRun = async () => {
    const parsedParams = parseParams();
    if (parsedParams === null) return;
    let targetId = progId.trim();
    if (!isBuiltin) {
      const savedId = await handleSave();
      if (!savedId) return;
      targetId = savedId;
    }
    setBusy(true);
    try {
      await api.startProgram(targetId, parsedParams);
      await onRefreshStatus();
      onNotify(`已启动程序：${targetId}`, 'success');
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
      onNotify('已停止运行中的程序', 'info');
    } catch (err) {
      onNotify(`停止失败: ${(err as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (id: string) => {
    setBusy(true);
    try {
      await api.deleteProgram(id);
      if (selectedId === id) applyTemplate(PROGRAM_TEMPLATES[0]);
      await loadPrograms();
      onNotify(`已删除自定义程序 ${id}`, 'info');
    } catch (err) {
      onNotify(`删除失败: ${(err as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleEditorKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Tab') {
      e.preventDefault();
      const el = e.currentTarget;
      const start = el.selectionStart;
      const end = el.selectionEnd;
      const next = code.slice(0, start) + '    ' + code.slice(end);
      setCode(next);
      requestAnimationFrame(() => {
        if (textareaRef.current) {
          textareaRef.current.selectionStart = textareaRef.current.selectionEnd = start + 4;
        }
      });
    } else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's') {
      e.preventDefault();
      void handleSave();
    }
  };

  const lines = code.split('\n');
  const customList = programs.filter((p) => !p.builtin);
  const builtinList = programs.filter((p) => p.builtin);
  const isCurrentRunning = Boolean(activeProgram) && activeProgram === progId.trim();

  return (
    <div className="space-y-6">
      {stockOnlyWarn && (
        <div className="rounded-2xl border border-[#F9AB00]/40 bg-[#FEF7E0] px-5 py-3.5 text-[13px] text-[#7A4100]">
          当前处于原厂 Zero-Mod 协议：可在线编写和语法校验，但运行自定义 Python 脚本需连接已部署 <code className="font-mono">pi_bridge (:9040)</code> 的树莓派或切至虚拟仿真模式。
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left Explorer (3 cols) */}
        <div className="lg:col-span-3 g-surface rounded-2xl p-5 space-y-5">
          <div className="flex items-center justify-between">
            <h2 className="text-[15px] font-semibold text-[#202124]">程序库</h2>
            <button
              type="button"
              onClick={() => applyTemplate(PROGRAM_TEMPLATES[3])}
              className="flex items-center gap-1 rounded-full bg-[#E8F0FE] px-3 py-1 text-[12px] font-medium text-[#1A73E8] hover:bg-[#D2E3FC] transition-colors"
            >
              <FilePlus2 className="h-3.5 w-3.5" />
              新建
            </button>
          </div>

          <div className="space-y-2">
            <div className="text-[12px] font-medium text-[#5F6368]">快速模板</div>
            <div className="space-y-1">
              {PROGRAM_TEMPLATES.map((tpl) => (
                <button
                  key={tpl.id}
                  type="button"
                  onClick={() => applyTemplate(tpl)}
                  className="w-full text-left rounded-xl px-3 py-2 text-[13px] text-[#202124] hover:bg-[#F1F3F4] transition-colors"
                >
                  {tpl.label}
                </button>
              ))}
            </div>
          </div>

          <div className="pt-4 border-t border-[#E0E3E7] space-y-2">
            <div className="text-[12px] font-medium text-[#5F6368]">
              自定义脚本 ({customList.length})
            </div>
            {customList.length === 0 ? (
              <p className="text-[12px] text-[#80868B] px-1">暂无已保存脚本</p>
            ) : (
              <div className="space-y-1">
                {customList.map((p) => (
                  <div
                    key={p.id}
                    className={`flex items-center justify-between rounded-xl px-3 py-2 text-[13px] transition-colors ${
                      selectedId === p.id
                        ? 'bg-[#E8F0FE] text-[#1A73E8] font-medium'
                        : 'text-[#202124] hover:bg-[#F1F3F4]'
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => selectProgram(p)}
                      className="truncate text-left flex-1"
                    >
                      {p.name || p.id}
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDelete(p.id)}
                      aria-label="删除程序"
                      className="rounded-full p-1 text-[#80868B] hover:text-[#D93025]"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {builtinList.length > 0 && (
            <div className="pt-4 border-t border-[#E0E3E7] space-y-2">
              <div className="text-[12px] font-medium text-[#5F6368]">内置任务源码参考</div>
              <div className="space-y-1">
                {builtinList.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => selectProgram(p)}
                    className={`w-full text-left rounded-xl px-3 py-2 text-[12px] truncate transition-colors ${
                      selectedId === p.id
                        ? 'bg-[#E8F0FE] text-[#1A73E8] font-medium'
                        : 'text-[#5F6368] hover:bg-[#F1F3F4] hover:text-[#202124]'
                    }`}
                  >
                    {p.id}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right Code Studio (9 cols) */}
        <div className="lg:col-span-9 space-y-5">
          {/* Toolbar & Metadata */}
          <div className="g-surface rounded-2xl p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 flex-1 min-w-[260px]">
                <input
                  type="text"
                  value={progId}
                  disabled={isBuiltin}
                  onChange={(e) => setProgId(e.target.value)}
                  placeholder="program_id"
                  className="rounded-xl border border-[#DADCE0] bg-[#FFFFFF] px-3.5 py-2 font-mono text-[13px] text-[#202124] focus:border-[#1A73E8] focus:outline-none disabled:bg-[#F8F9FA] disabled:text-[#5F6368]"
                />
                <input
                  type="text"
                  value={progName}
                  disabled={isBuiltin}
                  onChange={(e) => setProgName(e.target.value)}
                  placeholder="程序名称"
                  className="rounded-xl border border-[#DADCE0] bg-[#FFFFFF] px-3.5 py-2 text-[13px] text-[#202124] focus:border-[#1A73E8] focus:outline-none disabled:bg-[#F8F9FA] disabled:text-[#5F6368]"
                />
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => setApiDrawerOpen((v) => !v)}
                  className="flex items-center gap-1.5 rounded-full bg-[#F1F3F4] px-3.5 py-2 text-[13px] font-medium text-[#202124] hover:bg-[#E8EAED] transition-colors"
                >
                  <BookOpen className="h-3.5 w-3.5 text-[#5F6368]" />
                  API 速查
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleValidate}
                  className="flex items-center gap-1.5 rounded-full bg-[#F1F3F4] px-3.5 py-2 text-[13px] font-medium text-[#202124] hover:bg-[#E8EAED] transition-colors"
                >
                  <ShieldCheck className="h-3.5 w-3.5 text-[#188038]" />
                  校验
                </button>
                {isBuiltin ? (
                  <button
                    type="button"
                    onClick={cloneCurrentAsCustom}
                    className="flex items-center gap-1.5 rounded-full bg-[#E8F0FE] px-4 py-2 text-[13px] font-medium text-[#1A73E8] hover:bg-[#D2E3FC] transition-colors"
                  >
                    <Copy className="h-3.5 w-3.5" />
                    另存副本
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleSave()}
                    className="flex items-center gap-1.5 rounded-full bg-[#F1F3F4] px-4 py-2 text-[13px] font-medium text-[#202124] hover:bg-[#E8EAED] transition-colors"
                  >
                    <Save className="h-3.5 w-3.5" />
                    保存
                  </button>
                )}
                {isCurrentRunning ? (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={handleStop}
                    className="flex items-center gap-1.5 rounded-full bg-[#FCE8E6] px-5 py-2 text-[13px] font-medium text-[#D93025] hover:bg-[#FAD2CF] transition-colors"
                  >
                    <Square className="h-3.5 w-3.5" />
                    停止
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={busy || status.telemetry.estop || stockOnlyWarn}
                    onClick={handleRun}
                    className="flex items-center gap-1.5 rounded-full bg-[#1A73E8] px-5 py-2 text-[13px] font-medium text-white hover:bg-[#1557B0] active:scale-[0.98] transition-colors disabled:opacity-45"
                  >
                    <Play className="h-3.5 w-3.5" />
                    运行
                  </button>
                )}
              </div>
            </div>

            {validation && (
              <div
                className={`flex items-start gap-2.5 rounded-xl px-4 py-2.5 text-[13px] ${
                  validation.valid
                    ? 'bg-[#E6F4EA] text-[#137333]'
                    : 'bg-[#FCE8E6] text-[#A50E0E]'
                }`}
              >
                {validation.valid ? (
                  <CheckCircle2 className="h-4 w-4 mt-0.5 shrink-0" />
                ) : (
                  <XCircle className="h-4 w-4 mt-0.5 shrink-0" />
                )}
                <div>
                  {validation.valid
                    ? `AST 语法校验通过 · setup=${validation.has_setup ? '有' : '无'} · step=${validation.has_step ? '有' : '无'}`
                    : validation.errors.join('；')}
                </div>
              </div>
            )}

            {apiDrawerOpen && (
              <div className="rounded-xl bg-[#F8F9FA] border border-[#E0E3E7] p-4 space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-[13px] font-semibold text-[#202124]">MasterPi Python 运行时 API</span>
                  <button
                    type="button"
                    onClick={() => setApiDrawerOpen(false)}
                    className="rounded-full p-1 text-[#5F6368] hover:bg-[#E8EAED]"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-[12px]">
                  {API_REFERENCE_ITEMS.map((item) => (
                    <div key={item.sig} className="space-y-0.5">
                      <code className="font-mono text-[#1A73E8] font-medium">{item.sig}</code>
                      <div className="text-[#5F6368]">{item.desc}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Clean Light Code Editor with Line Numbers */}
            <div className="rounded-xl border border-[#E0E3E7] bg-[#F8F9FA] overflow-hidden flex">
              <div
                aria-hidden="true"
                className="select-none border-r border-[#E0E3E7] bg-[#F1F3F4]/70 px-3 py-3 text-right font-mono text-[12px] leading-6 text-[#80868B] tabular-nums"
              >
                {lines.map((_, i) => (
                  <div key={i}>{i + 1}</div>
                ))}
              </div>
              <textarea
                ref={textareaRef}
                value={code}
                readOnly={isBuiltin}
                spellCheck={false}
                onKeyDown={handleEditorKeyDown}
                onChange={(e) => setCode(e.target.value)}
                rows={Math.max(16, Math.min(26, lines.length + 1))}
                className="flex-1 bg-transparent px-4 py-3 font-mono text-[13px] leading-6 text-[#202124] focus:outline-none resize-y"
              />
            </div>

            {/* Params JSON */}
            <div className="space-y-1.5">
              <label className="block text-[12px] font-medium text-[#5F6368]">
                启动参数 (JSON)
              </label>
              <textarea
                value={paramsText}
                onChange={(e) => setParamsText(e.target.value)}
                rows={3}
                spellCheck={false}
                className="w-full rounded-xl border border-[#DADCE0] bg-[#FFFFFF] px-3.5 py-2.5 font-mono text-[12px] text-[#202124] focus:border-[#1A73E8] focus:outline-none"
              />
            </div>
          </div>

          <LogConsole
            logs={logs}
            onClear={onClearLogs}
            title="脚本标准输出与遥测日志"
            heightClass="h-44"
          />
        </div>
      </div>
    </div>
  );
};
