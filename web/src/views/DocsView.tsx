import React, { useState } from 'react';
import { Check, Copy, Search } from 'lucide-react';

interface DocsViewProps {
  onNotify: (msg: string, level?: 'info' | 'success' | 'warn' | 'error') => void;
}

const PROTOCOL_ITEMS = [
  { group: '网络发现', name: 'UDP 局域网广播', endpoint: 'UDP :9025 -> :9027', spec: '发送 LOBOT_NET_DISCOVER，回复 <MODEL>:<8位ID>，按 MASTERPI 与 1.0 区分协议版本' },
  { group: '网络配网', name: 'AP 切 STA 配网', endpoint: 'TCP :9026', spec: '原始 UTF-8 JSON {"setwifi":{"ssid":"...","passwd":"..."}}' },
  { group: '网络配网', name: 'STA 重置回 AP', endpoint: 'TCP :9028', spec: '发送纯文本 resetwifi，恢复 HW-* 热点 (192.168.149.1)' },
  { group: '视频流', name: 'MJPEG 实时画面', endpoint: 'GET :8080/?action=stream', spec: '640×480 多客户端并发流，单帧抓拍用 ?action=snapshot' },
  { group: '原厂 RPC', name: '模式生命周期', endpoint: 'POST :9030/ JSON-RPC 2.0', spec: 'LoadFunc([1..6,9]) -> StartFunc -> Heartbeat(2~3s) -> StopFunc -> UnloadFunc' },
  { group: '原厂 RPC', name: '5-DOF 机械臂', endpoint: 'SetPWMServo', spec: 'v2 含 count 字段，v1.0 省略 count；ID1 夹爪 [-90..6°]，ID3..6 [-90..90°]' },
  { group: '原厂 RPC', name: '麦轮四电机直驱', endpoint: 'SetBrushMotor', spec: '[1,m1, 2,m2, 3,m3, 4,m4] (-100..100)，已自动适配 v1.0 与 v2 转向极性' },
  { group: 'Bridge 扩展', name: '在线热调参端口', endpoint: 'POST :9040/api/programs/params', spec: '防抖 PID 滑块拖动即时生效，零重启更新运行中的控制器参数' },
  { group: 'Bridge 扩展', name: '自定义程序端口', endpoint: 'POST :9040/api/programs', spec: '上传 Python 脚本（setup / step / teardown），支持全传感器并发融合' },
];

