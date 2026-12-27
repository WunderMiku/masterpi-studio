"""Swiss International / Rhine Lab Archival OS console for MasterPi (PC Hub & Pi Standalone)."""

from __future__ import annotations

from .console_design import ICONS
from .console_design_workbench import WORKBENCH_CSS
from .jukebox_ui import JUKEBOX_ENGINE_JS, JUKEBOX_JS


def _slot_card_html(mask: int, code: str, fallback: str) -> str:
    return (
        f'<label class="slot-card" id="jbl-{mask}">'
        f'<div class="slot-card-top"><span class="slot-code num">{code}</span>'
        '<span class="slot-badge">DEFAULT</span></div>'
        f'<span class="slot-name">{fallback} · 点击上传</span>'
        f'<input type="file" accept="audio/*" hidden onchange="jbBindFile({mask},this)"/>'
        "</label>"
    )


def _render_popover_body(pc_hub: bool, pi_ip: str) -> str:
    if pc_hub:
        return (
            '<div class="pop-head"><span class="pop-title">PC COMPUTE / 算力服务</span>'
            '<span class="micro" id="pcFpsBadge">STANDBY</span></div>'
            '<div class="blk"><span class="micro">MODEL / 推理权重</span>'
            '<div class="pop-row"><select class="lab-select" id="pcModelSel"></select>'
            '<button class="btn-flat solid" id="pcYoloBtn" onclick="togglePcYolo()">启动</button></div></div>'
            '<div class="blk"><span class="micro">TARGET PI / 树莓派地址</span>'
            f'<div class="pop-row"><input class="lab-input" id="piIpInp" value="{pi_ip}" placeholder="树莓派 IP"/>'
            '<button class="btn-flat" onclick="savePiIp()">切换</button>'
            '<button class="btn-flat desktop-only" onclick="location.href=\'/studio\'">标注</button></div></div>'
        )
    return (
        '<div class="pop-head"><span class="pop-title">PC COMPUTE / 算力连接</span>'
        '<span class="micro" id="pcModalStat">STANDALONE</span></div>'
        '<div style="font-size:12.5px;color:var(--ink-soft);line-height:1.6">'
        '未连 PC 时默认使用树莓派本机规则。在电脑执行以下命令后打开 '
        '<span class="num" style="font-weight:700">http://localhost:8090</span> 即可启用 PC YOLO 与样本标注：</div>'
        f'<div class="code-strip">python yolo_pc/pc_hub.py --pi {pi_ip}</div>'
    )


