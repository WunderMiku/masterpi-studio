"""Full-screen Optical HUD + Feathered Edge Blur + View Stack design system (Rhine Lab / Swiss OS)."""

from __future__ import annotations

from .standby_asset import STANDBY_BLUR_DATA_URI

CONSOLE_CSS = r"""
:root {
  --mist: #F0EDE6;
  --ink: #141414;
  --ink-soft: #2D2B27;
  --ink-muted: #4E4A44;
  --ink-faint: #7E7970;
  --rule: rgba(20, 20, 20, 0.13);
  --rule-strong: rgba(20, 20, 20, 0.28);
  --danger: #C83E2B;
  --ok: #2E7D4F;
  --accent: #B85D2B;
  --drawer-w: clamp(380px, 36vw, 504px);
  --cam-ar-w: 4;
  --cam-ar-h: 3;
  --ease-mech: cubic-bezier(0.16, 1, 0.3, 1);
  --font-sans: "Inter", "MiSans", "PingFang SC", "HarmonyOS Sans SC", "Noto Sans SC", -apple-system, BlinkMacSystemFont, sans-serif;
  --font-mono: "JetBrains Mono", "SF Mono", "Roboto Mono", ui-monospace, Menlo, monospace;
}

*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
html, body { width: 100%; height: 100%; overflow: hidden; }
body {
  font-family: var(--font-sans);
  background: var(--mist);
  color: var(--ink);
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}
.num { font-family: var(--font-mono); font-variant-numeric: tabular-nums lining-nums; }
.micro {
  font-family: var(--font-mono); font-size: 13.5px; font-weight: 600;
  letter-spacing: 0.105em; text-transform: uppercase; color: var(--ink-muted); line-height: 1.35;
}
.ico {
  width: 14px; height: 14px; stroke: currentColor; fill: none;
  stroke-width: 1.5; stroke-linecap: square; stroke-linejoin: miter; flex-shrink: 0;
}

/* =========================================================================
   L0: 100vw x 100vh Fullscreen Optical World (Live Feed + Warm Lab Standby)
   ========================================================================= */
.l0-world {
  position: fixed; inset: 0; z-index: 0; overflow: hidden;
  background: #E8E3DA;
}
.l0-standby {
  position: absolute; inset: 0; pointer-events: none;
  background: #E8E3DA center/cover no-repeat;
  background-image: __STANDBY_BLUR_BG__;
}
.l0-standby-orb { display: none; }
.l0-standby-grid {
  position: absolute; inset: 0;
  background-image:
    linear-gradient(to right, rgba(20, 20, 20, 0.045) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(20, 20, 20, 0.045) 1px, transparent 1px);
  background-size: 140px 140px;
}
.l0-reticle {
  position: absolute; left: 50%; top: 50%; width: 220px; height: 220px;
  transform: translate(-50%, -50%); pointer-events: none; opacity: 0.42;
}
.l0-reticle::before, .l0-reticle::after {
  content: ""; position: absolute; background: rgba(20, 20, 20, 0.35);
}
.l0-reticle::before { left: 50%; top: 0; width: 1px; height: 100%; }
.l0-reticle::after { top: 50%; left: 0; height: 1px; width: 100%; }
.l0-reticle-ring {
  position: absolute; inset: 46px; border: 1px solid rgba(20, 20, 20, 0.24);
}
.l0-standby-stamp {
  position: absolute; left: 50%; top: calc(50% + 128px); transform: translateX(-50%);
  font-family: var(--font-mono); font-size: 10px; letter-spacing: 0.22em;
  color: rgba(20, 20, 20, 0.44); white-space: nowrap;
}
.l0-world.has-stream .l0-standby { opacity: 1; }
.l0-world.has-stream .l0-standby-stamp,
.l0-world.has-stream .l0-reticle { opacity: 0; }
/* Centered aspect-locked precision Lab aperture stage (crisp 0px frame + L-brackets + ticks) */
.cam-stage {
  position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%);
  width: min(calc(100vw - 84px), calc((100vh - 168px) * var(--cam-ar-w) / var(--cam-ar-h)));
  height: min(calc(100vh - 168px), calc((100vw - 84px) * var(--cam-ar-h) / var(--cam-ar-w)));
  max-width: calc(100vw - 48px); max-height: calc(100vh - 128px);
  z-index: 1; pointer-events: none;
  border: 1px solid rgba(20, 20, 20, 0.24);
  background: rgba(240, 237, 230, 0.28);
  transition: left 600ms var(--ease-mech), top 600ms var(--ease-mech),
              width 600ms var(--ease-mech), height 600ms var(--ease-mech),
              transform 600ms var(--ease-mech);
}
/* 4 crisp charcoal corner registration brackets (floating 7px outside frame) */
.cam-stage::before {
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
/* 4 precision midpoint crosshair ticks along frame edges */
.cam-stage::after {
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
.optic-meta .om-live { display: inline-flex; align-items: center; gap: 5px; }
.cam-full {
  position: absolute; inset: 0; width: 100%; height: 100%;
  object-fit: contain; display: block; z-index: 1;
}
.cam-full.is-offline { opacity: 0; }
.l0-world.has-stream .cam-stage { background: rgba(20, 20, 20, 0.04); }

/* Crisp client-side vector HUD overlay locked 1:1 to .cam-stage; fades cleanly under open menu! */
.hud-svg {
  position: absolute; inset: 0; width: 100%; height: 100%; z-index: 2; pointer-events: none;
  transition: opacity 220ms var(--ease-mech);
}
body.panel-open .hud-svg { opacity: 0.08; }
.hud-svg text {
  font-family: var(--font-mono); font-variant-numeric: tabular-nums;
}

/* =========================================================================
   Clean Drafting Paper Scrims (zero menu blur / zero feathered mist)
   ========================================================================= */
.hud-fog-top,
.hud-fog-bottom,
.hud-fog-br,
.menu-blur-snap { display: none; }
.hud-edge-blur-right {
  position: fixed; top: 0; right: 0; bottom: 0; width: min(56vw, 560px);
  z-index: 20; pointer-events: none; opacity: 0;
  background: rgba(240, 237, 230, 0.96);
  transition: opacity 220ms var(--ease-mech), background 200ms var(--ease-mech);
}
body.panel-open .hud-edge-blur-right { opacity: 1; }

/* Wide desktop: keep precision Lab aperture plate clear of ALL corner HUD anchors */
@media (min-width: 1024px) {
  .cam-stage {
    --slot-w: calc(100vw - 520px);
    --slot-h: calc(100vh - 360px);
    left: calc(42px + var(--slot-w) / 2);
    top: calc(156px + var(--slot-h) / 2);
    width: min(var(--slot-w), calc(var(--slot-h) * var(--cam-ar-w) / var(--cam-ar-h)));
    height: min(var(--slot-h), calc(var(--slot-w) * var(--cam-ar-h) / var(--cam-ar-w)));
  }
  body.panel-open .hud-svg { opacity: 1; }
  body.panel-open .hud-bl { opacity: 1; }
  body.panel-open .hud-edge-blur-right {
    width: calc(var(--drawer-w) + 42px); min-width: 0;
    background: transparent;
  }
  body.panel-open .cam-stage {
    --slot-w: calc(100vw - var(--drawer-w) - 114px);
    --slot-h: calc(100vh - 360px);
    left: calc(42px + var(--slot-w) / 2);
    top: calc(156px + var(--slot-h) / 2);
    width: min(var(--slot-w), calc(var(--slot-h) * var(--cam-ar-w) / var(--cam-ar-h)));
    height: min(var(--slot-h), calc(var(--slot-w) * var(--cam-ar-h) / var(--cam-ar-w)));
  }
}

/* Transparent click-away backdrop covering the left clear optical field */
.hud-dismiss {
  position: fixed; inset: 0; z-index: 18; display: none; background: transparent;
}
body.panel-open .hud-dismiss { display: block; }
"""

