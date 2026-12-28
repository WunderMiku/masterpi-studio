# Design System: MasterPi Studio

> **当前主控制台设计系统（Optical HUD：`/`, `/studio`, `/pi/wizard`）**采用 **《明日方舟》莱茵生命 / 瑞士国际主义（Swiss International Style）工业科研终端美学**，以下第一部分为现行规范；下方原 Material 3 规范仅对应早期 `web/` React 驾驶舱。

## 0. Current Optical HUD System (`console_design.py` / `label_ui.py` / `wizard.py`)

- **Themes (3 modes, Cookie + `localStorage` synced across all 3 pages):**
  1. `hud` (**光学框线**, default): sharp hairline `4:3` aperture frame + L-corner optical reticles, no menu blur.
  2. `hud_blur` (**羽化模糊**): progressive feathered edge masks + soft atmospheric mist over standby/live field.
  3. `workbench` (**工程台**): preserved split-pane archival workbench (`track_ui_workbench.py`).
- **Palette & Geometry (`border-radius: 0px` globally, circles reserved strictly for vinyl/optical discs):**
  - Mist `#F0EDE6` | Charcoal Ink `#141414` | Muted `#4E4A44` | Hairline `rgba(20,20,20,0.13)`
  - Red / E-STOP `#C83E2B` | Terracotta Accent `#B85D2B` | Ok Green `#2E7D4F` | Blue `#2F5D8A`
- **Typography:** Primary sans + `JetBrains Mono` (`tabular-nums lining-nums`) for oversized telemetry (`36–44px`), chapter indices (`01`–`06`), and uppercase micro labels (`10–11px`, `tracking: 0.11–0.14em`).
- **Spatial Architecture:**
  - **L0**: Fullscreen optical viewport + pre-baked warm standby blur backdrop (`standby_asset.py`).
  - **L1 / L2 View Stack**: Right-edge borderless floating views (`01 追踪控制`, `02 手动舵机`, `03 互动与音频` → `04 麦轮唱曲` / `05 音频槽位` / `06 歌词与封面检索`, `04 训练与任务` → `03 界面主题`, `系统与算力`). Strict top→bottom cascade delays (`165ms–508ms` enter, `0ms–144ms` exit).
  - **Vinyl & Lyrics Dock (`#vinylDock`)**: Appears on desktop `>=1024px` when right whitespace allows — `44%` spinning center album cover (`14s/rev`), outer `2px` cube-color optical ring + counter-rotating dashed tick ring (`28s/rev`), edge-faded `.lrc` lyrics, hairline `LRC OFFSET` (`±15.0s`).
  - **`/studio` Sample Strip**: `3px` square hairline scrollbar, wheel horizontal pan, wheel left↔right directional glide (`cubic-bezier(0.16, 1, 0.3, 1)`), elevated selected contact-sheet frame with inverted `#01..48` badge and `3px` `#B85D2B` bottom bar.
- **Motion:** Mechanical curve `cubic-bezier(0.16, 1, 0.3, 1)` across drawers, view transitions (`@view-transition { navigation: auto; }` with frozen `brand-mark`, `vtOut/In*`, `prefers-reduced-motion` fallback), and `steps(2, start)` status squares.

---

## Legacy Design System (`web/` React Cockpit)

## 1. Visual Theme & Atmosphere

A calm, airy, Google-crafted robotics workspace built for clarity, focus, and physical precision. The atmosphere draws from Google's modern Material 3 and Google Labs studio aesthetic: sunlit neutral surfaces, generous breathing room, whisper-light structural hairlines, and one unmistakable Google Blue accent. Every screen opens directly into the live instrument canvas — no heavy dark-neon clutter, no nested bordered card cages, and no decorative chrome competing with live video, PID telemetry, or mechanical controls.

- **Density:** Daily App Balanced (`4/10`) with generous negative space and clean visual grouping
- **Variance:** Asymmetric functional studio layout (`5/10`) — primary live viewport anchored alongside calm parameter rails
- **Motion:** Fluid, restrained cubic-bezier ease-out (`160ms–220ms`) with quiet breathing status indicators and full `prefers-reduced-motion` support

## 2. Color Palette & Roles

- **Porcelain Canvas** (`#F8F9FA`) — Primary page canvas background with effortless daylight readability
- **Pure Cloud Surface** (`#FFFFFF`) — Elevated workspace panels, top app bar, and interactive control cards
- **Tonal Mist Container** (`#F1F3F4`) — Segmented switches, quiet input wells, recessed slider tracks, and secondary hover pills
- **Graphite Ink** (`#202124`) — Primary headings, values, and high-contrast labels (never pure `#000000`)
- **Slate Secondary** (`#5F6368`) — Supporting copy, units, axis legends, and inactive navigation labels (WCAG AA compliant)
- **Whisper Hairline** (`#E0E3E7`) — 1px structural dividers and crisp panel edges
- **Google Studio Blue** (`#1A73E8`) — Singular primary brand accent for active tabs, primary actions, focus rings, slider fills, and active tracking indicators (hover `#1557B0`, soft tint `#E8F0FE`)
- **Semantic Status Only (never decorative):**
  - **Botanical Green** (`#188038`, tint `#E6F4EA`) — Connected state, PID locked-in-deadband stability, healthy battery
  - **Solar Amber** (`#B06000`, tint `#FEF7E0`) — Low-battery warning (`<7.0V`), ultrasonic safety shield active
  - **Signal Red** (`#D93025`, tint `#FCE8E6`) — Hardware Emergency Stop (`E-STOP`), critical cutoff (`<6.6V`), error state

