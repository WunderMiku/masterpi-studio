"""Refined de-ai-ui hardware console design system (zero card-soup, hairline dividers, 8px grid)."""

from __future__ import annotations

CONSOLE_CSS = r"""
:root {
  --canvas: #F6F6F7;
  --surface: #FFFFFF;
  --subtle: #F2F2F4;
  --hover: #EAEAEF;
  --hairline: rgba(17, 24, 39, 0.08);
  --hairline-strong: rgba(17, 24, 39, 0.14);
  --ink: #111827;
  --ink-2: #525866;
  --ink-3: #8C93A0;
  --accent: #2563EB;
  --accent-soft: rgba(37, 99, 235, 0.08);
  --ok: #0F766E;
  --warn: #B45309;
  --danger: #C81E1E;
  --danger-soft: rgba(200, 30, 30, 0.08);
  --font-sans: "Plus Jakarta Sans", "Inter", "MiSans", "PingFang SC", "HarmonyOS Sans SC", "Noto Sans SC", -apple-system, BlinkMacSystemFont, sans-serif;
  --font-mono: "JetBrains Mono", "Roboto Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  font-family: var(--font-sans);
  background: var(--canvas);
  color: var(--ink);
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  min-height: 100vh;
}
.num {
  font-variant-numeric: tabular-nums lining-nums;
  font-feature-settings: "tnum" 1, "lnum" 1;
}
.ico {
  width: 15px; height: 15px; stroke: currentColor; fill: none;
  stroke-width: 1.5; stroke-linecap: round; stroke-linejoin: round; flex-shrink: 0;
}

/* Calm hairline topbar — typographic metrics, no chip soup */
.topbar {
  height: 52px; padding: 0 24px; background: var(--surface);
  border-bottom: 1px solid var(--hairline);
  display: flex; align-items: center; justify-content: space-between; gap: 16px;
  position: sticky; top: 0; z-index: 30;
}
.brand-group { display: flex; align-items: center; gap: 24px; }
.brand {
  display: inline-flex; align-items: center; gap: 8px;
  font-size: 15px; font-weight: 600; letter-spacing: -0.02em;
}
.dot { width: 7px; height: 7px; border-radius: 50%; background: var(--ink-3); flex-shrink: 0; }
.dot.ok { background: #10B981; }
.dot.red { background: #DC2626; }
.dot.green { background: #16A34A; }
.dot.blue { background: #2563EB; }

.nav-tabs { display: none; align-items: center; gap: 20px; height: 52px; }
.nav-tabs.show { display: inline-flex; }
.nav-tab {
  height: 52px; padding: 0 2px; border: none; border-bottom: 2px solid transparent;
  background: transparent; color: var(--ink-3); font-family: inherit;
  font-size: 13.5px; font-weight: 500; cursor: pointer;
}
.nav-tab:hover { color: var(--ink-2); }
.nav-tab.active { color: var(--ink); font-weight: 600; border-bottom-color: var(--ink); }

.top-metrics { display: flex; align-items: center; gap: 20px; font-size: 13px; color: var(--ink-2); }
.t-item { display: inline-flex; align-items: baseline; gap: 6px; white-space: nowrap; }
.t-lbl { font-size: 12px; color: var(--ink-3); }
.t-val { font-size: 13.5px; font-weight: 600; color: var(--ink); }
.t-val.warn { color: var(--warn); }
.t-unit { font-size: 11.5px; color: var(--ink-3); }
.t-link {
  border: none; background: transparent; padding: 4px 0; cursor: pointer;
  font-family: inherit; font-size: 13px; font-weight: 500; color: var(--ink-2);
  display: inline-flex; align-items: center; gap: 6px;
}
.t-link:hover { color: var(--ink); }
.t-link.ok { color: var(--ok); }
.v-sep { width: 1px; height: 14px; background: var(--hairline-strong); }
.btn-estop {
  height: 30px; padding: 0 12px; border-radius: 6px; border: 1px solid rgba(200, 30, 30, 0.24);
  background: transparent; color: var(--danger);
  font-family: inherit; font-size: 12.5px; font-weight: 600; cursor: pointer;
}
.btn-estop:hover { background: var(--danger-soft); }
.btn-estop.active { background: var(--danger); border-color: var(--danger); color: #FFFFFF; }
"""