CONSOLE_CSS += r"""
@keyframes hardBlink {
  0%, 49% { opacity: 1; }
  50%, 100% { opacity: 0.16; }
}
.sq { display: inline-block; width: 5px; height: 5px; background: currentColor; flex-shrink: 0; }
.sq.ok { background: var(--ok); }
.sq.off { background: var(--ink-faint); }
.sq.live { animation: hardBlink 1.1s steps(2, start) infinite; }
.sq.danger { background: #FFFFFF; animation: hardBlink 0.7s steps(2, start) infinite; }

/* =========================================================================
   Layer 0: 4-Corner Restrained HUD Anchors (90%+ pure screen)
   ========================================================================= */
.hud-tl {
  position: fixed; top: 32px; left: 42px; z-index: 30;
  display: flex; flex-direction: column; gap: 6px; pointer-events: none;
}
.hud-brand {
  display: inline-flex; align-items: center; gap: 13px;
  font-size: clamp(26px, 2.25vw, 35px); font-weight: 800; letter-spacing: 0.1em; line-height: 1; color: var(--ink);
}
.hud-sub {
  font-family: var(--font-mono); font-size: 14px; letter-spacing: 0.14em;
  color: var(--ink-muted); padding-left: 18px;
}

.hud-tr {
  position: fixed; top: 28px; right: 42px; z-index: 35;
  display: flex; align-items: center; gap: 28px;
}
.hud-sys-btn {
  border: none; background: transparent; padding: 8px 0; cursor: pointer;
  display: inline-flex; align-items: center; gap: 10px;
  font-family: var(--font-mono); font-size: 16px; font-weight: 700; letter-spacing: 0.07em;
  color: var(--ink); border-bottom: 1.5px solid transparent;
  transition: border-color 180ms var(--ease-mech), color 180ms var(--ease-mech);
}
.hud-sys-btn:hover { border-bottom-color: var(--ink); }
.hud-sys-btn.ok { color: var(--ok); }
.hud-batt {
  position: fixed; left: 60px; top: 95px; z-index: 30;
  border: none; background: transparent; padding: 4px 0; cursor: pointer;
  display: inline-flex; align-items: center; gap: 7px;
  font-family: var(--font-mono); font-size: 13px; font-weight: 700; letter-spacing: 0.08em;
  color: var(--ink-soft); white-space: nowrap;
  transition: color 180ms var(--ease-mech);
}
.hud-batt:focus-visible { outline: 1.5px solid var(--ink); outline-offset: 4px; }
.hud-batt .bu { font-size: 11px; font-weight: 600; color: var(--ink-muted); margin-left: -4px; }
.hud-batt.warn { color: var(--accent); }
.hud-batt.warn .bu { color: var(--accent); }
.hud-batt.low { color: var(--danger); }
.hud-batt.low .bu { color: var(--danger); }
.hud-batt:hover { color: var(--ink); }
.sq.warn { background: var(--accent); }
.sq.crit { background: var(--danger); animation: hardBlink 0.7s steps(2, start) infinite; }

.btn-estop {
  height: 52px; padding: 0 24px; border: none; border-radius: 0;
  background: var(--danger); color: #FFFFFF; cursor: pointer;
  display: inline-flex; align-items: center; gap: 11px;
  font-family: var(--font-mono); font-size: 15px; font-weight: 700; letter-spacing: 0.07em;
  transition: filter 160ms var(--ease-mech);
}
.btn-estop:hover { filter: brightness(0.9); }
.btn-estop.active { background: var(--ink); outline: 2px solid var(--danger); outline-offset: -2px; }

/* Bottom-left oversized floating telemetry (borderless, crisp contrast) */
.hud-bl {
  position: fixed; left: 42px; bottom: 34px; z-index: 15;
  display: flex; flex-direction: column; gap: 16px; max-width: calc(100vw - 520px);
  transition: opacity 220ms var(--ease-mech);
}
.tm-row { display: flex; align-items: flex-end; gap: clamp(26px, 3vw, 44px); flex-wrap: nowrap; }
.tm-stat { display: flex; flex-direction: column; gap: 8px; flex-shrink: 0; }
.tm-stat:last-child { flex: 1 1 auto; min-width: 0; flex-shrink: 1; }
.tm-stat .micro { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tm-val {
  font-family: var(--font-mono); font-size: clamp(46px, 4.6vw, 68px); font-weight: 700;
  letter-spacing: -0.03em; line-height: 0.94; color: var(--ink);
  display: inline-flex; align-items: baseline; gap: 8px; white-space: nowrap;
}
.tm-u { font-family: var(--font-mono); font-size: 16.5px; font-weight: 600; letter-spacing: 0.06em; color: var(--ink-muted); }
.tm-meta { display: inline-flex; align-items: center; gap: 9px; }
.swatch { display: inline-block; width: 12px; height: 12px; border: 1px solid rgba(20, 20, 20, 0.35); flex-shrink: 0; }
.hud-evt {
  font-family: var(--font-mono); font-size: 15px; letter-spacing: 0.04em; color: var(--ink-muted);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 740px;
}

/* Bottom-right restrained entry dock (clears RIGHT first, re-enters from off-edge after drawer exits) */
.hud-br {
  position: fixed; right: 42px; bottom: 34px; z-index: 15; width: min(432px, 30vw); min-width: 340px;
  display: flex; flex-direction: column; gap: 24px;
  transition: opacity 0ms linear 0ms;
}
body.panel-open .hud-br { opacity: 0; pointer-events: none; transition: opacity 0ms linear 260ms; }
.hud-br .dock-item {
  opacity: 1; transform: translateX(0);
  transition: padding-left 180ms var(--ease-mech) 0ms, border-color 180ms var(--ease-mech) 0ms,
              opacity 380ms var(--ease-mech), transform 400ms var(--ease-mech);
}
.hud-br .dock-item:nth-child(1) { transition-delay: 0ms, 0ms, 210ms, 210ms; }
.hud-br .dock-item:nth-child(2) { transition-delay: 0ms, 0ms, 250ms, 250ms; }
.hud-br .dock-item:nth-child(3) { transition-delay: 0ms, 0ms, 290ms, 290ms; }
.hud-br .dock-item:nth-child(4) { transition-delay: 0ms, 0ms, 330ms, 330ms; }
.hud-br .cta-bar {
  opacity: 1; transform: translateY(0);
  transition: opacity 400ms var(--ease-mech) 375ms, transform 440ms var(--ease-mech) 375ms;
}
body.panel-open .hud-br .dock-item {
  opacity: 0; transform: translateX(64px);
  transition: padding-left 180ms var(--ease-mech) 0ms, border-color 180ms var(--ease-mech) 0ms,
              opacity 145ms cubic-bezier(0.4, 0, 1, 1), transform 155ms cubic-bezier(0.4, 0, 1, 1);
}
body.panel-open .hud-br .cta-bar {
  opacity: 0; transform: translateY(42px);
  transition: opacity 145ms cubic-bezier(0.4, 0, 1, 1), transform 155ms cubic-bezier(0.4, 0, 1, 1);
}
body.panel-open .hud-br .dock-item:nth-child(1) { transition-delay: 0ms, 0ms, 0ms, 0ms; }
body.panel-open .hud-br .dock-item:nth-child(2) { transition-delay: 0ms, 0ms, 22ms, 22ms; }
body.panel-open .hud-br .dock-item:nth-child(3) { transition-delay: 0ms, 0ms, 44ms, 44ms; }
body.panel-open .hud-br .dock-item:nth-child(4) { transition-delay: 0ms, 0ms, 66ms, 66ms; }
body.panel-open .hud-br .cta-bar { transition-delay: 88ms, 88ms; }

.dock-nav { display: flex; flex-direction: column; }
.dock-item {
  width: 100%; padding: 16px 0; border: none; border-bottom: 1px solid var(--rule);
  background: transparent; color: var(--ink); cursor: pointer;
  display: flex; align-items: baseline; justify-content: space-between; gap: 12px;
  font-family: inherit; font-size: 21px; font-weight: 600;
  transition: padding-left 180ms var(--ease-mech), border-color 180ms var(--ease-mech);
}
.dock-item:first-child { border-top: 1px solid var(--rule); }
.dock-item .d-left { display: inline-flex; align-items: baseline; gap: 18px; }
.dock-item .d-idx { font-family: var(--font-mono); font-size: 15px; color: var(--ink-muted); letter-spacing: 0.08em; }
.dock-item .d-arr { font-family: var(--font-mono); font-size: 18px; color: var(--ink-muted); transition: transform 180ms var(--ease-mech), color 180ms var(--ease-mech); }
.dock-item:hover { padding-left: 6px; border-bottom-color: var(--ink); }
.dock-item:hover .d-arr { transform: translateX(5px); color: var(--ink); }

/* Signature Rhine Lab Charcoal Primary CTA Bar (mechanical wipe) */
.cta-bar {
  position: relative; width: 100%; height: 68px; padding: 0 26px; overflow: hidden;
  border: none; border-radius: 0; background: var(--ink); color: #F4F1EA; cursor: pointer;
  display: flex; align-items: center; justify-content: space-between;
  font-family: inherit; font-size: 19px; font-weight: 700;
}
.cta-bar::before {
  content: ""; position: absolute; inset: 0; background: var(--accent);
  transform: scaleX(0); transform-origin: left center;
  transition: transform 280ms var(--ease-mech); z-index: 0;
}
.cta-bar:hover::before { transform: scaleX(1); }
.cta-bar > span { position: relative; z-index: 1; display: inline-flex; align-items: center; gap: 8px; }
.cta-bar .en { font-family: var(--font-mono); font-size: 14px; letter-spacing: 0.09em; }
.cta-bar .arr { display: inline-block; transition: transform 220ms var(--ease-mech); }
.cta-bar:hover .arr { transform: translateX(6px); }

/* =========================================================================
   Right-Side Minimalist Vinyl Turntable (shown only when blank area > threshold)
   ========================================================================= */
.vinyl-dock {
  position: fixed; right: 42px; width: var(--dock-w, min(432px, 30vw));
  top: 108px; bottom: 404px; z-index: 22; pointer-events: none;
  display: flex; flex-direction: column; justify-content: center; gap: 18px;
  opacity: 0; transform: translateX(64px);
  transition: opacity 150ms cubic-bezier(0.4, 0, 1, 1) 0ms,
              transform 165ms cubic-bezier(0.4, 0, 1, 1) 0ms;
}
.vinyl-top {
  display: flex; align-items: center; gap: clamp(18px, 1.8vw, 26px); flex-shrink: 0;
}
/* Edge-faded Rhine Lab synced lyrics viewport beneath vinyl disc */
.vinyl-lyrics {
  position: relative; width: 100%; height: clamp(106px, 17vh, 178px);
  overflow: hidden; border-top: 1px solid var(--rule); padding-top: 4px;
  -webkit-mask-image: linear-gradient(to bottom, transparent 0%, black 22%, black 76%, transparent 100%);
  mask-image: linear-gradient(to bottom, transparent 0%, black 22%, black 76%, transparent 100%);
  display: none;
}
body.vinyl-has-lyrics .vinyl-lyrics { display: block; }
.lyr-track {
  position: relative; width: 100%; will-change: transform;
  transition: transform 560ms var(--ease-mech);
}
.lyr-line {
  position: relative; padding: 6px 4px 6px 14px;
  font-size: 14px; font-weight: 500; line-height: 1.4; color: var(--ink-muted);
  opacity: 0.16; transform: scale(0.96); transform-origin: left center;
  transition: opacity 420ms var(--ease-mech), transform 460ms var(--ease-mech), color 320ms var(--ease-mech);
}
.lyr-line::before {
  content: ""; position: absolute; left: 0; top: 9px; bottom: 9px; width: 2px;
  background: var(--ink); transform: scaleY(0); transform-origin: center;
  transition: transform 340ms var(--ease-mech);
}
.lyr-line.near-1 { opacity: 0.52; transform: scale(0.98); }
.lyr-line.near-2 { opacity: 0.25; }
.lyr-line.active {
  opacity: 1; color: var(--ink); font-size: 15.5px; font-weight: 700; transform: scale(1);
}
.lyr-line.active::before { transform: scaleY(1); }
.lyr-trans {
  display: block; margin-top: 2px; font-size: 11.5px; font-weight: 400; color: var(--ink-muted);
}
.lyr-empty {
  position: absolute; inset: 0; display: flex; flex-direction: column;
  align-items: center; justify-content: center; gap: 6px; text-align: center;
  font-family: var(--font-mono); font-size: 10.5px; letter-spacing: 0.11em; color: var(--ink-muted);
}
.lyr-empty .sub { font-family: var(--font-sans); font-size: 12px; letter-spacing: 0; color: var(--ink-faint); }
/* Hairline per-song lyric timing offset control (pointer-events only on this row) */
.lyr-offset-row {
  display: none; align-items: center; justify-content: space-between; gap: 10px;
  padding-top: 6px; margin-top: -10px; border-top: 1px solid var(--rule);
  pointer-events: auto; opacity: 0.76; transition: opacity 180ms var(--ease-mech);
}
.lyr-offset-row:hover { opacity: 1; }
body.vinyl-has-lyrics .lyr-offset-row.has-lrc { display: flex; }
.lyr-off-lbl {
  font-family: var(--font-mono); font-size: 9.5px; font-weight: 700;
  letter-spacing: 0.12em; color: var(--ink-muted); white-space: nowrap;
}
.lyr-off-btns { display: inline-flex; align-items: center; gap: 6px; }
.lyr-off-btn, .lyr-off-val {
  border: none; border-bottom: 1px solid transparent; background: transparent;
  padding: 2px 4px; cursor: pointer; font-family: var(--font-mono); font-size: 10.5px;
  font-weight: 600; letter-spacing: 0.04em; color: var(--ink-muted);
  transition: color 140ms var(--ease-mech), border-color 140ms var(--ease-mech);
}
.lyr-off-btn:hover { color: var(--ink); border-bottom-color: var(--ink); }
.lyr-off-val { min-width: 44px; text-align: center; color: var(--ink); }
.lyr-off-val.nonzero { border-bottom-color: var(--ink); font-weight: 700; }
.lyr-off-val:hover { border-bottom-color: var(--ink); }
/* L2: 06 Metadata, Cover & Lyrics Search View */
.meta-search-row { display: flex; align-items: stretch; gap: 10px; }
.meta-links { display: flex; flex-wrap: wrap; gap: 16px; padding-bottom: 10px; border-bottom: 1px solid var(--rule); }
.meta-links a {
  font-family: var(--font-mono); font-size: 11px; font-weight: 600; letter-spacing: 0.06em;
  color: var(--ink-muted); text-decoration: none; border-bottom: 1px solid var(--rule-strong); padding-bottom: 2px;
}
.meta-links a:hover { color: var(--ink); border-bottom-color: var(--ink); }
.meta-sec { display: flex; flex-direction: column; gap: 8px; }
.meta-list { display: flex; flex-direction: column; max-height: 122px; overflow-y: auto; scrollbar-width: thin; }
#view-meta { gap: 12px; }
.meta-hit {
  display: flex; align-items: center; gap: 10px; padding: 8px 4px; width: 100%;
  border: none; border-bottom: 1px solid var(--rule); border-left: 3px solid transparent;
  background: transparent; text-align: left; cursor: pointer; font-family: inherit;
  transition: background 140ms var(--ease-mech), border-color 140ms var(--ease-mech);
}
.meta-hit:hover { background: rgba(20, 20, 20, 0.04); }
.meta-hit.sel { border-left-color: var(--ink); background: rgba(20, 20, 20, 0.05); }
.meta-cov { width: 42px; height: 42px; object-fit: cover; flex-shrink: 0; border: 1px solid var(--rule-strong); }
.meta-info { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.meta-t { font-size: 13px; font-weight: 700; color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.meta-s { font-family: var(--font-mono); font-size: 10.5px; color: var(--ink-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.meta-tag { font-family: var(--font-mono); font-size: 9.5px; font-weight: 700; letter-spacing: 0.08em; padding: 2px 5px; border: 1px solid var(--rule-strong); color: var(--ink-muted); flex-shrink: 0; }
.meta-tag.synced { color: var(--ok); border-color: var(--ok); }
.meta-bundle {
  display: flex; flex-direction: column; gap: 10px; padding-top: 12px;
  border-top: 1.5px solid var(--ink); margin-top: auto;
}
.meta-chk-row {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  padding: 6px 0; border-bottom: 1px solid var(--rule); font-size: 12.5px;
}
.meta-chk-row.is-disabled { opacity: 0.44; }
.meta-chk-lbl { display: inline-flex; align-items: center; gap: 8px; flex: 1; min-width: 0; cursor: pointer; font-weight: 600; }
.meta-chk-row.is-disabled .meta-chk-lbl { cursor: not-allowed; }
.meta-chk-lbl input[type="checkbox"] { width: 15px; height: 15px; accent-color: var(--ink); flex-shrink: 0; }
.meta-chk-sub { font-family: var(--font-mono); font-size: 10px; color: var(--ink-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 145px; }
.meta-pick-btn {
  border: none; border-bottom: 1px solid var(--ink); background: transparent;
  font-family: var(--font-mono); font-size: 10.5px; font-weight: 700; color: var(--ink);
  cursor: pointer; white-space: nowrap; padding: 2px 0; flex-shrink: 0;
}
.meta-pick-btn:hover { color: var(--accent); border-bottom-color: var(--accent); }
.meta-summary { font-family: var(--font-mono); font-size: 10.5px; color: var(--ink-muted); line-height: 1.45; }
.vinyl-label { overflow: hidden; }
.vinyl-label.has-cover { border: 1.5px solid rgba(244, 241, 234, 0.78); }
.vinyl-label.has-cover .vinyl-code { display: none; }
.vinyl-label.has-cover .vinyl-hole {
  position: relative; z-index: 2; width: 7px; height: 7px;
  background: var(--mist); border: 1.5px solid rgba(20, 20, 20, 0.55);
}
.vinyl-cover-img {
  position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover;
  opacity: 1; z-index: 1; display: none; border-radius: 50%;
}
.vinyl-label.has-cover .vinyl-cover-img { display: block; }
/* Concentric Rhine-Lab outer cube-color ring & subtle optical aura */
.vinyl-ring, .vinyl-ring-ticks {
  position: absolute; border-radius: 50%; pointer-events: none;
  transition: border-color 460ms var(--ease-mech), box-shadow 460ms var(--ease-mech), opacity 380ms var(--ease-mech);
}
.vinyl-ring {
  inset: -7px;
  border: 2px solid rgba(var(--vinyl-rgb, 20, 20, 20), 0.22);
  box-shadow: 0 0 0 1px rgba(var(--vinyl-rgb, 20, 20, 20), 0.08);
}
.vinyl-dock.has-color .vinyl-ring {
  border-color: rgba(var(--vinyl-rgb, 20, 20, 20), 0.85);
  box-shadow:
    0 0 0 1px rgba(var(--vinyl-rgb, 20, 20, 20), 0.22),
    0 0 18px 2px rgba(var(--vinyl-rgb, 20, 20, 20), 0.30),
    inset 0 0 10px rgba(var(--vinyl-rgb, 20, 20, 20), 0.14);
}
.vinyl-ring-ticks {
  inset: -13px;
  border: 1px dashed rgba(var(--vinyl-rgb, 20, 20, 20), 0.0);
  animation: vinylSpin 28s linear infinite reverse;
  animation-play-state: paused;
}
.vinyl-dock.has-color .vinyl-ring-ticks {
  border-color: rgba(var(--vinyl-rgb, 20, 20, 20), 0.42);
}
.vinyl-dock.has-color.is-playing .vinyl-ring-ticks { animation-play-state: running; }
/* Compact LRC attach pill on slot cards */
.slot-card-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 2px; }
.slot-lrc-btn {
  border: none; border-bottom: 1px solid var(--rule-strong); background: transparent;
  padding: 2px 0; cursor: pointer; font-family: var(--font-mono); font-size: 9.5px;
  font-weight: 700; letter-spacing: 0.08em; color: var(--ink-muted); white-space: nowrap; flex-shrink: 0;
}
.slot-lrc-btn:hover { color: var(--ink); border-bottom-color: var(--ink); }
.slot-lrc-btn.has-lrc { color: var(--ok); border-bottom-color: var(--ok); }
body.vinyl-wide:not(.panel-open) .vinyl-dock {
  opacity: 1; transform: translateX(0);
  transition: opacity 420ms var(--ease-mech) 240ms,
              transform 480ms var(--ease-mech) 240ms;
}
.vinyl-disc-wrap {
  position: relative; flex-shrink: 0; margin: 6px 8px 6px 10px;
  width: clamp(128px, 10.6vw, 156px); height: clamp(128px, 10.6vw, 156px);
}
.vinyl-disc {
  position: relative; width: 100%; height: 100%; border-radius: 50%;
  background:
    repeating-radial-gradient(circle at 50% 50%,
      rgba(255, 255, 255, 0.045) 0 1px,
      rgba(0, 0, 0, 0) 1px 4px),
    radial-gradient(circle at 50% 50%, #1F1E1B 0%, #141413 58%, #0E0E0D 100%);
  border: 1px solid rgba(20, 20, 20, 0.35);
  box-shadow: inset 0 0 0 2px rgba(255, 255, 255, 0.04);
  display: flex; align-items: center; justify-content: center;
  animation: vinylSpin 14s linear infinite;
  animation-play-state: paused;
}
.vinyl-dock.is-playing .vinyl-disc { animation-play-state: running; }
.vinyl-sheen {
  position: absolute; inset: 0; border-radius: 50%; pointer-events: none;
  background: conic-gradient(from 0deg,
    transparent 0deg, rgba(244, 241, 234, 0.11) 34deg, transparent 74deg,
    transparent 180deg, rgba(244, 241, 234, 0.08) 216deg, transparent 256deg, transparent 360deg);
}
.vinyl-label {
  position: relative; z-index: 2; width: 44%; height: 44%; border-radius: 50%;
  background: #ECE7DE; color: var(--ink);
  border: 1px solid rgba(20, 20, 20, 0.16);
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 3px;
  transition: background-color 420ms var(--ease-mech), color 280ms var(--ease-mech);
}
.vinyl-code {
  font-size: clamp(10px, 0.85vw, 12px); font-weight: 700; letter-spacing: 0.08em; line-height: 1;
}
.vinyl-hole {
  width: 6px; height: 6px; border-radius: 50%;
  background: var(--mist); border: 1px solid rgba(20, 20, 20, 0.3);
}
/* Minimalist geometric hairline tonearm */
.vinyl-arm {
  position: absolute; top: 2px; right: 2px; width: 12px; height: 62%;
  transform-origin: 6px 6px; transform: rotate(-12deg);
  transition: transform 520ms var(--ease-mech);
}
.vinyl-dock.is-playing .vinyl-arm { transform: rotate(21deg); }
.arm-pivot {
  position: absolute; top: 0; left: 0; width: 11px; height: 11px;
  background: var(--mist); border: 1.5px solid var(--ink);
}
.arm-rod {
  position: absolute; top: 10px; left: 4.5px; width: 1.5px; height: calc(100% - 14px);
  background: var(--ink);
}
.arm-rod::after {
  content: ""; position: absolute; left: -2.25px; bottom: -2px;
  width: 6px; height: 10px; background: var(--ink);
}
.vinyl-meta {
  flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 8px;
}
.vinyl-meta.swap { animation: vinylSwap 360ms var(--ease-mech) both; }
.vinyl-kicker {
  display: inline-flex; align-items: center; gap: 7px;
  font-family: var(--font-mono); font-size: 10px; font-weight: 700;
  letter-spacing: 0.13em; color: var(--ink-muted); white-space: nowrap;
}
.vinyl-title {
  font-size: clamp(16px, 1.28vw, 20px); font-weight: 800; letter-spacing: -0.02em;
  line-height: 1.24; color: var(--ink);
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
  overflow: hidden; word-break: break-word;
}
.vinyl-artist {
  font-size: clamp(12px, 0.95vw, 13.5px); font-weight: 500; color: var(--ink-muted);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
/* Strictly decorative non-interactive hairline progress bar */
.vinyl-prog {
  position: relative; width: 100%; height: 2px; margin-top: 6px;
  background: rgba(20, 20, 20, 0.14); overflow: hidden; pointer-events: none;
}
.vinyl-prog-fill {
  height: 100%; width: 0%; background: var(--ink);
  transition: width 260ms linear;
}
.vinyl-dock.is-synth.is-playing .vinyl-prog-fill {
  width: 34%; animation: vinylSynthSweep 4.8s ease-in-out infinite;
}
.vinyl-time {
  display: flex; justify-content: space-between; align-items: center;
  font-size: 10.5px; letter-spacing: 0.08em; color: var(--ink-muted);
}
@keyframes vinylSpin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
@keyframes vinylSwap { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: translateY(0); } }
@keyframes vinylSynthSweep {
  0% { transform: translateX(-100%); }
  50% { transform: translateX(195%); }
  100% { transform: translateX(-100%); }
}
.vinyl-dock { view-transition-name: vinyl-dock; }
::view-transition-group(vinyl-dock) { z-index: 12; }
::view-transition-old(vinyl-dock) { animation: 210ms cubic-bezier(0.4, 0, 1, 1) 25ms both vtOutRight; }
::view-transition-new(vinyl-dock) { animation: 480ms cubic-bezier(0.16, 1, 0.3, 1) 345ms both vtInRight; }
.grasp-bar {
  width: 100%; height: 50px; padding: 0 22px; border: 1.5px solid var(--ink); border-radius: 0;
  background: transparent; color: var(--ink); cursor: pointer;
  display: flex; align-items: center; justify-content: space-between;
  font-family: inherit; font-size: 16px; font-weight: 700;
  transition: background 180ms var(--ease-mech), color 180ms var(--ease-mech), border-color 180ms var(--ease-mech);
}
.grasp-bar .en { font-family: var(--font-mono); font-size: 12px; letter-spacing: 0.08em; }
.grasp-bar:hover { background: var(--ink); color: #F4F1EA; }
.grasp-bar.active { background: var(--accent); border-color: var(--accent); color: #FFFFFF; }
.grasp-bar.done { background: var(--ok); border-color: var(--ok); color: #FFFFFF; }
.track-ctas { margin-top: auto; display: flex; flex-direction: column; gap: 10px; }
.srv-foot {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding-top: 12px; border-top: 1px solid var(--rule);
}
.srv-hint { font-family: var(--font-mono); font-size: 11px; color: var(--ink-muted); letter-spacing: 0.04em; }
"""

