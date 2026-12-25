"""Refined de-ai-ui Hardware Console for MasterPi (Standalone Pi & Unified PC Hub)."""

from __future__ import annotations

from .console_design import CONSOLE_CSS, ICONS
from .jukebox_ui import JUKEBOX_ENGINE_JS, JUKEBOX_JS


def render_track_html(pc_hub: bool = False, pi_ip: str = "10.244.105.110") -> str:
    api_base = "/pi" if pc_hub else ""
    nav_cls = "nav-tabs show" if pc_hub else "nav-tabs"
    pc_sec_style = "" if pc_hub else "display:none"
    return (
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"/>'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"/>'
        "<title>MasterPi 控制台</title>"
        f"<style>{CONSOLE_CSS}</style></head><body>"
        '<header class="topbar">'
        '<div class="brand-group">'
        '<div class="brand"><span class="dot" id="runDot"></span><span>MasterPi</span></div>'
        f'<nav class="{nav_cls}">'
        '<button class="nav-tab active" onclick="location.href=\'/\'">控制中心</button>'
        '<button class="nav-tab desktop-only" onclick="location.href=\'/studio\'">样本与训练</button>'
        "</nav></div>"
        '<div class="top-metrics">'
        f'<button class="t-link" id="pcChip" onclick="openPcModal()">{ICONS["cpu"]}<span id="pcChipText">本机运行</span></button>'
        '<span class="v-sep"></span>'
        '<span class="t-item num"><span class="t-lbl">超声</span><span class="t-val" id="distVal">--</span><span class="t-unit">cm</span></span>'
        '<span class="v-sep"></span>'
        '<span class="t-item num"><span class="t-lbl">电压</span><span class="t-val" id="battVal">--</span><span class="t-unit">V</span></span>'
        '<span class="v-sep"></span>'
        '<button class="btn-estop" id="estopBtn" onclick="toggleEstop()">急停</button>'
        "</div></header>"
        '<main class="workbench">'
        '<section class="panel">'
        '<div class="stage-pad">'
        f'<div class="video-wrap"><img id="camFeed" src="{api_base}/stream" alt="MasterPi 实时画面"/></div>'
        "</div>"
        '<div class="readout-strip">'
        '<div class="ro-cell"><div class="ro-k">运行状态</div><div class="ro-v num" id="phasePill">已停止</div></div>'
        '<div class="ro-cell"><div class="ro-k">识别方块</div><div class="ro-v num"><span class="swatch" id="rgbSwatch"></span><span id="orderPill">0/3 · 待机</span></div></div>'
        '<div class="ro-cell"><div class="ro-k">状态编码</div><div class="ro-v num" id="songPill">000 · 静默待机</div></div>'
        "</div>"
        '<div class="util-bar">'
        '<div class="util-group">'
        f'<button class="ubtn" id="fn-song" onclick="toggleJukebox()">{ICONS["music"]}<span>点唱机</span></button>'
        f'<button class="ubtn" id="fn-wave" onclick="toggleWave()">{ICONS["hand"]}<span>挥手切色</span></button>'
        f'<button class="ubtn" id="fn-bend" onclick="togglePitchBend()">{ICONS["wave"]}<span>距离变调</span></button>'
        f'<button class="ubtn" id="fn-buzz" onclick="toggleMotorDrawer()">{ICONS["music"]}<span>麦轮唱曲</span></button>'
        f'<button class="ubtn" id="fn-local" onclick="jbToggleDrawer()">{ICONS["folder"]}<span>音频槽位</span></button>'
        "</div>"
        '<div class="evt-caption num" id="evtLine">等待识别方块</div>'
        "</div>"
        '<div class="drawer" id="jbDrawer">'
        '<div id="jbStatusWrap" style="grid-column:1/-1;display:flex;flex-direction:column;gap:6px;padding:2px 0 4px">'
        '<div id="jbStatusText" class="num" style="font-size:12px;color:var(--ink-2)">正在读取树莓派槽位...</div>'
        '<div id="jbProgTrack" style="display:none;height:6px;background:var(--hairline);border-radius:3px;overflow:hidden">'
        '<div id="jbProgBar" style="height:100%;width:0%;background:var(--accent);transition:width 80ms linear"></div>'
        '</div>'
        '</div>'
        '<label class="slot num" id="jbl-1">001 选音频<input type="file" accept="audio/*" hidden onchange="jbBindFile(1,this)"/></label>'
        '<label class="slot num" id="jbl-2">010 选音频<input type="file" accept="audio/*" hidden onchange="jbBindFile(2,this)"/></label>'
        '<label class="slot num" id="jbl-3">011 选音频<input type="file" accept="audio/*" hidden onchange="jbBindFile(3,this)"/></label>'
        '<label class="slot num" id="jbl-4">100 选音频<input type="file" accept="audio/*" hidden onchange="jbBindFile(4,this)"/></label>'
        '<label class="slot num" id="jbl-5">101 选音频<input type="file" accept="audio/*" hidden onchange="jbBindFile(5,this)"/></label>'
        '<label class="slot num" id="jbl-6">110 选音频<input type="file" accept="audio/*" hidden onchange="jbBindFile(6,this)"/></label>'
        '<label class="slot num" id="jbl-7">111 选音频<input type="file" accept="audio/*" hidden onchange="jbBindFile(7,this)"/></label>'
        '<button class="slot" onclick="jbSyncLocalToPi()">同步至树莓派</button>'
        '<button class="slot" onclick="jbClearAll()">清空已存</button>'
        "</div>"
        '<div class="drawer" id="motorDrawer">'
        '<button class="slot num" id="ms-1" onclick="playMotorSong(1)">001 小星星</button>'
        '<button class="slot num" id="ms-2" onclick="playMotorSong(2)">010 欢乐颂</button>'
        '<button class="slot num" id="ms-3" onclick="playMotorSong(3)">011 铃儿响叮当</button>'
        '<button class="slot num" id="ms-4" onclick="playMotorSong(4)">100 帝国进行曲</button>'
        '<button class="slot num" id="ms-5" onclick="playMotorSong(5)">101 生日快乐</button>'
        '<button class="slot num" id="ms-6" onclick="playMotorSong(6)">110 两只老虎</button>'
        '<button class="slot num" id="ms-7" onclick="playMotorSong(7)">111 超级马里奥</button>'
        '<button class="slot" onclick="stopMotorSong()">停止</button>'
        "</div></section>"
        '<aside class="panel">'
        '<div class="sec">'
        '<div class="sec-head"><span class="sec-title">任务控制</span><span class="sec-note num" id="srcSub">等待连接</span></div>'
        '<div class="cta-row">'
        f'<button class="btn btn-primary" id="startBtn" onclick="startTrack()">{ICONS["play"]}<span>开启追踪</span></button>'
        f'<button class="btn" id="stopBtn" onclick="stopTrack()">{ICONS["stop"]}<span>停止</span></button>'
        "</div></div>"
        '<div class="sec">'
        '<div class="sec-head"><span class="sec-title">追踪目标</span><span class="sec-note" id="colHint">全部为多块几何中心</span></div>'
        '<div class="seg seg-4" id="colSeg">'
        '<button class="seg-btn active" id="col-all" onclick="setColor(\'all\')">全部</button>'
        '<button class="seg-btn" id="col-red" onclick="setColor(\'red\')"><span class="dot red"></span>红</button>'
        '<button class="seg-btn" id="col-green" onclick="setColor(\'green\')"><span class="dot green"></span>绿</button>'
        '<button class="seg-btn" id="col-blue" onclick="setColor(\'blue\')"><span class="dot blue"></span>蓝</button>'
        "</div>"
        '<div class="kv-list">'
        '<div class="kv-row"><span class="kv-lbl">追踪方式</span>'
        '<div class="seg seg-2 kv-seg">'
        '<button class="seg-btn active" id="tm-spot" onclick="setTrackBehavior(\'spot\')">原地追随</button>'
        '<button class="seg-btn" id="tm-follow" onclick="setTrackBehavior(\'follow\')">恒距跟随</button>'
        "</div></div>"
        '<div class="kv-row"><span class="kv-lbl">供电模式</span>'
        '<div class="seg seg-2 kv-seg">'
        '<button class="seg-btn active" id="pw-low" onclick="setPowerMode(\'low\')">低压 · 麦轮</button>'
        '<button class="seg-btn" id="pw-high" onclick="setPowerMode(\'high\')">高压 · ID6</button>'
        "</div></div>"
        '<div class="kv-row"><span class="kv-lbl">视觉引擎</span>'
        '<div class="seg seg-2 kv-seg">'
        '<button class="seg-btn" id="vm-yolo" onclick="setVisionMode(\'yolo_pc\')" disabled>PC YOLO</button>'
        '<button class="seg-btn active" id="vm-robust" onclick="setVisionMode(\'robust\')">本机规则</button>'
        "</div></div>"
        "</div></div>"
        f'<div class="sec" id="pcSec" style="{pc_sec_style}">'
        '<div class="sec-head"><span class="sec-title">PC 算力服务</span><span class="sec-note num" id="pcFpsBadge">未启动</span></div>'
        '<div class="pc-line" style="margin-bottom:8px">'
        '<select class="pc-select" id="pcModelSel" style="flex:1"></select>'
        '<button class="btn btn-primary btn-sm" id="pcYoloBtn" onclick="togglePcYolo()">启动</button>'
        "</div>"
        '<div class="pc-line">'
        f'<input class="pc-input" id="piIpInp" value="{pi_ip}" placeholder="树莓派 IP"/>'
        '<button class="btn btn-sm" onclick="savePiIp()">切换</button>'
        '<button class="btn btn-sm desktop-only" onclick="location.href=\'/studio\'">标注</button>'
        "</div></div>"
        '<div class="sec">'
        '<div class="sec-head"><span class="sec-title">手动舵机</span><span class="sec-note">ID 5 已禁用</span></div>'
        '<div class="srv-list" id="servoPanel"></div>'
        "</div></aside></main>"
        '<div class="modal-mask" id="pcModal" onclick="if(event.target===this)closePcModal()">'
        '<div class="modal">'
        '<div class="sec-head" style="margin-bottom:0"><span class="sec-title" style="color:var(--ink);font-size:14px">PC 算力连接</span><button class="btn btn-sm" onclick="closePcModal()">关闭</button></div>'
        '<div style="font-size:13px;color:var(--ink-2);line-height:1.6">未连 PC 时默认使用树莓派本机规则。在电脑运行以下命令后打开 <span class="num" style="color:var(--ink);font-weight:600">http://localhost:8090</span> 即可启用 PC YOLO 与样本标注：</div>'
        f'<div class="code-box">python yolo_pc/pc_hub.py --pi {pi_ip}</div>'
        '<div class="pc-line" style="justify-content:space-between"><span class="sec-note" id="pcModalStat">检测中</span><button class="btn btn-primary btn-sm" onclick="closePcModal()">确定</button></div>'
        "</div></div>"
        '<div class="toast" id="toast"></div>'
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
  { id: 3, name: 'ID 3 腕俯仰', min: 15, max: 88, dur: 140, step: 4 },
  { id: 4, name: 'ID 4 肘俯仰', min: -86, max: -15, dur: 180, step: 4 },
  { id: 6, name: 'ID 6 底座左右', min: -80, max: 80, dur: 420, step: 5 },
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
let curServos = { 3: 74, 4: -80, 6: 0 };
let isRunning = false, isEstop = false, dragging = null, syncedInit = false;
let pcOnline = false, pcRunning = false, userPinnedRobust = false, lastDetChk = 0;
let jukeboxOn = false, waveOn = false, bendOn = false;
let audioCtx = null, noteTimer = null, songIdx = 0, activeMask = 0, rawMask = 0, rawMaskTs = 0;
let lastWaveTs = 0, lastOrderKey = '', lastDistCm = 30, events = [];

function toast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.classList.add('show');
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.remove('show'), 2000);
}

