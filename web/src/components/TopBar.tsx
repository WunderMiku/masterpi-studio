import React, { useEffect, useRef, useState } from 'react';
import {
  AlertOctagon,
  ChevronDown,
  Cpu,
  Plug,
  RefreshCw,
  ShieldCheck,
  Unplug,
  Wifi,
  Zap,
} from 'lucide-react';
import { api } from '../api/client';
import type {
  ConnectMode,
  DiscoveredDevice,
  HwRevSetting,
  StatusPayload,
  TransportMode,
  WorkspaceTab,
} from '../types';

interface TopBarProps {
  status: StatusPayload;
  wsConnected: boolean;
  activeTab: WorkspaceTab;
  onSelectTab: (tab: WorkspaceTab) => void;
  onTriggerEstop: () => void;
  onClearEstop: () => void;
  onOpenWifiModal: () => void;
  onRefreshStatus: () => void;
  onNotify: (msg: string, level?: 'info' | 'success' | 'warn' | 'error') => void;
}

const NAV_TABS: Array<{ id: WorkspaceTab; label: string }> = [
  { id: 'teleop', label: '驾驶舱' },
  { id: 'missions', label: 'PID 与任务' },
  { id: 'stock', label: '原厂模式' },
  { id: 'programs', label: '自定义程序' },
  { id: 'docs', label: '部署指南' },
];

const TRANSPORT_META: Record<
  TransportMode,
  { zh: string; dotClass: string; pillClass: string }
> = {
  simulator: {
    zh: '虚拟仿真',
    dotClass: 'bg-[#1A73E8]',
    pillClass: 'bg-[#E8F0FE] text-[#1A73E8] hover:bg-[#D2E3FC]',
  },
  stock_rpc: {
    zh: '原厂协议',
    dotClass: 'bg-[#B06000]',
    pillClass: 'bg-[#FEF7E0] text-[#B06000] hover:bg-[#FEEFC3]',
  },
  bridge: {
    zh: '树莓派桥接',
    dotClass: 'bg-[#188038]',
    pillClass: 'bg-[#E6F4EA] text-[#188038] hover:bg-[#CEEAD6]',
  },
};