def render_track_html(pc_hub: bool = False, pi_ip: str = "10.244.105.110") -> str:
    api_base = "/pi" if pc_hub else ""
    studio_attr = 'onclick="location.href=\'/studio\'"' if pc_hub else 'disabled title="仅 PC Hub 模式可用"'
    pid_attr = 'onclick="location.href=\'/pi/wizard\'"' if pc_hub else 'onclick="location.href=\'/wizard\'"'
    slots_html = "".join([
        _slot_card_html(1, "001", "小星星"),
        _slot_card_html(2, "010", "欢乐颂"),
        _slot_card_html(3, "011", "铃儿响叮当"),
        _slot_card_html(4, "100", "帝国进行曲"),
        _slot_card_html(5, "101", "生日快乐"),
        _slot_card_html(6, "110", "两只老虎"),
        _slot_card_html(7, "111", "超级马里奥"),
    ])
    pop_body = _render_popover_body(pc_hub, pi_ip)
    return (
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"/>'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"/>'
        "<title>MasterPi Lab — Workbench OS</title>"
        '<script>try{localStorage.setItem("masterpi_ui_theme","workbench");'
        'document.cookie="masterpi_ui_theme=workbench; path=/; max-age=31536000; SameSite=Lax";}catch(_){}'
        'addEventListener("pagereveal",e=>{if(e.viewTransition){e.viewTransition.ready.catch(()=>{});e.viewTransition.finished.catch(()=>{});}});</script>'
        f"<style>{WORKBENCH_CSS}</style></head><body>"
        # L0 ambient depth layer
        '<div class="l0-ambient" aria-hidden="true">'
        f'<img class="l0-feed" id="ambientFeed" src="{api_base}/stream" alt="" onerror="this.classList.add(\'is-offline\')"/>'
        '<div class="l0-veil"></div><div class="l0-noise"></div><div class="l0-grid"></div></div>'
        # L2 sticky glass topbar (68px)
        '<header class="topbar glass">'
        '<div class="brand-lockup">'
        '<div class="brand-title"><span class="blink-sq off" id="runDot"></span><span>MASTERPI LAB</span></div>'
        '<div class="brand-sub">ROBOTICS VISION &amp; CONTROL OS</div></div>'
        '<nav class="top-nav" aria-label="主导航">'
        '<button type="button" class="top-nav-btn active" onclick="location.href=\'/\'">'
        '<span class="idx">01</span><span>控制中心</span></button>'
        f'<button type="button" class="top-nav-btn desktop-only" {studio_attr}>'
        '<span class="idx">02</span><span>样本与训练</span></button>'
        f'<button type="button" class="top-nav-btn desktop-only" {pid_attr}>'
        '<span class="idx">03</span><span>向导与任务</span></button></nav>'
        '<div class="top-right">'
        '<span class="page-idx num">01</span>'
        '<button type="button" class="pc-pill" onclick="switchUiTheme(\'hud\')" title="切换全屏光学 HUD 视图">HUD 视图</button>'
        '<button type="button" class="pc-pill" id="pcChip" popovertarget="pcPopover">'
        '<span class="blink-sq off" id="pcDot"></span>'
        '<span id="pcChipText">PC STANDBY</span></button>'
        '<button type="button" class="btn-estop" id="estopBtn" onclick="toggleEstop()">'
        '<span class="blink-sq danger"></span><span id="estopTxt">EMERGENCY STOP [⇧ESC]</span></button>'
        "</div></header>"
        # Popover for PC compute settings (progressive disclosure)
        f'<div id="pcPopover" popover="auto" class="pc-popover glass">{pop_body}</div>'
        # Main spatial shell
        '<main class="shell">'
        # L1 optical stage
        '<section class="l1-stage">'
        '<div class="cam-frame" id="camFrame">'
        '<div class="bracket tl"></div><div class="bracket tr"></div>'
        '<div class="bracket bl"></div><div class="bracket br"></div>'
        '<div class="cam-tag"><span class="blink-sq live" id="camDot" style="background:var(--accent)"></span>'
        '<span id="camTagText">CAM-01 // STANDBY</span></div>'
        f'<img id="camFeed" src="{api_base}/stream" alt="MasterPi 实时画面" '
        'onload="document.getElementById(\'camFrame\').classList.remove(\'offline\');this.classList.remove(\'is-offline\')" '
        'onerror="document.getElementById(\'camFrame\').classList.add(\'offline\');this.classList.add(\'is-offline\')"/>'
        '<div class="cam-standby"><div class="cam-standby-code">CAM-01 // STANDBY</div>'
        '<div class="cam-standby-sub">NO OPTICAL SIGNAL · CONNECT MASTERPI TO STREAM 640×480</div></div>'
        "</div>"
        # Giant floating telemetry bar
        '<div class="telemetry-bar">'
        '<div class="tm-cell"><span class="micro">DIST / 距离</span>'
        '<div class="tm-big num"><span id="distBig">--.-</span><span class="tm-unit">cm</span></div>'
        '<div class="tm-sub"><span id="phasePill">已停止</span> · <span class="num" id="distVal">--</span> cm</div></div>'
        '<div class="tm-cell"><span class="micro">AZIMUTH / 偏角</span>'
        '<div class="tm-big num"><span id="azBig">--.-°</span></div>'
        '<div class="tm-sub"><span class="num" id="battVal">--</span>V · <span id="srcSub">本机规则</span></div></div>'
        '<div class="tm-cell"><span class="micro">LOCK / 方块</span>'
        '<div class="tm-big num"><span id="lockBig">00/03</span></div>'
        '<div class="tm-sub"><span class="swatch" id="rgbSwatch"></span><span id="orderPill">待机</span></div></div>'
        '<div class="tm-cell"><span class="micro">CODE / 编码</span>'
        '<div class="tm-big num"><span id="maskBig">000</span></div>'
        '<div class="tm-sub"><span id="songPill">静默待机</span></div></div>'
        "</div></section>"

        # L2 right floating frosted glass inspector (3 progressive-disclosure tabs)
        '<aside class="inspector glass">'
        '<div class="insp-tabs" role="tablist" aria-label="控制面板">'
        '<button type="button" class="insp-tab" role="tab" id="tabBtn1" aria-selected="true" onclick="switchTab(1)">'
        '<span class="t-num">01</span><span class="t-name">实时操控</span></button>'
        '<button type="button" class="insp-tab" role="tab" id="tabBtn2" aria-selected="false" onclick="switchTab(2)">'
        '<span class="t-num">02</span><span class="t-name">音频与槽位</span></button>'
        '<button type="button" class="insp-tab" role="tab" id="tabBtn3" aria-selected="false" onclick="switchTab(3)">'
        '<span class="t-num">03</span><span class="t-name">趣味模式</span></button>'
        "</div>"
        # Tab 01: Real-time tracking & caliper servos
        '<div role="tabpanel" id="tabPanel1" aria-labelledby="tabBtn1">'
        '<div class="tab-panel-body">'
        '<div class="blk"><div class="blk-head"><span class="micro">TARGET / 追踪目标</span>'
        '<span class="blk-note" id="colHint">全部为多块几何中心</span></div>'
        '<div class="seg seg-4" id="colSeg">'
        '<button type="button" class="seg-btn active" id="col-all" onclick="setColor(\'all\')">全部</button>'
        '<button type="button" class="seg-btn" id="col-red" onclick="setColor(\'red\')"><span class="dot red"></span>红</button>'
        '<button type="button" class="seg-btn" id="col-green" onclick="setColor(\'green\')"><span class="dot green"></span>绿</button>'
        '<button type="button" class="seg-btn" id="col-blue" onclick="setColor(\'blue\')"><span class="dot blue"></span>蓝</button>'
        "</div></div>"
        '<div class="pair-grid">'
        '<div class="pair-row"><span class="micro">TRACK MODE / 追踪方式</span>'
        '<div class="seg seg-2">'
        '<button type="button" class="seg-btn active" id="tm-spot" onclick="setTrackBehavior(\'spot\')">原地追随</button>'
        '<button type="button" class="seg-btn" id="tm-follow" onclick="setTrackBehavior(\'follow\')">恒距跟随</button>'
        "</div></div>"
        '<div class="pair-row"><span class="micro">POWER / 供电模式</span>'
        '<div class="seg seg-2">'
        '<button type="button" class="seg-btn active" id="pw-low" onclick="setPowerMode(\'low\')">低压 · 麦轮</button>'
        '<button type="button" class="seg-btn" id="pw-high" onclick="setPowerMode(\'high\')">高压 · ID6</button>'
        "</div></div>"
        '<div class="pair-row"><span class="micro">VISION / 视觉引擎</span>'
        '<div class="seg seg-2">'
        '<button type="button" class="seg-btn" id="vm-yolo" onclick="setVisionMode(\'yolo_pc\')" disabled>PC YOLO</button>'
        '<button type="button" class="seg-btn active" id="vm-robust" onclick="setVisionMode(\'robust\')">本机规则</button>'
        "</div></div></div>"
        '<div class="blk" style="padding-top:8px;border-top:1px solid var(--line)">'
        '<div class="blk-head"><span class="micro">SERVOS / 手动舵机</span>'
        '<span class="blk-note">ID 5 已禁用</span></div>'
        '<div class="srv-list" id="servoPanel"></div></div>'
        '<div class="cta-row">'
        '<button type="button" class="btn-wipe" id="startBtn" onclick="startTrack()">'
        '<span class="en">+ START TRACKING</span><span>开启追踪 <span class="arrow">↗</span></span></button>'
        '<button type="button" class="btn-flat cta-stop" id="stopBtn" onclick="stopTrack()">STOP</button>'
        "</div></div></div>"
        # Tab 02: Shared Audio Slots (2-col wide cards + industrial striped bar)
        '<div role="tabpanel" id="tabPanel2" aria-labelledby="tabBtn2" hidden>'
        '<div class="tab-panel-body" id="jbDrawer">'
        '<div class="jb-summary" id="jbStatusWrap">'
        '<div class="micro">RASPBERRY PI STORAGE / 共享音频槽位（64 MB/槽）</div>'
        '<div class="jb-status-line" id="jbStatusText">正在读取树莓派槽位...</div>'
        '<div class="jb-prog-track" id="jbProgTrack"><div class="jb-prog-bar" id="jbProgBar"></div></div>'
        '<div class="jb-actions">'
        '<button type="button" class="btn-flat solid" onclick="jbSyncLocalToPi()">同步至树莓派</button>'
        '<button type="button" class="btn-flat danger" onclick="jbClearAll()">清空已存</button>'
        "</div></div>"
        f'<div class="slot-grid">{slots_html}</div>'
        "</div></div>"
        # Tab 03: Command Mode Cards + Motor Synth Matrix + Live Log
        '<div role="tabpanel" id="tabPanel3" aria-labelledby="tabBtn3" hidden>'
        '<div class="tab-panel-body">'
        '<div class="blk"><span class="micro">INTERACTION MODES / 快捷交互模式</span>'
        '<div class="cmd-list">'
        f'<button type="button" class="cmd-card" id="fn-song" onclick="toggleJukebox()"><span class="cmd-left">{ICONS["music"]}<span>8 态点唱机 · 浏览器合成 / 共享音频</span></span><span class="cmd-arrow">→</span></button>'
        f'<button type="button" class="cmd-card" id="fn-wave" onclick="toggleWave()"><span class="cmd-left">{ICONS["hand"]}<span>挥手切色 · 超声 &lt;15cm 切换</span></span><span class="cmd-arrow">→</span></button>'
        f'<button type="button" class="cmd-card" id="fn-bend" onclick="togglePitchBend()"><span class="cmd-left">{ICONS["wave"]}<span>距离变调 · 随距离调制音高</span></span><span class="cmd-arrow">→</span></button>'
        f'<button type="button" class="cmd-card" id="fn-buzz" onclick="toggleMotorDrawer()"><span class="cmd-left">{ICONS["bell"]}<span>麦轮唱曲 · 7 首经典电机旋律</span></span><span class="cmd-arrow">↓</span></button>'
        '<div class="motor-grid" id="motorDrawer">'
        '<button type="button" class="motor-btn" id="ms-1" onclick="playMotorSong(1)">001 小星星</button>'
        '<button type="button" class="motor-btn" id="ms-2" onclick="playMotorSong(2)">010 欢乐颂</button>'
        '<button type="button" class="motor-btn" id="ms-3" onclick="playMotorSong(3)">011 铃儿响叮当</button>'
        '<button type="button" class="motor-btn" id="ms-4" onclick="playMotorSong(4)">100 帝国进行曲</button>'
        '<button type="button" class="motor-btn" id="ms-5" onclick="playMotorSong(5)">101 生日快乐</button>'
        '<button type="button" class="motor-btn" id="ms-6" onclick="playMotorSong(6)">110 两只老虎</button>'
        '<button type="button" class="motor-btn" id="ms-7" onclick="playMotorSong(7)">111 超级马里奥</button>'
        '<button type="button" class="motor-btn" onclick="stopMotorSong()">■ 停止播放</button>'
        "</div>"
        f'<button type="button" class="cmd-card" id="fn-local" onclick="switchTab(2)"><span class="cmd-left">{ICONS["folder"]}<span>管理共享音频槽位（001–111）</span></span><span class="cmd-arrow">→</span></button>'
        "</div></div>"
        '<div class="blk"><span class="micro">EVENT LOG / 实时事件记录</span>'
        '<div class="evt-log" id="evtLine">等待连接或识别方块</div></div>'
        "</div></div>"
        "</aside></main>"
        # Bottom corner archive stamps
        '<footer class="corner-bar">'
        '<span class="corner-stamp"><span class="blink-sq ok" id="footDot"></span><span id="footStatus">SESSION READY · ARCHIVAL LAB OS</span></span>'
        f'<span class="corner-stamp num"><span id="footIp">{pi_ip}</span> / <span id="footClock">--:--:--</span> / POWERED BY MASTERPI LAB <span class="corner-bar-mark"></span></span>'
        "</footer>"
        '<div class="toast" id="toast" role="status" aria-live="polite"></div>'
        f"<script>const API_BASE={api_base!r};const IS_PC_HUB={'true' if pc_hub else 'false'};\n"
        + JUKEBOX_JS
        + "\n"
        + JUKEBOX_ENGINE_JS
        + "\n"
        + _TRACK_RUNTIME_JS
        + "</script></body></html>"
    )


