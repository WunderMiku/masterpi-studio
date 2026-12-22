import React from 'react';

export interface RadarPoint {
  angleDeg: number;
  distanceCm: number;
}

interface UltrasonicRadarProps {
  points: RadarPoint[];
  currentAngleDeg?: number;
  currentDistanceCm?: number;
  dangerThresholdCm?: number;
  maxRangeCm?: number;
}

export function extractRadarPoints(
  missionTelemetry: Record<string, unknown> | undefined
): RadarPoint[] {
  if (!missionTelemetry) return [];
  const raw =
    missionTelemetry.radar_points ??
    missionTelemetry.scan_points ??
    missionTelemetry.radar ??
    missionTelemetry.points;

  const out: RadarPoint[] = [];

  if (Array.isArray(raw)) {
    for (const item of raw) {
      if (Array.isArray(item) && item.length >= 2) {
        const angle = Number(item[0]);
        const dist = Number(item[1]);
        if (Number.isFinite(angle) && Number.isFinite(dist)) {
          out.push({ angleDeg: angle, distanceCm: dist });
        }
      } else if (item && typeof item === 'object') {
        const obj = item as Record<string, unknown>;
        const angle = Number(obj.angle ?? obj.angle_deg ?? obj.deg ?? obj.a);
        const dist = Number(obj.distance_cm ?? obj.distance ?? obj.cm ?? obj.d);
        if (Number.isFinite(angle) && Number.isFinite(dist)) {
          out.push({ angleDeg: angle, distanceCm: dist });
        }
      }
    }
  } else if (raw && typeof raw === 'object') {
    for (const [k, v] of Object.entries(raw as Record<string, unknown>)) {
      const angle = Number(k);
      const dist = Number(v);
      if (Number.isFinite(angle) && Number.isFinite(dist)) {
        out.push({ angleDeg: angle, distanceCm: dist });
      }
    }
  }

  return out.sort((a, b) => a.angleDeg - b.angleDeg);
}

export const UltrasonicRadar: React.FC<UltrasonicRadarProps> = ({
  points,
  currentAngleDeg = 0,
  currentDistanceCm,
  dangerThresholdCm = 30,
  maxRangeCm = 120,
}) => {
  const width = 340;
  const height = 200;
  const cx = width / 2;
  const cy = height - 22;
  const radius = 148;

  const toPolar = (angleDeg: number, distCm: number) => {
    const clampedAngle = Math.max(-90, Math.min(90, angleDeg));
    const rad = ((90 - clampedAngle) * Math.PI) / 180;
    const r = (Math.max(0, Math.min(maxRangeCm, distCm)) / maxRangeCm) * radius;
    return {
      x: cx + r * Math.cos(rad),
      y: cy - r * Math.sin(rad),
    };
  };

  const rings = [30, 60, 90, 120];
  const sweepEnd = toPolar(currentAngleDeg, maxRangeCm);
  const dangerR = (Math.min(maxRangeCm, dangerThresholdCm) / maxRangeCm) * radius;

  const conePath =
    points.length >= 2
      ? [
          `M ${cx} ${cy}`,
          ...points.map((p) => {
            const pt = toPolar(p.angleDeg, p.distanceCm);
            return `L ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`;
          }),
          'Z',
        ].join(' ')
      : '';

  return (
    <div className="flex flex-col items-center">
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full max-w-[360px]">
        {/* Semicircle background */}
        <path
          d={`M ${cx - radius} ${cy} A ${radius} ${radius} 0 0 1 ${cx + radius} ${cy} Z`}
          fill="#F8F9FA"
          stroke="#E0E3E7"
          strokeWidth="1.2"
        />

        {/* Distance Rings */}
        {rings.map((cm) => {
          const r = (cm / maxRangeCm) * radius;
          return (
            <g key={cm}>
              <path
                d={`M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}`}
                fill="none"
                stroke="#E0E3E7"
                strokeWidth="1"
              />
              <text
                x={cx + 5}
                y={cy - r + 12}
                fill="#80868B"
                fontSize="10"
              >
                {cm}cm
              </text>
            </g>
          );
        })}

        {/* Danger Zone Arc */}
        <path
          d={`M ${cx - dangerR} ${cy} A ${dangerR} ${dangerR} 0 0 1 ${cx + dangerR} ${cy}`}
          fill="#FCE8E6"
          fillOpacity="0.45"
          stroke="#D93025"
          strokeWidth="1.2"
          strokeDasharray="4 4"
        />

        {/* Angle Spokes */}
        {[-60, -30, 0, 30, 60].map((deg) => {
          const end = toPolar(deg, maxRangeCm);
          return (
            <line
              key={deg}
              x1={cx}
              y1={cy}
              x2={end.x}
              y2={end.y}
              stroke="#E0E3E7"
              strokeWidth="1"
            />
          );
        })}

        {/* Free-space Cone */}
        {conePath && (
          <path d={conePath} fill="#1A73E8" fillOpacity="0.12" stroke="#1A73E8" strokeWidth="1.4" />
        )}

        {/* Active Sweep Ray */}
        <line
          x1={cx}
          y1={cy}
          x2={sweepEnd.x}
          y2={sweepEnd.y}
          stroke="#1A73E8"
          strokeWidth="2"
          strokeLinecap="round"
        />

        {/* Measured Obstacle Points */}
        {points.map((p, idx) => {
          const pt = toPolar(p.angleDeg, p.distanceCm);
          const isDanger = p.distanceCm <= dangerThresholdCm;
          return (
            <circle
              key={`${p.angleDeg}-${idx}`}
              cx={pt.x}
              cy={pt.y}
              r={isDanger ? 4 : 3}
              fill={isDanger ? '#D93025' : '#188038'}
              stroke="#FFFFFF"
              strokeWidth="1.2"
            />
          );
        })}

        {/* Robot Origin */}
        <circle cx={cx} cy={cy} r="5" fill="#1A73E8" stroke="#FFFFFF" strokeWidth="2" />

        <text x={cx - radius + 4} y={cy + 14} fill="#5F6368" fontSize="10">-90°</text>
        <text x={cx} y={cy + 14} textAnchor="middle" fill="#5F6368" fontSize="10">
          {currentAngleDeg.toFixed(0)}°
          {currentDistanceCm !== undefined ? ` · ${currentDistanceCm.toFixed(1)} cm` : ''}
        </text>
        <text x={cx + radius - 26} y={cy + 14} fill="#5F6368" fontSize="10">+90°</text>
      </svg>
    </div>
  );
};