async function api(path, method, body) {
  const opt = { method: method || 'GET', headers: {} };
  if (body !== undefined) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body); }
  const r = await fetch(API_BASE + path, opt);
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r.json();
}

function buildServos() {
  document.getElementById('servoPanel').innerHTML = SERVOS.map(s => `
    <div>
      <div class="srv-top">
        <span class="srv-name">${s.name}</span>
        <span class="srv-val num" id="sv${s.id}">${curServos[s.id]}°</span>
      </div>
      <div class="srv-ctrl">
        <button class="step-btn" onclick="nudge(${s.id},-${s.step})">−</button>
        <input class="slim" type="range" id="sr${s.id}" min="${s.min}" max="${s.max}" value="${curServos[s.id]}"
          onpointerdown="dragging=${s.id}" onpointerup="dragging=null" onpointercancel="dragging=null"
          oninput="onSlide(${s.id},this.value)"/>
        <button class="step-btn" onclick="nudge(${s.id},${s.step})">+</button>
      </div>
    </div>`).join('');
}

let slideTimers = {};
function sendServo(id, val) {
  const s = SERVOS.find(x => x.id === id);
  const v = Math.max(s.min, Math.min(s.max, Math.round(val)));
  curServos[id] = v;
  const r = document.getElementById('sr' + id), l = document.getElementById('sv' + id);
  if (r) r.value = v;
  if (l) l.textContent = v + '°';
  api('/api/arm/servos', 'POST', { servos: { [String(id)]: v }, duration_ms: s.dur }).catch(e => toast('舵机通信异常：' + e.message));
}
function onSlide(id, val) {
  const l = document.getElementById('sv' + id);
  if (l) l.textContent = Math.round(val) + '°';
  clearTimeout(slideTimers[id]);
  slideTimers[id] = setTimeout(() => sendServo(id, Number(val)), id === 6 ? 130 : 60);
}
function nudge(id, d) { sendServo(id, (curServos[id] || 0) + d); }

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
  bz.className = 'ubtn' + ((motorSongId > 0 || (md && md.classList.contains('open'))) ? ' active' : '');
  bz.querySelector('span').textContent = motorSongId > 0 ? '麦轮:唱' : '麦轮唱曲';
  for (let i = 1; i <= 7; i++) {
    const btn = document.getElementById('ms-' + i);
    if (btn) btn.style.borderColor = (motorSongId === i ? 'var(--accent)' : '');
    if (btn) btn.style.color = (motorSongId === i ? 'var(--accent)' : '');
  }
}

