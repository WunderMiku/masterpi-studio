import React, { useState } from 'react';
import { RotateCcw, Wifi, X } from 'lucide-react';
import { api } from '../api/client';

interface WifiModalProps {
  open: boolean;
  defaultHost: string;
  onClose: () => void;
  onNotify: (msg: string, level?: 'info' | 'success' | 'warn' | 'error') => void;
}

export const WifiModal: React.FC<WifiModalProps> = ({
  open,
  defaultHost,
  onClose,
  onNotify,
}) => {
  const [host, setHost] = useState(defaultHost || '192.168.149.1');
  const [ssid, setSsid] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);

  if (!open) return null;

  const handleProvision = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ssid.trim()) {
      onNotify('请填写 Wi-Fi 名称 (SSID)', 'warn');
      return;
    }
    setBusy(true);
    try {
      await api.wifiProvision({ host: host.trim(), ssid: ssid.trim(), password });
      onNotify('Wi-Fi 配置已发送至端口 9026，MasterPi 将自动重启联网', 'success');
      onClose();
    } catch (err) {
      onNotify(`Wi-Fi 配网失败: ${(err as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleReset = async () => {
    setBusy(true);
    try {
      await api.wifiReset({ host: host.trim() });
      onNotify('已向端口 9028 发送 resetwifi，设备将恢复 HW-* 热点', 'info');
      onClose();
    } catch (err) {
      onNotify(`Wi-Fi 重置失败: ${(err as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#202124]/35 backdrop-blur-[2px] p-4">
      <div className="g-popover w-full max-w-md rounded-3xl p-6 space-y-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-[#E8F0FE] text-[#1A73E8]">
              <Wifi className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-[16px] font-semibold text-[#202124]">Wi-Fi 配网与重置</h2>
              <p className="text-[12px] text-[#5F6368]">原厂 TCP 9026 配网 / TCP 9028 重置</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="关闭窗口"
            className="rounded-full p-2 text-[#5F6368] hover:bg-[#F1F3F4]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleProvision} className="space-y-4">
          <div>
            <label className="block text-[13px] font-medium text-[#202124] mb-1.5">
              目标机器人 IP
            </label>
            <input
              type="text"
              value={host}
              onChange={(e) => setHost(e.target.value)}
              placeholder="192.168.149.1"
              className="w-full rounded-xl border border-[#DADCE0] bg-[#FFFFFF] px-3.5 py-2.5 text-[14px] tabular-nums text-[#202124] focus:border-[#1A73E8] focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-[13px] font-medium text-[#202124] mb-1.5">
              路由器 Wi-Fi 名称 (SSID)
            </label>
            <input
              type="text"
              value={ssid}
              onChange={(e) => setSsid(e.target.value)}
              placeholder="输入 2.4GHz / 5GHz Wi-Fi 名称"
              className="w-full rounded-xl border border-[#DADCE0] bg-[#FFFFFF] px-3.5 py-2.5 text-[14px] text-[#202124] focus:border-[#1A73E8] focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-[13px] font-medium text-[#202124] mb-1.5">
              Wi-Fi 密码
            </label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="输入 Wi-Fi 密码"
              className="w-full rounded-xl border border-[#DADCE0] bg-[#FFFFFF] px-3.5 py-2.5 text-[14px] text-[#202124] focus:border-[#1A73E8] focus:outline-none"
            />
          </div>

          <div className="flex items-center justify-between gap-3 pt-2">
            <button
              type="button"
              disabled={busy}
              onClick={handleReset}
              className="flex items-center gap-1.5 rounded-full bg-[#FCE8E6] px-4 py-2 text-[13px] font-medium text-[#D93025] hover:bg-[#FAD2CF] transition-colors disabled:opacity-50"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              重置为 AP 热点
            </button>
            <button
              type="submit"
              disabled={busy}
              className="rounded-full bg-[#1A73E8] px-5 py-2 text-[13px] font-medium text-white hover:bg-[#1557B0] active:scale-[0.98] transition-colors disabled:opacity-50"
            >
              {busy ? '发送中...' : '下发配网'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
