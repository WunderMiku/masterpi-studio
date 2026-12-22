import React, { useRef, useState } from 'react';

interface MecanumJoystickProps {
  disabled?: boolean;
  onMove: (vx: number, vy: number) => void;
  onStop: () => void;
}

const SIZE = 156;
const CENTER = SIZE / 2;
const MAX_RADIUS = 52;
const DEADZONE = 0.08;

export const MecanumJoystick: React.FC<MecanumJoystickProps> = ({
  disabled = false,
  onMove,
  onStop,
}) => {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const activePointerId = useRef<number | null>(null);
  const lastEmitRef = useRef<number>(0);
  const [knob, setKnob] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);

  const emitFromClient = (clientX: number, clientY: number, force = false) => {
    const svg = svgRef.current;
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    const dx = ((clientX - rect.left) / rect.width) * SIZE - CENTER;
    const dy = ((clientY - rect.top) / rect.height) * SIZE - CENTER;
    const dist = Math.hypot(dx, dy);
    const clampedDist = Math.min(dist, MAX_RADIUS);
    const angle = Math.atan2(dy, dx);
    const cx = clampedDist * Math.cos(angle);
    const cy = clampedDist * Math.sin(angle);
    setKnob({ x: cx, y: cy });

    const nx = cx / MAX_RADIUS;
    const ny = cy / MAX_RADIUS;
    const mag = Math.hypot(nx, ny);

    const now = performance.now();
    if (!force && now - lastEmitRef.current < 55) return;
    lastEmitRef.current = now;

    if (mag < DEADZONE) {
      onMove(0, 0);
      return;
    }

    // MasterPi convention: vx = strafe right(+), vy = forward(+)
    const vx = Number(nx.toFixed(3));
    const vy = Number((-ny).toFixed(3));
    onMove(vx, vy);
  };

  const handlePointerDown = (e: React.PointerEvent<SVGSVGElement>) => {
    if (disabled) return;
    e.preventDefault();
    activePointerId.current = e.pointerId;
    e.currentTarget.setPointerCapture(e.pointerId);
    setDragging(true);
    emitFromClient(e.clientX, e.clientY, true);
  };

  const handlePointerMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!dragging || activePointerId.current !== e.pointerId) return;
    emitFromClient(e.clientX, e.clientY, false);
  };

  const handleRelease = (e: React.PointerEvent<SVGSVGElement>) => {
    if (activePointerId.current !== e.pointerId) return;
    activePointerId.current = null;
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
    setDragging(false);
    setKnob({ x: 0, y: 0 });
    onStop();
  };

  const vxDisplay = Number((knob.x / MAX_RADIUS).toFixed(2));
  const vyDisplay = Number((-knob.y / MAX_RADIUS).toFixed(2));

  return (
    <div className="flex flex-col items-center gap-2 select-none">
      <svg
        ref={svgRef}
        width={SIZE}
        height={SIZE}
        viewBox={`0 0 ${SIZE} ${SIZE}`}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handleRelease}
        onPointerCancel={handleRelease}
        className={`touch-none rounded-full ${
          disabled ? 'opacity-45 cursor-not-allowed' : 'cursor-grab active:cursor-grabbing'
        }`}
        role="application"
        aria-label="全向麦轮比例摇杆"
      >
        <defs>
          <filter id="g-puck-shadow" x="-30%" y="-30%" width="160%" height="160%">
            <feDropShadow dx="0" dy="3" stdDeviation="4" floodColor="#1A73E8" floodOpacity="0.28" />
          </filter>
        </defs>

        <circle cx={CENTER} cy={CENTER} r={73} fill="#F1F3F4" stroke="#E0E3E7" strokeWidth="1" />
        <circle cx={CENTER} cy={CENTER} r={48} fill="none" stroke="#DADCE0" strokeWidth="1" strokeDasharray="3 3" />
        <circle cx={CENTER} cy={CENTER} r={24} fill="none" stroke="#E0E3E7" strokeWidth="1" />

        {(knob.x !== 0 || knob.y !== 0) && (
          <line
            x1={CENTER}
            y1={CENTER}
            x2={CENTER + knob.x}
            y2={CENTER + knob.y}
            stroke="#1A73E8"
            strokeWidth="2.2"
            strokeLinecap="round"
            opacity="0.55"
          />
        )}

        <g transform={`translate(${CENTER + knob.x}, ${CENTER + knob.y})`} filter="url(#g-puck-shadow)">
          <circle r={dragging ? 23 : 21} fill="#1A73E8" stroke="#FFFFFF" strokeWidth="3.5" />
          <circle r="4.5" fill="#FFFFFF" opacity="0.95" />
        </g>
      </svg>

      <div className="flex items-center gap-3 text-[12px] tabular-nums text-[#5F6368]">
        <span>Vx <strong className="font-semibold text-[#202124]">{vxDisplay.toFixed(2)}</strong></span>
        <span>Vy <strong className="font-semibold text-[#202124]">{vyDisplay.toFixed(2)}</strong></span>
      </div>
    </div>
  );
};