async function pushParams() {
  if (!isRunning) return;
  try { await api('/api/programs/params', 'POST', { params: buildParams() }); }
  catch (e) { toast('参数更新失败：' + e.message); }
}

async function setColor(c) {
  if (cfg.follow_me && c === 'all') return;
  cfg.track_color = c; paintControls(); await pushParams();
  toast('目标：' + (c === 'all' ? '全部几何中心' : COLOR_NAME[c]));
}
async function setVisionMode(m) {
  if (m === 'yolo_pc' && !pcOnline) { toast('未检测到 PC 算力连接'); return; }
  userPinnedRobust = (m === 'robust');
  cfg.vision_mode = m; paintControls(); await pushParams();
  toast(m === 'yolo_pc' ? '已切换 PC YOLO' : '已切换本机规则');
}
async function setPowerMode(m) {
  cfg.power_mode = m; paintControls(); await pushParams();
  toast(m === 'high' ? '高电压：ID 6 转向' : '低电压：麦轮转');
}
async function setTrackBehavior(b) {
  cfg.follow_me = (b === 'follow');
  if (cfg.follow_me && cfg.track_color === 'all') cfg.track_color = 'green';
  paintControls(); await pushParams();
  toast(cfg.follow_me ? '已切换恒距跟随' : '已切换原地追随');
}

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
  events.unshift(tm + ' ' + txt);
  if (events.length > 2) events.pop();
  document.getElementById('evtLine').textContent = events[0];
}
function playTone(freq, durS, gainVal) { jbEnsureAudio(); jbPlayVoice(freq, durS, 'triangle', gainVal || 0.06); }
function toggleJukebox() {
  jbEnsureAudio(); jukeboxOn = !jukeboxOn; paintControls();
  if (jukeboxOn) { jbStartCurrent(); addEvt('开启点唱机'); } else jbStopTimers();
}
function toggleWave() { waveOn = !waveOn; paintControls(); toast(waveOn ? '挥手切色已开启' : '挥手切色已关闭'); }
function togglePitchBend() { bendOn = !bendOn; paintControls(); toast(bendOn ? '距离变调已开启' : '距离变调已关闭'); }
let motorSongId = 0;
function toggleMotorDrawer() {
  const md = document.getElementById('motorDrawer');
  document.getElementById('jbDrawer').classList.remove('open');
  md.classList.toggle('open');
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
function jbToggleDrawer() {
  document.getElementById('motorDrawer').classList.remove('open');
  document.getElementById('jbDrawer').classList.toggle('open');
  paintControls();
}
function openPcModal() {
  if (IS_PC_HUB) { document.getElementById('pcSec').scrollIntoView({ behavior: 'smooth' }); return; }
  document.getElementById('pcModal').classList.add('open');
}
function closePcModal() { document.getElementById('pcModal').classList.remove('open'); }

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
    btn.textContent = pcRunning ? '停止' : '启动';
    btn.className = 'btn btn-sm ' + (pcRunning ? 'btn-danger' : 'btn-primary');
    document.getElementById('pcFpsBadge').textContent = pcRunning ? `${d.yolo.fps.toFixed(1)} FPS · ${d.yolo.det_count} 块` : '未启动';
    const sel = document.getElementById('pcModelSel');
    if (sel && d.models && sel.options.length !== d.models.length) {
      sel.innerHTML = d.models.map(m => `<option value="${m.path}"${m.path === d.yolo.model ? ' selected' : ''}>${m.label}</option>`).join('');
    }
    const chip = document.getElementById('pcChip');
    chip.className = 't-link' + (pcRunning ? ' ok' : '');
    document.getElementById('pcChipText').textContent = pcRunning ? `PC YOLO · ${d.yolo.fps.toFixed(0)} FPS` : 'PC 待机';
  } catch (_) {}
}
async function togglePcYolo() {
  const model = document.getElementById('pcModelSel').value;
  await fetch(pcRunning ? '/pc/yolo/stop' : '/pc/yolo/start', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model }),
  });
  pollPcHub();
}
async function savePiIp() {
  const pi = document.getElementById('piIpInp').value.trim();
  if (!pi) return;
  await fetch('/pc/config', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pi }) });
  document.getElementById('camFeed').src = '/pi/stream?t=' + Date.now();
  toast('已切换树莓派：' + pi);
}

