"""Self-Contained 4-Step Visual Guided Wizard for MasterPi 4B Real-Robot RL Grasping.

Served directly by `pi_bridge` at `http://<Pi-IP>:9040/wizard` (works on phone, tablet,
and PC browser with zero external CDN dependencies and 100% Python 3.7 compatibility!).

Steps:
  1. Safe Downward Observe Pose Check (confirm camera looks at tabletop, not sky)
  2. Subjective Color & White-Balance Calibration (live green box + Sample / + / - / AWB)
  3. 4-Point Tabletop Position Calibration (optional, click 4 points or skip)
  4. Safe Dry-Run Verification -> 1-Click Pretrained 3D Neural RL Grasp!
"""

from __future__ import annotations

from .standby_asset import STANDBY_BLUR_DATA_URI

WIZARD_HTML: str = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1"/>
<title>MasterPi Lab — 抓举向导与任务</title>
<link rel="expect" href="#wizardSide" blocking="render"/>
<script>try{const q=new URLSearchParams(location.search).get('theme');const t=(q==='hud'||q==='hud_blur'||q==='workbench')?q:localStorage.getItem('masterpi_ui_theme');if(q===t&&t)localStorage.setItem('masterpi_ui_theme',t);if(t==='hud_blur')document.documentElement.classList.add('theme-blur');}catch(_){}</script>
<style>
  :root {
    --mist: #F0EDE6; --ink: #141414; --ink-soft: #2D2B27; --muted: #4E4A44;
    --line: rgba(20, 20, 20, 0.13); --line-strong: rgba(20, 20, 20, 0.30);
    --accent: #B85D2B; --blue: #2F5D8A; --green: #2E7D4F; --red: #C83E2B;
    --ease: cubic-bezier(0.16, 1, 0.3, 1);
    --drawer-w: clamp(360px, 34vw, 460px);
    --font-sans: "Inter", "MiSans", "PingFang SC", "HarmonyOS Sans SC", "Noto Sans SC", -apple-system, BlinkMacSystemFont, sans-serif;
    --font-mono: "JetBrains Mono", "SF Mono", "Roboto Mono", ui-monospace, Menlo, monospace;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; border-radius: 0; -webkit-tap-highlight-color: transparent; }
  html, body { width: 100%; min-height: 100%; }
  body {
    font-family: var(--font-sans); line-height: 1.5; color: var(--ink);
    background: #E8E3DA center/cover fixed no-repeat;
    background-image: __STANDBY_BLUR_BG__;
    -webkit-font-smoothing: antialiased; height: 100vh; overflow: hidden; overflow-x: hidden;
  }
  .bg-grid {
    position: fixed; inset: 0; pointer-events: none; z-index: 0;
    background-image:
      linear-gradient(to right, rgba(20, 20, 20, 0.045) 1px, transparent 1px),
      linear-gradient(to bottom, rgba(20, 20, 20, 0.045) 1px, transparent 1px);
    background-size: 140px 140px;
  }
  .micro { font-family: var(--font-mono); font-size: 10.5px; font-weight: 600; letter-spacing: 0.11em; text-transform: uppercase; color: var(--muted); }
  /* Floating Borderless HUD Top Anchors */
  .topbar {
    position: fixed; top: 0; left: 0; right: 0; height: 112px; padding: 28px 42px 0;
    z-index: 30; display: flex; align-items: flex-start; justify-content: space-between; gap: 20px; pointer-events: none;
    background: transparent;
  }
  .topbar .top-right { pointer-events: auto; }
  .top-left { display: flex; flex-direction: column; gap: 6px; margin-top: 4px; }
  .brand { font-size: clamp(26px, 2.25vw, 35px); font-weight: 800; letter-spacing: 0.1em; line-height: 1; display: inline-flex; align-items: center; gap: 13px; white-space: nowrap; }
  .brand-sub { font-family: var(--font-mono); font-size: 14px; letter-spacing: 0.14em; color: var(--muted); padding-left: 18px; }
  .dot { width: 5px; height: 5px; background: var(--green); display: inline-block; flex-shrink: 0; }
  .top-right { display: flex; align-items: center; gap: 28px; }
  .back-btn {
    border: none; border-bottom: 1.5px solid rgba(20, 20, 20, 0.24); background: transparent;
    padding: 0 2px; min-height: 44px; display: inline-flex; align-items: center;
    color: var(--ink); font-family: var(--font-mono); font-size: 16px; font-weight: 700;
    letter-spacing: 0.06em; cursor: pointer; white-space: nowrap; text-decoration: none;
    transition: border-color 160ms var(--ease), transform 160ms var(--ease);
  }
  .back-btn:hover { border-bottom-color: var(--ink); transform: translateX(-3px); }
  .v-crumb {
    align-self: flex-start; border: none; border-bottom: 1px solid rgba(20, 20, 20, 0.22);
    background: transparent; padding: 8px 14px 8px 0; min-height: 38px; cursor: pointer;
    display: inline-flex; align-items: center;
    font-family: var(--font-mono); font-size: 13.5px; font-weight: 700;
    letter-spacing: 0.08em; color: var(--ink-soft);
    transition: color 160ms var(--ease), border-color 160ms var(--ease), transform 160ms var(--ease);
  }
  .v-crumb:hover { color: var(--ink); border-bottom-color: var(--ink); transform: translateX(-3px); }
  .estop {
    height: 52px; padding: 0 24px; border: none; background: var(--red); color: #fff;
    font-family: var(--font-mono); font-weight: 700; font-size: 15px; letter-spacing: 0.07em;
    cursor: pointer; white-space: nowrap; display: inline-flex; align-items: center; gap: 11px;
  }
  .estop .sq-d { width: 5px; height: 5px; background: #fff; display: inline-block; flex-shrink: 0; }
  .estop:active { filter: brightness(0.9); }

  /* Fullscreen Split Stage (zero card boxes, zero black letterbox) */
  .wrap {
    position: relative; z-index: 10; height: 100vh; padding: 104px 42px 30px;
    display: grid; grid-template-columns: minmax(0, 1fr) var(--drawer-w);
    gap: 56px; align-items: stretch;
  }
  .stage-col { display: flex; flex-direction: column; gap: 12px; min-height: 0; min-width: 0; }
  .video-box {
    flex: 1 1 0; display: flex; align-items: center; justify-content: center;
    min-height: 0; overflow: visible; background: transparent; container-type: size; margin-top: 18px;
  }
  .optic-frame {
    position: relative;
    width: min(calc(100cqw - 16px), calc((100cqh - 16px) * 4 / 3));
    height: min(calc(100cqh - 16px), calc((100cqw - 16px) * 3 / 4));
    border: 1px solid rgba(20, 20, 20, 0.24);
    background: rgba(20, 20, 20, 0.04);
  }
  .optic-frame::before {
    content: ""; position: absolute; inset: -7px; pointer-events: none;
    background:
      linear-gradient(#141414, #141414) left top / 16px 2px no-repeat,
      linear-gradient(#141414, #141414) left top / 2px 16px no-repeat,
      linear-gradient(#141414, #141414) right top / 16px 2px no-repeat,
      linear-gradient(#141414, #141414) right top / 2px 16px no-repeat,
      linear-gradient(#141414, #141414) left bottom / 16px 2px no-repeat,
      linear-gradient(#141414, #141414) left bottom / 2px 16px no-repeat,
      linear-gradient(#141414, #141414) right bottom / 16px 2px no-repeat,
      linear-gradient(#141414, #141414) right bottom / 2px 16px no-repeat;
  }
  .optic-frame::after {
    content: ""; position: absolute; inset: -5px; pointer-events: none;
    background:
      linear-gradient(rgba(20,20,20,0.65), rgba(20,20,20,0.65)) center top / 1px 9px no-repeat,
      linear-gradient(rgba(20,20,20,0.65), rgba(20,20,20,0.65)) center bottom / 1px 9px no-repeat,
      linear-gradient(rgba(20,20,20,0.65), rgba(20,20,20,0.65)) left center / 9px 1px no-repeat,
      linear-gradient(rgba(20,20,20,0.65), rgba(20,20,20,0.65)) right center / 9px 1px no-repeat;
  }
  .optic-meta {
    position: absolute; left: 0; right: 0; top: -21px; display: flex; justify-content: space-between; align-items: center;
    font-family: var(--font-mono); font-size: 10px; font-weight: 600; letter-spacing: 0.12em;
    color: var(--muted); pointer-events: none; white-space: nowrap;
  }
  .video-box img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .video-bar {
    display: flex; align-items: baseline; justify-content: space-between; gap: 14px; flex-wrap: wrap;
    font-family: var(--font-mono); font-size: 11px; color: var(--muted); padding-top: 6px; border-top: 1px solid var(--line);
  }
  .chip-row { display: flex; gap: 22px; flex-wrap: wrap; align-items: center; }
  .chip {
    position: relative; border: none; background: transparent; padding: 6px 0;
    font-family: inherit; font-size: 16px; color: var(--muted); cursor: pointer; font-weight: 500;
  }
  .chip:hover { color: var(--ink); }
  .chip.sel-red { color: var(--red); font-weight: 800; border-bottom: 2px solid var(--red); }
  .chip.sel-green { color: var(--green); font-weight: 800; border-bottom: 2px solid var(--green); }
  .chip.sel-blue { color: var(--blue); font-weight: 800; border-bottom: 2px solid var(--blue); }

  /* Right Borderless Step Stack */
  .side-col { display: flex; flex-direction: column; gap: 18px; min-height: 0; overflow-y: auto; scrollbar-width: none; padding-top: 6px; }
  .side-col::-webkit-scrollbar { display: none; }
  .stepper { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; border-bottom: 1px solid var(--line); padding-bottom: 12px; }
  .step-pill {
    padding: 4px 0; font-family: var(--font-mono); font-size: 12px; font-weight: 600;
    color: var(--muted); cursor: pointer; border-bottom: 2px solid transparent; transition: .15s; text-align: left;
  }
  .step-pill.active { border-bottom-color: var(--ink); color: var(--ink); font-weight: 800; }
  .step-pill.done { border-bottom-color: var(--green); color: var(--green); }
  .card { display: flex; flex-direction: column; gap: 14px; }
  .v-head { display: flex; flex-direction: column; gap: 8px; border-bottom: 1.5px solid var(--ink); padding-bottom: 12px; }
  .v-title-row { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; }
  h2 { font-size: 24px; font-weight: 800; letter-spacing: -0.02em; line-height: 1.15; }
  .v-idx { font-family: var(--font-mono); font-size: 34px; font-weight: 700; letter-spacing: -0.04em; color: rgba(20, 20, 20, 0.22); line-height: 1; flex-shrink: 0; }
  p.desc { font-size: 14px; color: var(--ink-soft); line-height: 1.7; }
  .btn-row { display: flex; flex-wrap: wrap; gap: 10px 22px; align-items: center; }
  button.btn {
    border: none; background: transparent; padding: 6px 0; color: var(--ink-soft);
    font-family: inherit; font-size: 14.5px; font-weight: 600; cursor: pointer;
    border-bottom: 1px solid var(--line-strong); transition: color 150ms var(--ease), border-color 150ms var(--ease);
  }
  button.btn:hover { color: var(--ink); border-bottom-color: var(--ink); }
  button.btn-primary {
    width: 100%; height: 48px; padding: 0 20px; border: none;
    background: var(--ink); color: #F4F1EA; font-size: 15px; font-weight: 700;
    display: flex; align-items: center; justify-content: space-between;
  }
  button.btn-primary::after { content: "↗"; font-family: var(--font-mono); }
  button.btn-primary:hover { background: var(--accent); }
  button.btn-green { color: var(--green); border-bottom-color: var(--green); font-weight: 800; }
  button.btn-warn { color: var(--accent); border-bottom-color: var(--accent); font-weight: 700; }
  .status-box {
    margin-top: 4px; padding: 10px 0 10px 14px; border-left: 2px solid var(--line-strong);
    font-size: 12px; color: var(--ink-soft); font-family: var(--font-mono);
    white-space: pre-wrap; word-break: break-all;
  }
  .status-box.ok { border-left-color: var(--green); color: #1B5434; }
  .status-box.warn { border-left-color: var(--accent); color: #8A4F10; }
  .grid-4 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 18px; }
  .pt-card { border-bottom: 1px solid var(--line); padding: 8px 0; font-size: 13px; color: var(--ink-soft); }
  .pt-card.active { border-bottom: 2px solid var(--ink); color: var(--ink); font-weight: 700; }
  .pt-card.recorded { border-bottom: 2px solid var(--green); color: var(--green); }
  .hidden { display: none !important; }

  .bottom-meta { display: flex; flex-direction: column; gap: 10px; min-width: 0; flex-shrink: 0; }
  /* Cross-Document View Transitions (shared names with HUD & Studio) */
  @media (prefers-reduced-motion: no-preference) {
    @view-transition { navigation: auto; }
  }
  @media (prefers-reduced-motion: reduce) {
    @view-transition { navigation: none; }
    *, *::before, *::after { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; }
  }
  .brand { view-transition-name: brand-mark; }
  .brand-sub { view-transition-name: brand-sub; }
  .top-right { view-transition-name: top-right; }
  #wizardFrame { view-transition-name: optical-stage; }
  .bottom-meta { view-transition-name: bottom-meta; }
  .side-col { view-transition-name: side-panel; }
  /* Sync feathered blur theme when selected */
  html.theme-blur .topbar {
    background: linear-gradient(to bottom, rgba(240, 237, 230, 0.90) 0%, rgba(240, 237, 230, 0.66) 32%, rgba(240, 237, 230, 0.24) 68%, transparent 100%);
  }
  html.theme-blur .video-box { margin-top: 0; }
  html.theme-blur .optic-frame { border: none; background: transparent; width: min(100cqw, calc(100cqh * 4 / 3)); height: min(100cqh, calc(100cqw * 3 / 4)); }
  html.theme-blur .optic-frame::before, html.theme-blur .optic-frame::after, html.theme-blur .optic-meta { display: none; }
  html.theme-blur .video-box img {
    -webkit-mask-image:
      linear-gradient(to right, transparent 0%, rgba(0,0,0,0.03) 4%, rgba(0,0,0,0.12) 9%, rgba(0,0,0,0.29) 14%, rgba(0,0,0,0.52) 19%, rgba(0,0,0,0.74) 24%, rgba(0,0,0,0.90) 28%, rgba(0,0,0,0.98) 31%, black 34%, black 66%, rgba(0,0,0,0.98) 69%, rgba(0,0,0,0.90) 72%, rgba(0,0,0,0.74) 76%, rgba(0,0,0,0.52) 81%, rgba(0,0,0,0.29) 86%, rgba(0,0,0,0.12) 91%, rgba(0,0,0,0.03) 96%, transparent 100%),
      linear-gradient(to bottom, transparent 0%, rgba(0,0,0,0.08) 3%, rgba(0,0,0,0.34) 7%, rgba(0,0,0,0.68) 11%, rgba(0,0,0,0.92) 14%, black 18%, black 82%, rgba(0,0,0,0.92) 86%, rgba(0,0,0,0.68) 89%, rgba(0,0,0,0.34) 93%, rgba(0,0,0,0.08) 97%, transparent 100%);
    -webkit-mask-composite: source-in;
    mask-image:
      linear-gradient(to right, transparent 0%, rgba(0,0,0,0.03) 4%, rgba(0,0,0,0.12) 9%, rgba(0,0,0,0.29) 14%, rgba(0,0,0,0.52) 19%, rgba(0,0,0,0.74) 24%, rgba(0,0,0,0.90) 28%, rgba(0,0,0,0.98) 31%, black 34%, black 66%, rgba(0,0,0,0.98) 69%, rgba(0,0,0,0.90) 72%, rgba(0,0,0,0.74) 76%, rgba(0,0,0,0.52) 81%, rgba(0,0,0,0.29) 86%, rgba(0,0,0,0.12) 91%, rgba(0,0,0,0.03) 96%, transparent 100%),
      linear-gradient(to bottom, transparent 0%, rgba(0,0,0,0.08) 3%, rgba(0,0,0,0.34) 7%, rgba(0,0,0,0.68) 11%, rgba(0,0,0,0.92) 14%, black 18%, black 82%, rgba(0,0,0,0.92) 86%, rgba(0,0,0,0.68) 89%, rgba(0,0,0,0.34) 93%, rgba(0,0,0,0.08) 97%, transparent 100%);
    mask-composite: intersect;
  }
  .desk-txt { font-weight: 500; opacity: 0.72; }
  ::view-transition-group(root) { z-index: 0; animation-duration: 380ms; animation-timing-function: cubic-bezier(0.22, 1, 0.36, 1); }
  ::view-transition-group(optical-stage) { z-index: 1; animation-duration: 600ms; animation-timing-function: cubic-bezier(0.16, 1, 0.3, 1); }
  ::view-transition-group(bottom-meta) { z-index: 10; }
  ::view-transition-group(dock-br) { z-index: 12; }
  ::view-transition-group(side-panel) { z-index: 14; }
  ::view-transition-group(top-right) { z-index: 20; }
  ::view-transition-group(batt-hud) { z-index: 21; }
  ::view-transition-group(brand-sub) { z-index: 22; }
  ::view-transition-group(brand-mark) { z-index: 24; animation-duration: 0ms; }
  ::view-transition-old(brand-mark) { animation: none; opacity: 0; }
  ::view-transition-new(brand-mark) { animation: none; }
  ::view-transition-old(brand-sub) { animation: 190ms cubic-bezier(0.4, 0, 1, 1) 0ms both vtOutLeft; }
  ::view-transition-new(brand-sub) { animation: 420ms cubic-bezier(0.16, 1, 0.3, 1) 280ms both vtInLeft; }
  ::view-transition-old(batt-hud) { animation: 190ms cubic-bezier(0.4, 0, 1, 1) 25ms both vtOutLeft; }
  ::view-transition-new(batt-hud) { animation: 420ms cubic-bezier(0.16, 1, 0.3, 1) 330ms both vtInLeft; }
  /* Short crisp breathing gap: exit by 240ms, pause 70ms, enter at 310ms+ */
  ::view-transition-old(optical-stage),
  ::view-transition-new(optical-stage) { height: 100%; width: 100%; object-fit: cover; }
  ::view-transition-old(top-right) { animation: 200ms cubic-bezier(0.4, 0, 1, 1) 0ms both vtOutUp; }
  ::view-transition-old(bottom-meta) { animation: 210ms cubic-bezier(0.4, 0, 1, 1) 15ms both vtOutDown; }
  ::view-transition-old(dock-br),
  ::view-transition-old(side-panel) { animation: 210ms cubic-bezier(0.4, 0, 1, 1) 30ms both vtOutRight; }
  ::view-transition-new(top-right) { animation: 440ms cubic-bezier(0.16, 1, 0.3, 1) 310ms both vtInUp; }
  ::view-transition-new(dock-br),
  ::view-transition-new(side-panel) { animation: 480ms cubic-bezier(0.16, 1, 0.3, 1) 365ms both vtInRight; }
  ::view-transition-new(bottom-meta) { animation: 480ms cubic-bezier(0.16, 1, 0.3, 1) 420ms both vtInDown; }
  @keyframes vtOutLeft { to { opacity: 0; transform: translateX(-28px); } }
  @keyframes vtInLeft { from { opacity: 0; transform: translateX(-34px); } }
  @keyframes vtOutUp { to { opacity: 0; transform: translateY(-36px); } }
  @keyframes vtInUp { from { opacity: 0; transform: translateY(-44px); } }
  @keyframes vtOutRight { to { opacity: 0; transform: translateX(68px); } }
  @keyframes vtInRight { from { opacity: 0; transform: translateX(84px); } }
  @keyframes vtOutDown { to { opacity: 0; transform: translateY(42px); } }
  @keyframes vtInDown { from { opacity: 0; transform: translateY(52px); } }
  @keyframes wizInR { from { opacity: 0; transform: translateX(52px); } to { opacity: 1; transform: translateX(0); } }
  @keyframes wizInU { from { opacity: 0; transform: translateY(34px); } to { opacity: 1; transform: translateY(0); } }
  .card:not(.hidden) > * { animation: wizInR 480ms var(--ease) both; }
  .card:not(.hidden) > *:nth-child(1) { animation-delay: 260ms; }
  .card:not(.hidden) > *:nth-child(2) { animation-delay: 315ms; }
  .card:not(.hidden) > *:nth-child(3) { animation-delay: 370ms; }
  .card:not(.hidden) > *:nth-child(4) { animation-delay: 425ms; }
  .card:not(.hidden) > *:nth-child(5) { animation-delay: 480ms; }
  .chip-row > .chip { animation: wizInU 460ms var(--ease) both; }
  .chip-row > .chip:nth-child(2) { animation-delay: 340ms; }
  .chip-row > .chip:nth-child(3) { animation-delay: 385ms; }
  .chip-row > .chip:nth-child(4) { animation-delay: 430ms; }
  body.nav-leaving .top-right,
  body.nav-leaving .bottom-meta,
  body.nav-leaving .side-col { opacity: 0; transform: translateY(10px); transition: opacity 180ms cubic-bezier(0.4, 0, 1, 1), transform 180ms cubic-bezier(0.4, 0, 1, 1); }

  @media (max-width: 900px) {
    body { height: auto; overflow-y: auto; }
    .topbar { position: sticky; padding: 0 14px; height: 58px; align-items: center; background: rgba(240, 237, 230, 0.94); }
    .top-left { margin-top: 0; }
    .brand { font-size: 13px; letter-spacing: 0.04em; gap: 7px; }
    .brand-sub, .desk-txt { display: none; }
    .top-right { gap: 10px; flex-shrink: 0; } .back-btn { font-size: 12.5px; min-height: 36px; } .v-crumb { font-size: 14px; min-height: 42px; }
    .estop { height: 32px; padding: 0 10px; font-size: 10.5px; flex-shrink: 0; }
    .wrap { height: auto; grid-template-columns: 1fr; padding: 14px 16px 32px; gap: 20px; }
    .video-box { flex: none; width: 100%; aspect-ratio: 4 / 3; }
    .step-pill { font-size: 11px; }
    .grid-4 { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>
<div class="bg-grid" aria-hidden="true"></div>
<header class="topbar">
  <div class="top-left">
    <div class="brand"><span class="dot" id="connDot"></span><span>MASTERPI LAB</span></div>
    <div class="brand-sub">GUIDED WIZARD // 4-STEP CALIBRATION</div>
  </div>
  <div class="top-right">
    <button class="estop" onclick="triggerEstop()"><span class="sq-d"></span><span><span class="desk-txt">EMERGENCY </span>STOP</span></button>
    <button type="button" class="back-btn" onclick="goHome()">← 返回控制中心<span class="desk-txt"> [ESC]</span></button>
  </div>
</header>

<div class="wrap">
  <div class="stage-col">
    <div class="video-box">
      <div class="optic-frame" id="wizardFrame">
        <div class="optic-meta"><span>FIG.03 // CALIBRATION · 640×480</span><span>4:3 · LIVE</span></div>
        <img id="camView" alt="MasterPi 实时画面"/>
      </div>
    </div>
    <div class="bottom-meta">
    <div class="video-bar">
      <span id="camModeLabel">画面模式：主观颜色校验叠加（青框=吸色区 / 绿框=识别结果）</span>
      <span id="detectBrief">检测中...</span>
    </div>
    <div class="chip-row">
      <span class="micro">TARGET / 目标色块</span>
      <button class="chip sel-red" id="cRed" onclick="setColor('red')">红色 Red</button>
      <button class="chip" id="cGreen" onclick="setColor('green')">绿色 Green</button>
      <button class="chip" id="cBlue" onclick="setColor('blue')">蓝色 Blue</button>
    </div>
    </div>
  </div>

  <div class="side-col" id="wizardSide">
    <div class="stepper">
      <div class="step-pill active" id="pill1" onclick="goStep(1)">01 复位</div>
      <div class="step-pill" id="pill2" onclick="goStep(2)">02 吸色</div>
      <div class="step-pill" id="pill3" onclick="goStep(3)">03 标定</div>
      <div class="step-pill" id="pill4" onclick="goStep(4)">04 抓举</div>
    </div>

    <!-- STEP 1: Safe Downward Observe -->
    <div class="card" id="step1">
      <div class="v-head"><div class="v-title-row"><h2>复位到俯视桌面位</h2><span class="v-idx">01</span></div></div>
      <p class="desc">点击下方按钮，机械臂会在 0.7 秒内平稳摆到 <b>-55° 俯视姿态</b>（绝不望天、不往后折）。请把色块放到小车正前方约 15~20 cm 的桌面上，确认左侧画面能清楚看到它。</p>
      <button class="btn btn-primary" onclick="doObserve()">摆到俯视桌面位</button>
      <div class="btn-row">
        <button class="btn btn-green" onclick="goStep(2)">画面正常，下一步 →</button>
      </div>
      <div class="status-box" id="s1Log">等待复位...</div>
    </div>

    <!-- STEP 2: Subjective Color Calibration -->
    <div class="card hidden" id="step2">
      <div class="v-head"><div class="v-title-row"><h2>主观吸色 &amp; 白平衡校验</h2><span class="v-idx">02</span></div></div>
      <p class="desc">先把色块摆到画面正中的<b>青色方框</b>里，点「一键吸色」；然后在桌面上挪动色块，确认<b>绿色框稳稳咬住方块且不乱框背景</b>。</p>
      <button class="btn btn-primary" onclick="doSampleColor()">一键吸色（青框内）</button>
      <div class="btn-row">
        <button class="btn" onclick="adjustTol(1)">放宽 +</button>
        <button class="btn" onclick="adjustTol(-1)">收紧 -</button>
        <button class="btn" id="awbBtn" onclick="toggleAwb()">自动白平衡 AWB：开</button>
        <button class="btn" onclick="resetColor()">恢复默认</button>
      </div>
      <div class="btn-row">
        <button class="btn btn-green" onclick="markDone(2); goStep(3)">肉眼确认很准，下一步 →</button>
      </div>
      <div class="status-box" id="s2Log">加载当前颜色参数中...</div>
    </div>

    <!-- STEP 3: 4-Point Table Calibration -->
    <div class="card hidden" id="step3">
      <div class="v-head"><div class="v-title-row"><h2>4 点桌面位置标定</h2><span class="v-idx">03</span></div></div>
      <p class="desc">依次把色块放到小车正前方桌面以下 4 个位置，确认左侧绿框锁定后点「记录当前点」。如已标定过或想先试跑，可直接跳过。</p>
      <div class="grid-4" id="ptGrid"></div>
      <button class="btn btn-primary" id="recPtBtn" onclick="recordCalibPoint()">记录第 1 点 (正中近 0, 14cm)</button>
      <div class="btn-row">
        <button class="btn" onclick="resetCalibPoints()">重录 4 点</button>
        <button class="btn btn-warn" onclick="goStep(4)">先用已有/默认，跳过 →</button>
        <button class="btn btn-green hidden" id="saveCalibBtn" onclick="submitTableCalib()">保存 4 点标定 →</button>
      </div>
      <div class="status-box" id="s3Log">等待记录标定点...</div>
    </div>

    <!-- STEP 4: Dry-Run -> Real Pretrained 3D RL Grasp -->
    <div class="card hidden" id="step4">
      <div class="v-head"><div class="v-title-row"><h2>安全干跑验收 &amp; 开抓</h2><span class="v-idx">04</span></div></div>
      <p class="desc">自动加载仓库内置的 <b>MuJoCo 3D 成品权重（80% 域随机化胜率）</b>。建议先「安全干跑」核对黄色准星，确认无误再正式真机抓取。</p>
      <button class="btn btn-primary" onclick="startPolicy(false)">② 正式真机抓举！</button>
      <div class="btn-row">
        <button class="btn btn-warn" onclick="startPolicy(true)">① 安全干跑（不落臂）</button>
        <button class="btn" onclick="stopPolicy()">停止并归位</button>
      </div>
      <div class="status-box" id="s4Log">尚未启动策略。</div>
    </div>
  </div>
</div>

<script>
let curStep = 1;
let curColor = 'red';
let curProfiles = {};
let lastDetect = null;
let previewTimer = null;
let telemTimer = null;
let streamRunning = false;

const CALIB_TARGETS = [
  { label: '第 1 点：正中近', x: 0.0, y: 14.0 },
  { label: '第 2 点：偏左 6cm', x: -6.0, y: 16.5 },
  { label: '第 3 点：偏右 6cm', x: 6.0, y: 16.5 },
  { label: '第 4 点：正中远', x: 0.0, y: 20.0 },
];
let calibSamples = [];

const API_BASE = location.pathname.startsWith('/pi/') ? '/pi' : '';
async function api(path, body) {
  const opts = body !== undefined
    ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
    : { method: 'GET' };
  const res = await fetch(API_BASE + path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
  return data;
}

function goStep(n) {
  curStep = n;
  for (let i = 1; i <= 4; i++) {
    document.getElementById('step' + i).classList.toggle('hidden', i !== n);
    const p = document.getElementById('pill' + i);
    p.classList.toggle('active', i === n);
  }
  updateCameraSource();
  if (n === 2) loadColorProfile();
  if (n === 3) renderCalibGrid();
}

function markDone(n) {
  document.getElementById('pill' + n).classList.add('done');
}

function setColor(c) {
  curColor = c;
  ['red','green','blue'].forEach(k => {
    const el = document.getElementById('c' + k[0].toUpperCase() + k.slice(1));
    el.className = 'chip' + (k === c ? (' sel-' + k) : '');
  });
  if (curStep === 2) renderColorLog();
  refreshPreviewOnce();
}

function updateCameraSource() {
  const img = document.getElementById('camView');
  const lbl = document.getElementById('camModeLabel');
  if (curStep === 4 && streamRunning) {
    lbl.textContent = '画面模式：实时策略运行流（绿框=色块 / 黄准星=神经网络预测目标）';
    img.src = API_BASE + '/stream?t=' + Date.now();
  } else {
    lbl.textContent = '画面模式：主观颜色校验叠加（青框=吸色区 / 绿框=识别结果）';
    refreshPreviewOnce();
  }
}

function refreshPreviewOnce() {
  if (curStep === 4 && streamRunning) return;
  const img = document.getElementById('camView');
  img.src = API_BASE + '/api/color/preview.jpg?color=' + encodeURIComponent(curColor) + '&t=' + Date.now();
}

async function pollDetect() {
  try {
    const d = await api('/api/wizard/detect?color=' + encodeURIComponent(curColor));
    lastDetect = d;
    document.getElementById('connDot').style.background = 'var(--green)';
    const brief = document.getElementById('detectBrief');
    if (d.found) {
      brief.textContent = `已锁定 (${d.cx},${d.cy})px | 桌面≈(${d.table_x_cm>=0?'+':''}${d.table_x_cm}, ${d.table_y_cm})cm | 连通块=${d.components}`;
      brief.style.color = 'var(--green)';
    } else {
      brief.textContent = '未检测到目标色块（请放入镜头下方或调整吸色）';
      brief.style.color = 'var(--red)';
    }
  } catch (e) {
    document.getElementById('connDot').style.background = 'var(--red)';
  }
}

async function doObserve() {
  const log = document.getElementById('s1Log');
  log.className = 'status-box';
  log.textContent = '正在平稳摆到俯视桌面位...';
  try {
    const r = await api('/api/wizard/observe', {});
    const p = r.pulses || {};
    log.className = 'status-box ok';
    log.textContent = `已复位到 -55° 俯视桌面位！\n脉宽确认: ID1=${p[1]||p['1']} ID3=${p[3]||p['3']} ID4=${p[4]||p['4']} ID5=${p[5]||p['5']} ID6=${p[6]||p['6']} us`;
    markDone(1);
    refreshPreviewOnce();
  } catch (e) {
    log.className = 'status-box warn';
    log.textContent = '复位失败: ' + e.message;
  }
}

async function loadColorProfile() {
  try {
    const r = await api('/api/color/profile');
    curProfiles = r.profiles || {};
    renderColorLog();
  } catch (e) {
    document.getElementById('s2Log').textContent = '读取颜色配置失败: ' + e.message;
  }
}

function renderColorLog() {
  const cfg = curProfiles[curColor] || {};
  document.getElementById('awbBtn').textContent = '自动白平衡 AWB：' + (cfg.awb === false ? '关' : '开');
  const box = document.getElementById('s2Log');
  box.className = 'status-box' + (cfg.calibrated ? ' ok' : '');
  box.textContent = `当前 [${curColor.toUpperCase()}] 参数 (${cfg.calibrated ? '已主观标定' : '内置默认'}):\n` +
    `色相 H = ${cfg.h_center} ± ${cfg.h_tol}° | 饱和度 S >= ${cfg.s_min} | 亮度 V >= ${cfg.v_min} | AWB = ${cfg.awb !== false}`;
}

async function doSampleColor() {
  const box = document.getElementById('s2Log');
  box.textContent = '正在从画面正中青框吸色...';
  try {
    const awb = (curProfiles[curColor] || {}).awb !== false;
    const r = await api('/api/wizard/sample_color', { color: curColor, awb });
    curProfiles = r.profiles || curProfiles;
    renderColorLog();
    refreshPreviewOnce();
    pollDetect();
  } catch (e) {
    box.className = 'status-box warn';
    box.textContent = '吸色失败: ' + e.message;
  }
}

async function adjustTol(dir) {
  const cfg = Object.assign({}, curProfiles[curColor] || { h_center: 0, h_tol: 22, s_min: 0.36, v_min: 0.20, awb: true });
  cfg.h_tol = Math.max(8, Math.min(55, +(Number(cfg.h_tol) + dir * 4).toFixed(1)));
  cfg.s_min = Math.max(0.10, Math.min(0.80, +(Number(cfg.s_min) - dir * 0.04).toFixed(3)));
  cfg.v_min = Math.max(0.08, Math.min(0.75, +(Number(cfg.v_min) - dir * 0.04).toFixed(3)));
  cfg.calibrated = true;
  const r = await api('/api/color/profile', { [curColor]: cfg });
  curProfiles = r.profiles || curProfiles;
  renderColorLog();
  refreshPreviewOnce();
  pollDetect();
}

async function toggleAwb() {
  const cfg = Object.assign({}, curProfiles[curColor] || { h_center: 0, h_tol: 22, s_min: 0.36, v_min: 0.20, awb: true });
  cfg.awb = !(cfg.awb !== false);
  const r = await api('/api/color/profile', { [curColor]: cfg });
  curProfiles = r.profiles || curProfiles;
  renderColorLog();
  refreshPreviewOnce();
  pollDetect();
}

async function resetColor() {
  const defaults = {
    red: { h_center: 0, h_tol: 22, s_min: 0.36, v_min: 0.20, awb: true, calibrated: false },
    green: { h_center: 128, h_tol: 36, s_min: 0.28, v_min: 0.18, awb: true, calibrated: false },
    blue: { h_center: 222, h_tol: 32, s_min: 0.32, v_min: 0.18, awb: true, calibrated: false },
  };
  const r = await api('/api/color/profile', { [curColor]: defaults[curColor] });
  curProfiles = r.profiles || curProfiles;
  renderColorLog();
  refreshPreviewOnce();
}

function renderCalibGrid() {
  const grid = document.getElementById('ptGrid');
  grid.innerHTML = '';
  const nextIdx = calibSamples.length;
  CALIB_TARGETS.forEach((t, i) => {
    const rec = calibSamples[i];
    const cls = rec ? 'pt-card recorded' : (i === nextIdx ? 'pt-card active' : 'pt-card');
    grid.innerHTML += `<div class="${cls}"><b>${t.label}</b><br/>桌面 (${t.x>=0?'+':''}${t.x}, ${t.y}) cm<br/>` +
      (rec ? `已录像素: (${rec.px}, ${rec.py})` : (i === nextIdx ? '← 请放这里' : '待记录')) + `</div>`;
  });
  const btn = document.getElementById('recPtBtn');
  const saveBtn = document.getElementById('saveCalibBtn');
  if (nextIdx < 4) {
    const t = CALIB_TARGETS[nextIdx];
    btn.classList.remove('hidden');
    btn.textContent = `记录${t.label} (${t.x>=0?'+':''}${t.x}, ${t.y}cm)`;
    saveBtn.classList.add('hidden');
  } else {
    btn.classList.add('hidden');
    saveBtn.classList.remove('hidden');
  }
}

async function recordCalibPoint() {
  const log = document.getElementById('s3Log');
  await pollDetect();
  if (!lastDetect || !lastDetect.found) {
    log.className = 'status-box warn';
    log.textContent = '当前未检测到色块！请先确保画面绿框锁定色块（或回第 2 步调好吸色）。';
    return;
  }
  const idx = calibSamples.length;
  const tgt = CALIB_TARGETS[idx];
  calibSamples.push({ px: lastDetect.cx, py: lastDetect.cy, x_cm: tgt.x, y_cm: tgt.y });
  log.className = 'status-box ok';
  log.textContent = `已记录 ${tgt.label}: 像素 (${lastDetect.cx}, ${lastDetect.cy}) -> (${tgt.x}, ${tgt.y}) cm`;
  renderCalibGrid();
}

function resetCalibPoints() {
  calibSamples = [];
  renderCalibGrid();
  document.getElementById('s3Log').textContent = '已清空，请重新按顺序记录 4 点。';
}

async function submitTableCalib() {
  const log = document.getElementById('s3Log');
  try {
    const r = await api('/api/wizard/calibrate_table', { points: calibSamples });
    log.className = 'status-box ok';
    log.textContent = `4 点桌面标定已保存！重投影误差 RMSE = ${r.rmse_cm} cm`;
    markDone(3);
    setTimeout(() => goStep(4), 600);
  } catch (e) {
    log.className = 'status-box warn';
    log.textContent = '标定失败: ' + e.message;
  }
}

async function startPolicy(dryRun) {
  const log = document.getElementById('s4Log');
  log.className = 'status-box';
  log.textContent = dryRun ? '正在加载成品权重并启动安全干跑...' : '正在加载成品权重并启动真机抓举...';
  try {
    const r = await api('/api/wizard/start_pretrained', { color: curColor, dry_run: dryRun });
    streamRunning = true;
    updateCameraSource();
    log.className = 'status-box ok';
    log.textContent = `已启动 [${dryRun ? '安全干跑' : '正式真机抓取'}] | 模型=${r.model_dims} (${r.task})`;
    markDone(4);
  } catch (e) {
    log.className = 'status-box warn';
    log.textContent = '启动失败: ' + e.message;
  }
}

async function stopPolicy() {
  try {
    await api('/api/programs/stop', {});
    streamRunning = false;
    updateCameraSource();
    document.getElementById('s4Log').textContent = '已停止策略并回到俯视位。';
  } catch (e) {}
}

async function triggerEstop() {
  try {
    await api('/api/estop', {});
    streamRunning = false;
    updateCameraSource();
    alert('已触发急停（所有电机已断电、程序已停止）。重新运行前请确保安全。');
    await api('/api/estop/clear', {});
  } catch (e) {}
}

async function pollTelemetry() {
  if (curStep !== 4 || !streamRunning) return;
  try {
    const t = await api('/api/telemetry');
    const mt = t.mission_telemetry || {};
    const pos = mt.predicted_xyz || [0,0,0];
    const p = mt.mj_pulses || {};
    const box = document.getElementById('s4Log');
    box.className = 'status-box ok';
    box.textContent =
      `状态: ${mt.phase || '-'} | 推理: ${mt.infer_ms || 0} ms | 成功: ${mt.success_count || 0}/${mt.attempts || 0}\n` +
      `坐标: (${pos[0]}, ${pos[1]}, ${pos[2]}) cm | 结果: ${mt.last_outcome || '-'}\n` +
      `脉宽: ID1=${p[1]||p['1']||'-'} ID3=${p[3]||p['3']||'-'} ID4=${p[4]||p['4']||'-'} ID5=${p[5]||p['5']||'-'} ID6=${p[6]||p['6']||'-'}`;
  } catch (e) {}
}

window.addEventListener('pagereveal', e => {
  if (e.viewTransition) { e.viewTransition.ready.catch(() => {}); e.viewTransition.finished.catch(() => {}); }
});
function goHome() {
  const base = location.pathname.startsWith('/pi/') ? '/' : '/track';
  let url = base;
  try {
    const t = localStorage.getItem('masterpi_ui_theme');
    if (t === 'hud_blur' || t === 'workbench') url = base + '?theme=' + t;
  } catch (_) {}
  if ('onpagereveal' in window || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    location.href = url; return;
  }
  document.body.classList.add('nav-leaving');
  setTimeout(() => { location.href = url; }, 170);
}
window.addEventListener('keydown', ev => {
  if (ev.key === 'Escape') {
    ev.preventDefault();
    if (ev.shiftKey) triggerEstop();
    else goHome();
  }
});
// Start lightweight polling loops
loadColorProfile();
refreshPreviewOnce();
pollDetect();
previewTimer = setInterval(() => {
  if (!(curStep === 4 && streamRunning)) {
    refreshPreviewOnce();
    pollDetect();
  }
}, 900);
telemTimer = setInterval(pollTelemetry, 600);
</script>
</body>
</html>
"""

WIZARD_HTML = WIZARD_HTML.replace("__STANDBY_BLUR_BG__", 'url("' + STANDBY_BLUR_DATA_URI + '")')