_TRACK_RUNTIME_JS = r"""
const SERVOS = [
  { id: 1, name: 'ID 1 夹爪开合', min: -65, max: 4, dur: 180, step: 5 },
  { id: 3, name: 'ID 3 腕部俯仰', min: 15, max: 88, dur: 140, step: 4 },
  { id: 4, name: 'ID 4 肘部接力', min: -86, max: -15, dur: 180, step: 4 },
  { id: 6, name: 'ID 6 底座偏航', min: -80, max: 80, dur: 420, step: 5 },
];
const COLOR_NAME = { red: '红', green: '绿', blue: '蓝' };
const PHASE_MAP = {
  track_s3: ['追踪中', ''], track_s3_lock: ['已锁稳', 'ok'],
  pursuit: ['找回中', 'warn'], scanning: ['扫视中', 'warn'],
  scan_pitch: ['上下扫视', 'warn'], scan_yaw: ['环绕搜索', 'warn'],
  not_found_alert: ['未找到 · 警报', 'warn'], not_found_idle: ['未找到 · 待机', ''],
  vision_only: ['待命', ''], vision_busy: ['手部入镜', 'warn'],
  hold: ['防抖保持', 'warn'],
};
const FM_MAP = {
  follow_fwd: '前进', follow_back: '后退', follow_yaw: '转向',
  follow_hold: '恒距', follow_shield: '防撞停', follow_wait: '等目标',
};

let cfg = { vision_mode: 'yolo_pc', track_color: 'all', power_mode: 'low', follow_me: false, board_song: false };
let curServos = { 1: -2, 3: 74, 4: -80, 6: 0 };
let isRunning = false, isEstop = false, dragging = null, syncedInit = false;
let pcOnline = false, pcRunning = false, userPinnedRobust = false, lastDetChk = 0;
let jukeboxOn = false, waveOn = false, bendOn = false, motorSongId = 0;
let audioCtx = null, noteTimer = null, songIdx = 0, activeMask = 0, rawMask = 0, rawMaskTs = 0;
let lastWaveTs = 0, lastOrderKey = '', lastDistCm = 30, events = [];
let autoStoppingServo = false;
function saveUiState() {
  try {
    localStorage.setItem('masterpi_console_state', JSON.stringify({
      cfg: cfg, userPinnedRobust: userPinnedRobust,
      jukeboxOn: jukeboxOn, waveOn: waveOn, bendOn: bendOn,
    }));
  } catch (_) {}
}
function loadUiState() {
  try {
    const raw = localStorage.getItem('masterpi_console_state');
    if (!raw) return;
    const s = JSON.parse(raw);
    if (s && s.cfg && typeof s.cfg === 'object') {
      if (['yolo_pc', 'robust'].includes(s.cfg.vision_mode)) cfg.vision_mode = s.cfg.vision_mode;
      if (['all', 'red', 'green', 'blue'].includes(s.cfg.track_color)) cfg.track_color = s.cfg.track_color;
      if (['low', 'high'].includes(s.cfg.power_mode)) cfg.power_mode = s.cfg.power_mode;
      if (typeof s.cfg.follow_me === 'boolean') cfg.follow_me = s.cfg.follow_me;
      if (typeof s.cfg.board_song === 'boolean') cfg.board_song = s.cfg.board_song;
    }
    if (typeof s.userPinnedRobust === 'boolean') userPinnedRobust = s.userPinnedRobust;
    if (typeof s.jukeboxOn === 'boolean') jukeboxOn = s.jukeboxOn;
    if (typeof s.waveOn === 'boolean') waveOn = s.waveOn;
    if (typeof s.bendOn === 'boolean') bendOn = s.bendOn;
    if (cfg.follow_me && cfg.track_color === 'all') cfg.track_color = 'green';
  } catch (_) {}
}
loadUiState();

function switchTab(n) {
  for (let i = 1; i <= 3; i++) {
    const btn = document.getElementById('tabBtn' + i);
    const pnl = document.getElementById('tabPanel' + i);
    const on = (i === n);
    if (btn) btn.setAttribute('aria-selected', on ? 'true' : 'false');
    if (pnl) pnl.hidden = !on;
  }
  if (n === 2 && typeof jbRefreshSummary === 'function') jbRefreshSummary('');
}

function fmtDeg(v) {
  const n = Math.round(v);
  const sign = n < 0 ? '-' : '';
  return sign + String(Math.abs(n)).padStart(3, '0') + '°';
}

function toast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.classList.add('show');
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.remove('show'), 2200);
}

async function api(path, method, body) {
  const opt = { method: method || 'GET', headers: {} };
  if (body !== undefined) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body); }
  const r = await fetch(API_BASE + path, opt);
  if (!r.ok) {
    let msg = 'HTTP ' + r.status;
    try { const j = await r.json(); if (j && j.detail) msg = j.detail; } catch (_) {}
    throw new Error(msg);
  }
  return r.json();
}

function buildServos() {
  document.getElementById('servoPanel').innerHTML = SERVOS.map(s => `
    <div>
      <div class="srv-top">
        <span class="srv-name">${s.name}</span>
        <span class="srv-val" id="sv${s.id}">${fmtDeg(curServos[s.id])}</span>
      </div>
      <div class="srv-ctrl">
        <button type="button" class="step-btn" aria-label="${s.name} 减小" onclick="nudge(${s.id},-${s.step})">−</button>
        <input class="caliper" type="range" id="sr${s.id}" min="${s.min}" max="${s.max}" value="${curServos[s.id]}"
          aria-label="${s.name}" aria-valuetext="${fmtDeg(curServos[s.id])}"
          onpointerdown="dragging=${s.id}" onpointerup="dragging=null" onpointercancel="dragging=null"
          oninput="onSlide(${s.id},this.value)"/>
        <button type="button" class="step-btn" aria-label="${s.name} 增大" onclick="nudge(${s.id},${s.step})">+</button>
      </div>
    </div>`).join('');
}

async function ensureStopForManualServo() {
  if (!isRunning || autoStoppingServo) return;
  autoStoppingServo = true;
  try {
    await api('/api/programs/stop', 'POST', {});
    isRunning = false; paintControls();
    toast('操作手动舵机，已自动停止追踪');
  } catch (e) { toast('自动停止追踪失败：' + e.message); }
  finally { autoStoppingServo = false; }
}
let slideTimers = {};
async function sendServo(id, val) {
  const s = SERVOS.find(x => x.id === id);
  const v = Math.max(s.min, Math.min(s.max, Math.round(val)));
  curServos[id] = v;
  const r = document.getElementById('sr' + id), l = document.getElementById('sv' + id);
  if (r) { r.value = v; r.setAttribute('aria-valuetext', fmtDeg(v)); }
  if (l) l.textContent = fmtDeg(v);
  await ensureStopForManualServo();
  api('/api/arm/servos', 'POST', { servos: { [String(id)]: v }, duration_ms: s.dur }).catch(e => toast('舵机通信异常：' + e.message));
}
function onSlide(id, val) {
  ensureStopForManualServo();
  const r = document.getElementById('sr' + id), l = document.getElementById('sv' + id);
  if (l) l.textContent = fmtDeg(val);
  if (r) r.setAttribute('aria-valuetext', fmtDeg(val));
  clearTimeout(slideTimers[id]);
  slideTimers[id] = setTimeout(() => sendServo(id, Number(val)), id === 6 ? 130 : 60);
}
function nudge(id, d) { sendServo(id, (curServos[id] || 0) + d); }
"""

