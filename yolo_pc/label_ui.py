"""Unified de-ai-ui Sample Capture, Auto-Label & Fine-Tune Studio (served at /studio)."""

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>MasterPi Lab — 样本与训练</title>
<link rel="expect" href="#sidePanel" blocking="render"/>
<script>try{const q=new URLSearchParams(location.search).get('theme');const t=(q==='hud'||q==='hud_blur'||q==='workbench')?q:localStorage.getItem('masterpi_ui_theme');if(q===t&&t)localStorage.setItem('masterpi_ui_theme',t);if(t==='hud_blur')document.documentElement.classList.add('theme-blur');}catch(_){}</script>
<style>
  :root {
    --mist: #F0EDE6; --ink: #141414; --ink-soft: #2D2B27; --ink-muted: #4E4A44;
    --rule: rgba(20, 20, 20, 0.13); --rule-strong: rgba(20, 20, 20, 0.30);
    --accent: #B85D2B; --ok: #2E7D4F; --danger: #C83E2B;
    --c-red: #C83E2B; --c-green: #2E7D4F; --c-blue: #2F5D8A;
    --ease: cubic-bezier(0.16, 1, 0.3, 1);
    --drawer-w: clamp(360px, 31vw, 440px);
    --font-sans: "Inter", "MiSans", "PingFang SC", "HarmonyOS Sans SC", "Noto Sans SC", -apple-system, BlinkMacSystemFont, sans-serif;
    --font-mono: "JetBrains Mono", "SF Mono", "Roboto Mono", ui-monospace, Menlo, monospace;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; border-radius: 0; }
  html, body { width: 100%; min-height: 100%; }
  body {
    background: #E8E3DA center/cover fixed no-repeat;
    background-image: __STANDBY_BLUR_BG__;
    color: var(--ink); font-family: var(--font-sans);
    -webkit-font-smoothing: antialiased; height: 100vh; overflow: hidden; overflow-x: hidden;
  }
  .bg-grid {
    position: fixed; inset: 0; pointer-events: none; z-index: 0;
    background-image:
      linear-gradient(to right, rgba(20, 20, 20, 0.045) 1px, transparent 1px),
      linear-gradient(to bottom, rgba(20, 20, 20, 0.045) 1px, transparent 1px);
    background-size: 140px 140px;
  }
  .num { font-family: var(--font-mono); font-variant-numeric: tabular-nums lining-nums; }
  .micro {
    font-family: var(--font-mono); font-size: 10.5px; font-weight: 600;
    letter-spacing: 0.11em; text-transform: uppercase; color: var(--ink-muted);
  }
  /* Floating Borderless HUD Top Anchors (matches Optical HUD verbatim) */
  header {
    position: fixed; top: 0; left: 0; right: 0; height: 112px; padding: 28px 42px 0;
    z-index: 30; display: flex; align-items: flex-start; justify-content: space-between; gap: 20px; pointer-events: none;
    background: transparent;
  }
  header .hud-tr { pointer-events: auto; }
  .hud-tl { display: flex; flex-direction: column; gap: 6px; margin-top: 4px; }
  .brand { display: inline-flex; align-items: center; gap: 13px; font-size: clamp(26px, 2.25vw, 35px); font-weight: 800; letter-spacing: 0.1em; line-height: 1; white-space: nowrap; }
  .brand-sub { font-family: var(--font-mono); font-size: 14px; letter-spacing: 0.14em; color: var(--ink-muted); padding-left: 18px; }
  .dot { width: 5px; height: 5px; background: var(--ok); display: inline-block; flex-shrink: 0; }
  .dot.red { background: var(--c-red); } .dot.green { background: var(--c-green); } .dot.blue { background: var(--c-blue); }
  .hud-tr { display: flex; align-items: center; gap: 28px; }
  .back-btn {
    border: none; border-bottom: 1.5px solid rgba(20, 20, 20, 0.24); background: transparent;
    padding: 0 2px; min-height: 44px; display: inline-flex; align-items: center;
    color: var(--ink); font-family: var(--font-mono); font-size: 16px; font-weight: 700;
    letter-spacing: 0.06em; cursor: pointer; white-space: nowrap;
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
  .badge {
    font-family: var(--font-mono); font-size: 14px; font-weight: 600; letter-spacing: 0.08em;
    color: var(--ink-muted); display: inline-flex; align-items: center; gap: 6px; white-space: nowrap;
  }
  .badge.ok { color: var(--ok); }
  .badge.warn { color: var(--accent); }

  /* Fullscreen Stage Split (zero card boxes, zero hard borders) */
  main {
    position: relative; z-index: 10; height: 100vh; padding: 120px 42px 26px;
    display: grid; grid-template-columns: minmax(0, 1fr) var(--drawer-w);
    gap: 56px; align-items: stretch;
  }
  .stage-card { display: flex; flex-direction: column; gap: 12px; min-height: 0; min-width: 0; }
  .stage-wrap {
    flex: 1; display: flex; align-items: center; justify-content: center;
    overflow: visible; min-height: 0; position: relative; background: transparent;
    container-type: size; margin-top: 18px;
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
    color: var(--ink-muted); pointer-events: none; white-space: nowrap;
  }
  .stage-inner { position: relative; width: 100%; height: 100%; overflow: hidden; }
  #liveImg, #editor {
    width: 100%; height: 100%; object-fit: cover; display: block; user-select: none; touch-action: none;
  }
  #editor { position: relative; z-index: 1; cursor: crosshair; display: none; will-change: transform, opacity; }
  #stageGhost {
    position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover;
    pointer-events: none; display: none; z-index: 2; will-change: transform, opacity;
  }
  @keyframes pillFloat {
    from { opacity: 0; transform: translateY(6px); }
    to { opacity: 1; transform: translateY(0); }
  }
  #modePill.swap { animation: pillFloat 260ms var(--ease) both; }
  .hint-bar {
    display: flex; justify-content: space-between; align-items: baseline; gap: 16px; flex-wrap: wrap;
    font-family: var(--font-mono); font-size: 11px; color: var(--ink-muted); letter-spacing: 0.04em;
  }
  /* Oversized Floating Dataset Telemetry under Stage */
  .tm-row { display: flex; align-items: flex-end; gap: clamp(22px, 3vw, 44px); padding-top: 4px; }
  .tm-stat { display: flex; flex-direction: column; gap: 4px; }
  .tm-val { font-family: var(--font-mono); font-size: clamp(28px, 3vw, 42px); font-weight: 700; letter-spacing: -0.03em; line-height: 0.94; color: var(--ink); }
  .tm-val.r { color: var(--c-red); } .tm-val.g { color: var(--c-green); } .tm-val.b { color: var(--c-blue); }
  .strip {
    height: 84px; padding: 9px 2px 11px; border-top: 1px solid var(--rule);
    display: flex; align-items: center; gap: 10px;
    overflow-x: auto; overflow-y: hidden; overscroll-behavior-x: contain;
    scrollbar-width: thin; scrollbar-color: rgba(20, 20, 20, 0.34) rgba(20, 20, 20, 0.06);
    flex-shrink: 0;
  }
  .strip::-webkit-scrollbar { height: 3px; }
  .strip::-webkit-scrollbar-track { background: rgba(20, 20, 20, 0.06); }
  .strip::-webkit-scrollbar-thumb { background: rgba(20, 20, 20, 0.34); border-radius: 0; }
  .strip::-webkit-scrollbar-thumb:hover { background: var(--ink); }
  .thumb-item {
    position: relative; height: 54px; aspect-ratio: 4/3; padding: 0; flex-shrink: 0;
    border: 1px solid rgba(20, 20, 20, 0.16); background: transparent; cursor: pointer;
    opacity: 0.56; filter: saturate(0.7);
    transition: opacity 200ms var(--ease), transform 260ms var(--ease), border-color 180ms var(--ease), filter 200ms var(--ease), background 180ms var(--ease), padding 180ms var(--ease);
  }
  .thumb-item:hover { opacity: 0.94; filter: none; border-color: rgba(20, 20, 20, 0.58); }
  .thumb-item.sel {
    opacity: 1; filter: none; transform: translateY(-4px);
    padding: 2px; background: var(--mist); border: 2px solid var(--ink);
  }
  .thumb-item.sel::after {
    content: ""; position: absolute; left: -2px; right: -2px; bottom: -7px; height: 3px;
    background: var(--accent);
  }
  .thumb { width: 100%; height: 100%; object-fit: cover; display: block; }
  .thumb-idx {
    position: absolute; top: 0; left: 0; padding: 1px 4px; line-height: 1.15;
    font-size: 8.5px; font-weight: 700; letter-spacing: 0.06em;
    background: rgba(240, 237, 230, 0.84); color: var(--ink); pointer-events: none;
    transition: background 180ms var(--ease), color 180ms var(--ease);
  }
  .thumb-item.sel .thumb-idx {
    top: -1px; left: -1px; padding: 2px 5px;
    background: var(--ink); color: #F4F1EA;
  }
  .btn-saved { background: var(--ok) !important; color: #F4F1EA !important; }
  .strip-empty { font-family: var(--font-mono); color: var(--ink-muted); font-size: 11px; letter-spacing: 0.06em; }
  .strip-more {
    height: 54px; min-width: 62px; padding: 0 10px; flex-shrink: 0;
    border: 1px dashed var(--rule-strong); background: rgba(240, 237, 230, 0.55);
    color: var(--ink-muted); font-family: var(--font-mono); font-size: 10px; font-weight: 700;
    letter-spacing: 0.08em; cursor: pointer; display: inline-flex; flex-direction: column;
    align-items: center; justify-content: center; gap: 2px;
    transition: border-color 160ms var(--ease), color 160ms var(--ease);
  }
  .strip-more:hover:not(:disabled) { border-color: var(--ink); color: var(--ink); }
  .strip-more:disabled { opacity: 0.55; cursor: default; border-style: solid; }

  /* Right Borderless Floating Panel (matches HUD View Stack verbatim!) */
  .side { display: flex; flex-direction: column; min-height: 0; overflow-y: auto; scrollbar-width: none; padding: 6px 2px 12px; gap: 0; }
  .side::-webkit-scrollbar { display: none; }
  .v-head { display: flex; flex-direction: column; gap: 6px; padding-bottom: 12px; border-bottom: 1.5px solid var(--ink); margin-bottom: 4px; }
  .v-title-row { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; }
  .v-title { font-size: 26px; font-weight: 800; letter-spacing: -0.02em; line-height: 1.1; }
  .v-idx { font-family: var(--font-mono); font-size: 34px; font-weight: 700; letter-spacing: -0.04em; color: rgba(20, 20, 20, 0.22); line-height: 1; }
  .card { padding: 15px 0; border-bottom: 1px solid var(--rule); display: flex; flex-direction: column; gap: 10px; }
  .card:last-child { border-bottom: none; }
  .card-head { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
  .card-sub { font-family: var(--font-mono); font-size: 10.5px; color: var(--ink-muted); letter-spacing: 0.06em; }
  .seg { display: flex; gap: 22px; }
  .seg-btn {
    position: relative; padding: 6px 0; border: none; background: transparent; color: var(--ink-muted);
    font-family: inherit; font-size: 16.5px; font-weight: 500;
    display: inline-flex; align-items: center; gap: 7px; cursor: pointer; transition: color 160ms var(--ease);
  }
  .seg-btn:hover { color: var(--ink); }
  .seg-btn.active { color: var(--ink); font-weight: 800; }
  .seg-btn.active::after { content: ""; position: absolute; left: 0; right: 0; bottom: 0; border-bottom: 2px solid var(--ink); }
  .row-2 { display: flex; flex-wrap: wrap; gap: 10px 22px; align-items: center; }
  .btn {
    border: none; background: transparent; padding: 5px 0; color: var(--ink-soft);
    font-family: inherit; font-size: 14px; font-weight: 600; cursor: pointer;
    border-bottom: 1px solid var(--rule-strong); transition: color 150ms var(--ease), border-color 150ms var(--ease);
  }
  .btn:hover:not(:disabled) { color: var(--ink); border-bottom-color: var(--ink); }
  .btn:disabled { opacity: 0.3; cursor: not-allowed; }
  .btn-primary {
    position: relative; width: 100%; height: 48px; padding: 0 20px; border: none;
    background: var(--ink); color: #F4F1EA; font-family: inherit; font-size: 15px; font-weight: 700;
    display: flex; align-items: center; justify-content: space-between; overflow: hidden;
    transition: background 180ms var(--ease);
  }
  .btn-primary::after { content: "↗"; font-family: var(--font-mono); font-size: 15px; opacity: 0.85; }
  .btn-primary:hover:not(:disabled) { background: var(--accent); }
  .row-2 .btn-primary { width: auto; height: 40px; padding: 0 18px; flex: 1; font-size: 13.5px; }
  .btn-active { color: var(--danger); border-bottom-color: var(--danger); font-weight: 800; }
  .btn-danger { color: var(--danger); border-bottom-color: var(--danger); font-weight: 700; align-self: flex-start; }
  .bar { height: 5px; background: rgba(20, 20, 20, 0.1); overflow: hidden; }
  .bar > div { height: 100%; background: repeating-linear-gradient(-45deg, var(--ink) 0 5px, var(--accent) 5px 10px); width: 0%; transition: width .22s; }
  .train-msg { font-family: var(--font-mono); font-size: 11px; color: var(--ink-soft); line-height: 1.5; word-break: break-all; }

  .bottom-meta { display: flex; flex-direction: column; gap: 10px; min-width: 0; flex-shrink: 0; }
  /* Cross-Document View Transitions (shared names with HUD & Wizard) */
  @media (prefers-reduced-motion: no-preference) {
    @view-transition { navigation: auto; }
  }
  @media (prefers-reduced-motion: reduce) {
    @view-transition { navigation: none; }
    *, *::before, *::after { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; }
  }
  .brand { view-transition-name: brand-mark; }
  .brand-sub { view-transition-name: brand-sub; }
  .hud-tr { view-transition-name: top-right; }
  #studioFrame { view-transition-name: optical-stage; }
  .bottom-meta { view-transition-name: bottom-meta; }
  .side { view-transition-name: side-panel; }
  /* Sync feathered blur theme when selected */
  html.theme-blur header {
    background: linear-gradient(to bottom, rgba(240, 237, 230, 0.90) 0%, rgba(240, 237, 230, 0.66) 32%, rgba(240, 237, 230, 0.24) 68%, transparent 100%);
  }
  html.theme-blur .stage-wrap { margin-top: 0; }
  html.theme-blur .optic-frame { border: none; background: transparent; width: min(100cqw, calc(100cqh * 4 / 3)); height: min(100cqh, calc(100cqw * 3 / 4)); }
  html.theme-blur .optic-frame::before, html.theme-blur .optic-frame::after, html.theme-blur .optic-meta { display: none; }
  html.theme-blur #liveImg {
    -webkit-mask-image:
      linear-gradient(to right, transparent 0%, rgba(0,0,0,0.03) 4%, rgba(0,0,0,0.12) 9%, rgba(0,0,0,0.29) 14%, rgba(0,0,0,0.52) 19%, rgba(0,0,0,0.74) 24%, rgba(0,0,0,0.90) 28%, rgba(0,0,0,0.98) 31%, black 34%, black 66%, rgba(0,0,0,0.98) 69%, rgba(0,0,0,0.90) 72%, rgba(0,0,0,0.74) 76%, rgba(0,0,0,0.52) 81%, rgba(0,0,0,0.29) 86%, rgba(0,0,0,0.12) 91%, rgba(0,0,0,0.03) 96%, transparent 100%),
      linear-gradient(to bottom, transparent 0%, rgba(0,0,0,0.08) 3%, rgba(0,0,0,0.34) 7%, rgba(0,0,0,0.68) 11%, rgba(0,0,0,0.92) 14%, black 18%, black 82%, rgba(0,0,0,0.92) 86%, rgba(0,0,0,0.68) 89%, rgba(0,0,0,0.34) 93%, rgba(0,0,0,0.08) 97%, transparent 100%);
    -webkit-mask-composite: source-in;
    mask-image:
      linear-gradient(to right, transparent 0%, rgba(0,0,0,0.03) 4%, rgba(0,0,0,0.12) 9%, rgba(0,0,0,0.29) 14%, rgba(0,0,0,0.52) 19%, rgba(0,0,0,0.74) 24%, rgba(0,0,0,0.90) 28%, rgba(0,0,0,0.98) 31%, black 34%, black 66%, rgba(0,0,0,0.98) 69%, rgba(0,0,0,0.90) 72%, rgba(0,0,0,0.74) 76%, rgba(0,0,0,0.52) 81%, rgba(0,0,0,0.29) 86%, rgba(0,0,0,0.12) 91%, rgba(0,0,0,0.03) 96%, transparent 100%),
      linear-gradient(to bottom, transparent 0%, rgba(0,0,0,0.08) 3%, rgba(0,0,0,0.34) 7%, rgba(0,0,0,0.68) 11%, rgba(0,0,0,0.92) 14%, black 18%, black 82%, rgba(0,0,0,0.92) 86%, rgba(0,0,0,0.68) 89%, rgba(0,0,0,0.34) 93%, rgba(0,0,0,0.08) 97%, transparent 100%);
    mask-composite: intersect;
  }
  html.theme-blur #editor { outline: 1px solid rgba(20, 20, 20, 0.25); }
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
  /* Add desk-txt helper for subtle [ESC] hint */
  .desk-txt { font-weight: 500; opacity: 0.72; }
  /* Short crisp breathing gap: exit by 240ms, pause 70ms, enter at 310ms+ */
  ::view-transition-old(optical-stage),
  ::view-transition-new(optical-stage) { height: 100%; width: 100%; object-fit: cover; }
  @keyframes vtOutLeft { to { opacity: 0; transform: translateX(-28px); } }
  @keyframes vtInLeft { from { opacity: 0; transform: translateX(-34px); } }
  ::view-transition-old(top-right) { animation: 200ms cubic-bezier(0.4, 0, 1, 1) 0ms both vtOutUp; }
  ::view-transition-old(bottom-meta) { animation: 210ms cubic-bezier(0.4, 0, 1, 1) 15ms both vtOutDown; }
  ::view-transition-old(dock-br),
  ::view-transition-old(side-panel) { animation: 210ms cubic-bezier(0.4, 0, 1, 1) 30ms both vtOutRight; }
  ::view-transition-new(top-right) { animation: 440ms cubic-bezier(0.16, 1, 0.3, 1) 310ms both vtInUp; }
  ::view-transition-new(dock-br),
  ::view-transition-new(side-panel) { animation: 480ms cubic-bezier(0.16, 1, 0.3, 1) 365ms both vtInRight; }
  ::view-transition-new(bottom-meta) { animation: 480ms cubic-bezier(0.16, 1, 0.3, 1) 420ms both vtInDown; }
  @keyframes vtOutUp { to { opacity: 0; transform: translateY(-36px); } }
  @keyframes vtInUp { from { opacity: 0; transform: translateY(-44px); } }
  @keyframes vtOutRight { to { opacity: 0; transform: translateX(68px); } }
  @keyframes vtInRight { from { opacity: 0; transform: translateX(84px); } }
  @keyframes vtOutDown { to { opacity: 0; transform: translateY(42px); } }
  @keyframes vtInDown { from { opacity: 0; transform: translateY(52px); } }
  @keyframes stgInR { from { opacity: 0; transform: translateX(52px); } to { opacity: 1; transform: translateX(0); } }
  @keyframes stgInU { from { opacity: 0; transform: translateY(38px); } to { opacity: 1; transform: translateY(0); } }
  .side > * { animation: stgInR 480ms var(--ease) both; }
  .side > *:nth-child(1) { animation-delay: 260ms; }
  .side > *:nth-child(2) { animation-delay: 315ms; }
  .side > *:nth-child(3) { animation-delay: 370ms; }
  .side > *:nth-child(4) { animation-delay: 425ms; }
  .tm-row > .tm-stat { animation: stgInU 460ms var(--ease) both; }
  .tm-row > .tm-stat:nth-child(1) { animation-delay: 340ms; }
  .tm-row > .tm-stat:nth-child(2) { animation-delay: 385ms; }
  .tm-row > .tm-stat:nth-child(3) { animation-delay: 430ms; }
  .tm-row > .tm-stat:nth-child(4) { animation-delay: 475ms; }
  .tm-row > .tm-stat:nth-child(5) { animation-delay: 520ms; }
  body.nav-leaving .hud-tr,
  body.nav-leaving .bottom-meta,
  body.nav-leaving .side { opacity: 0; transform: translateY(10px); transition: opacity 180ms cubic-bezier(0.4, 0, 1, 1), transform 180ms cubic-bezier(0.4, 0, 1, 1); }

  @media (max-width: 960px) {
    body { height: auto; overflow-y: auto; }
    header { position: sticky; padding: 10px 14px 0; height: 58px; align-items: center; background: rgba(240, 237, 230, 0.94); }
    .hud-tl { margin-top: 0; }
    .brand { font-size: 13px; letter-spacing: 0.04em; gap: 7px; } .brand-sub, .hdr-src { display: none; }
    .hud-tr { gap: 12px; } .back-btn { font-size: 12.5px; min-height: 36px; } .desk-txt { display: none; }
    main { height: auto; grid-template-columns: 1fr; padding: 14px 16px 28px; gap: 18px; }
    .stage-wrap { flex: none; width: 100%; aspect-ratio: 4 / 3; }
  }
</style>
</head>
<body>
<div class="bg-grid" aria-hidden="true"></div>
<header>
  <div class="hud-tl">
    <div class="brand"><span class="dot"></span><span>MASTERPI LAB</span></div>
    <div class="brand-sub">OPTICAL STUDIO // SAMPLE &amp; TRAIN · <span id="modePill" class="badge ok">LIVE PREVIEW</span></div>
  </div>
  <div class="hud-tr">
    <span class="badge num hdr-src">SRC __PI_IP__:8080</span>
    <button type="button" class="back-btn" onclick="goHome()">← 返回控制中心<span class="desk-txt"> [ESC]</span></button>
  </div>
</header>
<main>
  <div class="stage-card">
    <div class="stage-wrap">
      <div class="optic-frame" id="studioFrame">
        <div class="optic-meta"><span>FIG.02 // SAMPLE &amp; TRAIN · 640×480</span><span>4:3 · EDITOR</span></div>
        <div class="stage-inner" id="stageInner">
          <img id="liveImg" src="/api/stream" alt="live" />
          <canvas id="editor" width="640" height="480"></canvas>
          <canvas id="stageGhost" width="640" height="480" aria-hidden="true"></canvas>
        </div>
      </div>
    </div>
    <div class="bottom-meta">
    <div class="hint-bar">
      <span id="hintLeft">点击「拍一张并自动标框」编辑单帧，或直接开启连拍采集</span>
      <span class="num">SPACE 拍 · ENTER 存 · 1/2/3 改色 · DEL 删框</span>
    </div>
    <div class="tm-row" aria-label="数据集统计">
      <div class="tm-stat"><span class="micro">TOTAL / 总张数</span><div id="stTotal" class="tm-val">0</div></div>
      <div class="tm-stat"><span class="micro">RED / 红框</span><div id="stRed" class="tm-val r">0</div></div>
      <div class="tm-stat"><span class="micro">GRN / 绿框</span><div id="stGreen" class="tm-val g">0</div></div>
      <div class="tm-stat"><span class="micro">BLU / 蓝框</span><div id="stBlue" class="tm-val b">0</div></div>
      <div class="tm-stat"><span class="micro">NEG / 负样本</span><div id="stEmpty" class="tm-val">0</div></div>
    </div>
    <div class="bar"><div id="dsBar"></div></div>
    <div id="strip" class="strip"><span class="strip-empty">NO SAMPLES RECORDED</span></div>
    </div>
  </div>
  <div class="side" id="sidePanel">
    <div class="v-head">
      <div class="v-title-row"><h2 class="v-title">样本与训练</h2><span class="v-idx">02</span></div>
    </div>
    <div class="card">
      <div class="card-head"><span class="micro">CLASS / 标注类别</span><span class="card-sub">选中框可改色</span></div>
      <div class="seg">
        <button class="seg-btn active" data-c="red" onclick="setColor('red')"><span class="dot red"></span>1 红</button>
        <button class="seg-btn" data-c="green" onclick="setColor('green')"><span class="dot green"></span>2 绿</button>
        <button class="seg-btn" data-c="blue" onclick="setColor('blue')"><span class="dot blue"></span>3 蓝</button>
      </div>
    </div>
    <div class="card">
      <span class="micro">CAPTURE / 采样与标注</span>
      <button id="btnSnap" class="btn btn-primary" onclick="snapFrame()">拍一张并自动标框</button>
      <div class="row-2">
        <button id="btnSave" class="btn btn-primary" onclick="saveCurrent()" disabled>保存当前帧</button>
        <button id="btnBack" class="btn" onclick="backToLive()">返回实时</button>
      </div>
      <div class="row-2">
        <button id="btnDelBox" class="btn" onclick="deleteSelected()" disabled>删除选中框</button>
        <button id="btnClear" class="btn" onclick="clearBoxes()" disabled>清空全部框</button>
      </div>
      <div class="row-2">
        <button id="btnBurst" class="btn" onclick="toggleBurst()">正样本连拍 (0.45s)</button>
        <button id="btnNegBurst" class="btn" onclick="toggleNegBurst()">负样本连拍 (强制 0 框)</button>
      </div>
      <button id="btnDelSample" class="btn btn-danger" onclick="deleteCurrentSample()" style="display:none">删除当前已存样本</button>
    </div>
    <div class="card">
      <div class="card-head"><span class="micro">TRAIN / 模型微调 (YOLO11N)</span><span class="card-sub">训练时自动暂停推理</span></div>
      <div class="row-2">
        <button id="btnTrain" class="btn btn-primary" onclick="startTrain()">开始训练 (40 轮)</button>
        <button id="btnDeploy" class="btn" onclick="deployBest()">部署并回控制</button>
      </div>
      <div class="bar"><div id="trBar"></div></div>
      <div id="trainMsg" class="train-msg num">待命</div>
    </div>
  </div>
</main>
<script>
const C_HEX = { red: "#C83E2B", green: "#2E7D4F", blue: "#2F5D8A" };
const C_NAME = { red: "红", green: "绿", blue: "蓝" };
let mode = "live", curColor = "red", curBoxes = [], selIdx = -1, curStem = null, curB64 = null;
let bgImg = new Image(), dragOp = null, draftBox = null;
let burstTimer = null, negBurstTimer = null, trainTimer = null;
const PAGE_SIZE = 50;
let recentStems = [], totalSamples = 0, hasMoreSamples = false, loadingMoreSamples = false;
let openSeq = 0, animSeq = 0, ghostAnim = null, inAnim = null;

const liveImg = document.getElementById("liveImg");
const cvs = document.getElementById("editor");
const ctx = cvs.getContext("2d");
const ghostCvs = document.getElementById("stageGhost");
const ghostCtx = ghostCvs ? ghostCvs.getContext("2d") : null;
const prefersReducedMotion = () => !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

function captureStageGhost() {
  if (!ghostCvs || !ghostCtx || prefersReducedMotion()) return false;
  try {
    if (mode !== "live" && cvs.width > 0 && cvs.height > 0) {
      ghostCvs.width = cvs.width; ghostCvs.height = cvs.height;
      ghostCtx.clearRect(0, 0, ghostCvs.width, ghostCvs.height);
      ghostCtx.drawImage(cvs, 0, 0);
      return true;
    }
    if (mode === "live" && liveImg.complete && liveImg.naturalWidth > 0) {
      ghostCvs.width = liveImg.naturalWidth || 640; ghostCvs.height = liveImg.naturalHeight || 480;
      ghostCtx.clearRect(0, 0, ghostCvs.width, ghostCvs.height);
      ghostCtx.drawImage(liveImg, 0, 0, ghostCvs.width, ghostCvs.height);
      return true;
    }
  } catch (_) {}
  return false;
}

function animateStageSwap(dir, drawNext, nextIsLive) {
  const hasGhost = captureStageGhost();
  if (ghostAnim) { try { ghostAnim.cancel(); } catch (_) {} ghostAnim = null; }
  if (inAnim) { try { inAnim.cancel(); } catch (_) {} inAnim = null; }
  drawNext();
  if (!hasGhost || prefersReducedMotion()) {
    if (ghostCvs) ghostCvs.style.display = "none";
    return;
  }
  const mySeq = ++animSeq;
  const outX = dir > 0 ? -56 : 56;
  const inX = dir > 0 ? 68 : -68;
  ghostCvs.style.display = "block";
  ghostAnim = ghostCvs.animate(
    [
      { opacity: 1, transform: "translateX(0px) scale(1)" },
      { opacity: 0, transform: `translateX(${outX}px) scale(0.985)` },
    ],
    { duration: 280, easing: "cubic-bezier(0.4, 0, 0.2, 1)", fill: "forwards" }
  );
  ghostAnim.onfinish = () => {
    if (mySeq !== animSeq) return;
    ghostCvs.style.display = "none";
    ghostCvs.style.transform = "";
    ghostCvs.style.opacity = "";
    ghostAnim = null;
  };
  const targetEl = nextIsLive ? liveImg : cvs;
  inAnim = targetEl.animate(
    [
      { opacity: 0, transform: `translateX(${inX}px) scale(0.985)` },
      { opacity: 1, transform: "translateX(0px) scale(1)" },
    ],
    { duration: 460, easing: "cubic-bezier(0.16, 1, 0.3, 1)", fill: "both" }
  );
  inAnim.onfinish = () => {
    if (mySeq !== animSeq) return;
    targetEl.style.transform = "";
    targetEl.style.opacity = "";
    inAnim = null;
  };
}

function setColor(c) {
  curColor = c;
  document.querySelectorAll(".seg-btn").forEach(b => b.classList.toggle("active", b.dataset.c === c));
  if (selIdx >= 0 && curBoxes[selIdx]) { curBoxes[selIdx].color = c; render(); }
}

function setModeUI(m) {
  if (saveFlashTimer) { clearTimeout(saveFlashTimer); saveFlashTimer = null; }
  const sb = document.getElementById("btnSave");
  if (sb) { sb.classList.remove("btn-saved"); sb.textContent = "保存当前帧"; }
  mode = m;
  const pill = document.getElementById("modePill");
  const isEdit = (m !== "live");
  liveImg.style.display = isEdit ? "none" : "block";
  cvs.style.display = isEdit ? "block" : "none";
  document.getElementById("btnSave").disabled = !isEdit;
  document.getElementById("btnClear").disabled = !isEdit;
  document.getElementById("btnDelBox").disabled = !isEdit || selIdx < 0;
  document.getElementById("btnDelSample").style.display = (m === "review") ? "block" : "none";
  pill.className = "badge " + (isEdit ? "warn" : "ok");
  pill.textContent = m === "live" ? "实时预览" : (m === "snap" ? "编辑新帧" : ("回看 " + curStem));
  pill.classList.remove("swap"); void pill.offsetWidth; pill.classList.add("swap");
  document.getElementById("hintLeft").textContent = isEdit
    ? "滚轮切图 · 拖框移动 · 拖四角缩放 · 空白拖画新框 · 1/2/3 改色 · Del 删除 · Enter 保存"
    : "点击「拍一张并自动标框」编辑单帧，或直接滚轮回看样本";
}

function render() {
  ctx.clearRect(0, 0, cvs.width, cvs.height);
  if (bgImg.complete && bgImg.naturalWidth > 0) ctx.drawImage(bgImg, 0, 0, cvs.width, cvs.height);
  curBoxes.forEach((b, i) => {
    const col = C_HEX[b.color] || "#141414";
    const sel = (i === selIdx);
    ctx.lineWidth = sel ? 2.5 : 2;
    ctx.strokeStyle = col;
    ctx.strokeRect(b.x0, b.y0, b.x1 - b.x0, b.y1 - b.y0);
    if (sel) {
      ctx.save(); ctx.setLineDash([5, 3]); ctx.lineWidth = 1.4; ctx.strokeStyle = "#141414";
      ctx.strokeRect(b.x0 - 5, b.y0 - 5, (b.x1 - b.x0) + 10, (b.y1 - b.y0) + 10);
      ctx.restore();
    }
    ctx.fillStyle = "rgba(240,237,230,0.92)";
    ctx.fillRect(b.x0, Math.max(0, b.y0 - 20), 34, 20);
    ctx.fillStyle = col;
    ctx.fillRect(b.x0, Math.max(0, b.y0 - 20), 3, 20);
    ctx.fillStyle = "#141414";
    ctx.font = "700 11px monospace";
    ctx.fillText(C_NAME[b.color] || b.color, b.x0 + 8, Math.max(14, b.y0 - 6));
    if (sel) {
      const hs = 8;
      [[b.x0, b.y0], [b.x1, b.y0], [b.x0, b.y1], [b.x1, b.y1]].forEach(([hx, hy]) => {
        ctx.fillStyle = "#141414"; ctx.fillRect(hx - hs / 2, hy - hs / 2, hs, hs);
      });
    }
  });
  if (draftBox) {
    ctx.lineWidth = 2.5; ctx.setLineDash([6, 4]); ctx.strokeStyle = C_HEX[curColor];
    ctx.strokeRect(draftBox.x0, draftBox.y0, draftBox.x1 - draftBox.x0, draftBox.y1 - draftBox.y0);
    ctx.setLineDash([]);
  }
  document.getElementById("btnDelBox").disabled = (mode === "live" || selIdx < 0);
}

function cvsPos(ev) {
  const r = cvs.getBoundingClientRect();
  return {
    x: Math.max(0, Math.min(cvs.width - 1, Math.round((ev.clientX - r.left) * cvs.width / r.width))),
    y: Math.max(0, Math.min(cvs.height - 1, Math.round((ev.clientY - r.top) * cvs.height / r.height))),
  };
}
function hitCorner(b, p, r = 13) {
  for (const [n, cx, cy] of [["nw", b.x0, b.y0], ["ne", b.x1, b.y0], ["sw", b.x0, b.y1], ["se", b.x1, b.y1]]) {
    if (Math.abs(p.x - cx) <= r && Math.abs(p.y - cy) <= r) return n;
  }
  return null;
}
function hitBox(p) {
  for (let i = curBoxes.length - 1; i >= 0; i--) {
    const b = curBoxes[i];
    if (p.x >= b.x0 && p.x <= b.x1 && p.y >= b.y0 && p.y <= b.y1) return i;
  }
  return -1;
}

cvs.addEventListener("pointerdown", ev => {
  if (mode === "live") return;
  cvs.setPointerCapture(ev.pointerId);
  const p = cvsPos(ev);
  if (selIdx >= 0 && curBoxes[selIdx]) {
    const c = hitCorner(curBoxes[selIdx], p);
    if (c) { dragOp = { kind: "corner", idx: selIdx, corner: c, start: p, orig: { ...curBoxes[selIdx] } }; return; }
  }
  for (let i = curBoxes.length - 1; i >= 0; i--) {
    const c = hitCorner(curBoxes[i], p);
    if (c) { selIdx = i; dragOp = { kind: "corner", idx: i, corner: c, start: p, orig: { ...curBoxes[i] } }; render(); return; }
  }
  const hi = hitBox(p);
  if (hi >= 0) { selIdx = hi; dragOp = { kind: "move", idx: hi, start: p, orig: { ...curBoxes[hi] } }; render(); return; }
  selIdx = -1; dragOp = { kind: "new", start: p }; draftBox = null; render();
});
cvs.addEventListener("pointermove", ev => {
  if (mode === "live") return;
  const p = cvsPos(ev);
  if (!dragOp) {
    if (selIdx >= 0 && curBoxes[selIdx]) {
      const c = hitCorner(curBoxes[selIdx], p);
      if (c) { cvs.style.cursor = (c === "nw" || c === "se") ? "nwse-resize" : "nesw-resize"; return; }
    }
    cvs.style.cursor = hitBox(p) >= 0 ? "move" : "crosshair";
    return;
  }
  if (dragOp.kind === "move") {
    const o = dragOp.orig, bw = o.x1 - o.x0, bh = o.y1 - o.y0;
    const nx0 = Math.max(0, Math.min(cvs.width - 1 - bw, o.x0 + p.x - dragOp.start.x));
    const ny0 = Math.max(0, Math.min(cvs.height - 1 - bh, o.y0 + p.y - dragOp.start.y));
    Object.assign(curBoxes[dragOp.idx], { x0: nx0, y0: ny0, x1: nx0 + bw, y1: ny0 + bh });
    render();
  } else if (dragOp.kind === "corner") {
    const o = dragOp.orig;
    let x0 = o.x0, y0 = o.y0, x1 = o.x1, y1 = o.y1;
    if (dragOp.corner.includes("w")) x0 = p.x;
    if (dragOp.corner.includes("e")) x1 = p.x;
    if (dragOp.corner.includes("n")) y0 = p.y;
    if (dragOp.corner.includes("s")) y1 = p.y;
    const nx0 = Math.min(x0, x1), nx1 = Math.max(x0, x1), ny0 = Math.min(y0, y1), ny1 = Math.max(y0, y1);
    if (nx1 - nx0 >= 10 && ny1 - ny0 >= 10) { Object.assign(curBoxes[dragOp.idx], { x0: nx0, y0: ny0, x1: nx1, y1: ny1 }); render(); }
  } else if (dragOp.kind === "new" && Math.abs(p.x - dragOp.start.x) > 8 && Math.abs(p.y - dragOp.start.y) > 8) {
    draftBox = { x0: Math.min(dragOp.start.x, p.x), y0: Math.min(dragOp.start.y, p.y), x1: Math.max(dragOp.start.x, p.x), y1: Math.max(dragOp.start.y, p.y) };
    render();
  }
});
cvs.addEventListener("pointerup", () => {
  if (!dragOp) return;
  if (dragOp.kind === "new" && draftBox && (draftBox.x1 - draftBox.x0) > 12 && (draftBox.y1 - draftBox.y0) > 12) {
    curBoxes.push({ color: curColor, ...draftBox }); selIdx = curBoxes.length - 1;
  }
  dragOp = null; draftBox = null; render();
});

async function snapFrame() {
  stopBurst();
  const res = await fetch("/api/autolabel");
  if (!res.ok) return;
  const d = await res.json();
  cvs.width = d.w; cvs.height = d.h; curB64 = d.jpg_b64; curStem = null; curBoxes = d.boxes || []; selIdx = -1;
  bgImg = new Image(); bgImg.onload = () => { setModeUI("snap"); render(); };
  bgImg.src = "data:image/jpeg;base64," + d.jpg_b64;
}
let saveFlashTimer = null;
function flashSaved(stem) {
  const btn = document.getElementById("btnSave");
  const pill = document.getElementById("modePill");
  if (saveFlashTimer) clearTimeout(saveFlashTimer);
  if (btn) { btn.classList.add("btn-saved"); btn.textContent = "已保存 ✓"; }
  if (pill && stem) { pill.className = "badge ok"; pill.textContent = "已保存 " + stem; }
  saveFlashTimer = setTimeout(() => {
    if (btn) { btn.classList.remove("btn-saved"); btn.textContent = "保存当前帧"; }
    if (pill && mode === "review" && curStem) { pill.className = "badge warn"; pill.textContent = "回看 " + curStem; }
    saveFlashTimer = null;
  }, 1300);
}
async function saveCurrent() {
  if (mode === "snap") {
    const r = await fetch("/api/capture", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ jpg_b64: curB64, boxes: curBoxes }) });
    if (r.ok) {
      const d = await r.json();
      const savedStem = d.stem || (d.summary && d.summary.recent && d.summary.recent[0]) || null;
      curStem = savedStem; curB64 = null;
      applySummary(d.summary);
      setModeUI(curStem ? "review" : "live");
      highlightThumb();
      if (curStem) flashSaved(curStem);
    }
  } else if (mode === "review" && curStem) {
    const r = await fetch("/api/samples/" + curStem, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ boxes: curBoxes }) });
    if (r.ok) {
      const d = await r.json();
      applySummary(d.summary);
      highlightThumb();
      flashSaved(curStem);
    }
  }
}
async function openSample(stem, explicitDir) {
  stopBurst();
  let dir = 1;
  if (typeof explicitDir === "number" && explicitDir !== 0) dir = explicitDir;
  else if (curStem) {
    const oi = recentStems.indexOf(curStem), ni = recentStems.indexOf(stem);
    if (oi >= 0 && ni >= 0) dir = ni >= oi ? 1 : -1;
  }
  const seq = ++openSeq;
  const r = await fetch("/api/samples/" + stem);
  if (!r.ok || seq !== openSeq) return;
  const d = await r.json();
  if (seq !== openSeq) return;
  const img = new Image();
  img.onload = () => {
    if (seq !== openSeq) return;
    animateStageSwap(dir, () => {
      cvs.width = d.w; cvs.height = d.h; curStem = stem; curB64 = null; curBoxes = d.boxes || []; selIdx = -1;
      bgImg = img;
      setModeUI("review");
      render();
      highlightThumb();
    }, false);
  };
  img.src = "/api/samples/" + stem + ".jpg";
}
function stepSample(dir) {
  if (mode === "snap" || dragOp || !recentStems.length) return;
  const idx = curStem ? recentStems.indexOf(curStem) : -1;
  const nextIdx = idx < 0
    ? (dir > 0 ? 0 : recentStems.length - 1)
    : (idx + dir + recentStems.length) % recentStems.length;
  if (dir > 0 && nextIdx >= recentStems.length - 5 && hasMoreSamples) loadMoreSamples();
  openSample(recentStems[nextIdx], dir);
}
async function deleteCurrentSample() {
  if (mode !== "review" || !curStem) return;
  const delStem = curStem;
  const r = await fetch("/api/samples/" + delStem, { method: "DELETE" });
  if (r.ok) {
    removeThumbFromStrip(delStem);
    applySummary((await r.json()).summary);
    backToLive();
  }
}
function backToLive() {
  if (mode === "live") return;
  animateStageSwap(-1, () => {
    curStem = null; curB64 = null; curBoxes = []; selIdx = -1; setModeUI("live"); highlightThumb();
  }, true);
}
function deleteSelected() { if (selIdx >= 0) { curBoxes.splice(selIdx, 1); selIdx = -1; render(); } }
function clearBoxes() { curBoxes = []; selIdx = -1; render(); }