CONSOLE_CSS += r"""
/* =========================================================================
   Layer 1 & Layer 2: Right Feathered View Stack (NO borders, NO card boxes)
   ========================================================================= */
/* Keep parent drawer container visible immediately so EVERY child block visibly cascades in & out! */
.hud-stage-right {
  position: fixed; top: 102px; right: 42px; bottom: 34px; width: var(--drawer-w); z-index: 30;
  pointer-events: none; overflow: hidden;
  visibility: hidden; transition: visibility 0s linear 320ms;
}
body.panel-open .hud-stage-right {
  visibility: visible; pointer-events: auto; transition: visibility 0s linear 0ms;
}

.view-stack { position: relative; width: 100%; height: 100%; }
.view {
  position: absolute; inset: 0; display: flex; flex-direction: column; gap: 22px;
  overflow-y: auto; overflow-x: hidden; scrollbar-width: none; padding: 4px 2px 16px;
  opacity: 1; pointer-events: none; visibility: hidden;
  transition: visibility 0s linear 290ms;
}
#view-track { padding-bottom: 0; gap: 14px; }
#view-track .v-head { gap: 6px; padding-bottom: 10px; }
#view-track .opt-grp { gap: 7px; padding-bottom: 12px; }
#view-track .opt-choice { font-size: 16px; padding: 4px 0; }
.opt-pair { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }
.opt-pair .opt-grp { border-bottom: none; padding-bottom: 0; }
.opt-pair .opt-bar { gap: 4px 14px; }
@media (max-width: 440px) { .opt-pair { grid-template-columns: 1fr; gap: 12px; } }
.view::-webkit-scrollbar { display: none; }
.view.active { pointer-events: auto; visibility: visible; transition: visibility 0s linear 0ms; }
.view.behind { pointer-events: none; visibility: hidden; transition: visibility 0s linear 260ms; }

/* Bidirectional per-block top->bottom cascade (NEVER hidden behind a faded parent!) */
.view > *,
.view .dir-row,
.view .motor-item,
.view .srv-list > div,
.view .slot-card {
  opacity: 0; transform: translateX(54px);
  transition: opacity 155ms cubic-bezier(0.4, 0, 1, 1), transform 170ms cubic-bezier(0.4, 0, 1, 1);
}
.view.behind > *,
.view.behind .dir-row,
.view.behind .motor-item,
.view.behind .srv-list > div,
.view.behind .slot-card { transform: translateX(-44px); }
body.panel-open .view.active > *,
body.panel-open .view.active .dir-row,
body.panel-open .view.active .motor-item,
body.panel-open .view.active .srv-list > div,
body.panel-open .view.active .slot-card {
  opacity: 1; transform: translateX(0);
  transition: opacity 380ms var(--ease-mech), transform 420ms var(--ease-mech);
}
/* Close / exit peel delays (top->bottom crisp exit) */
.view > *:nth-child(1), .view .dir-row:nth-child(1), .view .motor-item:nth-child(1), .view .srv-list > div:nth-child(1), .view .slot-card:nth-child(1) { transition-delay: 0ms; }
.view > *:nth-child(2), .view .dir-row:nth-child(2), .view .motor-item:nth-child(2), .view .srv-list > div:nth-child(2), .view .slot-card:nth-child(2) { transition-delay: 24ms; }
.view > *:nth-child(3), .view .dir-row:nth-child(3), .view .motor-item:nth-child(3), .view .srv-list > div:nth-child(3), .view .slot-card:nth-child(3) { transition-delay: 48ms; }
.view > *:nth-child(4), .view .dir-row:nth-child(4), .view .motor-item:nth-child(4), .view .srv-list > div:nth-child(4), .view .slot-card:nth-child(4) { transition-delay: 72ms; }
.view > *:nth-child(5), .view .dir-row:nth-child(5), .view .motor-item:nth-child(5), .view .slot-card:nth-child(5) { transition-delay: 96ms; }
.view > *:nth-child(6), .view .dir-row:nth-child(6), .view .motor-item:nth-child(6), .view .slot-card:nth-child(6) { transition-delay: 120ms; }
.view > *:nth-child(7), .view .dir-row:nth-child(7), .view .motor-item:nth-child(7), .view .slot-card:nth-child(7), #view-audio > .opt-grp { transition-delay: 144ms; }
.view > *:nth-child(8) { transition-delay: 168ms; }
.view > *:nth-child(9) { transition-delay: 192ms; }
/* Don't hide container divs whose inner list rows cascade individually */
.view > .dir-list, .view > .motor-list, .view > .srv-list, .view > .slot-grid { opacity: 1 !important; transform: none !important; transition: none !important; }
/* Open / enter cascade delays (short 50ms gap after dock exits, then brisk top->bottom wave!) */
body.panel-open .view.active > *:nth-child(1) { transition-delay: 165ms; }
body.panel-open .view.active > *:nth-child(2) { transition-delay: 225ms; }
body.panel-open .view.active > *:nth-child(3) { transition-delay: 285ms; }
body.panel-open .view.active > *:nth-child(4) { transition-delay: 345ms; }
body.panel-open .view.active > *:nth-child(5) { transition-delay: 405ms; }
body.panel-open .view.active > *:nth-child(6) { transition-delay: 465ms; }
body.panel-open .view.active > *:nth-child(7) { transition-delay: 525ms; }
body.panel-open .view.active > *:nth-child(8) { transition-delay: 585ms; }
body.panel-open .view.active > *:nth-child(9) { transition-delay: 645ms; }
body.panel-open .view.active .dir-row:nth-child(1), body.panel-open .view.active .motor-item:nth-child(1), body.panel-open .view.active .srv-list > div:nth-child(1), body.panel-open .view.active .slot-card:nth-child(1) { transition-delay: 220ms; }
body.panel-open .view.active .dir-row:nth-child(2), body.panel-open .view.active .motor-item:nth-child(2), body.panel-open .view.active .srv-list > div:nth-child(2), body.panel-open .view.active .slot-card:nth-child(2) { transition-delay: 268ms; }
body.panel-open .view.active .dir-row:nth-child(3), body.panel-open .view.active .motor-item:nth-child(3), body.panel-open .view.active .srv-list > div:nth-child(3), body.panel-open .view.active .slot-card:nth-child(3) { transition-delay: 316ms; }
body.panel-open .view.active .dir-row:nth-child(4), body.panel-open .view.active .motor-item:nth-child(4), body.panel-open .view.active .srv-list > div:nth-child(4), body.panel-open .view.active .slot-card:nth-child(4) { transition-delay: 364ms; }
body.panel-open .view.active .dir-row:nth-child(5), body.panel-open .view.active .motor-item:nth-child(5), body.panel-open .view.active .slot-card:nth-child(5) { transition-delay: 412ms; }
body.panel-open .view.active .dir-row:nth-child(6), body.panel-open .view.active .motor-item:nth-child(6), body.panel-open .view.active .slot-card:nth-child(6) { transition-delay: 460ms; }
body.panel-open .view.active .dir-row:nth-child(7), body.panel-open .view.active .motor-item:nth-child(7), body.panel-open .view.active .slot-card:nth-child(7), body.panel-open #view-audio.active > .opt-grp { transition-delay: 508ms; }

/* View Header & Breadcrumb */
.v-head {
  display: flex; flex-direction: column; gap: 8px;
  padding-bottom: 14px; border-bottom: 1.5px solid var(--ink);
}
.v-crumb {
  align-self: flex-start; border: none; border-bottom: 1px solid rgba(20, 20, 20, 0.22);
  background: transparent; padding: 8px 14px 8px 0; min-height: 38px; cursor: pointer;
  display: inline-flex; align-items: center; gap: 8px;
  font-family: var(--font-mono); font-size: 13.5px; font-weight: 700;
  letter-spacing: 0.08em; color: var(--ink-soft);
  transition: color 160ms var(--ease-mech), border-color 160ms var(--ease-mech), transform 160ms var(--ease-mech);
}
.v-crumb:hover { color: var(--ink); border-bottom-color: var(--ink); transform: translateX(-3px); }
.v-title-row { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; }
.v-title { font-size: 28px; font-weight: 800; letter-spacing: -0.02em; line-height: 1.1; }
.v-idx { font-family: var(--font-mono); font-size: 38px; font-weight: 700; letter-spacing: -0.04em; color: rgba(20, 20, 20, 0.22); line-height: 1; }

/* Borderless Swiss Option Rows (NO 1px small box borders!) */
.opt-grp { display: flex; flex-direction: column; gap: 10px; padding-bottom: 16px; border-bottom: 1px solid var(--rule); }
.opt-grp:last-of-type { border-bottom: none; }
.opt-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
.opt-bar { display: flex; flex-wrap: wrap; gap: 6px 18px; }
.opt-choice {
  position: relative; border: none; background: transparent; padding: 6px 0; cursor: pointer;
  display: inline-flex; align-items: center; gap: 7px;
  font-family: inherit; font-size: 17px; font-weight: 500; color: var(--ink-muted);
  transition: color 160ms var(--ease-mech);
}
.opt-choice:hover { color: var(--ink); }
.opt-choice.active { color: var(--ink); font-weight: 700; }
.opt-choice.active::after {
  content: ""; position: absolute; left: 0; right: 0; bottom: 0; border-bottom: 2px solid var(--ink);
}
.opt-choice:disabled { opacity: 0.3; cursor: not-allowed; pointer-events: none; }
.cdot { display: inline-block; width: 7px; height: 7px; flex-shrink: 0; }
.cdot.all {
  width: 12px; height: 7px;
  background: linear-gradient(to right, #C83E2B 0 33.33%, #2E7D4F 33.33% 66.66%, #2F5D8A 66.66% 100%);
}
.cdot.red { background: #C83E2B; }
.cdot.green { background: #2E7D4F; }
.cdot.blue { background: #2F5D8A; }

/* Borderless Vernier Caliper Servos (compact 5-axis + dual pose presets fit 1440x900) */
#view-servo { gap: 12px; padding-bottom: 4px; }
#view-servo .v-head { gap: 5px; padding-bottom: 10px; }
.srv-list { display: flex; flex-direction: column; gap: 10px; }
.srv-top { display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 2px; }
.srv-name { font-size: 12.5px; font-weight: 600; color: var(--ink-soft); }
.srv-val { font-family: var(--font-mono); font-size: 21px; font-weight: 700; letter-spacing: -0.03em; line-height: 1; }
.srv-ctrl { display: grid; grid-template-columns: 26px 1fr 26px; gap: 8px; align-items: center; }
.pose-presets {
  display: flex; flex-direction: column; gap: 8px;
  padding-top: 10px; border-top: 1px solid var(--rule); margin-top: auto;
}
.pose-row {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  padding: 6px 0; border-bottom: 1px solid rgba(20, 20, 20, 0.08);
}
.pose-row:last-child { border-bottom: none; padding-bottom: 0; }
.pose-meta { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.pose-title { font-size: 14px; font-weight: 700; color: var(--ink); line-height: 1.2; }
.pose-val { font-size: 12px; color: var(--ink-muted); letter-spacing: 0.02em; }
.pose-btns { display: inline-flex; align-items: center; gap: 10px; flex-shrink: 0; }
.txt-action.strong { color: var(--ink); font-weight: 700; border-bottom: 1.5px solid var(--ink); padding-bottom: 1px; }
.nudge-btn {
  width: 28px; height: 28px; border: none; background: transparent; color: var(--ink-muted);
  font-family: var(--font-mono); font-size: 18px; line-height: 1; cursor: pointer;
  display: inline-flex; align-items: center; justify-content: center;
  transition: color 140ms var(--ease-mech), background 140ms var(--ease-mech);
}
.nudge-btn:hover { color: #F4F1EA; background: var(--ink); }
input[type=range].caliper {
  -webkit-appearance: none; appearance: none; width: 100%; height: 28px; margin: 0; padding: 0;
  border: 0; background: transparent; cursor: ew-resize;
}
input[type=range].caliper:focus-visible { outline: 2px solid var(--ink); outline-offset: 4px; }
input[type=range].caliper::-webkit-slider-runnable-track {
  height: 28px; border: 0; border-bottom: 2px solid var(--ink);
  background-image:
    repeating-linear-gradient(to right, rgba(20, 20, 20, 0.45) 0 1px, transparent 1px 10%),
    repeating-linear-gradient(to right, rgba(20, 20, 20, 0.16) 0 1px, transparent 1px 2.5%);
  background-size: 100% 13px, 100% 7px; background-position: left bottom; background-repeat: no-repeat;
}
input[type=range].caliper::-webkit-slider-thumb {
  -webkit-appearance: none; appearance: none; width: 8px; height: 24px; margin-top: 2px;
  background: var(--ink); border: 0;
}
input[type=range].caliper::-moz-range-track {
  height: 28px; border: 0; border-bottom: 2px solid var(--ink);
  background-image:
    repeating-linear-gradient(to right, rgba(20, 20, 20, 0.45) 0 1px, transparent 1px 10%),
    repeating-linear-gradient(to right, rgba(20, 20, 20, 0.16) 0 1px, transparent 1px 2.5%);
  background-size: 100% 13px, 100% 7px; background-position: left bottom; background-repeat: no-repeat;
}
input[type=range].caliper::-moz-range-thumb { width: 8px; height: 24px; background: var(--ink); border: 0; }
"""

