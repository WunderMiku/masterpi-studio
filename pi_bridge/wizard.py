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

WIZARD_HTML: str = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1"/>
<title>MasterPi 4B 实机抓举引导向导</title>
<style>
  :root {
    --bg: #f8f9fa; --card: #ffffff; --ink: #202124; --muted: #5f6368;
    --line: #e0e3e7; --blue: #1a73e8; --blue-bg: #e8f0fe;
    --green: #188038; --green-bg: #e6f4ea; --red: #d93025; --red-bg: #fce8e6;
    --amber: #b06000; --amber-bg: #fef7e0;
  }
  * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
  body {
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "PingFang SC", "Microsoft YaHei", sans-serif;
    background: var(--bg); color: var(--ink); line-height: 1.5;
  }
  .topbar {
    position: sticky; top: 0; z-index: 20; background: #fff; border-bottom: 1px solid var(--line);
    padding: 12px 16px; display: flex; align-items: center; justify-content: space-between; gap: 10px;
  }
  .brand { font-size: 16px; font-weight: 700; display: flex; align-items: center; gap: 8px; }
  .dot { width: 10px; height: 10px; border-radius: 50%; background: var(--green); display: inline-block; }
  .estop {
    background: var(--red); color: #fff; border: none; border-radius: 999px;
    padding: 8px 16px; font-weight: 700; font-size: 13px; cursor: pointer;
  }
  .estop:active { transform: scale(0.96); }
  .wrap { max-width: 720px; margin: 0 auto; padding: 14px 14px 48px; }
  .stepper {
    display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; margin-bottom: 14px;
  }
  .step-pill {
    background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 8px 6px;
    text-align: center; font-size: 12px; color: var(--muted); cursor: pointer; transition: .15s;
  }
  .step-pill.active { background: var(--blue-bg); border-color: var(--blue); color: var(--blue); font-weight: 700; }
  .step-pill.done { background: var(--green-bg); border-color: var(--green); color: var(--green); font-weight: 600; }
  .card {
    background: var(--card); border: 1px solid var(--line); border-radius: 16px;
    padding: 16px; margin-bottom: 14px; box-shadow: 0 1px 3px rgba(0,0,0,0.04);
  }
  .video-box {
    position: relative; width: 100%; aspect-ratio: 4/3; background: #111827;
    border-radius: 12px; overflow: hidden; border: 1px solid var(--line);
  }
  .video-box img { width: 100%; height: 100%; object-fit: contain; display: block; }
  .video-bar {
    display: flex; align-items: center; justify-content: space-between; margin-top: 8px;
    font-size: 12px; color: var(--muted); flex-wrap: wrap; gap: 6px;
  }
  .chip-row { display: flex; gap: 8px; flex-wrap: wrap; margin: 10px 0; }
  .chip {
    border: 1px solid var(--line); background: #fff; border-radius: 999px;
    padding: 6px 14px; font-size: 13px; cursor: pointer; font-weight: 600;
  }
  .chip.sel-red { background: var(--red-bg); border-color: var(--red); color: var(--red); }
  .chip.sel-green { background: var(--green-bg); border-color: var(--green); color: var(--green); }
  .chip.sel-blue { background: var(--blue-bg); border-color: var(--blue); color: var(--blue); }
  h2 { margin: 0 0 6px; font-size: 18px; }
  p.desc { margin: 0 0 12px; font-size: 14px; color: var(--muted); }
  .btn-row { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
  button.btn {
    border: 1px solid var(--line); background: #fff; color: var(--ink);
    border-radius: 10px; padding: 10px 16px; font-size: 14px; font-weight: 600;
    cursor: pointer; flex: 1 1 auto; min-width: 110px;
  }
  button.btn:active { transform: scale(0.98); }
  button.btn-primary { background: var(--blue); border-color: var(--blue); color: #fff; }
  button.btn-green { background: var(--green); border-color: var(--green); color: #fff; }
  button.btn-warn { background: var(--amber-bg); border-color: #f9ab00; color: var(--amber); }
  .status-box {
    margin-top: 10px; padding: 10px 12px; border-radius: 10px; font-size: 13px;
    background: var(--bg); border: 1px solid var(--line); font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    white-space: pre-wrap; word-break: break-all;
  }
  .status-box.ok { background: var(--green-bg); border-color: #a8dab5; color: #0d652d; }
  .status-box.warn { background: var(--amber-bg); border-color: #fdd663; color: #8a4b00; }
  .grid-4 { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin: 10px 0; }
  .pt-card {
    border: 1px solid var(--line); border-radius: 10px; padding: 10px; font-size: 13px;
    background: var(--bg);
  }
  .pt-card.active { border-color: var(--blue); background: var(--blue-bg); }
  .pt-card.recorded { border-color: var(--green); background: var(--green-bg); }
  .hidden { display: none !important; }
</style>
</head>
<body>
<div class="topbar">
  <div class="brand"><span class="dot" id="connDot"></span> MasterPi 4B 抓举引导</div>
  <button class="estop" onclick="triggerEstop()">急停 E-STOP</button>
</div>

<div class="wrap">
  <!-- Stepper -->
  <div class="stepper">
    <div class="step-pill active" id="pill1" onclick="goStep(1)">1. 复位看桌</div>
    <div class="step-pill" id="pill2" onclick="goStep(2)">2. 主观吸色</div>
    <div class="step-pill" id="pill3" onclick="goStep(3)">3. 桌面标定</div>
    <div class="step-pill" id="pill4" onclick="goStep(4)">4. 试跑开抓</div>
  </div>

  <!-- Live Camera Card (shared across all steps) -->
  <div class="card">
    <div class="video-box">
      <img id="camView" alt="MasterPi 实时画面"/>
    </div>
    <div class="video-bar">
      <span id="camModeLabel">画面模式：主观颜色校验叠加（青框=吸色区 / 绿框=识别结果）</span>
      <span id="detectBrief">检测中...</span>
    </div>
    <div class="chip-row">
      <span style="font-size:13px;color:var(--muted);align-self:center;">目标色块：</span>
      <button class="chip sel-red" id="cRed" onclick="setColor('red')">红色 Red</button>
      <button class="chip" id="cGreen" onclick="setColor('green')">绿色 Green</button>
      <button class="chip" id="cBlue" onclick="setColor('blue')">蓝色 Blue</button>
    </div>
  </div>

  <!-- STEP 1: Safe Downward Observe -->
  <div class="card" id="step1">
    <h2>第 1 步：复位到俯视桌面位</h2>
    <p class="desc">点击下方按钮，机械臂会在 0.7 秒内平稳摆到 <b>-55° 俯视姿态</b>（绝不望天、不往后折）。请把色块放到小车正前方约 15~20 cm 的桌面上，确认画面能清楚看到它。</p>
    <div class="btn-row">
      <button class="btn btn-primary" onclick="doObserve()">摆到俯视桌面位</button>
      <button class="btn btn-green" onclick="goStep(2)">画面正常，下一步 →</button>
    </div>
    <div class="status-box" id="s1Log">等待复位...</div>
  </div>

  <!-- STEP 2: Subjective Color Calibration -->
  <div class="card hidden" id="step2">
    <h2>第 2 步：主观吸色 & 白平衡校验</h2>
    <p class="desc">先把色块摆到画面正中的<b>青色方框</b>里，点「一键吸色」；然后把色块在桌面上左右前后挪动，用你自己的眼睛确认<b>绿色框稳稳咬住方块且不乱框背景</b>。觉得偏紧/偏松可实时微调！</p>
    <div class="btn-row">
      <button class="btn btn-primary" onclick="doSampleColor()">一键吸色（青框内）</button>
      <button class="btn" onclick="adjustTol(1)">放宽 +</button>
      <button class="btn" onclick="adjustTol(-1)">收紧 -</button>
    </div>
    <div class="btn-row">
      <button class="btn" id="awbBtn" onclick="toggleAwb()">自动白平衡 AWB：开</button>
      <button class="btn" onclick="resetColor()">恢复默认</button>
      <button class="btn btn-green" onclick="markDone(2); goStep(3)">肉眼确认很准，下一步 →</button>
    </div>
    <div class="status-box" id="s2Log">加载当前颜色参数中...</div>
  </div>

  <!-- STEP 3: 4-Point Table Calibration -->
  <div class="card hidden" id="step3">
    <h2>第 3 步：4 点桌面位置标定（约 30 秒，可跳过）</h2>
    <p class="desc">为了把画面像素精准换算成机械臂抓取厘米坐标，依次把色块放到小车正前方桌面以下 4 个位置，确认上方绿框锁定后点「记录当前点」。如果以前标定过或想先试跑，可直接跳过。</p>
    <div class="grid-4" id="ptGrid"></div>
    <div class="btn-row">
      <button class="btn btn-primary" id="recPtBtn" onclick="recordCalibPoint()">记录第 1 点 (正中近 0, 14cm)</button>
      <button class="btn" onclick="resetCalibPoints()">重录 4 点</button>
    </div>
    <div class="btn-row">
      <button class="btn btn-warn" onclick="goStep(4)">先用已有/默认标定，跳过 →</button>
      <button class="btn btn-green hidden" id="saveCalibBtn" onclick="submitTableCalib()">保存 4 点标定并下一步 →</button>
    </div>
    <div class="status-box" id="s3Log">等待记录标定点...</div>
  </div>

  <!-- STEP 4: Dry-Run -> Real Pretrained 3D RL Grasp -->
  <div class="card hidden" id="step4">
    <h2>第 4 步：安全干跑验收 → 一键真机开抓！</h2>
    <p class="desc">系统将自动加载仓库内置的 <b>MuJoCo 3D 成品权重（80% 域随机化胜率）</b>。建议先点「安全干跑」核对画面里的黄色准星和桌面坐标，确认无误再点「正式真机抓取」！</p>
    <div class="btn-row">
      <button class="btn btn-warn" onclick="startPolicy(true)">① 安全干跑（不落臂）</button>
      <button class="btn btn-green" onclick="startPolicy(false)">② 正式真机抓举！</button>
      <button class="btn" onclick="stopPolicy()">停止并归位</button>
    </div>
    <div class="status-box" id="s4Log">尚未启动策略。</div>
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

async function api(path, body) {
  const opts = body !== undefined
    ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
    : { method: 'GET' };
  const res = await fetch(path, opts);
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
    img.src = '/stream?t=' + Date.now();
  } else {
    lbl.textContent = '画面模式：主观颜色校验叠加（青框=吸色区 / 绿框=识别结果）';
    refreshPreviewOnce();
  }
}

function refreshPreviewOnce() {
  if (curStep === 4 && streamRunning) return;
  const img = document.getElementById('camView');
  img.src = '/api/color/preview.jpg?color=' + encodeURIComponent(curColor) + '&t=' + Date.now();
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