CONSOLE_CSS += r"""
/* Two-pane workbench — NO stacked card soup */
.workbench {
  max-width: 1400px; margin: 0 auto; padding: 24px;
  display: grid; grid-template-columns: minmax(0, 1fr) 376px;
  gap: 20px; align-items: start;
}
@media (max-width: 1024px) { .workbench { grid-template-columns: 1fr; padding: 16px; } }
.panel {
  background: var(--surface); border-radius: 16px;
  border: 1px solid var(--hairline); overflow: hidden;
}

/* Left stage */
.stage-pad { padding: 20px 20px 0; }
.video-wrap {
  background: #121214; border-radius: 10px; overflow: hidden;
  aspect-ratio: 4 / 3; position: relative;
}
.video-wrap img { width: 100%; height: 100%; object-fit: contain; display: block; }

/* Typographic 3-column readout strip (replaces floating badge clutter) */
.readout-strip {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));
  border-top: 1px solid var(--hairline); margin-top: 16px;
}
.ro-cell { padding: 14px 20px; border-right: 1px solid var(--hairline); min-width: 0; }
.ro-cell:last-child { border-right: none; }
.ro-k { font-size: 11px; font-weight: 500; color: var(--ink-3); letter-spacing: 0.02em; margin-bottom: 4px; }
.ro-v {
  font-size: 14px; font-weight: 600; color: var(--ink);
  display: flex; align-items: center; gap: 6px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.ro-v.ok { color: var(--ok); }
.ro-v.warn { color: var(--warn); }
.swatch { width: 8px; height: 8px; border-radius: 50%; border: 1px solid rgba(17,24,39,0.14); flex-shrink: 0; }

/* Quiet inline audio & gesture bar */
.util-bar {
  padding: 12px 20px; border-top: 1px solid var(--hairline);
  display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
}
.util-group { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; }
.ubtn {
  height: 32px; padding: 0 10px; border-radius: 8px; border: none;
  background: transparent; color: var(--ink-2); font-family: inherit;
  font-size: 13px; font-weight: 500; display: inline-flex; align-items: center; gap: 6px;
  cursor: pointer; transition: background .14s, color .14s;
}
.ubtn:hover { background: var(--subtle); color: var(--ink); }
.ubtn.active { background: var(--ink); color: #FFFFFF; }
.ubtn.danger-active { background: var(--danger-soft); color: var(--danger); font-weight: 600; }
.evt-caption {
  font-size: 12px; color: var(--ink-3); white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; max-width: 280px;
}
.drawer {
  display: none; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px;
  padding: 12px 20px 16px; border-top: 1px solid var(--hairline); background: #FAFAFB;
}
.drawer.open { display: grid; }
.slot {
  display: block; min-width: 0; height: 32px; line-height: 30px; padding: 0 10px;
  border-radius: 6px; border: 1px dashed var(--hairline-strong);
  background: var(--surface); color: var(--ink-2); font-size: 12px; font-weight: 500;
  text-align: center; cursor: pointer;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.slot:hover { border-color: var(--ink); color: var(--ink); }

/* Right single unified inspector */
.sec { padding: 18px 20px; border-bottom: 1px solid var(--hairline); }
.sec:last-child { border-bottom: none; }
.sec-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }
.sec-title { font-size: 12px; font-weight: 600; color: var(--ink-3); letter-spacing: 0.03em; }
.sec-note { font-size: 12px; color: var(--ink-3); }

/* Primary CTA row (single product accent #2563EB) */
.cta-row { display: grid; grid-template-columns: 1.7fr 1fr; gap: 8px; }
.btn {
  height: 40px; padding: 0 14px; border-radius: 8px; border: 1px solid var(--hairline-strong);
  background: var(--surface); color: var(--ink); font-family: inherit;
  font-size: 13.5px; font-weight: 500; display: inline-flex; align-items: center;
  justify-content: center; gap: 6px; cursor: pointer; transition: background .14s;
}
.btn:hover { background: var(--subtle); }
.btn-primary { background: var(--accent); border-color: var(--accent); color: #FFFFFF; font-weight: 600; }
.btn-primary:hover { background: #1D4ED8; }
.btn-sm { height: 32px; padding: 0 10px; font-size: 12.5px; }
.btn-danger { background: var(--danger-soft); border-color: transparent; color: var(--danger); font-weight: 600; }

/* Differentiated controls: spacious color selector + inline key-value rows */
.seg { display: grid; gap: 3px; background: var(--subtle); padding: 3px; border-radius: 8px; }
.seg-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.seg-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.seg-4 { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.seg-btn {
  height: 32px; border: none; border-radius: 6px; background: transparent;
  color: var(--ink-2); font-family: inherit; font-size: 13px; font-weight: 500;
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
  cursor: pointer; transition: background .14s, color .14s;
}
.seg-btn:hover { color: var(--ink); }
.seg-btn.active { background: var(--surface); color: var(--ink); font-weight: 600; box-shadow: 0 1px 2px rgba(17,24,39,0.07); }
.seg-btn:disabled { opacity: 0.35; cursor: not-allowed; pointer-events: none; }

.kv-list { display: flex; flex-direction: column; gap: 12px; margin-top: 14px; }
.kv-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.kv-lbl { font-size: 13px; color: var(--ink-2); font-weight: 500; white-space: nowrap; }
.kv-seg { width: 196px; flex-shrink: 0; }
.kv-seg .seg-btn { height: 28px; font-size: 12.5px; }

/* Sleek slim sliders (no 12-button clutter) */
.srv-list { display: flex; flex-direction: column; gap: 14px; }
.srv-top { display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 6px; }
.srv-name { font-size: 13px; color: var(--ink-2); font-weight: 500; }
.srv-val { font-family: var(--font-mono); font-size: 13px; font-weight: 600; color: var(--ink); }
.srv-ctrl { display: grid; grid-template-columns: 26px 1fr 26px; gap: 8px; align-items: center; }
.step-btn {
  width: 26px; height: 26px; border-radius: 6px; border: 1px solid var(--hairline);
  background: var(--surface); color: var(--ink-2); font-size: 14px; line-height: 1;
  cursor: pointer; display: inline-flex; align-items: center; justify-content: center;
}
.step-btn:hover { background: var(--subtle); color: var(--ink); }
input[type=range].slim {
  -webkit-appearance: none; appearance: none; width: 100%; height: 4px;
  border-radius: 999px; background: var(--hover); outline: none; cursor: pointer;
}
input[type=range].slim::-webkit-slider-thumb {
  -webkit-appearance: none; width: 14px; height: 14px; border-radius: 50%;
  background: var(--surface); border: 1.5px solid var(--ink); box-shadow: 0 1px 3px rgba(0,0,0,0.14);
}
input[type=range].slim::-moz-range-thumb {
  width: 14px; height: 14px; border-radius: 50%;
  background: var(--surface); border: 1.5px solid var(--ink);
}

/* PC Hub inline block + modal + toast */
.pc-line { display: flex; align-items: center; gap: 8px; }
.pc-select, .pc-input {
  height: 32px; padding: 0 10px; border-radius: 6px; border: 1px solid var(--hairline-strong);
  background: var(--surface); color: var(--ink); font-family: inherit; font-size: 12.5px; min-width: 0;
}
.pc-input { flex: 1; font-family: var(--font-mono); }
.modal-mask {
  display: none; position: fixed; inset: 0; background: rgba(17, 24, 39, 0.28);
  z-index: 60; align-items: center; justify-content: center; padding: 20px;
}
.modal-mask.open { display: flex; }
.modal {
  width: 100%; max-width: 420px; background: var(--surface); border-radius: 14px;
  padding: 20px; border: 1px solid var(--hairline); box-shadow: 0 16px 40px rgba(17,24,39,0.12);
  display: flex; flex-direction: column; gap: 12px;
}
.code-box {
  padding: 10px 12px; border-radius: 8px; background: var(--subtle);
  font-family: var(--font-mono); font-size: 12px; color: var(--ink); word-break: break-all;
}
.toast {
  position: fixed; bottom: 20px; left: 50%; transform: translateX(-50%);
  background: #141415; color: #FAFAFA; padding: 9px 16px; border-radius: 8px;
  font-size: 12.5px; font-weight: 500; opacity: 0; pointer-events: none;
  transition: opacity .16s; z-index: 80;
}
.toast.show { opacity: 1; }

/* Responsive portrait phone & narrow tablet layout (same unified console) */
button, .seg-btn, .ubtn, .step-btn, .nav-tab { touch-action: manipulation; }
@media (max-width: 720px) {
  .desktop-only { display: none !important; }
  body { padding-bottom: max(18px, env(safe-area-inset-bottom)); }
  .topbar {
    height: auto; padding: 10px 14px; flex-wrap: wrap; gap: 8px; position: relative;
  }
  .brand-group { flex: 1 1 auto; gap: 12px; }
  .nav-tabs { height: auto; gap: 12px; }
  .nav-tab { height: 28px; font-size: 13px; }
  .top-metrics {
    width: 100%; order: 3; justify-content: space-between; gap: 10px;
    padding-top: 8px; border-top: 1px solid var(--hairline); font-size: 12.5px;
  }
  .v-sep { display: none; }
  .btn-estop {
    position: absolute; top: 8px; right: 14px; height: 34px; padding: 0 14px; font-size: 13px;
  }
  .workbench { padding: 10px 12px; gap: 12px; }
  .panel { border-radius: 14px; }
  .stage-pad { padding: 10px 10px 0; }
  .video-wrap { max-height: 36vh; border-radius: 8px; margin: 0 auto; }
  .readout-strip { margin-top: 10px; }
  .ro-cell { padding: 10px 8px; }
  .ro-k { font-size: 10.5px; }
  .ro-v { font-size: 12.5px; }
  .util-bar { padding: 10px 12px; gap: 8px; }
  .util-group {
    width: 100%; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px;
  }
  .ubtn {
    height: 38px; padding: 0 6px; justify-content: center; font-size: 12.5px;
    background: var(--subtle);
  }
  .evt-caption { max-width: 100%; width: 100%; }
  .drawer { grid-template-columns: repeat(2, minmax(0, 1fr)); padding: 10px 12px 14px; }
  #jbDrawer { grid-template-columns: 1fr; }
  #jbDrawer label.slot { text-align: left; padding: 0 12px; }
  .slot { height: 38px; line-height: 36px; font-size: 12.5px; }
  .sec { padding: 14px 14px; }
  .cta-row { gap: 10px; }
  .btn { height: 46px; font-size: 15px; border-radius: 10px; }
  .btn-sm { height: 38px; font-size: 13px; }
  .seg-btn { height: 40px; font-size: 14px; }
  .kv-list { gap: 10px; margin-top: 12px; }
  .kv-seg { width: 184px; }
  .kv-seg .seg-btn { height: 36px; font-size: 13px; }
  .srv-list { gap: 16px; }
  .srv-ctrl { grid-template-columns: 38px 1fr 38px; gap: 10px; }
  .step-btn { width: 38px; height: 38px; font-size: 18px; border-radius: 8px; }
  input[type=range].slim { height: 6px; }
  input[type=range].slim::-webkit-slider-thumb { width: 22px; height: 22px; }
  input[type=range].slim::-moz-range-thumb { width: 22px; height: 22px; }
  .pc-line { flex-wrap: wrap; }
  .pc-input { min-width: 140px; height: 38px; }
  .pc-select { height: 38px; }
}
@media (max-width: 380px) {
  .kv-row { flex-direction: column; align-items: stretch; gap: 6px; }
  .kv-seg { width: 100%; }
}
"""

