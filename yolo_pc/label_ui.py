"""Unified de-ai-ui Sample Capture, Auto-Label & Fine-Tune Studio (served at /studio)."""

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>MasterPi 样本与训练</title>
<style>
  :root {
    --canvas: #F5F5F7; --surface: #FFFFFF; --elevated: #F2F2F5; --hover: #E9E9EE;
    --line: rgba(15, 23, 42, 0.07); --line-strong: rgba(15, 23, 42, 0.13);
    --ink: #111827; --ink-2: #4B5563; --ink-3: #8E95A2;
    --accent: #2563EB; --accent-soft: rgba(37, 99, 235, 0.09);
    --ok: #047857; --ok-soft: rgba(16, 185, 129, 0.10);
    --warn: #B45309; --warn-soft: rgba(245, 158, 11, 0.11);
    --danger: #B91C1C; --danger-soft: rgba(239, 68, 68, 0.10);
    --font-sans: "Plus Jakarta Sans", "Inter", "MiSans", "PingFang SC", "HarmonyOS Sans SC", "Noto Sans SC", -apple-system, BlinkMacSystemFont, sans-serif;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: var(--canvas); color: var(--ink); font-family: var(--font-sans);
    -webkit-font-smoothing: antialiased; height: 100vh; display: flex; flex-direction: column; overflow: hidden;
  }
  .num { font-variant-numeric: tabular-nums lining-nums; font-feature-settings: "tnum" 1, "lnum" 1; }
  header {
    height: 56px; padding: 0 24px; background: var(--surface); border-bottom: 1px solid var(--line);
    display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-shrink: 0;
  }
  .brand-group { display: flex; align-items: center; gap: 16px; }
  .brand { display: flex; align-items: center; gap: 8px; font-size: 16px; font-weight: 600; letter-spacing: -0.01em; }
  .dot { width: 8px; height: 8px; border-radius: 50%; background: #10B981; }
  .dot.red { background: #DC2626; } .dot.green { background: #16A34A; } .dot.blue { background: #2563EB; }
  .nav-tabs { display: inline-flex; gap: 4px; background: var(--elevated); padding: 4px; border-radius: 999px; }
  .nav-tab {
    height: 30px; padding: 0 14px; border-radius: 999px; border: none;
    background: transparent; color: var(--ink-2); font-size: 13px; font-weight: 500; cursor: pointer;
  }
  .nav-tab.active { background: var(--surface); color: var(--ink); font-weight: 600; box-shadow: 0 1px 2px rgba(15,23,42,0.06); }
  .badge {
    height: 28px; padding: 0 10px; border-radius: 6px; background: var(--elevated);
    color: var(--ink-2); font-size: 12px; font-weight: 500; display: inline-flex; align-items: center; gap: 6px;
  }
  .badge.ok { background: var(--ok-soft); color: var(--ok); }
  .badge.warn { background: var(--warn-soft); color: var(--warn); }

  main {
    flex: 1; display: grid; grid-template-columns: minmax(0, 1fr) 360px;
    gap: 16px; padding: 16px 24px; min-height: 0;
  }
  .stage-card {
    background: var(--surface); border: 1px solid var(--line); border-radius: 16px; padding: 16px;
    display: flex; flex-direction: column; gap: 12px; min-height: 0;
  }
  .stage-wrap {
    flex: 1; background: #141415; border-radius: 12px; display: flex; align-items: center;
    justify-content: center; overflow: hidden; min-height: 0;
  }
  #liveImg, #editor {
    max-width: 100%; max-height: 100%; width: auto; height: auto;
    aspect-ratio: 4 / 3; display: block; user-select: none; touch-action: none;
  }
  #editor { cursor: crosshair; display: none; }
  .hint-bar {
    display: flex; justify-content: space-between; align-items: center; gap: 12px;
    font-size: 12px; color: var(--ink-2);
  }
  .side { display: flex; flex-direction: column; gap: 12px; min-height: 0; overflow-y: auto; }
  .card {
    background: var(--surface); border: 1px solid var(--line); border-radius: 16px;
    padding: 16px; display: flex; flex-direction: column; gap: 10px;
  }
  .card-head { display: flex; justify-content: space-between; align-items: center; }
  .card-title { font-size: 14px; font-weight: 600; color: var(--ink); }
  .card-sub { font-size: 12px; color: var(--ink-3); }
  .seg { display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px; background: var(--elevated); padding: 4px; border-radius: 10px; }
  .seg-btn {
    height: 36px; border: none; border-radius: 8px; background: transparent; color: var(--ink-2);
    font-family: inherit; font-size: 13px; font-weight: 500;
    display: inline-flex; align-items: center; justify-content: center; gap: 6px; cursor: pointer;
  }
  .seg-btn.active { background: var(--surface); color: var(--ink); font-weight: 600; box-shadow: 0 1px 2px rgba(15,23,42,0.06); }
  .row-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .btn {
    height: 40px; padding: 0 12px; border-radius: 10px; border: 1px solid transparent;
    background: var(--elevated); color: var(--ink); font-family: inherit; font-size: 13.5px; font-weight: 500;
    cursor: pointer; transition: background .14s;
  }
  .btn:hover { background: var(--hover); }
  .btn:disabled { opacity: 0.45; cursor: not-allowed; }
  .btn-primary { background: var(--accent); color: #FFFFFF; font-weight: 600; }
  .btn-primary:hover { background: #1D4ED8; }
  .btn-active { background: var(--danger-soft); color: var(--danger); border-color: rgba(239,68,68,0.28); font-weight: 600; }
  .btn-danger { background: var(--danger-soft); color: var(--danger); font-weight: 600; }

  .stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; text-align: center; }
  .stat { background: var(--canvas); border-radius: 10px; padding: 8px 4px; }
  .stat .v { font-size: 18px; font-weight: 600; color: var(--ink); }
  .stat .k { font-size: 11px; color: var(--ink-3); margin-top: 2px; }
  .bar { height: 6px; background: var(--elevated); border-radius: 999px; overflow: hidden; }
  .bar > div { height: 100%; background: var(--accent); width: 0%; transition: width .25s; }
  .train-msg { font-size: 12px; color: var(--ink-2); line-height: 1.5; word-break: break-all; }

  .strip {
    flex-shrink: 0; height: 84px; padding: 8px 24px; border-top: 1px solid var(--line);
    background: var(--surface); display: flex; align-items: center; gap: 8px; overflow-x: auto;
  }
  .thumb {
    height: 64px; aspect-ratio: 4/3; border-radius: 8px; border: 2px solid transparent;
    object-fit: cover; cursor: pointer; flex-shrink: 0; opacity: .88;
  }
  .thumb:hover, .thumb.sel { opacity: 1; border-color: var(--accent); }
  .strip-empty { color: var(--ink-3); font-size: 13px; }
</style>
</head>
<body>
<header>
  <div class="brand-group">
    <div class="brand"><span class="dot"></span><span>MasterPi</span></div>
    <div class="nav-tabs">
      <button class="nav-tab" onclick="location.href='/'">控制中心</button>
      <button class="nav-tab active" onclick="location.href='/studio'">样本与训练</button>
    </div>
  </div>
  <div style="display:flex;align-items:center;gap:8px">
    <span class="badge num">原始源 __PI_IP__:8080</span>
    <span id="modePill" class="badge ok">实时预览</span>
  </div>
</header>
<main>
  <div class="stage-card">
    <div class="stage-wrap">
      <img id="liveImg" src="/api/stream" alt="live" />
      <canvas id="editor" width="640" height="480"></canvas>
    </div>
    <div class="hint-bar">
      <span id="hintLeft">点击「拍一张并自动标框」编辑单帧，或直接开启连拍采集</span>
      <span class="num">Space 拍 · Enter 存 · 1/2/3 改色 · Del 删框</span>
    </div>
  </div>
  <div class="side">
    <div class="card">
      <div class="card-head"><span class="card-title">标注类别</span><span class="card-sub">选中框可直接改色</span></div>
      <div class="seg">
        <button class="seg-btn active" data-c="red" onclick="setColor('red')"><span class="dot red"></span>1 红</button>
        <button class="seg-btn" data-c="green" onclick="setColor('green')"><span class="dot green"></span>2 绿</button>
        <button class="seg-btn" data-c="blue" onclick="setColor('blue')"><span class="dot blue"></span>3 蓝</button>
      </div>
    </div>
    <div class="card">
      <div class="card-head"><span class="card-title">采样与标注</span></div>
      <button id="btnSnap" class="btn btn-primary" onclick="snapFrame()">拍一张并自动标框</button>
      <div class="row-2">
        <button id="btnSave" class="btn btn-primary" onclick="saveCurrent()" disabled>保存当前帧</button>
        <button id="btnBack" class="btn" onclick="backToLive()">返回实时画面</button>
      </div>
      <div class="row-2">
        <button id="btnDelBox" class="btn" onclick="deleteSelected()" disabled>删除选中框</button>
        <button id="btnClear" class="btn" onclick="clearBoxes()" disabled>清空全部框</button>
      </div>
      <button id="btnBurst" class="btn" onclick="toggleBurst()">正样本连拍 (0.45s)</button>
      <button id="btnNegBurst" class="btn" onclick="toggleNegBurst()">负样本连拍 (强制 0 框)</button>
      <button id="btnDelSample" class="btn btn-danger" onclick="deleteCurrentSample()" style="display:none">删除当前已存样本</button>
    </div>
    <div class="card">
      <div class="card-head"><span class="card-title">数据集统计</span><span class="card-sub num">负样本 <span id="stEmpty">0</span></span></div>
      <div class="stats">
        <div class="stat"><div id="stTotal" class="v num">0</div><div class="k">总张数</div></div>
        <div class="stat"><div id="stRed" class="v num">0</div><div class="k">红框</div></div>
        <div class="stat"><div id="stGreen" class="v num">0</div><div class="k">绿框</div></div>
        <div class="stat"><div id="stBlue" class="v num">0</div><div class="k">蓝框</div></div>
      </div>
      <div class="bar"><div id="dsBar"></div></div>
    </div>
    <div class="card">
      <div class="card-head"><span class="card-title">模型微调 (YOLO11n)</span><span class="card-sub">训练时自动暂停推理</span></div>
      <div class="row-2">
        <button id="btnTrain" class="btn btn-primary" onclick="startTrain()">开始训练 (40 轮)</button>
        <button id="btnDeploy" class="btn" onclick="deployBest()">部署并回控制</button>
      </div>
      <div class="bar"><div id="trBar"></div></div>
      <div id="trainMsg" class="train-msg num">待命</div>
    </div>
  </div>
</main>
<div id="strip" class="strip"><span class="strip-empty">暂无样本</span></div>
<script>
const C_HEX = { red: "#DC2626", green: "#16A34A", blue: "#2563EB" };
const C_NAME = { red: "红", green: "绿", blue: "蓝" };
let mode = "live", curColor = "red", curBoxes = [], selIdx = -1, curStem = null, curB64 = null;
let bgImg = new Image(), dragOp = null, draftBox = null;
let burstTimer = null, negBurstTimer = null, trainTimer = null;

const liveImg = document.getElementById("liveImg");
const cvs = document.getElementById("editor");
const ctx = cvs.getContext("2d");

function setColor(c) {
  curColor = c;
  document.querySelectorAll(".seg-btn").forEach(b => b.classList.toggle("active", b.dataset.c === c));
  if (selIdx >= 0 && curBoxes[selIdx]) { curBoxes[selIdx].color = c; render(); }
}

function setModeUI(m) {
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
  document.getElementById("hintLeft").textContent = isEdit
    ? "拖框体移动 · 拖四角缩放 · 空白处拖画新框 · 1/2/3 改色 · Del 删除 · Enter 保存"
    : "点击「拍一张并自动标框」编辑单帧，或直接开启连拍采集";
}

function render() {
  ctx.clearRect(0, 0, cvs.width, cvs.height);
  if (bgImg.complete && bgImg.naturalWidth > 0) ctx.drawImage(bgImg, 0, 0, cvs.width, cvs.height);
  curBoxes.forEach((b, i) => {
    const col = C_HEX[b.color] || "#FFFFFF";
    const sel = (i === selIdx);
    ctx.lineWidth = sel ? 3.5 : 2.5;
    ctx.strokeStyle = sel ? "#FACC15" : col;
    ctx.strokeRect(b.x0, b.y0, b.x1 - b.x0, b.y1 - b.y0);
    ctx.fillStyle = sel ? "#FACC15" : col;
    ctx.fillRect(b.x0, Math.max(0, b.y0 - 22), 32, 22);
    ctx.fillStyle = sel ? "#111827" : "#FFFFFF";
    ctx.font = "600 13px sans-serif";
    ctx.fillText(C_NAME[b.color] || b.color, b.x0 + 9, Math.max(15, b.y0 - 6));
    if (sel) {
      const hs = 9;
      [[b.x0, b.y0], [b.x1, b.y0], [b.x0, b.y1], [b.x1, b.y1]].forEach(([hx, hy]) => {
        ctx.fillStyle = "#FACC15"; ctx.fillRect(hx - hs / 2, hy - hs / 2, hs, hs);
        ctx.strokeStyle = "#111827"; ctx.lineWidth = 1.5; ctx.strokeRect(hx - hs / 2, hy - hs / 2, hs, hs);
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
async function saveCurrent() {
  if (mode === "snap") {
    const r = await fetch("/api/capture", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ jpg_b64: curB64, boxes: curBoxes }) });
    if (r.ok) { applySummary((await r.json()).summary); backToLive(); }
  } else if (mode === "review" && curStem) {
    const r = await fetch("/api/samples/" + curStem, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ boxes: curBoxes }) });
    if (r.ok) { applySummary((await r.json()).summary); backToLive(); }
  }
}
async function openSample(stem) {
  stopBurst();
  const r = await fetch("/api/samples/" + stem);
  if (!r.ok) return;
  const d = await r.json();
  cvs.width = d.w; cvs.height = d.h; curStem = stem; curB64 = null; curBoxes = d.boxes || []; selIdx = -1;
  bgImg = new Image(); bgImg.onload = () => { setModeUI("review"); render(); highlightThumb(); };
  bgImg.src = "/api/samples/" + stem + ".jpg?t=" + Date.now();
}
async function deleteCurrentSample() {
  if (mode !== "review" || !curStem) return;
  const r = await fetch("/api/samples/" + curStem, { method: "DELETE" });
  if (r.ok) { applySummary((await r.json()).summary); backToLive(); }
}
function backToLive() { curStem = null; curB64 = null; curBoxes = []; selIdx = -1; setModeUI("live"); highlightThumb(); }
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
function highlightThumb() { document.querySelectorAll(".thumb").forEach(el => el.classList.toggle("sel", el.dataset.stem === curStem)); }
function applySummary(s) {
  if (!s) return;
  document.getElementById("stTotal").textContent = s.total;
  document.getElementById("stEmpty").textContent = s.empty || 0;
  document.getElementById("stRed").textContent = s.counts.red;
  document.getElementById("stGreen").textContent = s.counts.green;
  document.getElementById("stBlue").textContent = s.counts.blue;
  document.getElementById("dsBar").style.width = Math.min(100, Math.round(s.total * 100 / 200)) + "%";
  const strip = document.getElementById("strip");
  strip.innerHTML = (s.recent && s.recent.length)
    ? s.recent.map(st => `<img class="thumb${st === curStem ? ' sel' : ''}" data-stem="${st}" src="/api/samples/${st}.jpg" onclick="openSample('${st}')" title="${st}" />`).join("")
    : '<span class="strip-empty">暂无样本</span>';
  if (s.train) applyTrain(s.train);
}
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
async function deployBest() {
  await fetch("/pc/yolo/start", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  location.href = "/";
}
document.addEventListener("keydown", ev => {
  if (ev.key === "1") setColor("red");
  else if (ev.key === "2") setColor("green");
  else if (ev.key === "3") setColor("blue");
  else if (ev.key === " ") { ev.preventDefault(); snapFrame(); }
  else if (ev.key === "Enter" && mode !== "live") saveCurrent();
  else if ((ev.key === "Delete" || ev.key === "Backspace") && mode !== "live") deleteSelected();
  else if (ev.key === "Escape") backToLive();
});
fetch("/api/samples").then(r => r.json()).then(applySummary);
</script>
</body>
</html>
"""