CONSOLE_CSS += r"""
/* L1 Directory List Rows (borderless, only 1px bottom hairline) */
.dir-list { display: flex; flex-direction: column; }
.dir-row {
  width: 100%; padding: 16px 0; border: none; border-bottom: 1px solid var(--rule);
  background: transparent; color: var(--ink); cursor: pointer; text-align: left;
  display: flex; align-items: center; justify-content: space-between; gap: 14px;
  font-family: inherit; transition: padding-left 180ms var(--ease-mech), border-color 180ms var(--ease-mech);
}
.dir-row:hover { padding-left: 6px; border-bottom-color: var(--ink); }
.dir-main { display: flex; align-items: baseline; gap: 12px; min-width: 0; }
.dir-num { font-family: var(--font-mono); font-size: 11px; color: var(--ink-muted); letter-spacing: 0.08em; flex-shrink: 0; }
.dir-text { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.dir-title { font-size: 17.5px; font-weight: 700; line-height: 1.25; }
.dir-sub { font-size: 13.5px; color: var(--ink-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.dir-right { display: inline-flex; align-items: center; gap: 8px; flex-shrink: 0; font-family: var(--font-mono); font-size: 11px; color: var(--ink-muted); }
.dir-row.on .dir-right { color: var(--ok); font-weight: 700; }
.dir-row.on .dir-num { color: var(--accent); font-weight: 700; }

/* L2 Motor Synth: 48px Hero Code + Borderless Single-Column Track List */
.motor-hero {
  display: flex; align-items: flex-end; justify-content: space-between; gap: 12px;
  padding: 6px 0 14px; border-bottom: 1px solid var(--rule);
}
.motor-code-xl { font-family: var(--font-mono); font-size: 48px; font-weight: 700; letter-spacing: -0.04em; line-height: 0.9; }
.motor-meta { display: flex; flex-direction: column; gap: 4px; }
.motor-title { font-size: 16px; font-weight: 700; }
.txt-action {
  border: none; background: transparent; padding: 6px 0; cursor: pointer;
  white-space: nowrap; flex-shrink: 0;
  font-family: var(--font-mono); font-size: 12px; font-weight: 700; letter-spacing: 0.08em;
  color: var(--ink-muted); border-bottom: 1px solid var(--rule-strong);
  transition: color 160ms var(--ease-mech), border-color 160ms var(--ease-mech);
}
.txt-action:hover { color: var(--ink); border-bottom-color: var(--ink); }
.txt-action.danger:hover { color: var(--danger); border-bottom-color: var(--danger); }

.motor-list { display: flex; flex-direction: column; }
.motor-item {
  width: 100%; padding: 14px 0 14px 12px; border: none; border-bottom: 1px solid var(--rule);
  border-left: 3px solid transparent; background: transparent; color: var(--ink-soft);
  cursor: pointer; display: flex; align-items: baseline; justify-content: space-between; gap: 12px;
  font-family: inherit; font-size: 16.5px; font-weight: 500;
  transition: border-left-color 160ms var(--ease-mech), color 160ms var(--ease-mech), padding-left 160ms var(--ease-mech);
}
.motor-item:hover { color: var(--ink); padding-left: 16px; }
.motor-item.active { border-left-color: var(--ink); color: var(--ink); font-weight: 700; }
.motor-item .m-code { font-family: var(--font-mono); font-size: 12px; color: var(--ink-muted); }
.motor-item.active .m-code { color: var(--ink); }

/* L2 Shared Audio Slots: Borderless 2-Column Grid + Striped Progress Bar */
.jb-head { display: flex; flex-direction: column; gap: 12px; padding-bottom: 14px; border-bottom: 1px solid var(--rule); }
.jb-status-line { font-family: var(--font-mono); font-size: 11px; color: var(--ink-soft); line-height: 1.5; }
.jb-prog-track { display: none; height: 8px; background: rgba(20, 20, 20, 0.1); overflow: hidden; }
.jb-prog-bar {
  height: 100%; width: 0%;
  background: repeating-linear-gradient(-45deg, var(--accent) 0 6px, #8E421B 6px 12px);
  transition: width 90ms linear;
}
.jb-act-row { display: flex; align-items: center; justify-content: space-between; gap: 14px; }
.slot-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px 20px; }
.slot-card {
  display: flex; flex-direction: column; gap: 4px; padding: 0 0 12px 0;
  border: none; border-bottom: 1px solid var(--rule); background: transparent;
  color: var(--ink); cursor: pointer; min-width: 0;
  transition: border-color 160ms var(--ease-mech);
}
.slot-card:hover { border-bottom-color: var(--ink); }
.slot-card.synced { border-bottom-color: var(--ink); }
.slot-card.local { border-bottom-color: var(--accent); }
.slot-card.playing { border-bottom: 2px solid var(--ink); }
.slot-card-top { display: flex; align-items: baseline; justify-content: space-between; gap: 6px; }
.slot-code { font-family: var(--font-mono); font-size: 26px; font-weight: 700; letter-spacing: -0.04em; line-height: 1; }
.slot-badge { font-family: var(--font-mono); font-size: 9.5px; letter-spacing: 0.08em; color: var(--ink-muted); }
.slot-card.synced .slot-badge { color: var(--ok); font-weight: 700; }
.slot-card.local .slot-badge { color: #9A4318; font-weight: 700; }
.slot-name { font-size: 12.5px; font-weight: 600; color: var(--ink-soft); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

/* Borderless Sharp-Corner System Controls (Rhine Lab spec sheet) */
.line-input, .line-select {
  width: 100%; min-width: 0; height: 42px; padding: 0 2px; border: none; border-radius: 0;
  border-bottom: 1.5px solid var(--ink); background: transparent; color: var(--ink);
  font-family: var(--font-mono); font-size: 14px; outline: none;
  -webkit-appearance: none; appearance: none;
}
.line-select { padding-right: 18px; cursor: pointer; }
.line-select::picker-icon { color: var(--ink); }
.line-input:focus-visible, .line-select:focus-visible { border-bottom-color: var(--accent); }
.sys-stats { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; padding-bottom: 18px; border-bottom: 1px solid var(--rule); }
.sys-stat { display: flex; flex-direction: column; gap: 8px; }
.sys-big { font-family: var(--font-mono); font-size: 30px; font-weight: 700; letter-spacing: -0.03em; line-height: 1; }
.sys-actions { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding-top: 2px; }
.sys-btn {
  height: 38px; padding: 0 18px; border: 1px solid var(--ink); border-radius: 0;
  background: var(--ink); color: #F4F1EA; cursor: pointer;
  white-space: nowrap; flex-shrink: 0;
  font-family: var(--font-mono); font-size: 12.5px; font-weight: 700; letter-spacing: 0.08em;
  transition: background 160ms var(--ease-mech), color 160ms var(--ease-mech);
}
.sys-btn:hover { background: var(--accent); border-color: var(--accent); }
.sys-btn.ghost { background: transparent; color: var(--ink); }
.sys-btn.ghost:hover { background: var(--ink); color: #F4F1EA; border-color: var(--ink); }

.toast {
  position: fixed; bottom: 26px; left: 50%; transform: translateX(-50%);
  background: var(--ink); color: #F4F1EA; padding: 10px 18px;
  font-family: var(--font-mono); font-size: 11px; letter-spacing: 0.05em;
  opacity: 0; pointer-events: none; transition: opacity 180ms var(--ease-mech); z-index: 90;
}
.toast.show { opacity: 1; }

@media (prefers-reduced-motion: reduce) {
  @view-transition { navigation: none; }
  *, *::before, *::after { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; }
}

/* Cross-Document View Transitions: morph optical stage, keep brand frozen, nonlinear fade chrome */
@media (prefers-reduced-motion: no-preference) {
  @view-transition { navigation: auto; }
}
.hud-brand { view-transition-name: brand-mark; }
.hud-sub { view-transition-name: brand-sub; }
.hud-batt { view-transition-name: batt-hud; }
.hud-tr { view-transition-name: top-right; }
.cam-stage { view-transition-name: optical-stage; }
.hud-bl { view-transition-name: bottom-meta; }
.hud-br { view-transition-name: dock-br; }
.hud-stage-right { view-transition-name: side-panel; }

/* Explicit View Transition z-order so optical-stage NEVER paints over HUD dock/chrome! */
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
::view-transition-old(optical-stage),
::view-transition-new(optical-stage) { height: 100%; width: 100%; object-fit: cover; }
/* Short crisp breathing gap: exit by 240ms, pause 70ms, enter at 310ms+ */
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
/* Gentle fallback exit/enter for browsers without cross-document View Transitions */
body.nav-leaving .hud-tr,
body.nav-leaving .hud-bl,
body.nav-leaving .hud-br,
body.nav-leaving .hud-stage-right { opacity: 0 !important; transform: translateY(10px) !important; transition: opacity 180ms cubic-bezier(0.4, 0, 1, 1), transform 180ms cubic-bezier(0.4, 0, 1, 1); }

button { touch-action: manipulation; }
@media (max-width: 768px) {
  .desktop-only { display: none !important; }
  .hud-tl { top: max(16px, env(safe-area-inset-top)); left: 16px; gap: 2px; max-width: 40vw; }
  .hud-brand { font-size: clamp(13.5px, 3.65vw, 23px); letter-spacing: 0.045em; gap: 7px; white-space: nowrap; }
  .hud-sub { display: none; }
  .hud-tr { top: max(12px, env(safe-area-inset-top)); right: 16px; gap: clamp(8px, 2.4vw, 16px); max-width: 60vw; }
  .hud-sys-btn { font-size: clamp(10px, 2.5vw, 14px); padding: 6px 0; max-width: 210px; gap: clamp(5px, 1.5vw, 10px); letter-spacing: 0.05em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .hud-batt {
    position: fixed; left: 28px; top: calc(max(16px, env(safe-area-inset-top)) + clamp(20px, 4.9vw, 29px));
    padding: 0; font-size: clamp(11.5px, 2.95vw, 14.5px); gap: 6px;
  }
  .hud-batt .bu { font-size: clamp(10px, 2.4vw, 12.5px); margin-left: -3px; }
  .btn-estop {
    height: clamp(34px, 8.8vw, 44px); padding: 0 clamp(10px, 3vw, 20px);
    font-size: clamp(10.5px, 2.7vw, 14px); letter-spacing: 0.05em; flex-shrink: 0;
  }
  /* Center 4:3 precision frame cleanly between top bar and telemetry on any portrait height */
  .cam-stage {
    top: calc(86px + max(0px, (100vh - 398px - min(calc(100vw - 32px), 44vh)) * 0.45));
    transform: translateX(-50%);
    width: min(calc(100vw - 32px), calc(44vh * 4 / 3));
    height: min(calc((100vw - 32px) * 3 / 4), 44vh);
  }
  .optic-meta { top: -21px; font-size: clamp(10px, 2.35vw, 12px); }
  .l0-standby-stamp { top: 44%; font-size: 10px; }
  .l0-reticle { top: 32%; width: 148px; height: 148px; }
  .hud-bl {
    left: 16px; right: 16px; max-width: none; gap: 10px;
    bottom: calc(clamp(234px, 29.5vh, 296px) + env(safe-area-inset-bottom));
  }
  .tm-row { display: grid; grid-template-columns: 1fr 1fr 1.25fr; gap: clamp(10px, 3vw, 22px); align-items: end; }
  .tm-stat { gap: 5px; }
  .tm-stat .micro { font-size: clamp(10.5px, 2.6vw, 13px); letter-spacing: 0.06em; }
  .tm-val { font-size: clamp(28px, 7.6vw, 42px); gap: 5px; }
  .tm-u { font-size: clamp(11px, 2.8vw, 14px); }
  .hud-evt { font-size: clamp(12px, 3vw, 14px); max-width: none; }
  /* 2x2 borderless mobile menu dock + full-width CTA bar anchored cleanly at bottom */
  .hud-br {
    right: 16px; left: 16px; width: auto; min-width: 0; gap: 14px;
    bottom: calc(16px + env(safe-area-inset-bottom));
  }
  .dock-nav { display: grid; grid-template-columns: 1fr 1fr; gap: 0 clamp(18px, 4.5vw, 36px); }
  .dock-item {
    font-size: clamp(17.5px, 4.5vw, 22px); padding: clamp(15px, 3.8vw, 20px) 0;
    min-height: 54px; border-top: 1px solid var(--rule);
  }
  .dock-item .d-left { gap: clamp(9px, 2.5vw, 14px); }
  .dock-item .d-idx { font-size: clamp(12.5px, 3vw, 15px); }
  .dock-item .d-arr { font-size: clamp(15px, 3.8vw, 19px); }
  .cta-bar {
    height: clamp(56px, 14vw, 66px); padding: 0 clamp(18px, 4.5vw, 26px);
    font-size: clamp(17px, 4.3vw, 20px);
  }
  .cta-bar .en { font-size: clamp(12px, 3vw, 14px); }
  .hud-edge-blur-right {
    width: 100vw; min-width: 0;
    background: rgba(240, 237, 230, 0.96);
  }
  .hud-stage-right {
    top: calc(68px + max(0px, env(safe-area-inset-top)));
    right: 16px; left: 16px; width: auto; min-width: 0;
    bottom: calc(16px + env(safe-area-inset-bottom));
  }
  /* Mobile portrait servo split: header pinned at top, viewport in middle-upper, 4 sliders in lower half */
  body.view-servo .hud-edge-blur-right {
    background: transparent; opacity: 0; pointer-events: none;
  }
  body.view-servo {
    --servo-cam-h: min(calc((100vw - 32px) * 3 / 4), 32vh);
  }
  body.view-servo .cam-stage {
    top: calc(max(16px, env(safe-area-inset-top)) + 158px);
    transform: translateX(-50%);
    width: min(calc(100vw - 32px), calc(32vh * 4 / 3));
    height: var(--servo-cam-h);
  }
  body.view-servo .hud-svg { opacity: 1; }
  body.view-servo .hud-bl { opacity: 0; pointer-events: none; }
  #view-servo {
    gap: 0; padding-top: 0; padding-bottom: 8px;
  }
  #view-servo .v-head { gap: 4px; padding-bottom: 8px; }
  #view-servo .v-crumb { font-size: 12.5px; min-height: 30px; padding: 4px 12px 4px 0; }
  #view-servo .v-title { font-size: 21px; }
  #view-servo .v-idx { font-size: 25px; }
  #view-servo .srv-list {
    margin-top: calc(min(calc((100vw - 32px) * 3 / 4), 32vh) + 56px);
    gap: 14px;
  }
  #view-servo .srv-top { margin-bottom: 2px; }
  #view-servo .srv-val { font-size: 22px; }
  #view-servo .srv-name { font-size: 12.5px; }
  .v-title { font-size: 24px; }
  .v-idx { font-size: 30px; }
  .v-crumb { font-size: 14px; min-height: 42px; }
  .opt-choice { font-size: 16px; padding: 8px 0; }
  .slot-grid { grid-template-columns: 1fr; }
}
"""