async function poll() {
  try {
    const t = await api('/api/telemetry');
    isRunning = t.active_program === 'sonar_retreat_alert' && t.program_state === 'running';
    isEstop = !!t.estop;
    document.getElementById('runDot').className = 'dot' + (isRunning ? ' ok' : '');
    document.getElementById('distVal').textContent = typeof t.ultrasonic_cm === 'number' ? t.ultrasonic_cm.toFixed(1) : '--';
    const bv = document.getElementById('battVal');
    bv.textContent = typeof t.battery_v === 'number' ? t.battery_v.toFixed(2) : '--';
    bv.className = 't-val' + (t.battery_low ? ' warn' : '');
    const eb = document.getElementById('estopBtn');
    eb.className = 'btn-estop' + (isEstop ? ' active' : '');
    eb.textContent = isEstop ? '解除急停' : '急停';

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
          if (r) r.value = v;
          if (l) l.textContent = Math.round(v) + '°';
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
      document.getElementById('pcChip').className = 't-link' + (pcOnline ? ' ok' : '');
      document.getElementById('pcChipText').textContent = pcOnline ? 'PC 算力已连' : '本机运行';
      const ms = document.getElementById('pcModalStat');
      if (ms) ms.textContent = pcOnline ? '当前已接收 PC YOLO 数据' : '当前为树莓派本机运行';
    }
    document.getElementById('srcSub').textContent = mt.det_source === 'yolo_pc' ? 'PC YOLO' : (mt.det_source === 'fb:robust' ? '回退本机' : '本机规则');

    const rgb = Array.isArray(mt.mixed_rgb) && mt.mixed_rgb.length === 3 ? mt.mixed_rgb : (t.sonar_rgb || [0,0,0]);
    document.getElementById('rgbSwatch').style.background = `rgb(${rgb[0]},${rgb[1]},${rgb[2]})`;

    const pill = document.getElementById('phasePill');
    if (isRunning && mt.phase) {
      const info = PHASE_MAP[mt.phase] || [mt.phase, ''];
      const fm = mt.follow_me && FM_MAP[mt.follow_state] ? ` · ${FM_MAP[mt.follow_state]}` : '';
      const tp = mt.target_pose;
      const poseTxt = tp && typeof tp.dist_cm === 'number'
        ? ` · ${tp.dist_cm.toFixed(1)} cm / ${tp.az_deg >= 0 ? '+' : ''}${tp.az_deg.toFixed(1)}°`
        : (mt.area ? ` · ${mt.area.toLocaleString()} px` : '');
      pill.textContent = info[0] + fm + poseTxt;
      pill.className = 'ro-v num ' + info[1];
    } else {
      pill.textContent = isEstop ? '急停锁定' : '已停止';
      pill.className = 'ro-v num';
    }

    const order = Array.isArray(mt.cube_order) ? mt.cube_order : [];
    const cnt = typeof mt.cube_count === 'number' ? mt.cube_count : order.length;
    document.getElementById('orderPill').textContent = `${cnt}/3` + (order.length ? ' · ' + order.map(c => COLOR_NAME[c] || c).join(' / ') : ' · 待机');
    const mask = typeof mt.cube_mask === 'number' ? mt.cube_mask : 0;
    const bin = mask.toString(2).padStart(3, '0');
    document.getElementById('songPill').textContent = `${bin} · ${jbSongName(mask)}`;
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
    }
    if (motorSongId > 0) {
      const ms = await api('/api/motor_songs');
      if (!ms.playing && motorSongId > 0) { motorSongId = 0; paintControls(); }
    }
  } catch (_) {}
}

buildServos();
paintControls();
poll();
setInterval(poll, 280);
if (IS_PC_HUB) { pollPcHub(); setInterval(pollPcHub, 1200); }
"""

TRACK_HTML: str = render_track_html(pc_hub=False)
