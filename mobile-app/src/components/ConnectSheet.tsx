import React, { useState } from 'react';
import { Cpu, Plug, RefreshCw, RotateCcw, Smartphone, Wifi, X, Zap } from 'lucide-react';
import { robotClient, triggerHaptic } from '../engine/robotClient';
import type { DiscoveredDevice, HwRev, RobotState } from '../types';

interface ConnectSheetProps {
  open: boolean;
  state: RobotState;
  onClose: () => void;
  onNotify: (msg: string) => void;
}

const HOTSPOT_CACHE_KEY = 'masterpi_saved_phone_hotspot_v1';

function loadSavedHotspot(): { ssid: string; password: string } {
  try {
    const raw = localStorage.getItem(HOTSPOT_CACHE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as { ssid?: string; password?: string };
      return { ssid: parsed.ssid || '', password: parsed.password || '' };
    }
  } catch {
    // ignore
  }
  return { ssid: '', password: '' };
}

export const ConnectSheet: React.FC<ConnectSheetProps> = ({
  open,
  state,
  onClose,
  onNotify,
}) => {
  const savedHotspot = loadSavedHotspot();
  const [host, setHost] = useState(state.host === '127.0.0.1' ? '192.168.149.1' : state.host);
  const [hwRev, setHwRev] = useState<HwRev>(state.hwRev);
  const [mode, setMode] = useState<'auto' | 'stock_rpc' | 'bridge'>('auto');
  const [devices, setDevices] = useState<DiscoveredDevice[]>([]);
  const [scanning, setScanning] = useState(false);
  const [busy, setBusy] = useState(false);

  const [showHotspot, setShowHotspot] = useState(false);
  const [hsSsid, setHsSsid] = useState(savedHotspot.ssid);
  const [hsPass, setHsPass] = useState(savedHotspot.password);
  const [hsSent, setHsSent] = useState(false);

  const [showWifi, setShowWifi] = useState(false);
  const [ssid, setSsid] = useState('');
  const [password, setPassword] = useState('');

  if (!open) return null;

  const handleScan = async () => {
    triggerHaptic('light');
    setScanning(true);
    try {
      const list = await robotClient.discoverLan();
      setDevices(list);
      onNotify(list.length ? `发现 ${list.length} 台 MasterPi` : '未扫描到设备，可尝试 AP 直连或先确认热点已开启');
    } catch (err) {
      onNotify(`扫描失败: ${(err as Error).message}`);
    } finally {
      setScanning(false);
    }
  };

  const doConnect = async (
    targetMode: 'simulator' | 'auto' | 'stock_rpc' | 'bridge',
    targetHost: string,
    targetRev: HwRev = hwRev
  ) => {
    triggerHaptic('medium');
    setBusy(true);
    try {
      await robotClient.connect(targetMode, targetHost, targetRev);
      onNotify(targetMode === 'simulator' ? '已切换至手机虚拟仿真' : `已连接 ${targetHost}`);
      onClose();
    } catch (err) {
      onNotify(`连接失败: ${(err as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const handlePairPhoneHotspot = async () => {
    if (!hsSsid.trim()) {
      onNotify('请先输入你手机的个人热点名称');
      return;
    }
    try {
      localStorage.setItem(HOTSPOT_CACHE_KEY, JSON.stringify({ ssid: hsSsid.trim(), password: hsPass }));
    } catch {
      // ignore
    }
    triggerHaptic('medium');
    setBusy(true);
    try {
      const targetIp = host.trim() || '192.168.149.1';
      const msg = await robotClient.provisionWifi(targetIp, hsSsid.trim(), hsPass);
      setHsSent(true);
      onNotify(msg);
    } catch (err) {
      onNotify(`下发热点配置失败: ${(err as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleOpenHotspotSettings = () => {
    triggerHaptic('light');
    const ok = robotClient.openHotspotSettings();
    if (!ok) {
      onNotify('请在手机系统设置中开启「个人热点 (2.4GHz)」');
    }
  };

  const handleProvision = async () => {
    if (!ssid.trim()) {
      onNotify('请输入路由器 Wi-Fi 名称');
      return;
    }
    setBusy(true);
    try {
      const msg = await robotClient.provisionWifi(host.trim() || '192.168.149.1', ssid.trim(), password);
      onNotify(msg);
      setShowWifi(false);
    } catch (err) {
      onNotify(`配网失败: ${(err as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleResetWifi = async () => {
    setBusy(true);
    try {
      const msg = await robotClient.resetWifi(host.trim());
      onNotify(msg);
    } catch (err) {
      onNotify(`重置失败: ${(err as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-[#202124]/40 backdrop-blur-[2px]"
      onClick={onClose}
    >
      <div
        className="app-sheet w-full max-w-md rounded-t-3xl bg-[#FFFFFF] px-5 pt-3 shadow-2xl max-h-[88dvh] overflow-y-auto overscroll-contain space-y-4"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Material 3 Bottom Sheet Drag Handle */}
        <div className="mx-auto h-1 w-10 rounded-full bg-[#DADCE0]" />

        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-[17px] font-semibold text-[#202124]">设备连接与配网</h2>
            <p className="text-[12px] text-[#5F6368] mt-0.5 tabular-nums">
              当前：{state.transport} · {state.host} ({state.hwRev})
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="关闭"
            className="flex h-9 w-9 items-center justify-center rounded-full bg-[#F1F3F4] text-[#5F6368]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Quick Mode Buttons */}
        <div className="grid grid-cols-2 gap-2.5">
          <button
            type="button"
            disabled={busy}
            onClick={() => void doConnect('simulator', '127.0.0.1')}
            className="flex items-center justify-center gap-2 rounded-2xl bg-[#E8F0FE] py-3 text-[14px] font-medium text-[#1A73E8] active:scale-[0.98] transition-transform"
          >
            <Cpu className="h-4 w-4" />
            虚拟仿真
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setHost('192.168.149.1');
              void doConnect('auto', '192.168.149.1');
            }}
            className="flex items-center justify-center gap-2 rounded-2xl bg-[#E6F4EA] py-3 text-[14px] font-medium text-[#137333] active:scale-[0.98] transition-transform"
          >
            <Zap className="h-4 w-4" />
            AP 热点直连
          </button>
        </div>

        {/* Guided One-Tap Phone Personal Hotspot Pairing */}
        <div className="rounded-2xl border border-[#D2E3FC] bg-[#F8FAFF] p-3.5 space-y-2.5">
          <button
            type="button"
            onClick={() => setShowHotspot((v) => !v)}
            className="w-full flex items-center justify-between text-left"
          >
            <div className="flex items-center gap-2">
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#E8F0FE] text-[#1A73E8] shrink-0">
                <Smartphone className="h-4 w-4" />
              </div>
              <div>
                <div className="text-[14px] font-semibold text-[#202124]">连到本机手机热点</div>
                <div className="text-[11px] text-[#5F6368]">户外免路由器，手机不断 5G，配一次以后自动连</div>
              </div>
            </div>
            <span className="text-[12px] font-medium text-[#1A73E8] shrink-0 pl-2">
              {showHotspot ? '收起' : '配置'}
            </span>
          </button>

          {showHotspot && (
            <div className="space-y-2.5 pt-1 border-t border-[#E0E8F9]">
              <div className="text-[12px] text-[#5F6368] leading-relaxed">
                ① 手机先连机器人 <span className="font-mono text-[#202124]">HW-*</span> 热点 → 填一次你本机的 <strong className="text-[#202124]">2.4GHz</strong> 热点名和密码并发送（本地记住，下次一键下发）。
              </div>
              <input
                type="text"
                value={hsSsid}
                onChange={(e) => setHsSsid(e.target.value)}
                placeholder="你的手机热点名称（如：MyPhone）"
                className="w-full rounded-xl border border-[#DADCE0] bg-[#FFFFFF] px-3 py-2.5 text-[#202124] focus:border-[#1A73E8] focus:outline-none"
              />
              <input
                type="password"
                value={hsPass}
                onChange={(e) => setHsPass(e.target.value)}
                placeholder="你的手机热点密码"
                className="w-full rounded-xl border border-[#DADCE0] bg-[#FFFFFF] px-3 py-2.5 text-[#202124] focus:border-[#1A73E8] focus:outline-none"
              />

              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handlePairPhoneHotspot()}
                  className="rounded-full bg-[#1A73E8] py-2.5 text-[13px] font-medium text-white active:scale-[0.98] transition-transform disabled:opacity-45"
                >
                  ① 发送热点配置
                </button>
                <button
                  type="button"
                  onClick={handleOpenHotspotSettings}
                  className="rounded-full bg-[#FFFFFF] border border-[#DADCE0] py-2.5 text-[13px] font-medium text-[#202124] active:scale-[0.98] transition-transform"
                >
                  ② 去开个人热点
                </button>
              </div>

              {hsSent && (
                <div className="rounded-xl bg-[#E6F4EA] px-3 py-2 text-[12px] text-[#137333]">
                  已下发！请点击「② 去开个人热点」打开 2.4GHz 热点，等待 15–25 秒后点下方「扫描设备」即可直连。
                </div>
              )}
            </div>
          )}
        </div>

        {/* UDP LAN & Phone Hotspot Discovery */}
        <div className="space-y-2.5 pt-1 border-t border-[#F1F3F4]">
          <div className="flex items-center justify-between pt-2">
            <span className="text-[14px] font-medium text-[#202124]">局域网 / 热点发现 (UDP 9027)</span>
            <button
              type="button"
              disabled={scanning}
              onClick={() => void handleScan()}
              className="flex items-center gap-1.5 rounded-full bg-[#F1F3F4] px-3.5 py-1.5 text-[13px] font-medium text-[#202124] active:scale-95 transition-transform"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${scanning ? 'animate-spin' : ''}`} />
              {scanning ? '扫描中' : '扫描设备'}
            </button>
          </div>

          {devices.length > 0 && (
            <div className="space-y-2">
              {devices.map((dev) => (
                <button
                  key={`${dev.ip}-${dev.device_id}`}
                  type="button"
                  onClick={() => {
                    setHost(dev.ip);
                    void doConnect(dev.bridge_available ? 'bridge' : 'auto', dev.ip, dev.hw_rev);
                  }}
                  className="w-full flex items-center justify-between rounded-2xl bg-[#F8F9FA] border border-[#E0E3E7] px-4 py-3 text-left active:bg-[#E8F0FE]"
                >
                  <div>
                    <div className="text-[14px] font-semibold tabular-nums text-[#202124]">{dev.ip}</div>
                    <div className="text-[12px] text-[#5F6368]">{dev.device_id} · {dev.hw_rev}</div>
                  </div>
                  <span className="rounded-full bg-[#E8F0FE] px-2.5 py-0.5 text-[12px] font-medium text-[#1A73E8]">
                    {dev.bridge_available ? 'Bridge' : 'Stock'}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Manual IP Connect */}
        <div className="space-y-3 pt-2 border-t border-[#F1F3F4]">
          <div className="grid grid-cols-3 gap-2.5">
            <div className="col-span-2">
              <label className="block text-[12px] text-[#5F6368] mb-1">机器人 IP</label>
              <input
                type="text"
                inputMode="decimal"
                value={host}
                onChange={(e) => setHost(e.target.value)}
                placeholder="192.168.149.1"
                className="w-full rounded-xl border border-[#DADCE0] bg-[#F8F9FA] px-3 py-2.5 text-[#202124] tabular-nums focus:bg-[#FFFFFF] focus:border-[#1A73E8] focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-[12px] text-[#5F6368] mb-1">版本</label>
              <select
                value={hwRev}
                onChange={(e) => setHwRev(e.target.value as HwRev)}
                className="w-full rounded-xl border border-[#DADCE0] bg-[#F8F9FA] px-2.5 py-2.5 text-[#202124] focus:border-[#1A73E8] focus:outline-none"
              >
                <option value="v2">v2</option>
                <option value="v1.0">v1.0</option>
              </select>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value as 'auto' | 'stock_rpc' | 'bridge')}
              className="rounded-xl border border-[#DADCE0] bg-[#F8F9FA] px-3 py-2.5 text-[#202124]"
            >
              <option value="auto">自动探测</option>
              <option value="bridge">Bridge 9040</option>
              <option value="stock_rpc">原厂 9030</option>
            </select>
            <button
              type="button"
              disabled={busy || !host.trim()}
              onClick={() => void doConnect(mode, host.trim())}
              className="flex-1 flex items-center justify-center gap-2 rounded-full bg-[#1A73E8] py-3 text-[14px] font-medium text-white active:scale-[0.98] transition-transform disabled:opacity-45"
            >
              <Plug className="h-4 w-4" />
              {busy ? '连接中...' : '立即连接'}
            </button>
          </div>
        </div>

        {/* Collapsible Router Wi-Fi Provisioning (:9026 / :9028) */}
        <div className="pt-2 border-t border-[#F1F3F4]">
          <button
            type="button"
            onClick={() => setShowWifi((v) => !v)}
            className="w-full flex items-center justify-between py-2 text-[14px] font-medium text-[#5F6368]"
          >
            <span className="flex items-center gap-2">
              <Wifi className="h-4 w-4" />
              路由器配网 (9026) 与重置回 AP (9028)
            </span>
            <span className="text-[12px] text-[#1A73E8]">{showWifi ? '收起' : '展开'}</span>
          </button>

          {showWifi && (
            <div className="space-y-3 pt-2">
              <input
                type="text"
                value={ssid}
                onChange={(e) => setSsid(e.target.value)}
                placeholder="输入路由器 Wi-Fi 名称 (2.4GHz SSID)"
                className="w-full rounded-xl border border-[#DADCE0] bg-[#F8F9FA] px-3.5 py-2.5 text-[#202124]"
              />
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="输入路由器密码"
                className="w-full rounded-xl border border-[#DADCE0] bg-[#F8F9FA] px-3.5 py-2.5 text-[#202124]"
              />
              <div className="flex items-center gap-2.5">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleResetWifi()}
                  className="flex items-center justify-center gap-1.5 rounded-full bg-[#FCE8E6] px-4 py-2.5 text-[13px] font-medium text-[#D93025]"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  重置 AP
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleProvision()}
                  className="flex-1 rounded-full bg-[#1A73E8] py-2.5 text-[13px] font-medium text-white"
                >
                  下发路由器配网
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