_TRACK_RUNTIME_JS += r"""
function buildParams() {
  const highV = cfg.power_mode === 'high';
  const tc = (cfg.follow_me && cfg.track_color === 'all') ? 'green' : cfg.track_color;
  const vmode = (pcOnline && cfg.vision_mode === 'yolo_pc') ? 'yolo_pc' : 'robust';
  return {
    vision_mode: vmode,
    vision_only: true,
    track_s3: true,
    use_s4: true,
    use_s6: (!cfg.follow_me) && highV,
    use_chassis: (!cfg.follow_me) && (!highV),
    follow_me: !!cfg.follow_me,
    s6_range: 22,
    use_s1: false,
    track_color: tc,
    board_song: !!cfg.board_song,
    chassis_speed: 62,
    follow_speed: 62,
    follow_size: 92,
    max_area: 22000,
  };
}

function paintControls() {
  document.getElementById('pw-low').classList.toggle('active', cfg.power_mode !== 'high');
  document.getElementById('pw-high').classList.toggle('active', cfg.power_mode === 'high');
  document.getElementById('tm-spot').classList.toggle('active', !cfg.follow_me);
  document.getElementById('tm-follow').classList.toggle('active', !!cfg.follow_me);

  const colSeg = document.getElementById('colSeg');
  const colAll = document.getElementById('col-all');
  if (cfg.follow_me) {
    colSeg.className = 'seg seg-3';
    colAll.style.display = 'none';
    if (cfg.track_color === 'all') cfg.track_color = 'green';
  } else {
    colSeg.className = 'seg seg-4';
    colAll.style.display = '';
  }
  document.getElementById('colHint').textContent = cfg.follow_me ? '单色目标' : '全部为多块几何中心';
  ['all', 'red', 'green', 'blue'].forEach(c => {
    const el = document.getElementById('col-' + c);
    if (el) el.classList.toggle('active', cfg.track_color === c);
  });

  const vy = document.getElementById('vm-yolo');
  const vr = document.getElementById('vm-robust');
  vy.disabled = !pcOnline;
  const effYolo = pcOnline && cfg.vision_mode === 'yolo_pc';
  vy.classList.toggle('active', effYolo);
  vr.classList.toggle('active', !effYolo);

  document.getElementById('fn-song').classList.toggle('active', jukeboxOn);
  document.getElementById('fn-wave').classList.toggle('active', waveOn);
  document.getElementById('fn-bend').classList.toggle('active', bendOn);
  const bz = document.getElementById('fn-buzz');
  const md = document.getElementById('motorDrawer');
  if (bz) bz.className = 'cmd-card' + ((motorSongId > 0 || (md && md.classList.contains('open'))) ? ' active' : '');
  for (let i = 1; i <= 7; i++) {
    const btn = document.getElementById('ms-' + i);
    if (btn) btn.classList.toggle('active', motorSongId === i);
  }
  for (let m = 1; m <= 7; m++) {
    const card = document.getElementById('jbl-' + m);
    if (card) card.classList.toggle('playing', jukeboxOn && activeMask === m);
  }
}

async function pushParams() {
  if (!isRunning) return;
  try { await api('/api/programs/params', 'POST', { params: buildParams() }); }
  catch (e) { toast('参数更新失败：' + e.message); }
}

async function setColor(c) {
  if (cfg.follow_me && c === 'all') return;
  cfg.track_color = c; saveUiState(); paintControls(); await pushParams();
  toast('目标：' + (c === 'all' ? '全部几何中心' : COLOR_NAME[c]));
}
async function setVisionMode(m) {
  if (m === 'yolo_pc' && !pcOnline) { toast('未检测到 PC 算力连接'); return; }
  userPinnedRobust = (m === 'robust');
  cfg.vision_mode = m; saveUiState(); paintControls(); await pushParams();
  toast(m === 'yolo_pc' ? '已切换 PC YOLO' : '已切换本机规则');
}
async function setPowerMode(m) {
  cfg.power_mode = m; saveUiState(); paintControls(); await pushParams();
  toast(m === 'high' ? '高电压：ID 6 转向' : '低电压：麦轮转');
}
async function setTrackBehavior(b) {
  cfg.follow_me = (b === 'follow');
  if (cfg.follow_me && cfg.track_color === 'all') cfg.track_color = 'green';
  saveUiState(); paintControls(); await pushParams();
  toast(cfg.follow_me ? '已切换恒距跟随' : '已切换原地追随');
}
"""