export const TopBar: React.FC<TopBarProps> = ({
  status,
  wsConnected,
  activeTab,
  onSelectTab,
  onTriggerEstop,
  onClearEstop,
  onOpenWifiModal,
  onRefreshStatus,
  onNotify,
}) => {
  const [popoverOpen, setPopoverOpen] = useState(false);
  const [discovering, setDiscovering] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [devices, setDevices] = useState<DiscoveredDevice[]>([]);
  const [manualHost, setManualHost] = useState(status.host || '192.168.149.1');
  const [connectMode, setConnectMode] = useState<ConnectMode>('auto');
  const [hwRev, setHwRev] = useState<HwRevSetting>('auto');
  const [showAdvancedPorts, setShowAdvancedPorts] = useState(false);
  const [rpcPort, setRpcPort] = useState(9030);
  const [bridgePort, setBridgePort] = useState(9040);
  const [videoPort, setVideoPort] = useState(8080);

  const popoverRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!popoverOpen) return;
    const onOutside = (e: MouseEvent) => {
      if (popoverRef.current && !popoverRef.current.contains(e.target as Node)) {
        setPopoverOpen(false);
      }
    };
    document.addEventListener('mousedown', onOutside);
    return () => document.removeEventListener('mousedown', onOutside);
  }, [popoverOpen]);

  const { telemetry } = status;
  const transportMeta = TRANSPORT_META[status.transport] ?? TRANSPORT_META.simulator;

  const batteryV = Number(telemetry.battery_v ?? 0);
  const batteryCritical = batteryV > 0 && batteryV < 6.6;
  const batteryWarn = telemetry.battery_low || (batteryV > 0 && batteryV < 7.0);
  const ultrasonicCm = Number(telemetry.ultrasonic_cm ?? 0);
  const rttMs = Number(status.latency_ms ?? 0);

  const handleDiscover = async () => {
    setDiscovering(true);
    try {
      const res = await api.discover();
      const found = res.devices ?? [];
      setDevices(found);
      if (found.length === 0) {
        onNotify('未在局域网发现 MasterPi 设备，可检查 Wi-Fi 或使用 AP 直连', 'warn');
      } else {
        onNotify(`扫描完成，发现 ${found.length} 台 MasterPi 设备`, 'success');
      }
    } catch (err) {
      onNotify(`局域网扫描失败: ${(err as Error).message}`, 'error');
    } finally {
      setDiscovering(false);
    }
  };

  const handleConnect = async (opts: {
    mode: ConnectMode;
    host: string;
    hw_rev?: HwRevSetting;
  }) => {
    setConnecting(true);
    try {
      await api.connect({
        mode: opts.mode,
        host: opts.host,
        hw_rev: opts.hw_rev ?? hwRev,
        rpc_port: rpcPort,
        bridge_port: bridgePort,
        video_port: videoPort,
      });
      await onRefreshStatus();
      onNotify(`已连接 ${opts.host} (${opts.mode})`, 'success');
      setPopoverOpen(false);
    } catch (err) {
      onNotify(`连接失败: ${(err as Error).message}`, 'error');
    } finally {
      setConnecting(false);
    }
  };

  const handleDisconnect = async () => {
    setConnecting(true);
    try {
      await api.disconnect();
      await onRefreshStatus();
      onNotify('已安全断开当前连接', 'info');
    } catch (err) {
      onNotify(`断开失败: ${(err as Error).message}`, 'error');
    } finally {
      setConnecting(false);
    }
  };

  return (
    <header className="sticky top-0 z-40 select-none bg-[#FFFFFF]/95 backdrop-blur-md border-b border-[#E0E3E7]">
      <div className="mx-auto max-w-[1360px] flex h-[60px] items-center justify-between gap-2 sm:gap-4 px-3 sm:px-6 lg:px-8">
        {/* Brand Wordmark */}
        <div className="flex items-center gap-2 sm:gap-3 shrink-0 min-w-0">
          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#E8F0FE] text-[#1A73E8] shrink-0">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1">
              <circle cx="12" cy="12" r="3.2" />
              <path d="M12 3v5.5M12 15.5V21M3 12h5.5M15.5 12H21" strokeLinecap="round" />
            </svg>
          </div>
          <span className="text-[15px] sm:text-[16px] font-semibold tracking-[-0.02em] text-[#202124] truncate">
            MasterPi <span className="hidden sm:inline font-normal text-[#5F6368]">Studio</span>
          </span>
        </div>

        {/* Centered Segmented Pill Navigation (Desktop) */}
        <nav
          aria-label="主工作区导航"
          className="hidden md:flex items-center rounded-full bg-[#F1F3F4] p-1 gap-0.5"
        >
          {NAV_TABS.map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => onSelectTab(tab.id)}
                className={`rounded-full px-4 py-1.5 text-[13px] font-medium transition-colors duration-150 ${
                  active
                    ? 'bg-[#FFFFFF] text-[#1A73E8] shadow-[0_1px_2px_rgba(60,64,67,0.12)]'
                    : 'text-[#5F6368] hover:text-[#202124]'
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </nav>

        {/* Right: Quiet Connection Trigger + Tabular Telemetry + Calm Crimson E-STOP */}
        <div className="flex items-center gap-2 sm:gap-3 shrink-0">
          {/* Quiet tabular telemetry (desktop wide) */}
          <div className="hidden xl:flex items-center gap-4 text-[13px] tabular-nums text-[#5F6368] pr-1">
            <span
              className={
                batteryCritical
                  ? 'text-[#D93025] font-semibold'
                  : batteryWarn
                    ? 'text-[#B06000] font-medium'
                    : 'text-[#202124]'
              }
              title="2S 锂电池电压（低于 7.0V 预警）"
            >
              {batteryV > 0 ? `${batteryV.toFixed(1)}V` : '--V'}
            </span>
            <span className="text-[#DADCE0]">·</span>
            <span className="text-[#202124]" title="前置超声波实时距离">
              {ultrasonicCm > 0 ? `${ultrasonicCm.toFixed(0)} cm` : '-- cm'}
            </span>
          </div>

          {/* Connection Popover Trigger */}
          <div className="relative" ref={popoverRef}>
            <button
              type="button"
              onClick={() => setPopoverOpen((v) => !v)}
              className={`flex items-center gap-1.5 sm:gap-2 rounded-full px-2.5 sm:px-3.5 py-1.5 text-[12px] sm:text-[13px] font-medium transition-colors duration-150 ${transportMeta.pillClass}`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  status.connected
                    ? `${transportMeta.dotClass} animate-g-breathe`
                    : 'bg-[#9AA0A6]'
                }`}
              />
              <span>{transportMeta.zh}</span>
              <span className="hidden sm:inline tabular-nums opacity-75 text-[12px]">
                {status.connected && wsConnected ? `${rttMs.toFixed(0)}ms` : '离线'}
              </span>
              <ChevronDown className="h-3.5 w-3.5 opacity-70" />
            </button>

            {popoverOpen && (
              <div className="g-popover absolute right-0 top-full mt-2.5 w-[372px] max-w-[92vw] rounded-2xl p-5 z-50">
                <div className="flex items-center justify-between pb-3.5 border-b border-[#E0E3E7]">
                  <div>
                    <div className="text-[14px] font-semibold text-[#202124]">设备连接</div>
                    <div className="text-[12px] text-[#5F6368] tabular-nums mt-0.5">
                      {status.host} · {status.hw_rev} · {status.telemetry.hal_mode}
                    </div>
                  </div>
                  {status.connected && (
                    <button
                      type="button"
                      disabled={connecting}
                      onClick={handleDisconnect}
                      className="flex items-center gap-1 rounded-full bg-[#FCE8E6] px-3 py-1 text-[12px] font-medium text-[#D93025] hover:bg-[#FAD2CF] transition-colors"
                    >
                      <Unplug className="h-3.5 w-3.5" />
                      断开
                    </button>
                  )}
                </div>

                {/* Quick Switch */}
                <div className="grid grid-cols-2 gap-2.5 mt-4">
                  <button
                    type="button"
                    disabled={connecting}
                    onClick={() => handleConnect({ mode: 'simulator', host: '127.0.0.1' })}
                    className="flex items-center justify-center gap-1.5 rounded-xl bg-[#E8F0FE] px-3 py-2.5 text-[13px] font-medium text-[#1A73E8] hover:bg-[#D2E3FC] transition-colors"
                  >
                    <Cpu className="h-4 w-4" />
                    虚拟仿真
                  </button>
                  <button
                    type="button"
                    disabled={connecting}
                    onClick={() => {
                      setManualHost('192.168.149.1');
                      handleConnect({ mode: 'auto', host: '192.168.149.1' });
                    }}
                    className="flex items-center justify-center gap-1.5 rounded-xl bg-[#F1F3F4] px-3 py-2.5 text-[13px] font-medium text-[#202124] hover:bg-[#E8EAED] transition-colors"
                  >
                    <Zap className="h-4 w-4 text-[#188038]" />
                    AP 直连
                  </button>
                </div>

                {/* LAN Discovery */}
                <div className="mt-4 pt-4 border-t border-[#E0E3E7]">
                  <div className="flex items-center justify-between mb-2.5">
                    <span className="text-[13px] font-medium text-[#202124]">
                      局域网扫描 (UDP 9027)
                    </span>
                    <button
                      type="button"
                      disabled={discovering}
                      onClick={handleDiscover}
                      className="flex items-center gap-1.5 rounded-full bg-[#F1F3F4] px-3 py-1 text-[12px] font-medium text-[#202124] hover:bg-[#E8EAED] transition-colors disabled:opacity-50"
                    >
                      <RefreshCw className={`h-3.5 w-3.5 ${discovering ? 'animate-spin' : ''}`} />
                      {discovering ? '扫描中' : '扫描设备'}
                    </button>
                  </div>

                  {devices.length > 0 ? (
                    <div className="space-y-1.5 max-h-36 overflow-y-auto">
                      {devices.map((dev) => (
                        <button
                          key={`${dev.ip}-${dev.device_id}`}
                          type="button"
                          onClick={() => {
                            setManualHost(dev.ip);
                            handleConnect({
                              mode: dev.bridge_available ? 'bridge' : 'auto',
                              host: dev.ip,
                              hw_rev: dev.hw_rev,
                            });
                          }}
                          className="w-full flex items-center justify-between rounded-xl bg-[#F8F9FA] px-3 py-2 text-left hover:bg-[#E8F0FE] transition-colors"
                        >
                          <div>
                            <div className="text-[13px] font-medium text-[#202124] tabular-nums">
                              {dev.ip}
                            </div>
                            <div className="text-[12px] text-[#5F6368]">
                              {dev.device_id} · {dev.hw_rev}
                            </div>
                          </div>
                          <span className="text-[12px] font-medium text-[#1A73E8]">
                            {dev.bridge_available ? 'Bridge' : 'Stock'}
                          </span>
                        </button>
                      ))}
                    </div>
                  ) : (
                    <p className="text-[12px] text-[#5F6368] leading-relaxed">
                      点击扫描自动发现局域网内的 MasterPi 设备。
                    </p>
                  )}
                </div>

                {/* Manual Host */}
                <div className="mt-4 pt-4 border-t border-[#E0E3E7] space-y-3">
                  <div className="grid grid-cols-3 gap-2">
                    <div className="col-span-2">
                      <label className="block text-[12px] text-[#5F6368] mb-1">设备 IP 地址</label>
                      <input
                        type="text"
                        value={manualHost}
                        onChange={(e) => setManualHost(e.target.value)}
                        placeholder="192.168.149.1"
                        className="w-full rounded-xl border border-[#DADCE0] bg-[#FFFFFF] px-3 py-2 text-[13px] tabular-nums text-[#202124] focus:border-[#1A73E8] focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-[12px] text-[#5F6368] mb-1">硬件版本</label>
                      <select
                        value={hwRev}
                        onChange={(e) => setHwRev(e.target.value as HwRevSetting)}
                        className="w-full rounded-xl border border-[#DADCE0] bg-[#FFFFFF] px-2.5 py-2 text-[13px] text-[#202124] focus:border-[#1A73E8] focus:outline-none"
                      >
                        <option value="auto">自动</option>
                        <option value="v2">v2</option>
                        <option value="v1.0">v1.0</option>
                      </select>
                    </div>
                  </div>

                  <div className="flex items-center justify-between gap-2">
                    <select
                      value={connectMode}
                      onChange={(e) => setConnectMode(e.target.value as ConnectMode)}
                      className="rounded-xl border border-[#DADCE0] bg-[#FFFFFF] px-3 py-2 text-[13px] text-[#202124] focus:border-[#1A73E8] focus:outline-none"
                    >
                      <option value="auto">自动探测</option>
                      <option value="bridge">仅 Bridge (9040)</option>
                      <option value="stock_rpc">仅原厂 (9030)</option>
                      <option value="simulator">虚拟仿真</option>
                    </select>
                    <button
                      type="button"
                      disabled={connecting || !manualHost.trim()}
                      onClick={() => handleConnect({ mode: connectMode, host: manualHost.trim() })}
                      className="flex-1 flex items-center justify-center gap-1.5 rounded-full bg-[#1A73E8] px-4 py-2 text-[13px] font-medium text-white hover:bg-[#1557B0] active:scale-[0.98] transition-colors disabled:opacity-50"
                    >
                      <Plug className="h-3.5 w-3.5" />
                      {connecting ? '连接中...' : '连接设备'}
                    </button>
                  </div>

                  <div className="flex items-center justify-between pt-1">
                    <button
                      type="button"
                      onClick={() => setShowAdvancedPorts((v) => !v)}
                      className="text-[12px] text-[#5F6368] hover:text-[#202124]"
                    >
                      {showAdvancedPorts ? '隐藏端口设置' : '高级端口设置'}
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setPopoverOpen(false);
                        onOpenWifiModal();
                      }}
                      className="flex items-center gap-1 text-[12px] font-medium text-[#1A73E8] hover:text-[#1557B0]"
                    >
                      <Wifi className="h-3.5 w-3.5" />
                      Wi-Fi 配网 / 重置
                    </button>
                  </div>

                  {showAdvancedPorts && (
                    <div className="grid grid-cols-3 gap-2 pt-1">
                      <div>
                        <label className="block text-[11px] text-[#5F6368] mb-1">RPC</label>
                        <input
                          type="number"
                          value={rpcPort}
                          onChange={(e) => setRpcPort(Number(e.target.value) || 9030)}
                          className="w-full rounded-lg border border-[#DADCE0] px-2.5 py-1.5 text-[12px] tabular-nums"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] text-[#5F6368] mb-1">Bridge</label>
                        <input
                          type="number"
                          value={bridgePort}
                          onChange={(e) => setBridgePort(Number(e.target.value) || 9040)}
                          className="w-full rounded-lg border border-[#DADCE0] px-2.5 py-1.5 text-[12px] tabular-nums"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] text-[#5F6368] mb-1">MJPEG</label>
                        <input
                          type="number"
                          value={videoPort}
                          onChange={(e) => setVideoPort(Number(e.target.value) || 8080)}
                          className="w-full rounded-lg border border-[#DADCE0] px-2.5 py-1.5 text-[12px] tabular-nums"
                        />
                      </div>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Primary E-STOP Control */}
          {telemetry.estop ? (
            <button
              type="button"
              onClick={onClearEstop}
              className="flex items-center gap-1.5 rounded-full bg-[#188038] px-3 sm:px-4 py-1.5 text-[12px] sm:text-[13px] font-medium text-white hover:bg-[#137333] active:scale-[0.98] transition-colors shrink-0"
            >
              <ShieldCheck className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
              <span>解除急停</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={onTriggerEstop}
              title="紧急停止所有电机与任务 (快捷键 Escape)"
              className="flex items-center gap-1.5 rounded-full bg-[#D93025] px-3 sm:px-4 py-1.5 text-[12px] sm:text-[13px] font-medium text-white hover:bg-[#B3261E] active:scale-[0.98] transition-colors shrink-0"
            >
              <AlertOctagon className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
              <span>急停</span>
            </button>
          )}
        </div>
      </div>

      {/* Mobile Segmented Tab Bar */}
      <nav
        aria-label="移动端导航"
        className="flex md:hidden items-center gap-1 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden border-t border-[#E0E3E7] bg-[#FFFFFF] px-3 py-2"
      >
        {NAV_TABS.map((tab) => {
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => onSelectTab(tab.id)}
              className={`whitespace-nowrap rounded-full px-3 py-1.5 text-[12px] font-medium transition-colors ${
                active
                  ? 'bg-[#E8F0FE] text-[#1A73E8]'
                  : 'text-[#5F6368] hover:bg-[#F1F3F4]'
              }`}
            >
              {tab.label}
            </button>
          );
        })}
      </nav>

      {/* Latched E-STOP Banner */}
      {telemetry.estop && (
        <div className="bg-[#FCE8E6] border-t border-[#F6AEA9] px-4 py-2.5">
          <div className="mx-auto max-w-[1360px] flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-[13px] font-medium text-[#A50E0E]">
              <AlertOctagon className="h-4 w-4 shrink-0" />
              <span>紧急急停已锁定：底盘电机与运行中程序均已安全停止，确认安全后点击右侧解除。</span>
            </div>
            <button
              type="button"
              onClick={onClearEstop}
              className="rounded-full bg-[#FFFFFF] border border-[#F6AEA9] px-3.5 py-1 text-[12px] font-medium text-[#A50E0E] hover:bg-[#FDE7E5] transition-colors"
            >
              确认解除急停
            </button>
          </div>
        </div>
      )}
    </header>
  );
};
