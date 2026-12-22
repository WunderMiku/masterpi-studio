import React, { useState } from 'react';
import { Camera, RefreshCw, VideoOff } from 'lucide-react';
import type { StatusPayload } from '../types';

interface VideoFeedProps {
  status: StatusPayload;
  subtitle?: string;
  statusPill?: { label: string; tone: 'green' | 'blue' | 'amber' | 'neutral' };
  compact?: boolean;
  onNotify?: (msg: string, level?: 'info' | 'success' | 'warn' | 'error') => void;
}

export const VideoFeed: React.FC<VideoFeedProps> = ({
  status,
  subtitle,
  statusPill,
  compact = false,
  onNotify,
}) => {
  const [streamKey, setStreamKey] = useState(0);
  const [streamError, setStreamError] = useState(false);

  const pillTone =
    statusPill?.tone === 'green'
      ? 'bg-[#E6F4EA]/95 text-[#137333]'
      : statusPill?.tone === 'blue'
        ? 'bg-[#E8F0FE]/95 text-[#1A73E8]'
        : statusPill?.tone === 'amber'
          ? 'bg-[#FEF7E0]/95 text-[#B06000]'
          : 'bg-[#FFFFFF]/92 text-[#202124]';

  const pillDot =
    statusPill?.tone === 'green'
      ? 'bg-[#188038]'
      : statusPill?.tone === 'blue'
        ? 'bg-[#1A73E8]'
        : statusPill?.tone === 'amber'
          ? 'bg-[#D97706]'
          : 'bg-[#5F6368]';

  const handleSnapshot = async () => {
    try {
      const res = await fetch(`/api/video/snapshot?ts=${Date.now()}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `masterpi-snapshot-${Date.now()}.jpg`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      onNotify?.('已保存高清快照', 'success');
    } catch (err) {
      onNotify?.(`抓拍失败: ${(err as Error).message}`, 'error');
    }
  };

  return (
    <div className="g-surface rounded-2xl overflow-hidden">
      <div
        className={`relative w-full bg-[#17191C] overflow-hidden ${
          compact ? 'aspect-[16/10]' : 'aspect-[4/3]'
        }`}
      >
        {!streamError ? (
          <img
            key={streamKey}
            src={`/api/video/stream?k=${streamKey}`}
            alt="MasterPi Live Camera Stream"
            onError={() => setStreamError(true)}
            className="h-full w-full object-contain"
          />
        ) : (
          <div className="flex h-full w-full flex-col items-center justify-center gap-3 bg-[#F8F9FA] p-6 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-[#FFFFFF] text-[#5F6368] shadow-sm">
              <VideoOff className="h-5 w-5" />
            </div>
            <div className="text-[14px] font-medium text-[#202124]">实时画面暂时中断</div>
            <p className="text-[13px] text-[#5F6368] max-w-xs">
              请确认机器人已连接或切换至虚拟仿真模式。
            </p>
            <button
              type="button"
              onClick={() => {
                setStreamError(false);
                setStreamKey((k) => k + 1);
              }}
              className="rounded-full bg-[#1A73E8] px-4 py-1.5 text-[13px] font-medium text-white hover:bg-[#1557B0] transition-colors"
            >
              重新连接画面
            </button>
          </div>
        )}

        {/* Stitch-matched Whisper-Light Floating Top-Left Pill */}
        <div className="pointer-events-none absolute left-3.5 top-3.5 flex items-center gap-2 rounded-full bg-[#FFFFFF]/92 backdrop-blur-sm px-3 py-1.5 text-[12px] font-medium text-[#202124] shadow-[0_1px_3px_rgba(60,64,67,0.18)]">
          <span
            className={`h-2 w-2 rounded-full ${
              streamError
                ? 'bg-[#D93025]'
                : status.connected
                  ? 'bg-[#188038] animate-g-breathe'
                  : 'bg-[#9AA0A6]'
            }`}
          />
          <span className="tabular-nums">640×480</span>
          {subtitle && (
            <span className="hidden sm:inline text-[#5F6368] truncate max-w-[200px]">
              · {subtitle}
            </span>
          )}
        </div>

        {/* Stitch-matched Whisper-Light Floating Top-Right Actions */}
        <div className="absolute right-3.5 top-3.5 flex items-center gap-2">
          {statusPill && (
            <span
              className={`flex items-center gap-1.5 rounded-full backdrop-blur-sm px-3 py-1.5 text-[12px] font-medium shadow-[0_1px_3px_rgba(60,64,67,0.16)] ${pillTone}`}
            >
              <span className={`h-2 w-2 rounded-full ${pillDot}`} />
              {statusPill.label}
            </span>
          )}
          <button
            type="button"
            onClick={handleSnapshot}
            className="flex items-center gap-1.5 rounded-full bg-[#FFFFFF]/92 backdrop-blur-sm px-3 py-1.5 text-[12px] font-medium text-[#202124] shadow-[0_1px_3px_rgba(60,64,67,0.18)] hover:bg-[#FFFFFF] transition-colors"
            title="抓拍单帧 JPEG"
          >
            <Camera className="h-3.5 w-3.5 text-[#1A73E8]" />
            <span>拍照</span>
          </button>
          <button
            type="button"
            onClick={() => {
              setStreamError(false);
              setStreamKey((k) => k + 1);
            }}
            aria-label="刷新视频流"
            className="rounded-full bg-[#FFFFFF]/92 backdrop-blur-sm p-1.5 text-[#5F6368] shadow-[0_1px_3px_rgba(60,64,67,0.18)] hover:bg-[#FFFFFF] hover:text-[#202124] transition-colors"
            title="重连视频流"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
};
