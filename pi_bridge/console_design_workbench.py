"""Preserved Swiss / Rhine Lab Archival Workbench theme CSS."""

from __future__ import annotations

WORKBENCH_CSS = r"""
:root {
  --bg: #F0EDE6;
  --glass: rgba(240, 237, 230, 0.68);
  --glass-strong: rgba(240, 237, 230, 0.86);
  --veil: rgba(240, 237, 230, 0.74);
  --ink: #141414;
  --ink-soft: #2E2C28;
  --ink-muted: #6E6A63;
  --ink-faint: #9B958B;
  --line: rgba(20, 20, 20, 0.12);
  --line-strong: rgba(20, 20, 20, 0.24);
  --accent: #C46B39;
  --danger: #C83E2B;
  --ok: #2E7D4F;
  --warn: #B4631E;
  --ease-mech: cubic-bezier(0.16, 1, 0.3, 1);
  --font-sans: "Inter", "MiSans", "PingFang SC", "HarmonyOS Sans SC", "Noto Sans SC", -apple-system, BlinkMacSystemFont, sans-serif;
  --font-mono: "JetBrains Mono", "SF Mono", "Roboto Mono", ui-monospace, Menlo, monospace;
}

*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
html, body { min-height: 100%; }
body {
  font-family: var(--font-sans);
  background: var(--bg);
  color: var(--ink);
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  overflow-x: hidden;
  border-radius: 0;
}
.num { font-family: var(--font-mono); font-variant-numeric: tabular-nums lining-nums; }
.micro {
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 500;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--ink-muted);
  line-height: 1.3;
}
.ico {
  width: 14px; height: 14px; stroke: currentColor; fill: none;
  stroke-width: 1.5; stroke-linecap: square; stroke-linejoin: miter; flex-shrink: 0;
}

/* L0: Atmospheric depth layer (blurred live feed + paper veil + SVG grain + architectural ticks) */
.l0-ambient {
  position: fixed; inset: 0; z-index: 0; overflow: hidden; pointer-events: none;
  background:
    radial-gradient(circle at 18% 24%, rgba(212, 198, 178, 0.55) 0%, transparent 48%),
    radial-gradient(circle at 78% 72%, rgba(196, 175, 148, 0.42) 0%, transparent 52%),
    linear-gradient(135deg, #EAE5DC 0%, #F4F1EA 45%, #E3DDD2 100%);
}
.l0-feed {
  position: absolute; inset: -10%; width: 120%; height: 120%;
  object-fit: cover; transform: scale(1.15);
  filter: blur(56px) saturate(0.5) brightness(1.08);
  opacity: 0.65;
}
.l0-feed.is-offline { display: none; }
.l0-veil {
  position: absolute; inset: 0;
  background: var(--veil);
}
.l0-noise {
  position: absolute; inset: 0; opacity: 0.032; mix-blend-mode: multiply;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='180' height='180'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='2' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='0.9'/%3E%3C/svg%3E");
}
.l0-grid {
  position: absolute; inset: 0;
  background-image:
    linear-gradient(to right, rgba(20, 20, 20, 0.045) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(20, 20, 20, 0.045) 1px, transparent 1px);
  background-size: 160px 160px;
}

/* L2 warm frosted glass surface */
.glass {
  background: var(--glass);
  backdrop-filter: blur(24px) saturate(1.1);
  -webkit-backdrop-filter: blur(24px) saturate(1.1);
  border: 1px solid rgba(20, 20, 20, 0.14);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.55), 0 24px 48px -16px rgba(20, 20, 20, 0.08);
  border-radius: 0;
}

@keyframes hardBlink {
  0%, 49% { opacity: 1; }
  50%, 100% { opacity: 0.18; }
}
.blink-sq {
  display: inline-block; width: 7px; height: 7px; background: currentColor; flex-shrink: 0;
  border-radius: 0;
}
.blink-sq.live { animation: hardBlink 1.1s steps(2, start) infinite; }
.blink-sq.ok { background: var(--ok); }
.blink-sq.off { background: var(--ink-faint); }
.blink-sq.danger { background: #FFFFFF; animation: hardBlink 0.7s steps(2, start) infinite; }

/* Top HUD Bar (68px) */
.topbar {
  position: sticky; top: 0; z-index: 40; height: 68px; padding: 0 28px;
  display: flex; align-items: center; justify-content: space-between; gap: 20px;
  border-top: none; border-left: none; border-right: none;
  border-bottom: 1px solid var(--line-strong);
}
.brand-lockup { display: flex; flex-direction: column; gap: 2px; flex-shrink: 0; }
.brand-title {
  display: flex; align-items: center; gap: 9px;
  font-size: 17px; font-weight: 800; letter-spacing: 0.08em; line-height: 1;
}
.brand-sub {
  font-family: var(--font-mono); font-size: 9.5px; letter-spacing: 0.16em;
  color: var(--ink-muted); padding-left: 16px;
}

.top-nav { display: flex; align-items: stretch; gap: 28px; height: 68px; }
.top-nav-btn {
  position: relative; height: 100%; padding: 0 2px; border: none; background: transparent;
  display: inline-flex; align-items: center; gap: 8px; cursor: pointer;
  color: var(--ink-muted); font-family: inherit; font-size: 13px; font-weight: 600;
  letter-spacing: 0.02em; transition: color 180ms var(--ease-mech);
}
.top-nav-btn .idx { font-family: var(--font-mono); font-size: 10.5px; color: var(--ink-faint); }
.top-nav-btn:hover { color: var(--ink); }
.top-nav-btn.active { color: var(--ink); }
.top-nav-btn.active .idx { color: var(--ink); }
.top-nav-btn.active::after {
  content: ""; position: absolute; inset: auto 0 0 0; border-bottom: 2px solid var(--ink);
}
.top-nav-btn:disabled { opacity: 0.42; cursor: not-allowed; }
.page-idx {
  font-family: var(--font-mono); font-size: 26px; font-weight: 700;
  letter-spacing: -0.04em; color: rgba(20, 20, 20, 0.14); user-select: none;
}

.top-right { display: flex; align-items: center; gap: 14px; flex-shrink: 0; }
.pc-pill {
  height: 36px; padding: 0 12px; display: inline-flex; align-items: center; gap: 8px;
  background: rgba(255, 255, 255, 0.42); border: 1px solid var(--line-strong);
  color: var(--ink); font-family: var(--font-mono); font-size: 11px; font-weight: 600;
  letter-spacing: 0.06em; cursor: pointer; border-radius: 0;
  transition: background 180ms var(--ease-mech), border-color 180ms var(--ease-mech);
}
.pc-pill:hover { background: rgba(255, 255, 255, 0.72); border-color: var(--ink); }
.pc-pill.ok { border-color: rgba(46, 125, 79, 0.45); color: var(--ok); }

/* Native Popover for PC Compute Service (progressive enhancement + anchor positioning) */
.pc-popover {
  width: 340px; padding: 20px; color: var(--ink);
  transition: opacity 220ms var(--ease-mech), transform 220ms var(--ease-mech);
}
.pc-popover:is(:popover-open, .\:popover-open) { display: flex; flex-direction: column; gap: 14px; }
@supports (position-area: block-end) {
  .pc-popover {
    inset: auto; margin: 10px 0 0 0;
    position-area: block-end span-inline-start;
    position-try-fallbacks: flip-block, flip-inline, flip-block flip-inline;
  }
}
@supports not (position-area: block-end) {
  .pc-popover { position: fixed; top: 76px; right: 28px; left: auto; margin: 0; }
}
.pop-head {
  display: flex; align-items: baseline; justify-content: space-between;
  padding-bottom: 10px; border-bottom: 1.5px solid var(--ink);
}
.pop-title { font-size: 12px; font-weight: 700; letter-spacing: 0.06em; }
.pop-row { display: flex; align-items: center; gap: 8px; }
.lab-input, .lab-select {
  height: 36px; padding: 0 10px; min-width: 0; flex: 1; border-radius: 0;
  border: 1px solid var(--line-strong); background: rgba(255, 255, 255, 0.56);
  color: var(--ink); font-family: var(--font-mono); font-size: 12px;
}
.lab-input:focus-visible, .lab-select:focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
.code-strip {
  padding: 10px 12px; border: 1px dashed var(--line-strong); background: rgba(20, 20, 20, 0.04);
  font-family: var(--font-mono); font-size: 11px; word-break: break-all; color: var(--ink-soft);
}

.btn-estop {
  height: 42px; padding: 0 16px; border: none; border-radius: 0;
  background: var(--danger); color: #FFFFFF; cursor: pointer;
  display: inline-flex; align-items: center; gap: 9px;
  font-family: var(--font-mono); font-size: 11px; font-weight: 700; letter-spacing: 0.08em;
  transition: filter 160ms var(--ease-mech);
}
.btn-estop:hover { filter: brightness(0.92); }
.btn-estop.active { background: var(--ink); outline: 2px solid var(--danger); outline-offset: -2px; }

/* Main Spatial Grid: L1 Optical Stage + L2 Floating Glass Console */
.shell {
  position: relative; z-index: 10; width: 100%; max-width: 1580px; margin: 0 auto;
  padding: 20px 28px 12px;
  display: grid; grid-template-columns: minmax(0, 1fr) 420px; gap: 24px;
  align-items: start;
}
@media (max-width: 1180px) { .shell { grid-template-columns: minmax(0, 1fr) 388px; gap: 18px; padding: 18px 20px 12px; } }
@media (max-width: 980px) { .shell { grid-template-columns: 1fr; padding: 16px; } }

/* L1 Optical Stage (unboxed, breathing room, corner L-brackets) */
.l1-stage { display: flex; flex-direction: column; gap: 18px; min-width: 0; }
.cam-frame {
  position: relative; width: 100%; aspect-ratio: 4 / 3; max-height: calc(100vh - 280px);
  background: #1C1B19; overflow: hidden; border: 1px solid rgba(20, 20, 20, 0.18);
  box-shadow: 0 28px 60px -24px rgba(20, 20, 20, 0.24);
}
.cam-frame img { width: 100%; height: 100%; object-fit: contain; display: block; }
.cam-frame img.is-offline { display: none; }
.cam-standby {
  position: absolute; inset: 0; display: none; flex-direction: column;
  align-items: center; justify-content: center; gap: 14px; text-align: center;
  background:
    radial-gradient(circle at 50% 45%, rgba(240, 237, 230, 0.14) 0%, transparent 55%),
    linear-gradient(to right, rgba(240, 237, 230, 0.05) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(240, 237, 230, 0.05) 1px, transparent 1px),
    #1B1A17;
  background-size: 100% 100%, 48px 48px, 48px 48px, 100% 100%;
  color: rgba(240, 237, 230, 0.72);
}
.cam-frame.offline .cam-standby { display: flex; }
.cam-standby-code {
  font-family: var(--font-mono); font-size: 32px; font-weight: 700; letter-spacing: 0.14em;
  color: rgba(240, 237, 230, 0.9);
}
.cam-standby-sub { font-family: var(--font-mono); font-size: 10.5px; letter-spacing: 0.18em; color: rgba(240, 237, 230, 0.48); }
.cam-tag {
  position: absolute; top: 20px; left: 20px; z-index: 4; padding: 5px 10px;
  display: inline-flex; align-items: center; gap: 8px;
  background: rgba(240, 237, 230, 0.84); backdrop-filter: blur(12px);
  border: 1px solid rgba(20, 20, 20, 0.22);
  font-family: var(--font-mono); font-size: 10px; font-weight: 700;
  letter-spacing: 0.12em; color: var(--ink);
}
.bracket { position: absolute; width: 22px; height: 22px; z-index: 4; pointer-events: none; border-color: rgba(240, 237, 230, 0.85); border-style: solid; }
.bracket.tl { top: 8px; left: 8px; border-width: 1.5px 0 0 1.5px; }
.bracket.tr { top: 8px; right: 8px; border-width: 1.5px 1.5px 0 0; }
.bracket.bl { bottom: 8px; left: 8px; border-width: 0 0 1.5px 1.5px; }
.bracket.br { bottom: 8px; right: 8px; border-width: 0 1.5px 1.5px 0; }

/* Oversized Floating Telemetry Strip directly under L1 viewport */
.telemetry-bar {
  display: grid; grid-template-columns: 1.35fr 1fr 1fr 0.85fr;
  border-top: 1.5px solid var(--ink); border-bottom: 1px solid var(--line-strong);
  padding: 18px 0 14px; gap: 0;
}
.tm-cell { padding: 0 14px; border-right: 1px solid var(--line); min-width: 0; display: flex; flex-direction: column; gap: 7px; }
.tm-cell .micro { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tm-cell:first-child { padding-left: 0; }
.tm-cell:last-child { border-right: none; padding-right: 0; }
.tm-big {
  font-family: var(--font-mono); font-size: clamp(26px, 2.7vw, 40px); font-weight: 700;
  letter-spacing: -0.03em; line-height: 1; color: var(--ink);
  display: flex; align-items: baseline; gap: 6px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.tm-big.ok { color: var(--ok); }
.tm-big.warn { color: var(--warn); }
.tm-unit { font-family: var(--font-mono); font-size: 11px; font-weight: 500; letter-spacing: 0.1em; color: var(--ink-muted); }
.tm-sub { font-size: 12px; color: var(--ink-soft); display: flex; align-items: center; gap: 7px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.swatch { width: 9px; height: 9px; border: 1px solid rgba(20, 20, 20, 0.28); flex-shrink: 0; }

/* L2 Right Floating Frosted Glass Console */
.inspector { padding: 20px 24px; display: flex; flex-direction: column; gap: 16px; min-width: 0; }
.insp-tabs {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));
  border-bottom: 1px solid var(--line-strong); gap: 4px;
}
.insp-tab {
  position: relative; padding: 0 4px 10px; border: none; background: transparent;
  cursor: pointer; text-align: left; display: flex; flex-direction: column; gap: 2px;
  color: var(--ink-muted); font-family: inherit;
  transition: color 180ms var(--ease-mech);
}
.insp-tab .t-num { font-family: var(--font-mono); font-size: 10px; letter-spacing: 0.12em; color: var(--ink-faint); }
.insp-tab .t-name { font-size: 13px; font-weight: 700; white-space: nowrap; }
.insp-tab:hover { color: var(--ink); }
.insp-tab[aria-selected="true"] { color: var(--ink); }
.insp-tab[aria-selected="true"] .t-num { color: var(--accent); }
.insp-tab[aria-selected="true"]::after {
  content: ""; position: absolute; inset: auto 0 -1px 0; border-bottom: 2px solid var(--ink);
}
.insp-tab:focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }

.tab-panel-body { display: flex; flex-direction: column; gap: 14px; }
@keyframes panelIn {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}
[role="tabpanel"]:not([hidden]) .tab-panel-body { animation: panelIn 220ms var(--ease-mech); }

.blk { display: flex; flex-direction: column; gap: 10px; }
.blk-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; }
.blk-note { font-family: var(--font-mono); font-size: 10.5px; color: var(--ink-muted); letter-spacing: 0.04em; }

.seg { display: grid; gap: 6px; }
.seg-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.seg-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.seg-4 { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.seg-btn {
  height: 38px; padding: 0 8px; border-radius: 0;
  border: 1px solid var(--line-strong); background: rgba(255, 255, 255, 0.34);
  color: var(--ink-soft); font-family: inherit; font-size: 13px; font-weight: 600;
  display: inline-flex; align-items: center; justify-content: center; gap: 7px;
  cursor: pointer; transition: background 180ms var(--ease-mech), color 180ms var(--ease-mech), border-color 180ms var(--ease-mech);
}
.seg-btn:hover { background: rgba(255, 255, 255, 0.68); border-color: var(--ink); color: var(--ink); }
.seg-btn.active { background: var(--ink); border-color: var(--ink); color: #F4F1EA; }
.seg-btn:disabled { opacity: 0.34; cursor: not-allowed; pointer-events: none; }
.dot { width: 8px; height: 8px; flex-shrink: 0; }
.dot.red { background: #C83E2B; }
.dot.green { background: #2E7D4F; }
.dot.blue { background: #2F5D8A; }

.pair-grid { display: grid; grid-template-columns: 1fr; gap: 10px; }
.pair-row { display: flex; flex-direction: column; gap: 5px; }

/* Vernier Caliper Servo Sliders (native <input type="range">, 30px tick ruler track) */
.srv-list { display: flex; flex-direction: column; gap: 10px; }
.srv-top { display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 2px; }
.srv-name { font-size: 12px; font-weight: 600; color: var(--ink-soft); }
.srv-val {
  font-family: var(--font-mono); font-size: 20px; font-weight: 700;
  letter-spacing: -0.03em; line-height: 1; color: var(--ink);
}
.srv-ctrl { display: grid; grid-template-columns: 30px 1fr 30px; gap: 10px; align-items: center; }
.step-btn {
  width: 30px; height: 30px; border-radius: 0; border: 1px solid var(--line-strong);
  background: rgba(255, 255, 255, 0.42); color: var(--ink); font-family: var(--font-mono);
  font-size: 16px; line-height: 1; cursor: pointer;
  display: inline-flex; align-items: center; justify-content: center;
  transition: background 150ms var(--ease-mech), color 150ms var(--ease-mech);
}
.step-btn:hover { background: var(--ink); border-color: var(--ink); color: #F4F1EA; }
input[type=range].caliper {
  -webkit-appearance: none; appearance: none; width: 100%; height: 30px; margin: 0; padding: 0;
  border: 0; border-radius: 0; background: transparent; cursor: ew-resize;
}
input[type=range].caliper:focus-visible { outline: 2px solid var(--ink); outline-offset: 4px; }
input[type=range].caliper::-webkit-slider-runnable-track {
  height: 30px; border: 0; border-bottom: 2px solid var(--ink); border-radius: 0;
  background-image:
    repeating-linear-gradient(to right, rgba(20, 20, 20, 0.42) 0 1px, transparent 1px 10%),
    repeating-linear-gradient(to right, rgba(20, 20, 20, 0.16) 0 1px, transparent 1px 2.5%);
  background-size: 100% 13px, 100% 7px;
  background-position: left bottom, left bottom;
  background-repeat: no-repeat;
}
input[type=range].caliper::-webkit-slider-thumb {
  -webkit-appearance: none; appearance: none; width: 8px; height: 26px; margin-top: 2px;
  background: var(--ink); border: 0; border-radius: 0;
  box-shadow: 0 0 0 1px rgba(240, 237, 230, 0.85);
}
input[type=range].caliper::-moz-range-track {
  height: 30px; border: 0; border-bottom: 2px solid var(--ink); border-radius: 0;
  background-image:
    repeating-linear-gradient(to right, rgba(20, 20, 20, 0.42) 0 1px, transparent 1px 10%),
    repeating-linear-gradient(to right, rgba(20, 20, 20, 0.16) 0 1px, transparent 1px 2.5%);
  background-size: 100% 13px, 100% 7px;
  background-position: left bottom, left bottom;
  background-repeat: no-repeat;
}
input[type=range].caliper::-moz-range-thumb {
  width: 8px; height: 26px; background: var(--ink); border: 0; border-radius: 0;
}

/* Rhine Lab Primary Action Bar (mechanical wipe hover) */
.cta-row { display: grid; grid-template-columns: 1fr 78px; gap: 10px; padding-top: 6px; border-top: 1px solid var(--line); }
.btn-wipe {
  position: relative; height: 52px; padding: 0 18px; overflow: hidden; border-radius: 0;
  border: 1.5px solid var(--ink); background: var(--ink); color: #F4F1EA; cursor: pointer;
  display: flex; align-items: center; justify-content: space-between;
  font-family: inherit; font-size: 14px; font-weight: 700;
  transition: color 220ms var(--ease-mech);
}
.btn-wipe::before {
  content: ""; position: absolute; inset: 0; background: var(--accent);
  transform: scaleX(0); transform-origin: left center;
  transition: transform 280ms var(--ease-mech); z-index: 0;
}
.btn-wipe:hover::before { transform: scaleX(1); }
.btn-wipe > span { position: relative; z-index: 1; display: inline-flex; align-items: center; gap: 8px; }
.btn-wipe .en { font-family: var(--font-mono); font-size: 11px; letter-spacing: 0.1em; }
.btn-wipe .arrow { display: inline-block; transition: transform 220ms var(--ease-mech); }
.btn-wipe:hover .arrow { transform: translateX(6px); }

.btn-flat {
  height: 40px; padding: 0 12px; border-radius: 0; border: 1px solid var(--line-strong);
  background: rgba(255, 255, 255, 0.36); color: var(--ink); cursor: pointer;
  font-family: inherit; font-size: 12.5px; font-weight: 600;
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
  transition: background 180ms var(--ease-mech), color 180ms var(--ease-mech), border-color 180ms var(--ease-mech);
}
.btn-flat:hover { background: var(--ink); border-color: var(--ink); color: #F4F1EA; }
.btn-flat.cta-stop { height: 52px; font-family: var(--font-mono); font-size: 11px; letter-spacing: 0.08em; }
.btn-flat.danger { border-color: rgba(200, 62, 43, 0.45); color: var(--danger); }
.btn-flat.danger:hover { background: var(--danger); border-color: var(--danger); color: #FFFFFF; }
.btn-flat.solid { background: var(--ink); border-color: var(--ink); color: #F4F1EA; }
.btn-flat.solid:hover { background: var(--accent); border-color: var(--accent); }

/* Tab 02: Shared Audio Slots — 2-column wide archival cards */
.jb-summary {
  padding: 12px 14px; border: 1px solid var(--line-strong);
  background: rgba(255, 255, 255, 0.34); display: flex; flex-direction: column; gap: 8px;
}
.jb-status-line { font-family: var(--font-mono); font-size: 11px; color: var(--ink-soft); line-height: 1.5; }
.jb-prog-track {
  display: none; height: 10px; border: 1px solid var(--ink);
  background: rgba(20, 20, 20, 0.06); overflow: hidden;
}
.jb-prog-bar {
  height: 100%; width: 0%;
  background: repeating-linear-gradient(
    -45deg, var(--accent) 0 6px, #A85426 6px 12px
  );
  transition: width 90ms linear;
}
.jb-actions { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.slot-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.slot-card {
  position: relative; display: flex; flex-direction: column; justify-content: space-between;
  gap: 8px; min-height: 82px; padding: 12px; border-radius: 0;
  border: 1px dashed var(--line-strong); background: rgba(255, 255, 255, 0.32);
  color: var(--ink); cursor: pointer; min-width: 0;
  transition: background 180ms var(--ease-mech), border-color 180ms var(--ease-mech), color 180ms var(--ease-mech);
}
.slot-card:hover { border-style: solid; border-color: var(--ink); background: rgba(255, 255, 255, 0.62); }
.slot-card.synced { border-style: solid; border-color: var(--ink); background: rgba(255, 255, 255, 0.52); }
.slot-card.local { border-style: solid; border-color: var(--accent); background: rgba(196, 107, 57, 0.08); }
.slot-card.playing { background: var(--ink); border-style: solid; border-color: var(--ink); color: #F4F1EA; }
.slot-card-top { display: flex; align-items: baseline; justify-content: space-between; gap: 6px; }
.slot-code { font-family: var(--font-mono); font-size: 24px; font-weight: 700; letter-spacing: -0.04em; line-height: 1; }
.slot-badge { font-family: var(--font-mono); font-size: 9.5px; letter-spacing: 0.08em; text-transform: uppercase; color: var(--ink-muted); }
.slot-card.synced .slot-badge { color: var(--ok); }
.slot-card.local .slot-badge { color: #9A4318; font-weight: 700; }
.slot-card.playing .slot-badge { color: rgba(244, 241, 234, 0.72); }
.slot-name { font-size: 12px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

/* Tab 03: Command Mode Cards + Motor Synth Matrix + Live Log */
.cmd-list { display: flex; flex-direction: column; gap: 8px; }
.cmd-card {
  width: 100%; height: 48px; padding: 0 14px; border-radius: 0;
  border: 1px solid var(--line-strong); background: rgba(255, 255, 255, 0.34);
  color: var(--ink); cursor: pointer;
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  font-family: inherit; font-size: 13px; font-weight: 600;
  transition: background 180ms var(--ease-mech), color 180ms var(--ease-mech), border-color 180ms var(--ease-mech);
}
.cmd-card:hover { background: rgba(255, 255, 255, 0.7); border-color: var(--ink); }
.cmd-card.active, .cmd-card.danger-active { background: var(--ink); border-color: var(--ink); color: #F4F1EA; }
.cmd-left { display: inline-flex; align-items: center; gap: 10px; }
.cmd-arrow { font-family: var(--font-mono); font-size: 12px; opacity: 0.65; transition: transform 180ms var(--ease-mech); }
.cmd-card:hover .cmd-arrow { transform: translateX(4px); opacity: 1; }
.motor-grid { display: none; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; padding: 10px 0 4px; border-bottom: 1px solid var(--line); }
.motor-grid.open { display: grid; }
.motor-btn {
  height: 36px; padding: 0 10px; border-radius: 0; border: 1px solid var(--line-strong);
  background: rgba(255, 255, 255, 0.42); color: var(--ink-soft); cursor: pointer;
  font-family: var(--font-mono); font-size: 11.5px; font-weight: 600;
  text-align: left; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.motor-btn:hover { border-color: var(--ink); color: var(--ink); }
.motor-btn.active { background: var(--ink); border-color: var(--ink); color: #F4F1EA; }
.evt-log {
  padding: 10px 12px; border-left: 2px solid var(--ink); background: rgba(20, 20, 20, 0.035);
  font-family: var(--font-mono); font-size: 11px; color: var(--ink-soft); line-height: 1.5;
}

/* Bottom Corner Archive Stamps */
.corner-bar {
  position: relative; z-index: 10; width: 100%; max-width: 1580px; margin: 0 auto;
  padding: 6px 28px 14px; display: flex; align-items: center; justify-content: space-between;
  gap: 12px; flex-wrap: wrap;
}
.corner-stamp {
  font-family: var(--font-mono); font-size: 10px; letter-spacing: 0.14em;
  color: var(--ink-muted); display: inline-flex; align-items: center; gap: 8px;
}
.corner-bar-mark { display: inline-block; width: 16px; height: 3px; background: var(--ink); }

.toast {
  position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%);
  background: var(--ink); color: #F4F1EA; padding: 10px 18px; border-radius: 0;
  font-family: var(--font-mono); font-size: 11.5px; letter-spacing: 0.04em;
  opacity: 0; pointer-events: none; transition: opacity 180ms var(--ease-mech); z-index: 90;
}
.toast.show { opacity: 1; }

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; }
}

/* Mobile portrait <= 720px */
button, .seg-btn, .cmd-card, .step-btn, .insp-tab, .top-nav-btn { touch-action: manipulation; }
@media (max-width: 720px) {
  .desktop-only { display: none !important; }
  .page-idx { display: none; }
  .topbar { height: auto; padding: 10px 14px; flex-wrap: wrap; gap: 10px; }
  .brand-title { font-size: 15px; }
  .brand-sub { font-size: 8.5px; padding-left: 0; }
  .top-nav { height: 32px; gap: 16px; order: 3; width: 100%; border-top: 1px solid var(--line); padding-top: 2px; }
  .top-right { gap: 8px; margin-left: auto; }
  .pc-pill { height: 34px; padding: 0 8px; font-size: 10px; }
  .btn-estop { height: 34px; padding: 0 10px; font-size: 10px; }
  .shell { padding: 12px 12px 16px; gap: 14px; }
  .cam-frame { max-height: 36vh; }
  .telemetry-bar { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px 0; padding: 14px 0; }
  .tm-cell { padding: 0 10px; border-right: 1px solid var(--line); }
  .tm-cell:nth-child(2n) { border-right: none; }
  .tm-big { font-size: 26px; }
  .inspector { padding: 18px 16px; gap: 18px; }
  .slot-grid { grid-template-columns: 1fr; }
  .corner-bar { padding: 0 14px 18px; font-size: 9px; }
}
"""