ICONS = {
    "play": '<svg class="ico" viewBox="0 0 24 24"><polygon points="6 4 20 12 6 20 6 4"/></svg>',
    "stop": '<svg class="ico" viewBox="0 0 24 24"><rect x="6" y="6" width="12" height="12" rx="1.5"/></svg>',
    "music": '<svg class="ico" viewBox="0 0 24 24"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>',
    "hand": '<svg class="ico" viewBox="0 0 24 24"><path d="M18 11V6a2 2 0 0 0-4 0v4"/><path d="M14 10V4a2 2 0 0 0-4 0v6"/><path d="M10 10.5V6a2 2 0 0 0-4 0v8"/><path d="M18 8a2 2 0 1 1 4 0v6a8 8 0 0 1-8 8h-2c-2.8 0-4.5-.9-5.9-2.5L3.3 16a2 2 0 0 1 3-2.6L8 15"/></svg>',
    "wave": '<svg class="ico" viewBox="0 0 24 24"><path d="M2 12h3l2-6 4 12 3-9 2 3h6"/></svg>',
    "bell": '<svg class="ico" viewBox="0 0 24 24"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/></svg>',
    "folder": '<svg class="ico" viewBox="0 0 24 24"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>',
    "cpu": '<svg class="ico" viewBox="0 0 24 24"><rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/></svg>',
}