_TRACK_RUNTIME_JS += r"""
async function startTrack() {
  try {
    await api('/api/programs/sonar_retreat_alert/start', 'POST', { params: buildParams() });
    isRunning = true; toast('已开启追踪');
  } catch (e) { toast('启动失败：' + e.message); }
}
async function stopTrack() {
  try { await api('/api/programs/stop', 'POST', {}); isRunning = false; toast('已停止追踪'); }
  catch (e) { toast('停止失败：' + e.message); }
}
async function toggleEstop() {
  try {
    await api(isEstop ? '/api/estop/clear' : '/api/estop', 'POST', {});
    toast(isEstop ? '已解除急停' : '已触发急停');
  } catch (e) { toast(e.message); }
}

function addEvt(txt) {
  const tm = new Date().toTimeString().slice(0, 8);
  events.unshift(tm + '  ' + txt);
  if (events.length > 4) events.pop();
  const el = document.getElementById('evtLine');
  if (el) el.innerHTML = events.map(s => s.replace(/</g, '&lt;')).join('<br/>');
}
function playTone(freq, durS, gainVal) { jbEnsureAudio(); jbPlayVoice(freq, durS, 'triangle', gainVal || 0.06); }
function toggleJukebox() {
  jbEnsureAudio(); jukeboxOn = !jukeboxOn; saveUiState(); paintControls();
  if (jukeboxOn) { jbStartCurrent(); addEvt('开启点唱机'); } else jbStopTimers();
}
function toggleWave() { waveOn = !waveOn; saveUiState(); paintControls(); toast(waveOn ? '挥手切色已开启' : '挥手切色已关闭'); }
function togglePitchBend() { bendOn = !bendOn; saveUiState(); paintControls(); toast(bendOn ? '距离变调已开启' : '距离变调已关闭'); }
if (jukeboxOn) {
  const _unlockJb = () => { if (jukeboxOn) { jbEnsureAudio(); jbStartCurrent(); } };
  window.addEventListener('pointerdown', _unlockJb, { once: true });
  window.addEventListener('keydown', _unlockJb, { once: true });
}
function toggleMotorDrawer() {
  const md = document.getElementById('motorDrawer');
  if (md) md.classList.toggle('open');
  paintControls();
}
async function playMotorSong(id) {
  if (motorSongId === id) { await stopMotorSong(); return; }
  try {
    const r = await api('/api/motor_songs/play', 'POST', { song_id: id, loop: false });
    motorSongId = r.song_id || id;
    paintControls();
    addEvt('麦轮唱曲 ' + (r.name || id));
    toast('麦轮播放：' + (r.name || id));
  } catch (e) { toast(e.message || '播放失败'); }
}
async function stopMotorSong() {
  try { await api('/api/motor_songs/stop', 'POST', {}); } catch (_) {}
  motorSongId = 0; paintControls(); toast('已停止麦轮唱曲');
}

async function pollPcHub() {
  if (!IS_PC_HUB) return;
  try {
    const d = await (await fetch('/pc/status')).json();
    pcRunning = !!d.yolo.running;
    if (pcRunning !== pcOnline) {
      pcOnline = pcRunning;
      if (pcOnline && !userPinnedRobust) cfg.vision_mode = 'yolo_pc';
      if (!pcOnline && cfg.vision_mode === 'yolo_pc') cfg.vision_mode = 'robust';
      paintControls();
    }
    const btn = document.getElementById('pcYoloBtn');
    if (btn) {
      btn.textContent = pcRunning ? '停止' : '启动';
      btn.className = 'btn-flat ' + (pcRunning ? 'danger' : 'solid');
    }
    const fb = document.getElementById('pcFpsBadge');
    if (fb) fb.textContent = pcRunning ? `${d.yolo.fps.toFixed(1)} FPS · ${d.yolo.det_count} BLK` : 'STANDBY';
    const sel = document.getElementById('pcModelSel');
    if (sel && d.models && sel.options.length !== d.models.length) {
      sel.innerHTML = d.models.map(m => `<option value="${m.path}"${m.path === d.yolo.model ? ' selected' : ''}>${m.label}</option>`).join('');
    }
    const chip = document.getElementById('pcChip');
    const dot = document.getElementById('pcDot');
    chip.className = 'pc-pill' + (pcRunning ? ' ok' : '');
    if (dot) dot.className = 'blink-sq ' + (pcRunning ? 'ok live' : 'off');
    document.getElementById('pcChipText').textContent = pcRunning ? `PC ONLINE · ${d.yolo.fps.toFixed(0)}FPS` : 'PC STANDBY';
  } catch (_) {}
}
async function togglePcYolo() {
  const model = (document.getElementById('pcModelSel') || {}).value || '';
  await fetch(pcRunning ? '/pc/yolo/stop' : '/pc/yolo/start', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model }),
  });
  pollPcHub();
}
async function savePiIp() {
  const inp = document.getElementById('piIpInp');
  const pi = inp ? inp.value.trim() : '';
  if (!pi) return;
  await fetch('/pc/config', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pi }) });
  document.getElementById('camFeed').src = '/pi/stream?t=' + Date.now();
  const amb = document.getElementById('ambientFeed');
  if (amb) { amb.classList.remove('is-offline'); amb.src = '/pi/stream?t=' + Date.now(); }
  const fi = document.getElementById('footIp');
  if (fi) fi.textContent = pi;
  toast('已切换树莓派：' + pi);
}
"""

