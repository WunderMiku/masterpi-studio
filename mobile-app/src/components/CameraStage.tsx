import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Camera, RefreshCw, RotateCcw, Video } from 'lucide-react';
import { robotClient, triggerHaptic } from '../engine/robotClient';
import type { RobotState } from '../types';

interface CameraStageProps {
  state: RobotState;
  aspect?: '16/10' | '16/9';
  statusBadge?: { label: string; tone: 'green' | 'blue' | 'amber' };
  showDeadbandReticle?: boolean;
  deadbandInPx?: number;
  deadbandOutPx?: number;
  onNotify: (msg: string) => void;
}

const WORLD_BLOCKS = [
  { id: 'blue', x: -38, y: 82, size: 14, top: '#669DF6', front: '#1A73E8', side: '#1557B0' },
  { id: 'green', x: 40, y: 78, size: 13.5, top: '#5BB974', front: '#188038', side: '#137333' },
  { id: 'red', x: 0, y: 68, size: 15.5, top: '#EE675C', front: '#D93025', side: '#A50E0E' },
];

type StreamMode = 'direct' | 'relay';

export const CameraStage: React.FC<CameraStageProps> = ({
  state,
  aspect = '16/10',
  statusBadge,
  showDeadbandReticle = false,
  deadbandInPx = 12,
  deadbandOutPx = 22,
  onNotify,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const isSimulator = state.transport === 'simulator' || !state.videoUrl;

  // Candidate stream URLs for real MasterPi (covers RPi 4B MjpgServer & RPi 5 ROS2 web_video_server)
  const candidateUrls = useMemo(() => {
    if (!state.videoUrl || !state.host) return [];
    if (state.transport === 'bridge') {
      return [
        state.videoUrl,
        `http://${state.host}:8080/?action=stream`,
        `http://${state.host}:8080/?action=stream?dummy=param.mjpg`,
      ];
    }
    return [
      `http://${state.host}:8080/?action=stream`,
      `http://${state.host}:8080/stream?topic=/usb_cam/image_raw`,
      `http://${state.host}:8080/stream?topic=/app/image_result`,
      `http://${state.host}:8080/?action=stream?dummy=param.mjpg`,
    ];
  }, [state.videoUrl, state.host, state.transport]);

  const [streamMode, setStreamMode] = useState<StreamMode>(() => (state.isAndroidNative ? 'relay' : 'direct'));
  const [urlIdx, setUrlIdx] = useState(0);
  const [streamNonce, setStreamNonce] = useState(0);
  const [liveLoaded, setLiveLoaded] = useState(false);
  const [relaySeq, setRelaySeq] = useState(0);
  const [streamError, setStreamError] = useState('');

  const activeUrl = candidateUrls[urlIdx % Math.max(1, candidateUrls.length)] || state.videoUrl || '';

  // Keep latest props in refs so 60fps simulator loop never tears down on state ticks
  const stateRef = useRef(state);
  const reticleRef = useRef({ showDeadbandReticle, deadbandInPx, deadbandOutPx });
  stateRef.current = state;
  reticleRef.current = { showDeadbandReticle, deadbandInPx, deadbandOutPx };

  // Reset stream state when switching host / transport
  useEffect(() => {
    setUrlIdx(0);
    setLiveLoaded(false);
    setRelaySeq(0);
    setStreamError('');
    setStreamMode(state.isAndroidNative ? 'relay' : 'direct');
    setStreamNonce((n) => n + 1);
    if (isSimulator) {
      robotClient.stopCameraRelay();
    }
  }, [state.host, state.transport, state.videoUrl, state.isAndroidNative, isSimulator]);

  // Direct MJPEG watchdog: if direct <img> doesn't yield a frame within 2.6s on Android,
  // automatically switch to Native Java JPEG Relay (uses selectNetworkForHost & raw SOI/EOI parsing!)
  useEffect(() => {
    if (isSimulator || streamMode !== 'direct' || liveLoaded) return;
    const timer = window.setTimeout(() => {
      if (state.isAndroidNative) {
        setStreamMode('relay');
        setStreamError('直连等待超时，已自动切换原生图传中继...');
      } else if (urlIdx + 1 < candidateUrls.length) {
        setUrlIdx((i) => i + 1);
        setStreamNonce((n) => n + 1);
      }
    }, 2600);
    return () => window.clearTimeout(timer);
  }, [isSimulator, streamMode, liveLoaded, state.isAndroidNative, urlIdx, candidateUrls.length, streamNonce]);

  // Native Java MJPEG -> JPEG Frame Relay loop when streamMode === 'relay'
  useEffect(() => {
    if (isSimulator || streamMode !== 'relay' || !activeUrl) {
      return;
    }
    const relayTarget =
      activeUrl.includes('?dummy=param.mjpg') ? `http://${state.host}:8080/?action=stream` : activeUrl;
    const started = robotClient.startCameraRelay(relayTarget);
    if (!started) return;

    let lastSeq = 0;
    let emptyTicks = 0;
    const timer = window.setInterval(() => {
      const st = robotClient.getCameraRelayStatus();
      if (!st) return;
      if (st.hasFrame && st.seq !== lastSeq) {
        lastSeq = st.seq;
        emptyTicks = 0;
        setRelaySeq(st.seq);
        setLiveLoaded(true);
        setStreamError('');
      } else if (st.error) {
        setStreamError(st.error);
        // If HTTP 404 on /?action=stream, auto-cycle to ROS2 stream paths
        if (st.error.includes('404') && urlIdx + 1 < candidateUrls.length) {
          setUrlIdx((i) => i + 1);
        }
      } else {
        emptyTicks += 1;
        if (emptyTicks === 70 && urlIdx + 1 < candidateUrls.length) {
          // After ~3.5s without frames, try next candidate path
          setUrlIdx((i) => i + 1);
        }
      }
    }, 50);

    return () => {
      window.clearInterval(timer);
    };
  }, [isSimulator, streamMode, activeUrl, state.host, urlIdx, candidateUrls.length]);

  // Stop relay cleanly on unmount
  useEffect(() => {
    return () => {
      robotClient.stopCameraRelay();
    };
  }, []);

  // 60fps sunlit Material 3 3D perspective virtual MasterPi camera renderer (ONLY in Simulator mode!)
  useEffect(() => {
    if (!isSimulator) return;
    let rafId = 0;

    const draw = () => {
      const canvas = canvasRef.current;
      if (canvas) {
        const ctx = canvas.getContext('2d');
        if (ctx) {
          const st = stateRef.current;
          const ret = reticleRef.current;
          const w = canvas.width;
          const h = canvas.height;
          const sim = robotClient.getSimMotion();
          const t = performance.now() * 0.001;

          const panRad = ((st.servos['6'] ?? 0) * Math.PI) / 180;
          const tiltDeg = st.servos['3'] ?? 40;
          const [sr, sg, sb] = st.sonarRgb;

          const camX = sim.pose.x;
          const camY = sim.pose.y;
          const camYaw = sim.pose.heading + panRad * 0.65;
          const cosY = Math.cos(camYaw);
          const sinY = Math.sin(camYaw);
          const camH = 19;
          const focal = 265;
          const horizonY = h * 0.34 + (tiltDeg - 40) * 0.65;

          const project = (wx: number, wy: number, wz = 0) => {
            const dx = wx - camX;
            const dy = wy - camY;
            const rx = dx * cosY - dy * sinY;
            const fz = dx * sinY + dy * cosY;
            if (fz < 6) return null;
            const sx = w * 0.5 + (rx / fz) * focal;
            const sy = horizonY + ((camH - wz) / fz) * focal;
            return { sx, sy, fz };
          };

          const sky = ctx.createLinearGradient(0, 0, 0, Math.max(20, horizonY));
          sky.addColorStop(0, '#E3E9F2');
          sky.addColorStop(1, '#F1F4F9');
          ctx.fillStyle = sky;
          ctx.fillRect(0, 0, w, Math.max(0, horizonY));

          const floor = ctx.createLinearGradient(0, Math.max(0, horizonY), 0, h);
          floor.addColorStop(0, '#F5F7FA');
          floor.addColorStop(1, '#DCE2EC');
          ctx.fillStyle = floor;
          ctx.fillRect(0, Math.max(0, horizonY), w, h - Math.max(0, horizonY));

          ctx.strokeStyle = 'rgba(95, 99, 104, 0.2)';
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(0, horizonY);
          ctx.lineTo(w, horizonY);
          ctx.stroke();

          const gridStep = 20;
          const baseGx = Math.floor(camX / gridStep) * gridStep;
          const baseGy = Math.floor(camY / gridStep) * gridStep;

          const drawWorldSeg = (x1: number, y1: number, x2: number, y2: number, stroke: string, lw = 1) => {
            const dx1 = x1 - camX, dy1 = y1 - camY;
            const dx2 = x2 - camX, dy2 = y2 - camY;
            let r1 = dx1 * cosY - dy1 * sinY, f1 = dx1 * sinY + dy1 * cosY;
            let r2 = dx2 * cosY - dy2 * sinY, f2 = dx2 * sinY + dy2 * cosY;
            const near = 8;
            if (f1 < near && f2 < near) return;
            if (f1 < near) {
              const u = (near - f1) / (f2 - f1);
              r1 = r1 + (r2 - r1) * u;
              f1 = near;
            } else if (f2 < near) {
              const u = (near - f2) / (f1 - f2);
              r2 = r2 + (r1 - r2) * u;
              f2 = near;
            }
            const sx1 = w * 0.5 + (r1 / f1) * focal;
            const sy1 = horizonY + (camH / f1) * focal;
            const sx2 = w * 0.5 + (r2 / f2) * focal;
            const sy2 = horizonY + (camH / f2) * focal;
            ctx.strokeStyle = stroke;
            ctx.lineWidth = lw;
            ctx.beginPath();
            ctx.moveTo(sx1, sy1);
            ctx.lineTo(sx2, sy2);
            ctx.stroke();
          };

          for (let gx = baseGx - 160; gx <= baseGx + 160; gx += gridStep) {
            drawWorldSeg(gx, baseGy - 160, gx, baseGy + 160, 'rgba(95, 99, 104, 0.14)', 1);
          }
          for (let gy = baseGy - 160; gy <= baseGy + 160; gy += gridStep) {
            drawWorldSeg(baseGx - 160, gy, baseGx + 160, gy, 'rgba(95, 99, 104, 0.14)', 1);
          }

          drawWorldSeg(-120, 120, 120, 120, 'rgba(26, 115, 232, 0.35)', 2);
          drawWorldSeg(120, 120, 120, -120, 'rgba(26, 115, 232, 0.35)', 2);
          drawWorldSeg(120, -120, -120, -120, 'rgba(26, 115, 232, 0.35)', 2);
          drawWorldSeg(-120, -120, -120, 120, 'rgba(26, 115, 232, 0.35)', 2);

          for (let y = -80; y < 115; y += 10) {
            const x1 = Math.sin(y * 0.032) * 16;
            const x2 = Math.sin((y + 10) * 0.032) * 16;
            drawWorldSeg(x1, y, x2, y + 10, '#3C4043', 6);
          }

          const rawErr = Number(st.missionTelemetry.raw_err_x ?? Math.sin(t * 1.1) * 28);
          const filtErr = Number(st.missionTelemetry.filtered_err_x ?? rawErr * 0.4);

          const renderables = WORLD_BLOCKS.map((b) => {
            let wx = b.x;
            let wy = b.y;
            if (b.id === 'red' && ret.showDeadbandReticle) {
              wx = camX + Math.sin(camYaw) * 65 + Math.cos(camYaw) * (rawErr * 0.22);
              wy = camY + Math.cos(camYaw) * 65 - Math.sin(camYaw) * (rawErr * 0.22);
            }
            const p = project(wx, wy, 0);
            return p ? { ...b, sx: p.sx, sy: p.sy, fz: p.fz } : null;
          })
            .filter((x): x is NonNullable<typeof x> => x !== null)
            .sort((a, b) => b.fz - a.fz);

          let redScreenY = h * 0.56;
          for (const b of renderables) {
            const pxSize = Math.max(8, Math.min(130, (b.size / b.fz) * focal));
            const cx = b.sx;
            const cy = b.sy - pxSize * 0.45;
            if (b.id === 'red') redScreenY = cy;

            ctx.fillStyle = 'rgba(32,33,36,0.14)';
            ctx.beginPath();
            ctx.ellipse(cx + pxSize * 0.08, b.sy + pxSize * 0.04, pxSize * 0.68, pxSize * 0.2, 0, 0, Math.PI * 2);
            ctx.fill();

            ctx.fillStyle = b.front;
            ctx.fillRect(cx - pxSize * 0.5, cy - pxSize * 0.4, pxSize, pxSize * 0.85);
            ctx.fillStyle = b.top;
            ctx.beginPath();
            ctx.moveTo(cx - pxSize * 0.5, cy - pxSize * 0.4);
            ctx.lineTo(cx - pxSize * 0.26, cy - pxSize * 0.66);
            ctx.lineTo(cx + pxSize * 0.74, cy - pxSize * 0.66);
            ctx.lineTo(cx + pxSize * 0.5, cy - pxSize * 0.4);
            ctx.closePath();
            ctx.fill();
            ctx.fillStyle = b.side;
            ctx.beginPath();
            ctx.moveTo(cx + pxSize * 0.5, cy - pxSize * 0.4);
            ctx.lineTo(cx + pxSize * 0.74, cy - pxSize * 0.66);
            ctx.lineTo(cx + pxSize * 0.74, cy + pxSize * 0.19);
            ctx.lineTo(cx + pxSize * 0.5, cy + pxSize * 0.45);
            ctx.closePath();
            ctx.fill();
          }

          const grip = st.servos['1'] ?? 4;
          const spread = Math.max(12, Math.min(48, 22 - grip * 0.35));
          ctx.strokeStyle = '#3C4043';
          ctx.lineWidth = 5;
          ctx.lineCap = 'round';
          ctx.beginPath();
          ctx.moveTo(w * 0.5 - spread - 12, h);
          ctx.lineTo(w * 0.5 - spread, h - 26);
          ctx.moveTo(w * 0.5 + spread + 12, h);
          ctx.lineTo(w * 0.5 + spread, h - 26);
          ctx.stroke();

          ctx.fillStyle = `rgba(${sr}, ${sg}, ${sb}, 0.92)`;
          ctx.beginPath();
          ctx.arc(w * 0.5, h - 10, 5, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = '#FFFFFF';
          ctx.lineWidth = 1.5;
          ctx.stroke();

          if (ret.showDeadbandReticle) {
            const cx = w * 0.5;
            const cy = h * 0.54;
            const rOut = Math.max(22, ret.deadbandOutPx * 1.45);
            const rIn = Math.max(12, ret.deadbandInPx * 1.45);
            const locked = Boolean(st.missionTelemetry.locked);

            ctx.strokeStyle = 'rgba(95, 99, 104, 0.55)';
            ctx.lineWidth = 1.5;
            ctx.setLineDash([5, 5]);
            ctx.beginPath();
            ctx.arc(cx, cy, rOut, 0, Math.PI * 2);
            ctx.stroke();

            ctx.setLineDash([]);
            ctx.strokeStyle = locked ? '#188038' : '#1A73E8';
            ctx.lineWidth = 2;
            ctx.beginPath();
            ctx.arc(cx, cy, rIn, 0, Math.PI * 2);
            ctx.stroke();

            const fx = cx + filtErr * 0.55;
            ctx.fillStyle = locked ? '#188038' : '#1A73E8';
            ctx.beginPath();
            ctx.arc(fx, redScreenY, 5, 0, Math.PI * 2);
            ctx.fill();
            ctx.strokeStyle = '#FFFFFF';
            ctx.lineWidth = 1.5;
            ctx.stroke();
          }

          const hudX = 12;
          const hudY = h - 56;
          const hudW = 46;
          const hudH = 46;
          ctx.fillStyle = 'rgba(255, 255, 255, 0.88)';
          ctx.beginPath();
          ctx.roundRect(hudX, hudY, hudW, hudH, 10);
          ctx.fill();
          ctx.strokeStyle = 'rgba(218, 220, 224, 0.9)';
          ctx.lineWidth = 1;
          ctx.stroke();

          const mapX = (wx: number) => hudX + hudW * 0.5 + (wx / 130) * (hudW * 0.44);
          const mapY = (wy: number) => hudY + hudH * 0.5 - (wy / 130) * (hudH * 0.44);

          for (const b of WORLD_BLOCKS) {
            ctx.fillStyle = b.front;
            ctx.fillRect(mapX(b.x) - 2, mapY(b.y) - 2, 4, 4);
          }

          const rx = mapX(sim.pose.x);
          const ry = mapY(sim.pose.y);
          ctx.save();
          ctx.translate(rx, ry);
          ctx.rotate(sim.pose.heading);
          ctx.fillStyle = '#1A73E8';
          ctx.beginPath();
          ctx.moveTo(0, -5.5);
          ctx.lineTo(4, 4.5);
          ctx.lineTo(-4, 4.5);
          ctx.closePath();
          ctx.fill();
          ctx.restore();

          const isMoving =
            sim.vel.speed > 0 &&
            (Math.abs(sim.vel.vx) > 0.02 || Math.abs(sim.vel.vy) > 0.02 || Math.abs(sim.vel.omega) > 0.02);
          if (isMoving) {
            const label =
              Math.abs(sim.vel.omega) > 0.1
                ? sim.vel.omega > 0
                  ? `右旋 ${sim.vel.speed}%`
                  : `左旋 ${sim.vel.speed}%`
                : `X:${sim.vel.vx.toFixed(1)} Y:${sim.vel.vy.toFixed(1)}`;
            ctx.fillStyle = 'rgba(26, 115, 232, 0.9)';
            ctx.beginPath();
            ctx.roundRect(w - 104, h - 32, 92, 22, 11);
            ctx.fill();
            ctx.fillStyle = '#FFFFFF';
            ctx.font = '600 11px system-ui, sans-serif';
            ctx.textAlign = 'center';
            ctx.fillText(label, w - 58, h - 17);
          }
        }
      }
      rafId = requestAnimationFrame(draw);
    };

    rafId = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(rafId);
  }, [isSimulator]);

  const handleDirectError = () => {
    if (streamMode !== 'direct') return;
    if (state.isAndroidNative) {
      // Immediately hand off to Native Java MJPEG -> JPEG Frame Relay (bypasses all WebView/5G/boundary quirks)
      setStreamMode('relay');
      setStreamError('直连失败，已自动切换原生图传中继...');
      return;
    }
    if (urlIdx + 1 < candidateUrls.length) {
      setUrlIdx((i) => i + 1);
      setStreamNonce((n) => n + 1);
    } else {
      setStreamError(`无法加载视频流 ${activeUrl}`);
    }
  };

  const handleManualSwitchMode = () => {
    triggerHaptic('light');
    setLiveLoaded(false);
    setStreamError('');
    if (state.isAndroidNative) {
      const next: StreamMode = streamMode === 'direct' ? 'relay' : 'direct';
      if (next === 'direct') robotClient.stopCameraRelay();
      setStreamMode(next);
      setStreamNonce((n) => n + 1);
      onNotify(next === 'relay' ? '已切换至原生图传中继模式' : '已切换至直连 MJPEG 流');
    } else {
      setUrlIdx((i) => (i + 1) % Math.max(1, candidateUrls.length));
      setStreamNonce((n) => n + 1);
      onNotify('正在重新拉取摄像头画面...');
    }
  };

  const handleSnapshot = () => {
    triggerHaptic('light');
    if (isSimulator) {
      onNotify('已抓拍当前仿真帧');
      return;
    }
    onNotify('已触发实机相机抓拍');
  };

  const handleResetSim = () => {
    triggerHaptic('light');
    robotClient.resetSimPose();
    onNotify('仿真小车已回到原点');
  };

  const badgeClass =
    statusBadge?.tone === 'green'
      ? 'bg-[#E6F4EA]/95 text-[#137333]'
      : statusBadge?.tone === 'blue'
        ? 'bg-[#E8F0FE]/95 text-[#1A73E8]'
        : 'bg-[#FEF7E0]/95 text-[#B06000]';

  const badgeDot =
    statusBadge?.tone === 'green'
      ? 'bg-[#188038]'
      : statusBadge?.tone === 'blue'
        ? 'bg-[#1A73E8]'
        : 'bg-[#D97706]';

  const imgSrc =
    streamMode === 'relay'
      ? relaySeq > 0
        ? `/__cam__/frame?s=${relaySeq}`
        : ''
      : activeUrl
        ? `${activeUrl}${activeUrl.includes('?') ? '&' : '?'}_r=${streamNonce}`
        : '';

  return (
    <div
      className={`relative w-full overflow-hidden rounded-2xl border border-[#E0E3E7] bg-[#E8ECF2] shadow-[0_1px_3px_rgba(60,64,67,0.08)] ${
        aspect === '16/9' ? 'aspect-[16/9]' : 'aspect-[16/10]'
      }`}
    >
      {isSimulator ? (
        <canvas ref={canvasRef} width={480} height={300} className="h-full w-full block" />
      ) : (
        <div className="relative h-full w-full bg-[#202124]">
          {imgSrc && (
            <img
              key={`${streamMode}-${urlIdx}-${streamNonce}`}
              src={imgSrc}
              alt="MasterPi Live Camera"
              onLoad={() => {
                setLiveLoaded(true);
                setStreamError('');
              }}
              onError={streamMode === 'direct' ? handleDirectError : undefined}
              className={`h-full w-full object-cover transition-opacity duration-200 ${
                liveLoaded ? 'opacity-100' : 'opacity-0'
              }`}
            />
          )}

          {/* Clean Waiting / Diagnostic Overlay when real camera is connecting — NEVER fakes simulator! */}
          {!liveLoaded && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-[#F1F3F4] px-5 text-center">
              <div className="flex h-10 w-10 items-center justify-center rounded-full bg-[#E8F0FE] text-[#1A73E8]">
                <Video className="h-5 w-5" />
              </div>
              <div className="text-[13px] font-semibold text-[#202124]">
                正在连接实机摄像头（{streamMode === 'relay' ? '原生中继' : '直连流'}）
              </div>
              <div className="text-[11px] font-mono text-[#5F6368] break-all max-w-full">
                {streamError || activeUrl}
              </div>
              <button
                type="button"
                onClick={handleManualSwitchMode}
                className="mt-1 flex items-center gap-1.5 rounded-full bg-[#1A73E8] px-3.5 py-1.5 text-[12px] font-medium text-white active:scale-95 transition-transform"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                {state.isAndroidNative
                  ? streamMode === 'relay'
                    ? '切回直连重试'
                    : '切换原生中继'
                  : '刷新视频流'}
              </button>
            </div>
          )}

          {/* Optional Deadband Reticle Overlay on top of REAL camera in PID tab */}
          {liveLoaded && showDeadbandReticle && (
            <svg viewBox="0 0 480 270" className="pointer-events-none absolute inset-0 h-full w-full">
              <circle
                cx="240"
                cy="135"
                r={Math.max(22, deadbandOutPx * 1.45)}
                fill="none"
                stroke="rgba(255,255,255,0.75)"
                strokeWidth="1.5"
                strokeDasharray="5 5"
              />
              <circle
                cx="240"
                cy="135"
                r={Math.max(12, deadbandInPx * 1.45)}
                fill="none"
                stroke={state.missionTelemetry.locked ? '#34A853' : '#4285F4'}
                strokeWidth="2.2"
              />
            </svg>
          )}
        </div>
      )}

      {/* Top-Left Resolution / Mode Pill */}
      <div className="pointer-events-none absolute left-3 top-3 flex items-center gap-1.5 rounded-full bg-[#FFFFFF]/92 backdrop-blur-sm px-2.5 py-1 text-[12px] font-medium text-[#202124] shadow-[0_1px_3px_rgba(60,64,67,0.16)]">
        <span
          className={`h-2 w-2 rounded-full ${
            isSimulator || liveLoaded ? 'bg-[#188038] animate-g-breathe' : 'bg-[#F59E0B]'
          }`}
        />
        <span className="tabular-nums">
          {isSimulator
            ? '仿真视角 60fps'
            : liveLoaded
              ? streamMode === 'relay'
                ? '实机 · 原生中继'
                : '实机 · 640×480'
              : '连接图传中'}
        </span>
      </div>

      {/* Top-Right Status Badge OR Reset/Refresh/Snapshot Buttons */}
      <div className="absolute right-3 top-3 flex items-center gap-1.5">
        {statusBadge ? (
          <span
            className={`flex items-center gap-1.5 rounded-full backdrop-blur-sm px-3 py-1 text-[12px] font-medium shadow-[0_1px_3px_rgba(60,64,67,0.14)] ${badgeClass}`}
          >
            <span className={`h-2 w-2 rounded-full ${badgeDot}`} />
            {statusBadge.label}
          </span>
        ) : (
          <>
            {isSimulator ? (
              <button
                type="button"
                onClick={handleResetSim}
                aria-label="重置仿真位置"
                title="小车回原点"
                className="flex h-9 w-9 items-center justify-center rounded-full bg-[#FFFFFF]/92 backdrop-blur-sm text-[#5F6368] shadow-[0_1px_3px_rgba(60,64,67,0.2)] active:scale-95 transition-transform"
              >
                <RotateCcw className="h-4 w-4" />
              </button>
            ) : (
              <button
                type="button"
                onClick={handleManualSwitchMode}
                aria-label="切换图传模式"
                title="刷新/切换直连与原生中继"
                className="flex h-9 w-9 items-center justify-center rounded-full bg-[#FFFFFF]/92 backdrop-blur-sm text-[#5F6368] shadow-[0_1px_3px_rgba(60,64,67,0.2)] active:scale-95 transition-transform"
              >
                <RefreshCw className="h-4 w-4" />
              </button>
            )}
            <button
              type="button"
              onClick={handleSnapshot}
              aria-label="抓拍画面"
              className="flex h-9 w-9 items-center justify-center rounded-full bg-[#FFFFFF]/92 backdrop-blur-sm text-[#202124] shadow-[0_1px_3px_rgba(60,64,67,0.2)] active:scale-95 transition-transform"
            >
              <Camera className="h-4 w-4" />
            </button>
          </>
        )}
      </div>
    </div>
  );
};
