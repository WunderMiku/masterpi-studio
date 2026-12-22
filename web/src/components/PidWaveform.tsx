import React from 'react';

export interface PidSample {
  raw: number;
  filtered: number;
}

interface PidWaveformProps {
  samples: PidSample[];
  deadbandInPx: number;
  deadbandOutPx: number;
}

export const PidWaveform: React.FC<PidWaveformProps> = ({
  samples,
  deadbandInPx,
  deadbandOutPx,
}) => {
  const width = 560;
  const height = 166;
  const padLeft = 36;
  const padRight = 12;
  const padY = 16;
  const midY = height / 2;
  const maxErr = 120;

  const yFor = (err: number) => {
    const clamped = Math.max(-maxErr, Math.min(maxErr, err));
    return midY - (clamped / maxErr) * (height / 2 - padY);
  };

  const dbInH = (Math.min(maxErr, deadbandInPx) / maxErr) * (height / 2 - padY);
  const dbOutH = (Math.min(maxErr, deadbandOutPx) / maxErr) * (height / 2 - padY);

  const buildPath = (key: 'raw' | 'filtered') => {
    if (samples.length < 2) return '';
    const innerW = width - padLeft - padRight;
    return samples
      .map((s, idx) => {
        const x = padLeft + (idx / Math.max(1, samples.length - 1)) * innerW;
        const y = yFor(s[key]);
        return `${idx === 0 ? 'M' : 'L'} ${x.toFixed(1)} ${y.toFixed(1)}`;
      })
      .join(' ');
  };

  return (
    <div className="space-y-3">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full h-44"
        role="img"
        aria-label="PID 误差滤波对比波形"
      >
        {/* Subtle horizontal reference lines matching Stitch pid_missions.png */}
        {[120, 60, 0, -60, -120].map((v) => {
          const y = yFor(v);
          return (
            <g key={v}>
              <line
                x1={padLeft}
                y1={y}
                x2={width - padRight}
                y2={y}
                stroke={v === 0 ? '#DADCE0' : '#F1F3F4'}
                strokeWidth="1"
              />
              <text
                x={padLeft - 6}
                y={y + 3.5}
                textAnchor="end"
                fill="#80868B"
                fontSize="10"
              >
                {v === 0 ? '0px' : v > 0 ? `+${v}` : `${v}`}
              </text>
            </g>
          );
        })}

        {/* Soft Blue Shaded Deadband Band */}
        <rect
          x={padLeft}
          y={midY - dbOutH}
          width={width - padLeft - padRight}
          height={dbOutH * 2}
          fill="#E8F0FE"
          opacity="0.4"
        />
        <rect
          x={padLeft}
          y={midY - dbInH}
          width={width - padLeft - padRight}
          height={dbInH * 2}
          fill="#E8F0FE"
          opacity="0.85"
        />

        {samples.length < 2 ? (
          <text
            x={(padLeft + width - padRight) / 2}
            y={midY + 4}
            textAnchor="middle"
            fill="#5F6368"
            fontSize="12"
          >
            点击右上角「启动任务」后实时绘制原始误差与 EMA 滤波收敛曲线
          </text>
        ) : (
          <>
            <path
              d={buildPath('raw')}
              fill="none"
              stroke="#9AA0A6"
              strokeWidth="1.4"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            <path
              d={buildPath('filtered')}
              fill="none"
              stroke="#1A73E8"
              strokeWidth="2.4"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </>
        )}
      </svg>

      {/* Bottom Legend Row matching Stitch pid_missions.png */}
      <div className="flex items-center justify-between text-[12px] text-[#5F6368]">
        <div className="flex items-center gap-4">
          <span className="flex items-center gap-1.5">
            <span className="inline-block h-0.5 w-3.5 rounded bg-[#9AA0A6]" />
            Raw Error (原始误差)
          </span>
          <span className="flex items-center gap-1.5 text-[#202124] font-medium">
            <span className="inline-block h-0.5 w-3.5 rounded bg-[#1A73E8]" />
            EMA Filtered Error (滤波误差)
          </span>
        </div>
        <span className="tabular-nums text-[#80868B]">死区 ±{deadbandInPx}/{deadbandOutPx}px</span>
      </div>
    </div>
  );
};