function stopBurst() {
  if (burstTimer) { clearInterval(burstTimer); burstTimer = null; }
  if (negBurstTimer) { clearInterval(negBurstTimer); negBurstTimer = null; }
  const b = document.getElementById("btnBurst"); b.className = "btn"; b.textContent = "正样本连拍 (0.45s)";
  const nb = document.getElementById("btnNegBurst"); nb.className = "btn"; nb.textContent = "负样本连拍 (强制 0 框)";
}
function toggleBurst() {
  if (burstTimer) { stopBurst(); return; }
  stopBurst(); backToLive();
  const b = document.getElementById("btnBurst"); b.className = "btn btn-active"; b.textContent = "停止正样本连拍";
  const tick = async () => { const r = await fetch("/api/capture", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }); if (r.ok) applySummary((await r.json()).summary); };
  tick(); burstTimer = setInterval(tick, 450);
}
function toggleNegBurst() {
  if (negBurstTimer) { stopBurst(); return; }
  stopBurst(); backToLive();
  const nb = document.getElementById("btnNegBurst"); nb.className = "btn btn-active"; nb.textContent = "停止负样本连拍";
  const tick = async () => { const r = await fetch("/api/capture", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ boxes: [] }) }); if (r.ok) applySummary((await r.json()).summary); };
  tick(); negBurstTimer = setInterval(tick, 400);
}
function highlightThumb() {
  document.querySelectorAll(".thumb-item").forEach(el => {
    const on = el.dataset.stem === curStem;
    el.classList.toggle("sel", on);
    if (on) el.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "nearest" });
  });
}
function makeThumbEl(st, idx) {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "thumb-item" + (st === curStem ? " sel" : "");
  btn.dataset.stem = st;
  btn.title = st;
  btn.onclick = () => openSample(st);
  btn.innerHTML = `<img class="thumb" loading="lazy" src="/api/samples/${st}.jpg" alt="${st}" /><span class="thumb-idx num">${String(idx + 1).padStart(2, "0")}</span>`;
  return btn;
}
function reindexThumbs() {
  document.querySelectorAll("#strip .thumb-item").forEach((el, i) => {
    const tag = el.querySelector(".thumb-idx");
    if (tag) tag.textContent = String(i + 1).padStart(2, "0");
  });
}
function removeThumbFromStrip(stem) {
  const i = recentStems.indexOf(stem);
  if (i >= 0) recentStems.splice(i, 1);
  const el = document.querySelector(`#strip .thumb-item[data-stem="${CSS.escape(stem)}"]`);
  if (el) el.remove();
  reindexThumbs();
}
function syncStripMore() {
  const strip = document.getElementById("strip");
  if (!strip || !recentStems.length) return;
  let more = document.getElementById("stripMore");
  if (!more) {
    more = document.createElement("button");
    more.type = "button";
    more.id = "stripMore";
    more.className = "strip-more";
    more.onclick = () => loadMoreSamples();
    strip.appendChild(more);
  } else if (more.parentNode === strip && strip.lastElementChild !== more) {
    strip.appendChild(more);
  }
  if (loadingMoreSamples) {
    more.disabled = true;
    more.innerHTML = `<span>...</span><span>${recentStems.length}/${totalSamples || recentStems.length}</span>`;
  } else if (hasMoreSamples) {
    more.disabled = false;
    more.innerHTML = `<span>+${Math.min(PAGE_SIZE, Math.max(0, totalSamples - recentStems.length))}</span><span>${recentStems.length}/${totalSamples}</span>`;
  } else {
    more.disabled = true;
    more.innerHTML = `<span>END</span><span>${recentStems.length}/${totalSamples || recentStems.length}</span>`;
  }
}
async function loadMoreSamples() {
  if (loadingMoreSamples || !hasMoreSamples) return;
  loadingMoreSamples = true;
  syncStripMore();
  try {
    const r = await fetch(`/api/samples?offset=${recentStems.length}&limit=${PAGE_SIZE}`);
    if (!r.ok) return;
    const d = await r.json();
    const strip = document.getElementById("strip");
    const more = document.getElementById("stripMore");
    const seen = new Set(recentStems);
    const added = (Array.isArray(d.recent) ? d.recent : []).filter(st => !seen.has(st));
    if (added.length && strip) {
      const frag = document.createDocumentFragment();
      added.forEach((st, k) => frag.appendChild(makeThumbEl(st, recentStems.length + k)));
      recentStems.push(...added);
      strip.insertBefore(frag, more || null);
    }
    if (typeof d.total === "number") totalSamples = d.total;
    hasMoreSamples = !!d.has_more && added.length > 0 && recentStems.length < totalSamples;
  } catch (_) {}
  finally {
    loadingMoreSamples = false;
    syncStripMore();
  }
}
function checkStripLoadMore() {
  const strip = document.getElementById("strip");
  if (!strip || !hasMoreSamples || loadingMoreSamples) return;
  if (strip.scrollWidth - strip.scrollLeft - strip.clientWidth < 260) loadMoreSamples();
}
function applySummary(s) {
  if (!s) return;
  totalSamples = typeof s.total === "number" ? s.total : 0;
  document.getElementById("stTotal").textContent = totalSamples;
  document.getElementById("stEmpty").textContent = s.empty || 0;
  document.getElementById("stRed").textContent = s.counts.red;
  document.getElementById("stGreen").textContent = s.counts.green;
  document.getElementById("stBlue").textContent = s.counts.blue;
  document.getElementById("dsBar").style.width = Math.min(100, Math.round(totalSamples * 100 / 200)) + "%";
  const strip = document.getElementById("strip");
  const incoming = Array.isArray(s.recent) ? s.recent : [];
  if (!recentStems.length || !incoming.length) {
    recentStems = incoming.slice();
    strip.innerHTML = "";
    if (!recentStems.length) {
      strip.innerHTML = '<span class="strip-empty">暂无样本</span>';
      hasMoreSamples = false;
    } else {
      const frag = document.createDocumentFragment();
      recentStems.forEach((st, i) => frag.appendChild(makeThumbEl(st, i)));
      strip.appendChild(frag);
      hasMoreSamples = typeof s.has_more === "boolean" ? s.has_more : recentStems.length < totalSamples;
      syncStripMore();
    }
  } else {
    const seen = new Set(recentStems);
    const head = recentStems[0];
    const fresh = incoming.filter(st => !seen.has(st) && st > head);
    if (fresh.length) {
      const frag = document.createDocumentFragment();
      fresh.forEach((st, i) => frag.appendChild(makeThumbEl(st, i)));
      recentStems.unshift(...fresh);
      strip.insertBefore(frag, strip.firstChild);
      reindexThumbs();
    }
    hasMoreSamples = recentStems.length < totalSamples;
    syncStripMore();
  }
  if (s.train) applyTrain(s.train);
}
(function bindStripWheel() {
  const strip = document.getElementById("strip");
  if (!strip) return;
  strip.addEventListener("scroll", checkStripLoadMore, { passive: true });
  strip.addEventListener("wheel", ev => {
    if (strip.scrollWidth <= strip.clientWidth) return;
    const raw = Math.abs(ev.deltaY) >= Math.abs(ev.deltaX) ? ev.deltaY : ev.deltaX;
    if (!raw) return;
    const scale = ev.deltaMode === 1 ? 28 : (ev.deltaMode === 2 ? strip.clientWidth : 1);
    const next = Math.max(0, Math.min(strip.scrollWidth - strip.clientWidth, strip.scrollLeft + raw * scale));
    if (next !== strip.scrollLeft || Math.abs(ev.deltaY) >= Math.abs(ev.deltaX)) {
      ev.preventDefault();
      strip.scrollLeft = next;
      checkStripLoadMore();
    }
  }, { passive: false });
})();
(function bindStageWheel() {
  const frame = document.getElementById("studioFrame");
  if (!frame) return;
  let accum = 0, lastTs = 0, resetTimer = null;
  frame.addEventListener("wheel", ev => {
    if (mode === "snap" || dragOp || !recentStems.length) return;
    const raw = ev.deltaY;
    if (!raw) return;
    ev.preventDefault();
    const scale = ev.deltaMode === 1 ? 28 : (ev.deltaMode === 2 ? frame.clientHeight : 1);
    accum += raw * scale;
    clearTimeout(resetTimer);
    resetTimer = setTimeout(() => { accum = 0; }, 180);
    const now = Date.now();
    if (Math.abs(accum) >= 30 && (now - lastTs) >= 90) {
      const dir = accum > 0 ? 1 : -1;
      accum = 0;
      lastTs = now;
      stepSample(dir);
    }
  }, { passive: false });
})();
function applyTrain(t) {
  document.getElementById("btnTrain").disabled = !!t.running;
  const pct = t.epochs ? Math.round((t.epoch || 0) * 100 / t.epochs) : 0;
  document.getElementById("trBar").style.width = (t.running ? pct : (t.best_pt ? 100 : 0)) + "%";
  document.getElementById("trainMsg").textContent = (t.message || "待命").replace(/！/g, "");
  if (t.running && !trainTimer) {
    trainTimer = setInterval(async () => { const r = await fetch("/api/train/status"); if (r.ok) applyTrain(await r.json()); }, 1500);
  } else if (!t.running && trainTimer) { clearInterval(trainTimer); trainTimer = null; }
}
async function startTrain() {
  stopBurst();
  const r = await fetch("/api/train", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ epochs: 40 }) });
  const d = await r.json(); applyTrain(d.train || { message: "无法启动训练" });
}
function homeUrl() {
  try {
    const t = localStorage.getItem("masterpi_ui_theme");
    if (t === "hud_blur" || t === "workbench") return "/?theme=" + t;
  } catch (_) {}
  return "/";
}
async function deployBest() {
  await fetch("/pc/yolo/start", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  location.href = homeUrl();
}
window.addEventListener("pagereveal", e => {
  if (e.viewTransition) { e.viewTransition.ready.catch(() => {}); e.viewTransition.finished.catch(() => {}); }
});
function goHome() {
  const url = homeUrl();
  if ("onpagereveal" in window || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    location.href = url; return;
  }
  document.body.classList.add("nav-leaving");
  setTimeout(() => { location.href = url; }, 170);
}
document.addEventListener("keydown", ev => {
  if (ev.key === "1") setColor("red");
  else if (ev.key === "2") setColor("green");
  else if (ev.key === "3") setColor("blue");
  else if (ev.key === " ") { ev.preventDefault(); snapFrame(); }
  else if (ev.key === "Enter" && mode !== "live") saveCurrent();
  else if ((ev.key === "Delete" || ev.key === "Backspace") && mode !== "live") deleteSelected();
  else if (ev.key === "Escape") { if (mode !== "live") backToLive(); else goHome(); }
});
fetch("/api/samples").then(r => r.json()).then(applySummary);
</script>
</body>
</html>
"""