## 3. Typography Rules

- **Primary Sans Family:** `Plus Jakarta Sans` (paired with `Noto Sans SC` / system Chinese sans) — geometric, friendly, and crisp across Chinese and English labels
- **Telemetry & Code Family:** `JetBrains Mono` — used strictly for the Custom Program Python code editor, live log stream, and protocol payloads; regular UI numbers use `font-variant-numeric: tabular-nums` on the primary sans font
- **Scale Discipline:**
  - Page section heading: `20px` (`1.25rem`), SemiBold (`600`), tight tracking (`-0.02em`)
  - Body & control labels: `14px` (`0.875rem`), Regular/Medium (`400`/`500`), relaxed line-height (`1.5`)
  - Secondary captions & table metadata: `13px` (`0.8125rem`), Regular (`400`), `#5F6368`
- **Casing:** Sentence case across all labels and navigation; no tracked-out `ALL CAPS` micro-kickers

## 4. Component Stylings

- **Top Navigation Bar:** Single clean `60px` Pure Cloud Surface bar (`#FFFFFF`) separated by a `1px` Whisper Hairline (`#E0E3E7`). Left: clean geometric MasterPi mark + `MasterPi Studio` wordmark. Center: minimal segmented pill navigation for the 5 workspaces (Teleop, Anti-Jitter PID & Missions, Stock Modes & LAB, Custom Programs, Deploy & Protocol). Right: quiet connection status chip (click to open discovery/Wi-Fi popover), subtle battery/distance readout, and one clear crimson pill **E-STOP** control.
- **Workspace Surfaces:** Clean `16px`–`20px` rounded containers (`rounded-2xl`) on Porcelain Canvas with `1px` `#E0E3E7` borders and soft ambient elevation (`0 1px 2px rgba(60,64,67,0.06), 0 1px 3px 1px rgba(60,64,67,0.03)`). Never nest bordered cards inside bordered cards — use spacing and `1px` horizontal dividers inside a panel.
- **Tactile Controls:**
  - **Primary CTA Buttons:** Full-pill (`rounded-full`) `#1A73E8` fill with white text, subtle press scale (`active:scale-[0.98]`), zero outer neon glow.
  - **Mode & Color Selectors:** Connected tonal segmented controls (`#F1F3F4` track, `#FFFFFF` active thumb with crisp soft shadow) rather than walls of separate bordered buttons.
  - **Sliders (5-DOF Arm & Anti-Jitter PID Tuner):** Clean Material 3 continuous track (`6px` height, `#E0E3E7` rail, `#1A73E8` active fill, crisp circular thumb) with live tabular value right-aligned.
  - **2D Mecanum Joystick:** Calm light circular pad (`#F1F3F4` well, subtle concentric rings, `#1A73E8` weighted puck with soft drop shadow).
- **Live Camera Stage:** Clean `4:3` rounded (`rounded-2xl`) video viewport with minimal floating pill controls only for Snapshot and live resolution/lock status — no noisy corner reticles or opaque text banners.
- **Anti-Jitter PID Tuner Panel:** Dedicated live-tuning workspace showing real-time Raw vs Filtered Error waveform (SVG dual-line chart), deadband lock indicator, and live hot-update sliders (`Kp`, `Kd`, `EMA Alpha`, `Deadband Lock/Unlock`, `Max Step Deg`, `Servo Duration ms`, `Wheel Follow + Min Duty`) that tune the running tracker without restart.

## 5. Layout Principles

- Max container width `1360px`, centered with generous `24px–32px` page margins and `24px` grid gutters.
- Asymmetric 2-column studio layout (`7:5` or `8:4` split): live visual stage (camera / 180° radar / PID error chart) commands the primary left zone while controls breathe cleanly in the right rail.
- Mobile collapse (`< 900px`): stacks cleanly into a single column with minimum `44px` touch targets and zero horizontal overflow.

## 6. Motion Philosophy

- Transitions name explicit properties (`background-color`, `border-color`, `transform`, `opacity`) at `180ms cubic-bezier(0.22, 1, 0.36, 1)`. Never use `transition: all`.
- Subtle breathing opacity pulse (`2.4s ease-in-out`) reserved exclusively for active live connection / running mission indicators.
- Respect `@media (prefers-reduced-motion: reduce)`.

## 7. Anti-Patterns (Strictly Banned)

- No dark cyberpunk / neon emerald / purple glow themes
- No pure black (`#000000`)
- No `Inter` font or generic serif fonts
- No nested card-inside-card boxes or walls of bordered micro-buttons
- No decorative `01`/`02` heading prefixes, eyebrow kickers, or fake `LIVE` / `99.9%` telemetry badges
- No overlapping text on controls or cluttered opaque video overlays
