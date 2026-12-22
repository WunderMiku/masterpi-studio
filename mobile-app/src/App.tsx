import React, { useEffect, useState } from 'react';
import {
  AlertOctagon,
  Code2,
  Gamepad2,
  LayoutGrid,
  ShieldCheck,
  SlidersHorizontal,
} from 'lucide-react';
import { ConnectSheet } from './components/ConnectSheet';
import { robotClient, triggerHaptic } from './engine/robotClient';
import type { LogEntry, MobileTab, PidSample, RobotState } from './types';
import { MobileModesView } from './views/MobileModesView';
import { MobilePidView } from './views/MobilePidView';
import { MobileProgramsView } from './views/MobileProgramsView';
import { MobileTeleopView } from './views/MobileTeleopView';

const BOTTOM_TABS: Array<{ id: MobileTab; label: string; icon: typeof Gamepad2 }> = [
  { id: 'teleop', label: '遥控', icon: Gamepad2 },
  { id: 'pid', label: 'PID 调参', icon: SlidersHorizontal },
  { id: 'modes', label: '模式', icon: LayoutGrid },
  { id: 'programs', label: '程序', icon: Code2 },
];

export const App: React.FC = () => {
  const [tab, setTab] = useState<MobileTab>('teleop');
  const [state, setState] = useState<RobotState>(() => robotClient.getState());
  const [logs, setLogs] = useState<LogEntry[]>(() => robotClient.getLogs());
  const [pidSamples, setPidSamples] = useState<PidSample[]>(() => robotClient.getPidSamples());
  const [connectOpen, setConnectOpen] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    const u1 = robotClient.subscribe(setState);
    const u2 = robotClient.subscribeLogs(setLogs);
    const u3 = robotClient.subscribePid(setPidSamples);
    return () => {
      u1();
      u2();
      u3();
    };
  }, []);

  const notify = (msg: string) => {
    setToast(msg);
    window.setTimeout(() => {
      setToast((cur) => (cur === msg ? null : cur));
    }, 2600);
  };

  const transportLabel =
    state.transport === 'bridge'
      ? '桥接'
      : state.transport === 'stock_rpc'
        ? '原厂'
        : '虚拟仿真';

  return (
    <div className="app-shell mx-auto w-full max-w-[480px] relative">
      {/* Compact Native Mobile Top App Bar matching Stitch mobile_teleop.png */}
      <header className="app-header shrink-0 bg-[#FFFFFF] border-b border-[#E0E3E7]">
        <div className="flex h-14 items-center justify-between gap-2 px-3.5">
          {/* Left: App Icon + Title */}
          <div className="flex items-center gap-2 min-w-0">
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#E8F0FE] text-[#1A73E8] shrink-0">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
                <circle cx="12" cy="12" r="3.2" />
                <path d="M12 3v5.5M12 15.5V21M3 12h5.5M15.5 12H21" strokeLinecap="round" />
              </svg>
            </div>
            <span className="text-[16px] font-semibold tracking-[-0.02em] text-[#202124] truncate">
              MasterPi
            </span>
          </div>

          {/* Right: Clickable Status Pill + Crimson E-STOP Pill */}
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => {
                triggerHaptic('light');
                setConnectOpen(true);
              }}
              className="flex items-center gap-1.5 rounded-full bg-[#F1F3F4] px-3 py-1.5 text-[12px] font-medium text-[#202124] active:bg-[#E8F0FE] transition-colors"
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  state.connected ? 'bg-[#188038] animate-g-breathe' : 'bg-[#9AA0A6]'
                }`}
              />
              <span className="tabular-nums">
                {transportLabel} · {state.batteryV.toFixed(1)}V
              </span>
            </button>

            {state.estop ? (
              <button
                type="button"
                onClick={() => void robotClient.clearEstop()}
                className="flex items-center gap-1 rounded-full bg-[#188038] px-3.5 py-1.5 text-[13px] font-semibold text-white active:scale-95 transition-transform"
              >
                <ShieldCheck className="h-3.5 w-3.5" />
                解除
              </button>
            ) : (
              <button
                type="button"
                onClick={() => void robotClient.triggerEstop()}
                className="flex items-center gap-1 rounded-full bg-[#D93025] px-3.5 py-1.5 text-[13px] font-semibold text-white active:scale-95 transition-transform"
              >
                <AlertOctagon className="h-3.5 w-3.5" />
                急停
              </button>
            )}
          </div>
        </div>

        {/* Latched E-STOP Banner */}
        {state.estop && (
          <div className="flex items-center justify-between bg-[#FCE8E6] px-4 py-2 text-[12px] font-medium text-[#A50E0E]">
            <span>急停已锁定：所有电机与任务已停机</span>
            <button
              type="button"
              onClick={() => void robotClient.clearEstop()}
              className="rounded-full bg-[#FFFFFF] px-3 py-0.5 text-[#A50E0E]"
            >
              解除急停
            </button>
          </div>
        )}
      </header>

      {/* Scrollable Portrait Content Area */}
      <main className="app-scroll px-3.5 py-3.5">
        {tab === 'teleop' && <MobileTeleopView state={state} onNotify={notify} />}
        {tab === 'pid' && (
          <MobilePidView state={state} pidSamples={pidSamples} onNotify={notify} />
        )}
        {tab === 'modes' && <MobileModesView state={state} onNotify={notify} />}
        {tab === 'programs' && (
          <MobileProgramsView
            state={state}
            logs={logs}
            onClearLogs={() => robotClient.clearLogs()}
            onNotify={notify}
          />
        )}
      </main>

      {/* Material 3 4-Tab Bottom Navigation Bar matching Stitch mobile_teleop.png */}
      <nav
        aria-label="底部应用导航"
        className="app-bottom-nav shrink-0 grid grid-cols-4 border-t border-[#E0E3E7] bg-[#FFFFFF] px-2 pt-2"
      >
        {BOTTOM_TABS.map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                triggerHaptic('light');
                setTab(item.id);
              }}
              className="flex flex-col items-center justify-center gap-1 py-1"
            >
              <span
                className={`flex h-8 w-14 items-center justify-center rounded-full transition-colors ${
                  active ? 'bg-[#E8F0FE] text-[#1A73E8]' : 'text-[#5F6368]'
                }`}
              >
                <Icon className="h-[19px] w-[19px]" />
              </span>
              <span
                className={`text-[11px] leading-none ${
                  active ? 'font-semibold text-[#1A73E8]' : 'font-medium text-[#5F6368]'
                }`}
              >
                {item.label}
              </span>
            </button>
          );
        })}
      </nav>

      {/* Material 3 Connection & Wi-Fi Bottom Sheet */}
      <ConnectSheet
        open={connectOpen}
        state={state}
        onClose={() => setConnectOpen(false)}
        onNotify={notify}
      />

      {/* Floating Mobile Snackbar above Bottom Nav */}
      {toast && (
        <div className="pointer-events-none fixed left-1/2 bottom-20 z-50 -translate-x-1/2 w-[90vw] max-w-sm flex justify-center">
          <div className="rounded-2xl bg-[#202124]/95 px-4 py-2.5 text-[12.5px] font-medium leading-snug text-white shadow-lg text-center break-words">
            {toast}
          </div>
        </div>
      )}
    </div>
  );
};

export default App;