CONSOLE_CSS = CONSOLE_CSS.replace("__STANDBY_BLUR_BG__", 'url("' + STANDBY_BLUR_DATA_URI + '")')

# Optional feathered-blur theme override (selected via ?theme=hud_blur)
CONSOLE_BLUR_CSS = r"""
.cam-stage {
  border: none; background: transparent; max-width: 100vw; max-height: 100vh;
}
.cam-stage::before, .cam-stage::after, .optic-meta { display: none; }
.l0-world.has-stream .cam-stage { background: transparent; }
.cam-full {
  -webkit-mask-image:
    linear-gradient(to right,
      transparent 0%, rgba(0,0,0,0.03) 4%, rgba(0,0,0,0.12) 9%, rgba(0,0,0,0.29) 14%,
      rgba(0,0,0,0.52) 19%, rgba(0,0,0,0.74) 24%, rgba(0,0,0,0.90) 28%, rgba(0,0,0,0.98) 31%,
      black 34%, black 66%,
      rgba(0,0,0,0.98) 69%, rgba(0,0,0,0.90) 72%, rgba(0,0,0,0.74) 76%, rgba(0,0,0,0.52) 81%,
      rgba(0,0,0,0.29) 86%, rgba(0,0,0,0.12) 91%, rgba(0,0,0,0.03) 96%, transparent 100%),
    linear-gradient(to bottom,
      transparent 0%, rgba(0,0,0,0.08) 3%, rgba(0,0,0,0.34) 7%, rgba(0,0,0,0.68) 11%,
      rgba(0,0,0,0.92) 14%, black 18%, black 82%,
      rgba(0,0,0,0.92) 86%, rgba(0,0,0,0.68) 89%, rgba(0,0,0,0.34) 93%, rgba(0,0,0,0.08) 97%, transparent 100%);
  -webkit-mask-composite: source-in;
  mask-image:
    linear-gradient(to right,
      transparent 0%, rgba(0,0,0,0.03) 4%, rgba(0,0,0,0.12) 9%, rgba(0,0,0,0.29) 14%,
      rgba(0,0,0,0.52) 19%, rgba(0,0,0,0.74) 24%, rgba(0,0,0,0.90) 28%, rgba(0,0,0,0.98) 31%,
      black 34%, black 66%,
      rgba(0,0,0,0.98) 69%, rgba(0,0,0,0.90) 72%, rgba(0,0,0,0.74) 76%, rgba(0,0,0,0.52) 81%,
      rgba(0,0,0,0.29) 86%, rgba(0,0,0,0.12) 91%, rgba(0,0,0,0.03) 96%, transparent 100%),
    linear-gradient(to bottom,
      transparent 0%, rgba(0,0,0,0.08) 3%, rgba(0,0,0,0.34) 7%, rgba(0,0,0,0.68) 11%,
      rgba(0,0,0,0.92) 14%, black 18%, black 82%,
      rgba(0,0,0,0.92) 86%, rgba(0,0,0,0.68) 89%, rgba(0,0,0,0.34) 93%, rgba(0,0,0,0.08) 97%, transparent 100%);
  mask-composite: intersect;
}
.hud-fog-top {
  display: block; position: fixed; top: 0; left: 0; right: 0; height: 112px; z-index: 13; pointer-events: none;
  background: linear-gradient(to bottom,
    rgba(240, 237, 230, 0.90) 0%, rgba(240, 237, 230, 0.66) 32%,
    rgba(240, 237, 230, 0.24) 68%, transparent 100%);
}
.hud-fog-bottom {
  display: block; position: fixed; left: 0; right: 0; bottom: 0; height: 260px; z-index: 13; pointer-events: none;
  background: linear-gradient(to top,
    rgba(240, 237, 230, 0.96) 0%, rgba(240, 237, 230, 0.80) 32%,
    rgba(240, 237, 230, 0.36) 64%, transparent 100%);
}
.hud-fog-br {
  display: block; position: fixed; right: 0; bottom: 0; width: min(760px, 54vw); height: min(640px, 74vh);
  z-index: 12; pointer-events: none; transition: opacity 380ms var(--ease-mech) 60ms;
  background: radial-gradient(ellipse 96% 94% at 86% 78%,
    rgba(240, 237, 230, 0.95) 0%, rgba(240, 237, 230, 0.90) 36%, rgba(240, 237, 230, 0.76) 56%,
    rgba(240, 237, 230, 0.48) 72%, rgba(240, 237, 230, 0.16) 86%, transparent 100%);
}
body.panel-open .hud-fog-br { opacity: 0; transition: opacity 210ms cubic-bezier(0.4, 0, 1, 1); }
.menu-blur-snap {
  display: block; position: fixed; inset: 0; width: 100%; height: 100%; z-index: 12; pointer-events: none;
  background: #ECE7DE center/cover no-repeat; background-image: __STANDBY_BLUR_BG__;
  opacity: 0; transition: opacity 280ms var(--ease-mech);
}
body.panel-open .menu-blur-snap { opacity: 0.90; }
body.panel-open .hud-bl { opacity: 0.70; }
@media (min-width: 769px) {
  .cam-stage {
    left: 50%; top: 50%; transform: translate(-50%, -50%);
    width: min(100vw, calc(100vh * var(--cam-ar-w) / var(--cam-ar-h)));
    height: min(100vh, calc(100vw * var(--cam-ar-h) / var(--cam-ar-w)));
  }
  .hud-edge-blur-right {
    width: min(68vw, 960px); min-width: 560px;
    background: linear-gradient(to left,
      rgba(240, 237, 230, 0.96) 0%, rgba(240, 237, 230, 0.95) 56%,
      rgba(240, 237, 230, 0.82) 72%, rgba(240, 237, 230, 0.36) 86%, transparent 100%);
  }
}
@media (min-width: 1024px) {
  body.panel-open .menu-blur-snap { opacity: 0; }
  body.panel-open .hud-bl { opacity: 1; }
  body.panel-open .hud-edge-blur-right {
    width: calc(var(--drawer-w) + 160px); min-width: 0;
    background: linear-gradient(to left,
      rgba(240, 237, 230, 0.96) 0%, rgba(240, 237, 230, 0.92) 72%,
      rgba(240, 237, 230, 0.42) 88%, transparent 100%);
  }
  body.panel-open .cam-stage {
    --slot-w: calc(100vw - var(--drawer-w) - 114px);
    --slot-h: calc(100vh - 306px);
    left: calc(42px + var(--slot-w) / 2);
    top: calc(112px + var(--slot-h) / 2);
    width: min(var(--slot-w), calc(var(--slot-h) * var(--cam-ar-w) / var(--cam-ar-h)));
    height: min(var(--slot-h), calc(var(--slot-w) * var(--cam-ar-h) / var(--cam-ar-w)));
  }
}
@media (max-width: 768px) {
  .hud-fog-top { height: 74px; }
  .hud-fog-bottom { height: 220px; }
  .hud-fog-br { display: none; }
  .hud-edge-blur-right {
    width: 100vw; min-width: 0;
    background: rgba(240, 237, 230, 0.96);
  }
  .cam-stage {
    left: 50%;
    top: calc(86px + max(0px, (100vh - 398px - min(calc(100vw - 32px), 44vh)) * 0.45));
    transform: translateX(-50%);
    width: min(100vw, calc(44vh * 4 / 3));
    height: min(75vw, 44vh);
  }
  body.panel-open .hud-bl,
  body.view-servo .hud-bl { opacity: 0; pointer-events: none; }
  body.view-servo .menu-blur-snap { opacity: 0; }
  body.view-servo .hud-edge-blur-right { background: transparent; opacity: 0; pointer-events: none; }
  body.view-servo .cam-stage {
    top: calc(max(16px, env(safe-area-inset-top)) + 158px);
    transform: translateX(-50%);
    width: min(100vw, calc(32vh * 4 / 3));
    height: min(75vw, 32vh);
  }
}
"""