export const DocsView: React.FC<DocsViewProps> = ({ onNotify }) => {
  const [query, setQuery] = useState('');
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const copyText = async (id: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      onNotify('命令已复制到剪贴板', 'success');
      setTimeout(() => setCopiedId(null), 1600);
    } catch {
      onNotify('复制失败，请手动选中复制', 'warn');
    }
  };

  const deployCmd = `scp -r ./pi_bridge pi@192.168.149.1:~/masterpi_bridge
ssh pi@192.168.149.1 "cd ~/masterpi_bridge && sudo bash install.sh"`;

  const filtered = PROTOCOL_ITEMS.filter((item) => {
    if (!query.trim()) return true;
    const q = query.toLowerCase();
    return (
      item.group.toLowerCase().includes(q) ||
      item.name.toLowerCase().includes(q) ||
      item.endpoint.toLowerCase().includes(q) ||
      item.spec.toLowerCase().includes(q)
    );
  });

  return (
    <div className="space-y-6 max-w-[1040px] mx-auto">
      {/* Mode Comparison */}
      <div className="g-surface rounded-2xl p-6 space-y-5">
        <div>
          <h2 className="text-[20px] font-semibold tracking-[-0.02em] text-[#202124]">
            连接模式与树莓派桥接部署
          </h2>
          <p className="text-[14px] text-[#5F6368] mt-1 leading-relaxed max-w-[65ch]">
            MasterPi Studio 支持零改装直连原厂固件，也支持在树莓派部署轻量伴侣服务解锁全部传感器并发融合与防抖 PID 在线调参。
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 pt-3 border-t border-[#E0E3E7]">
          <div className="space-y-2">
            <h3 className="text-[15px] font-semibold text-[#202124]">
              原厂零改装模式（Stock Zero-Mod · :9030）
            </h3>
            <ul className="space-y-1.5 text-[14px] text-[#5F6368] leading-relaxed list-disc pl-5">
              <li>无需改动树莓派 SD 卡，连上 HW-* 热点或同局域网即用</li>
              <li>完整复现 WonderPi 6.0.4 全部 19 个 MasterPi RPC 指令与视频流</li>
              <li>内置麦轮比例混控、5 轴关键帧编排与修复后的 LAB 校准</li>
            </ul>
          </div>

          <div className="space-y-2">
            <h3 className="text-[15px] font-semibold text-[#1A73E8]">
              树莓派桥接增强模式（Pi Bridge · :9040）
            </h3>
            <ul className="space-y-1.5 text-[14px] text-[#5F6368] leading-relaxed list-disc pl-5">
              <li>自动识别 RPi 4B (HiwonderSDK) 与 RPi 5 (STM32 SDK)，与原厂服务和平共存</li>
              <li>解锁 10Hz 全传感器遥测（超声波数值、2S 电压、主板双 RGB、蜂鸣器）</li>
              <li>支持防抖 PID 在线热调参、180° 雷达哨兵与自定义 Python 程序加载端口</li>
            </ul>
          </div>
        </div>

        {/* One-command deploy block */}
        <div className="pt-4 border-t border-[#E0E3E7] space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-[13px] font-medium text-[#202124]">
              一键部署 Pi Bridge 到树莓派（RPi 4B / RPi 5 通用）
            </span>
            <button
              type="button"
              onClick={() => copyText('deploy', deployCmd)}
              className="flex items-center gap-1.5 rounded-full bg-[#F1F3F4] px-3 py-1 text-[12px] font-medium text-[#202124] hover:bg-[#E8EAED] transition-colors"
            >
              {copiedId === 'deploy' ? <Check className="h-3.5 w-3.5 text-[#188038]" /> : <Copy className="h-3.5 w-3.5" />}
              {copiedId === 'deploy' ? '已复制' : '复制命令'}
            </button>
          </div>
          <pre className="rounded-xl bg-[#F8F9FA] border border-[#E0E3E7] p-4 font-mono text-[13px] text-[#202124] overflow-x-auto leading-relaxed">
            {deployCmd}
          </pre>
        </div>
      </div>

      {/* Searchable Protocol Table */}
      <div className="g-surface rounded-2xl p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-[16px] font-semibold text-[#202124]">MasterPi 协议与接口速查</h3>
          <div className="relative w-full sm:w-64">
            <Search className="h-4 w-4 text-[#80868B] absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="搜索端口或方法名..."
              className="w-full rounded-full border border-[#DADCE0] bg-[#F8F9FA] pl-9 pr-4 py-1.5 text-[13px] text-[#202124] focus:bg-[#FFFFFF] focus:border-[#1A73E8] focus:outline-none"
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-[13px]">
            <thead>
              <tr className="border-b border-[#E0E3E7] text-[#5F6368]">
                <th className="py-2.5 pr-4 font-medium">分类</th>
                <th className="py-2.5 pr-4 font-medium">能力</th>
                <th className="py-2.5 pr-4 font-medium">端点 / 方法</th>
                <th className="py-2.5 font-medium">说明与安全规范</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F3F4]">
              {filtered.map((row) => (
                <tr key={`${row.group}-${row.name}`}>
                  <td className="py-3 pr-4 text-[#5F6368] whitespace-nowrap">{row.group}</td>
                  <td className="py-3 pr-4 font-medium text-[#202124] whitespace-nowrap">{row.name}</td>
                  <td className="py-3 pr-4 font-mono text-[12px] text-[#1A73E8] whitespace-nowrap">{row.endpoint}</td>
                  <td className="py-3 text-[#5F6368] leading-relaxed">{row.spec}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