_TRACK_RUNTIME_JS += r"""
async function poll() {
  try {
    const t = await api('/api/telemetry');
    isRunning = t.active_program === 'sonar_retreat_alert' && t.program_state === 'running';
    isEstop = !!t.estop;
    document.getElementById('runDot').className = 'blink-sq ' + (isRunning ? 'ok live' : 'off');
    const distTxt = typeof t.ultrasonic_cm === 'number' ? t.ultrasonic_cm.toFixed(1) : '--';
    document.getElementById('distVal').textContent = distTxt;
    const bv = document.getElementById('battVal');
    bv.textContent = typeof t.battery_v === 'number' ? t.battery_v.toFixed(2) : '--';
    const eb = document.getElementById('estopBtn');
    eb.className = 'btn-estop' + (isEstop ? ' active' : '');
    const et = document.getElementById('estopTxt');
    if (et) et.textContent = isEstop ? 'CLEAR ESTOP [UNLOCK]' : 'EMERGENCY STOP [⇧ESC]';

    if (typeof t.ultrasonic_cm === 'number') {
      lastDistCm = t.ultrasonic_cm;
      const nowMs = Date.now();
      if (waveOn && isRunning && t.ultrasonic_cm > 1.0 && t.ultrasonic_cm < 15.0 && (nowMs - lastWaveTs) > 1400) {
        lastWaveTs = nowMs;
        const seq = cfg.follow_me ? ['red', 'green', 'blue'] : ['all', 'red', 'green', 'blue'];
        const nxt = seq[(seq.indexOf(cfg.track_color) + 1) % seq.length];
        setColor(nxt); addEvt('挥手切至 ' + (nxt === 'all' ? '全部' : COLOR_NAME[nxt]));
        if (audioCtx && audioCtx.state === 'running') playTone(880, 0.08, 0.06);
      }
    }

    if (t.servos) {
      SERVOS.forEach(s => {
        const v = t.servos[String(s.id)];
        if (typeof v === 'number' && dragging !== s.id) {
          curServos[s.id] = v;
          const r = document.getElementById('sr' + s.id), l = document.getElementById('sv' + s.id);
          if (r) { r.value = v; r.setAttribute('aria-valuetext', fmtDeg(v)); }
          if (l) l.textContent = fmtDeg(v);
        }
      });
    }

    const mt = t.mission_telemetry || {};
    let nextPc = Boolean(pcRunning || mt.pc_yolo_online || mt.det_source === 'yolo_pc');
    if (!isRunning && !pcRunning && (Date.now() - lastDetChk) > 1200) {
      lastDetChk = Date.now();
      try {
        const d = await api('/api/vision/detections');
        nextPc = (typeof d.age_s === 'number' && d.age_s < 1.2);
      } catch (_) {}
    } else if (!isRunning && !pcRunning) {
      nextPc = pcOnline;
    }
    if (nextPc !== pcOnline) {
      pcOnline = nextPc;
      if (pcOnline && !userPinnedRobust) cfg.vision_mode = 'yolo_pc';
      if (!pcOnline && cfg.vision_mode === 'yolo_pc') cfg.vision_mode = 'robust';
      paintControls();
    }
    if (!syncedInit && isRunning && mt.det_source) {
      syncedInit = true;
      cfg.power_mode = mt.use_s6 ? 'high' : 'low';
      cfg.follow_me = !!mt.follow_me;
      if (mt.track_color) cfg.track_color = mt.track_color;
      if (cfg.follow_me && cfg.track_color === 'all') cfg.track_color = 'green';
      if (mt.det_source === 'yolo_pc') { cfg.vision_mode = 'yolo_pc'; userPinnedRobust = false; }
      else if (mt.det_source === 'robust') { cfg.vision_mode = 'robust'; userPinnedRobust = true; }
      paintControls();
    }

    if (!IS_PC_HUB) {
      const chip = document.getElementById('pcChip');
      const dot = document.getElementById('pcDot');
      chip.className = 'pc-pill' + (pcOnline ? ' ok' : '');
      if (dot) dot.className = 'blink-sq ' + (pcOnline ? 'ok live' : 'off');
      document.getElementById('pcChipText').textContent = pcOnline ? 'PC ONLINE' : 'STANDALONE';
      const ms = document.getElementById('pcModalStat');
      if (ms) ms.textContent = pcOnline ? 'PC YOLO ACTIVE' : 'STANDALONE';
    }
    const srcLabel = mt.det_source === 'yolo_pc' ? 'PC YOLO' : (mt.det_source === 'fb:robust' ? '回退本机' : '本机规则');
    document.getElementById('srcSub').textContent = srcLabel;
    const ct = document.getElementById('camTagText');
    if (ct) ct.textContent = mt.det_source === 'yolo_pc' ? 'CAM-01 // YOLO11N · LIVE' : 'CAM-01 // ROBUST · LIVE';
    const fs = document.getElementById('footStatus');
    if (fs) fs.textContent = 'SESSION AUTHORIZED · ' + (pcOnline ? 'PC YOLO LINKED' : 'STANDALONE PI');

    const rgb = Array.isArray(mt.mixed_rgb) && mt.mixed_rgb.length === 3 ? mt.mixed_rgb : (t.sonar_rgb || [0, 0, 0]);
    document.getElementById('rgbSwatch').style.background = `rgb(${rgb[0]},${rgb[1]},${rgb[2]})`;

    const tp = mt.target_pose;
    document.getElementById('distBig').textContent = (tp && typeof tp.dist_cm === 'number') ? tp.dist_cm.toFixed(1) : (typeof t.ultrasonic_cm === 'number' ? t.ultrasonic_cm.toFixed(1) : '--.-');
    document.getElementById('azBig').textContent = (tp && typeof tp.az_deg === 'number') ? ((tp.az_deg >= 0 ? '+' : '') + tp.az_deg.toFixed(1) + '°') : '--.-°';

    const pill = document.getElementById('phasePill');
    if (isRunning && mt.phase) {
      const info = PHASE_MAP[mt.phase] || [mt.phase, ''];
      const fm = mt.follow_me && FM_MAP[mt.follow_state] ? ` · ${FM_MAP[mt.follow_state]}` : '';
      pill.textContent = info[0] + fm;
    } else {
      pill.textContent = isEstop ? '急停锁定' : '已停止';
    }

    const order = Array.isArray(mt.cube_order) ? mt.cube_order : [];
    const cnt = typeof mt.cube_count === 'number' ? mt.cube_count : order.length;
    document.getElementById('lockBig').textContent = String(cnt).padStart(2, '0') + '/03';
    document.getElementById('orderPill').textContent = order.length ? order.map(c => COLOR_NAME[c] || c).join(' / ') : '待机';
    const mask = typeof mt.cube_mask === 'number' ? mt.cube_mask : 0;
    const bin = mask.toString(2).padStart(3, '0');
    document.getElementById('maskBig').textContent = bin;
    document.getElementById('songPill').textContent = jbSongName(mask);
    if (jukeboxOn && jbAudioEl && !jbAudioEl.paused) jbAudioEl.playbackRate = jbBend();
    const okKey = order.join(',');
    if (isRunning && okKey !== lastOrderKey) {
      if (lastOrderKey !== '') addEvt('排位 ' + (order.length ? order.map(c => COLOR_NAME[c]).join('/') : '空台'));
      lastOrderKey = okKey;
    }
    if (mask !== rawMask) { rawMask = mask; rawMaskTs = Date.now(); }
    if (mask !== activeMask && (Date.now() - rawMaskTs) >= 350) {
      activeMask = mask;
      if (jukeboxOn) { addEvt(`切曲 ${bin} ${jbSongName(mask)}`); jbStartCurrent(); }
      paintControls();
    }
    if (motorSongId > 0) {
      const ms = await api('/api/motor_songs');
      if (!ms.playing && motorSongId > 0) { motorSongId = 0; paintControls(); }
    }
  } catch (_) {}
}

function switchUiTheme(t) {
  saveUiState();
  try {
    localStorage.setItem('masterpi_ui_theme', t);
    document.cookie = 'masterpi_ui_theme=' + t + '; path=/; max-age=31536000; SameSite=Lax';
  } catch (_) {}
  const base = IS_PC_HUB ? '/' : '/track';
  location.href = base + '?theme=' + encodeURIComponent(t);
}
function tickClock() {
  const el = document.getElementById('footClock');
  if (el) el.textContent = new Date().toTimeString().slice(0, 8);
}
window.addEventListener('keydown', ev => {
  if (ev.key === 'Escape' && ev.shiftKey) { ev.preventDefault(); toggleEstop(); }
});

buildServos();
paintControls();
tickClock();
setInterval(tickClock, 1000);
poll();
setInterval(poll, 280);
if (IS_PC_HUB) { pollPcHub(); setInterval(pollPcHub, 1200); }
"""

TRACK_HTML: str = render_track_html(pc_hub=False)