CONSOLE_BLUR_CSS = CONSOLE_BLUR_CSS.replace("__STANDBY_BLUR_BG__", 'url("' + STANDBY_BLUR_DATA_URI + '")')

ICONS = {
    "play": '<svg class="ico" viewBox="0 0 24 24"><polygon points="6 4 20 12 6 20 6 4"/></svg>',
    "stop": '<svg class="ico" viewBox="0 0 24 24"><rect x="6" y="6" width="12" height="12"/></svg>',
    "music": '<svg class="ico" viewBox="0 0 24 24"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="16" r="2.5"/></svg>',
    "hand": '<svg class="ico" viewBox="0 0 24 24"><path d="M18 11V6a2 2 0 0 0-4 0v4"/><path d="M14 10V4a2 2 0 0 0-4 0v6"/><path d="M10 10.5V6a2 2 0 0 0-4 0v8"/><path d="M18 8a2 2 0 1 1 4 0v6a8 8 0 0 1-8 8h-2c-2.8 0-4.5-.9-5.9-2.5L3.3 16a2 2 0 0 1 3-2.6L8 15"/></svg>',
    "wave": '<svg class="ico" viewBox="0 0 24 24"><path d="M2 12h3l2-6 4 12 3-9 2 3h6"/></svg>',
    "bell": '<svg class="ico" viewBox="0 0 24 24"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/></svg>',
    "folder": '<svg class="ico" viewBox="0 0 24 24"><path d="M3 7h6l2 2h10v10H3z"/></svg>',
    "cpu": '<svg class="ico" viewBox="0 0 24 24"><rect x="6" y="6" width="12" height="12"/><path d="M9 1v5M15 1v5M9 18v5M15 18v5M18 9h5M18 15h5M1 9h5M1 15h5"/></svg>',
}
