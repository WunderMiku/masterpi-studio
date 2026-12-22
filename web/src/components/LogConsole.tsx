import React, { useEffect, useRef } from 'react';
import { Trash2 } from 'lucide-react';
import type { LogEntry } from '../types';

interface LogConsoleProps {
  logs: LogEntry[];
  onClear: () => void;
  title?: string;
  heightClass?: string;
}

function formatTs(ts: number): string {
  const d = new Date(ts > 1e12 ? ts : ts * 1000);
  return d.toTimeString().slice(0, 8);
}

export const LogConsole: React.FC<LogConsoleProps> = ({
  logs,
  onClear,
  title = '运行日志',
  heightClass = 'h-48',
}) => {
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, [logs.length]);

  return (
    <div className="g-surface rounded-2xl overflow-hidden flex flex-col">
      <div className="flex items-center justify-between px-4 py-2.5 border-b border-[#E0E3E7]">
        <span className="text-[13px] font-medium text-[#202124]">
          {title} <span className="text-[#80868B] font-normal tabular-nums">({logs.length})</span>
        </span>
        <button
          type="button"
          onClick={onClear}
          className="flex items-center gap-1 rounded-full px-2.5 py-1 text-[12px] text-[#5F6368] hover:bg-[#F1F3F4] hover:text-[#202124] transition-colors"
        >
          <Trash2 className="h-3 w-3" />
          清空
        </button>
      </div>
      <div
        className={`${heightClass} overflow-y-auto bg-[#F8F9FA] px-4 py-3 font-mono text-[12px] leading-relaxed space-y-1`}
      >
        {logs.length === 0 ? (
          <div className="text-[#80868B]">暂无日志输出…</div>
        ) : (
          logs.map((entry) => {
            const color =
              entry.level === 'error'
                ? 'text-[#D93025]'
                : entry.level === 'warn'
                  ? 'text-[#B06000]'
                  : 'text-[#3C4043]';
            return (
              <div key={entry.id} className="flex items-start gap-2.5">
                <span className="text-[#80868B] shrink-0 tabular-nums">{formatTs(entry.ts)}</span>
                <span className={`${color} break-all whitespace-pre-wrap`}>{entry.msg}</span>
              </div>
            );
          })
        )}
        <div ref={bottomRef} />
      </div>
    </div>
  );
};
