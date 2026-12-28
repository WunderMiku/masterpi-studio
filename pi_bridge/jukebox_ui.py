"""Polyphonic Web Audio 8-state cube jukebox + local MP3/WAV slot loader for /track."""

JUKEBOX_JS = r"""
// 3-bit 编码: mask = (red?4:0) | (green?2:0) | (blue?1:0)
// 每首歌: lead=[freq,beats], bass=[freq,beats]（0=休止符）
const JB_SONGS = {
  0: { name: '静默待机', bpm: 100, wave: 'sine', lead: [], bass: [] },
  1: {
    name: '小星星', bpm: 118, wave: 'triangle',
    lead: [
      [262,1],[262,1],[392,1],[392,1],[440,1],[440,1],[392,2],
      [349,1],[349,1],[330,1],[330,1],[294,1],[294,1],[262,2],
      [392,1],[392,1],[349,1],[349,1],[330,1],[330,1],[294,2],
      [392,1],[392,1],[349,1],[349,1],[330,1],[330,1],[294,2],
    ],
    bass: [[131,4],[165,4],[175,4],[131,4],[196,4],[175,4],[165,4],[196,4]],
  },
  2: {
    name: '欢乐颂', bpm: 128, wave: 'triangle',
    lead: [
      [330,1],[330,1],[349,1],[392,1],[392,1],[349,1],[330,1],[294,1],
      [262,1],[262,1],[294,1],[330,1],[330,1.5],[294,0.5],[294,2],
      [330,1],[330,1],[349,1],[392,1],[392,1],[349,1],[330,1],[294,1],
      [262,1],[262,1],[294,1],[330,1],[294,1.5],[262,0.5],[262,2],
    ],
    bass: [[131,4],[196,4],[131,4],[196,4],[131,4],[196,4],[131,4],[131,4]],
  },
  3: {
    name: '铃儿响叮当', bpm: 152, wave: 'triangle',
    lead: [
      [330,1],[330,1],[330,2],[330,1],[330,1],[330,2],
      [330,1],[392,1],[262,1.5],[294,0.5],[330,4],
      [349,1],[349,1],[349,1.5],[349,0.5],[349,1],[330,1],[330,1],[330,0.5],[330,0.5],
      [330,1],[294,1],[294,1],[330,1],[294,2],[392,2],
    ],
    bass: [[131,4],[131,4],[131,4],[131,4],[175,4],[131,4],[147,4],[196,4]],
  },
  4: {
    name: '帝国进行曲', bpm: 108, wave: 'sawtooth',
    lead: [
      [392,1],[392,1],[392,1],[311,0.75],[466,0.25],[392,1],[311,0.75],[466,0.25],[392,2],
      [587,1],[587,1],[587,1],[622,0.75],[466,0.25],[370,1],[311,0.75],[466,0.25],[392,2],
    ],
    bass: [[98,2],[98,2],[156,1],[98,1],[98,2],[147,2],[147,2],[156,1],[117,1],[98,2]],
  },
  5: {
    name: '生日快乐', bpm: 120, wave: 'sine',
    lead: [
      [262,0.75],[262,0.25],[294,1],[262,1],[349,1],[330,2],
      [262,0.75],[262,0.25],[294,1],[262,1],[392,1],[349,2],
      [262,0.75],[262,0.25],[523,1],[440,1],[349,1],[330,1],[294,2],
      [466,0.75],[466,0.25],[440,1],[349,1],[392,1],[349,2],
    ],
    bass: [[175,3],[131,3],[131,3],[175,3],[175,3],[117,3],[131,3],[175,3]],
  },
  6: {
    name: '两只老虎', bpm: 132, wave: 'triangle',
    lead: [
      [262,1],[294,1],[330,1],[262,1],[262,1],[294,1],[330,1],[262,1],
      [330,1],[349,1],[392,2],[330,1],[349,1],[392,2],
      [392,0.5],[440,0.5],[392,0.5],[349,0.5],[330,1],[262,1],
      [392,0.5],[440,0.5],[392,0.5],[349,0.5],[330,1],[262,1],
      [262,1],[196,1],[262,2],[262,1],[196,1],[262,2],
    ],
    bass: [[131,4],[131,4],[131,4],[131,4],[131,4],[131,4],[131,2],[196,2],[131,4]],
  },
  7: {
    name: '超级马里奥', bpm: 162, wave: 'square',
    lead: [
      [659,0.5],[659,0.5],[0,0.5],[659,0.5],[0,0.5],[523,0.5],[659,1],[784,1],[0,1],[392,1],[0,1],
      [523,0.75],[0,0.5],[392,0.75],[0,0.5],[330,0.75],[0,0.5],[440,0.75],[494,0.75],[466,0.5],[440,1],
      [392,0.65],[659,0.65],[784,0.65],[880,1],[698,0.5],[784,0.5],[0,0.5],[659,1],[523,0.5],[587,0.5],[494,1],
    ],
    bass: [[196,2],[196,2],[131,2],[196,2],[131,2],[165,2],[175,2],[196,2]],
  },
};

const JB_CUSTOM = {}; // mask -> { url, name, title?, artist?, has_lyrics? }
const JB_LYRICS = {}; // mask -> { loaded, has_lyrics, lines: [{t, text, trans}] }
let JB_POS = {}; // String(mask) -> saved playback seconds (persisted in localStorage)
const JB_SYNTH_POS = {}; // String(mask) -> { lead, bass }
try { const _jp = JSON.parse(localStorage.getItem('masterpi_jb_positions') || '{}'); if (_jp && typeof _jp === 'object') JB_POS = _jp; } catch (_) {}
let jbAudioEl = null, jbCurUrl = '', jbCurMask = 0, jbPendingSeek = null, jbLastPosSaveTs = 0;
let jbMaster = null, jbBassIdx = 0, jbBassTimer = null;
"""

JUKEBOX_ENGINE_JS = r"""
function jbEnsureAudio() {
  if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  if (audioCtx.state === 'suspended') audioCtx.resume();
  if (!jbMaster) {
    const comp = audioCtx.createDynamicsCompressor();
    comp.threshold.value = -14; comp.ratio.value = 4;
    const bus = audioCtx.createGain();
    bus.gain.value = 1.0;
    const delay = audioCtx.createDelay(0.6);
    delay.delayTime.value = 0.22;
    const fb = audioCtx.createGain(); fb.gain.value = 0.20;
    const wet = audioCtx.createGain(); wet.gain.value = 0.14;
    bus.connect(comp);
    bus.connect(delay); delay.connect(fb); fb.connect(delay); delay.connect(wet); wet.connect(comp);
    comp.connect(audioCtx.destination);
    jbMaster = bus;
  }
}

function jbPlayVoice(freq, durS, wave, vol) {
  if (!audioCtx || !jbMaster || freq <= 0) return;
  const now = audioCtx.currentTime;
  const o1 = audioCtx.createOscillator();
  const o2 = audioCtx.createOscillator();
  const g = audioCtx.createGain();
  o1.type = wave || 'triangle';
  o2.type = 'sine';
  o1.frequency.value = freq;
  o2.frequency.value = freq * (wave === 'square' ? 1.003 : 2.0);
  const g2 = audioCtx.createGain(); g2.gain.value = wave === 'square' ? 0.35 : 0.18;
  g.gain.setValueAtTime(0.0005, now);
  g.gain.linearRampToValueAtTime(vol, now + 0.014);
  g.gain.exponentialRampToValueAtTime(Math.max(0.001, vol * 0.42), now + durS * 0.45);
  g.gain.exponentialRampToValueAtTime(0.0005, now + Math.max(0.06, durS));
  o1.connect(g); o2.connect(g2); g2.connect(g); g.connect(jbMaster);
  o1.start(now); o2.start(now);
  const stopAt = now + Math.max(0.07, durS + 0.02);
  o1.stop(stopAt); o2.stop(stopAt);
}

function jbSavePositions(force) {
  const now = Date.now();
  if (!force && now - jbLastPosSaveTs < 1500) return;
  jbLastPosSaveTs = now;
  try { localStorage.setItem('masterpi_jb_positions', JSON.stringify(JB_POS)); } catch (_) {}
}

function jbSaveCurrentPos(force) {
  if (jbCurMask < 1 || jbCurMask > 7) return;
  const k = String(jbCurMask);
  if (JB_CUSTOM[jbCurMask]) {
    if (!jbAudioEl || jbAudioEl.readyState < 1) return;
    if (jbPendingSeek && jbPendingSeek.url === jbCurUrl) return;
    const t = jbAudioEl.currentTime || 0;
    const d = jbAudioEl.duration;
    JB_POS[k] = (Number.isFinite(d) && d > 2 && t >= d - 0.8) ? 0 : Math.round(t * 100) / 100;
    jbSavePositions(!!force);
  } else {
    JB_SYNTH_POS[k] = { lead: songIdx, bass: jbBassIdx };
  }
}

function jbApplyPendingSeek() {
  if (!jbAudioEl || !jbPendingSeek || jbPendingSeek.url !== jbCurUrl) return;
  if (jbAudioEl.readyState < 1) return;
  const target = jbPendingSeek.t;
  jbPendingSeek = null;
  const d = jbAudioEl.duration;
  const clamped = (Number.isFinite(d) && d > 2 && target >= d - 0.8) ? 0 : Math.max(0, target);
  if (clamped > 0.1) {
    try { jbAudioEl.currentTime = clamped; } catch (_) {}
  }
}

function jbStopTimers() {
  jbSaveCurrentPos(true);
  if (noteTimer) { clearTimeout(noteTimer); noteTimer = null; }
  if (jbBassTimer) { clearTimeout(jbBassTimer); jbBassTimer = null; }
  if (jbAudioEl) { jbAudioEl.pause(); }
}

function jbBend() {
  if (!bendOn) return 1.0;
  return Math.max(0.78, Math.min(1.42, 1.48 - Math.max(8, Math.min(45, lastDistCm)) / 62));
}

function jbStepLead() {
  if (noteTimer) { clearTimeout(noteTimer); noteTimer = null; }
  if (!jukeboxOn) return;
  if (JB_CUSTOM[activeMask]) return;
  const sg = JB_SONGS[activeMask] || JB_SONGS[0];
  if (!sg.lead.length) { noteTimer = setTimeout(jbStepLead, 220); return; }
  const [freq, beats] = sg.lead[songIdx % sg.lead.length];
  const bend = jbBend();
  const sec = (60 / sg.bpm) * beats / bend;
  if (freq > 0) jbPlayVoice(freq * (bendOn ? (0.92 + (bend - 0.78) * 0.32) : 1.0), sec * 0.92, sg.wave, sg.wave === 'sawtooth' ? 0.055 : 0.095);
  songIdx++;
  noteTimer = setTimeout(jbStepLead, Math.max(70, Math.round(sec * 1000)));
}

function jbStepBass() {
  if (jbBassTimer) { clearTimeout(jbBassTimer); jbBassTimer = null; }
  if (!jukeboxOn || JB_CUSTOM[activeMask]) return;
  const sg = JB_SONGS[activeMask] || JB_SONGS[0];
  if (!sg.bass.length) return;
  const [freq, beats] = sg.bass[jbBassIdx % sg.bass.length];
  const bend = jbBend();
  const sec = (60 / sg.bpm) * beats / bend;
  if (freq > 0) jbPlayVoice(freq, sec * 0.88, 'triangle', 0.065);
  jbBassIdx++;
  jbBassTimer = setTimeout(jbStepBass, Math.max(120, Math.round(sec * 1000)));
}

function jbStartCurrent() {
  jbStopTimers();
  if (!jukeboxOn) return;
  jbCurMask = activeMask;
  if (activeMask === 0) return;
  const custom = JB_CUSTOM[activeMask];
  if (custom) {
    if (!jbAudioEl) {
      jbAudioEl = new Audio();
      jbAudioEl.loop = true;
      jbAudioEl.preload = 'auto';
      jbAudioEl.volume = 0.72;
      jbAudioEl.addEventListener('loadedmetadata', jbApplyPendingSeek);
      jbAudioEl.addEventListener('timeupdate', () => {
        if (!jbAudioEl.paused && jbCurMask >= 1 && jbCurMask <= 7) jbSaveCurrentPos(false);
      });
      window.addEventListener('pagehide', () => jbSaveCurrentPos(true));
    }
    let saved = Number(JB_POS[String(activeMask)] || 0);
    if (!Number.isFinite(saved) || saved < 0) saved = 0;
    if (jbCurUrl !== custom.url) {
      jbCurUrl = custom.url;
      jbPendingSeek = saved > 0.2 ? { url: custom.url, t: saved } : null;
      jbAudioEl.src = custom.url;
      jbApplyPendingSeek();
    } else {
      jbPendingSeek = null;
      if (saved > 0.2 && jbAudioEl.readyState >= 1 && Math.abs((jbAudioEl.currentTime || 0) - saved) > 0.8) {
        const d = jbAudioEl.duration;
        try { jbAudioEl.currentTime = (Number.isFinite(d) && d > 2 && saved >= d - 0.8) ? 0 : saved; } catch (_) {}
      }
    }
    jbAudioEl.playbackRate = bendOn ? jbBend() : 1.0;
    jbAudioEl.play().catch(() => {});
    return;
  }
  const sp = JB_SYNTH_POS[String(activeMask)] || { lead: 0, bass: 0 };
  songIdx = sp.lead || 0; jbBassIdx = sp.bass || 0;
  jbStepLead();
  jbStepBass();
}

function jbSongName(mask) {
  const c = JB_CUSTOM[mask];
  if (!c) return (JB_SONGS[mask] || JB_SONGS[0]).name;
  const label = c.title || c.name;
  return (c.source === 'pi' ? '树莓派 ' : '本地 ') + label;
}

function jbApiUrl(path) {
  return ((typeof API_BASE === 'string' && API_BASE) ? API_BASE : '') + path;
}

function jbRevokeIfBlob(entry) {
  if (entry && typeof entry.url === 'string' && entry.url.startsWith('blob:')) {
    try { URL.revokeObjectURL(entry.url); } catch (_) {}
  }
}

function jbToggleDrawer() {
  const el = document.getElementById('jbDrawer');
  if (el) el.style.display = el.style.display === 'none' ? 'grid' : 'none';
}

function jbFmtBytes(b) {
  if (!b || b <= 0) return '';
  if (b < 1024 * 1024) return Math.round(b / 1024) + 'KB';
  return (b / (1024 * 1024)).toFixed(1) + 'MB';
}

function jbSetStatus(txt, isErr, pct) {
  const el = document.getElementById('jbStatusText');
  const tr = document.getElementById('jbProgTrack');
  const bar = document.getElementById('jbProgBar');
  if (el) { el.textContent = txt; el.style.color = isErr ? 'var(--danger)' : 'var(--ink-soft)'; }
  if (tr && bar) {
    if (typeof pct === 'number' && pct >= 0) {
      tr.style.display = 'block';
      bar.style.width = Math.max(0, Math.min(100, pct)) + '%';
    } else {
      tr.style.display = 'none';
      bar.style.width = '0%';
    }
  }
}

function jbRefreshSummary(extraErr) {
  let piN = 0, piBytes = 0, localN = 0;
  for (let m = 1; m <= 7; m++) {
    const c = JB_CUSTOM[m];
    if (!c) continue;
    if (c.source === 'pi') { piN++; piBytes += Number(c.size || 0); }
    else localN++;
  }
  let msg = '树莓派已存 ' + piN + '/7 槽位';
  if (piBytes > 0) msg += '（共 ' + jbFmtBytes(piBytes) + '）';
  if (localN > 0) msg += ' · 另有 ' + localN + ' 首仅在本机';
  if (extraErr) msg += ' ｜ ' + extraErr;
  jbSetStatus(msg, !!extraErr, -1);
  const sub = document.getElementById('audioSlotsSub');
  if (sub) sub.textContent = '已存 ' + piN + '/7' + (piBytes > 0 ? ' · ' + jbFmtBytes(piBytes) : '') + (localN > 0 ? ' · 另有 ' + localN + ' 首本机' : '');
}

function jbPaintSlot(mask, name, source, size) {
  const lbl = document.getElementById('jbl-' + mask);
  if (!lbl) return;
  const fallbackName = (JB_SONGS[mask] && JB_SONGS[mask].name) || '选音频';
  const badgeEl = lbl.querySelector('.slot-badge');
  const nameEl = lbl.querySelector('.slot-name');
  lbl.classList.remove('synced', 'local', 'playing');
  if (name) {
    if (source === 'pi') {
      lbl.classList.add('synced');
      if (badgeEl) badgeEl.textContent = 'PI · ' + (size ? jbFmtBytes(size) : 'SYNCED');
    } else {
      lbl.classList.add('local');
      if (badgeEl) badgeEl.textContent = 'LOCAL ONLY';
    }
    if (nameEl) nameEl.textContent = name;
    lbl.title = name + (source === 'pi' ? '（已存树莓派 ' + jbFmtBytes(size) + '）' : '（仅本机，待同步）');
  } else {
    if (badgeEl) badgeEl.textContent = 'DEFAULT';
    if (nameEl) nameEl.textContent = fallbackName + ' · 点击上传';
    lbl.title = '点击选择音频上传至树莓派';
  }
  if (typeof jukeboxOn !== 'undefined' && jukeboxOn && typeof activeMask !== 'undefined' && activeMask === mask) {
    lbl.classList.add('playing');
  }
}

function jbOpenDb() {
  return new Promise((resolve, reject) => {
    if (!window.indexedDB) { reject(new Error('no indexedDB')); return; }
    const req = indexedDB.open('masterpi_jukebox', 1);
    req.onupgradeneeded = () => {
      if (!req.result.objectStoreNames.contains('slots')) req.result.createObjectStore('slots');
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function jbSaveSlot(mask, file, name) {
  try {
    const db = await jbOpenDb();
    await new Promise((resolve, reject) => {
      const tx = db.transaction('slots', 'readwrite');
      tx.objectStore('slots').put({ name, blob: file }, String(mask));
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
    db.close();
  } catch (_) {}
}

function jbUploadSlot(mask, blob, rawName, onProgress) {
  return new Promise((resolve, reject) => {
    const url = jbApiUrl('/api/audio_slots/' + mask + '?name=' + encodeURIComponent(rawName || ('slot_' + mask + '.mp3')));
    const xhr = new XMLHttpRequest();
    xhr.open('POST', url, true);
    xhr.setRequestHeader('Content-Type', (blob && blob.type) || 'application/octet-stream');
    xhr.upload.onprogress = ev => {
      if (onProgress && ev.lengthComputable) onProgress(ev.loaded, ev.total);
    };
    xhr.onerror = () => reject(new Error('网络错误或连接中断'));
    xhr.ontimeout = () => reject(new Error('上传超时'));
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          const j = JSON.parse(xhr.responseText);
          resolve(j.slot);
        } catch (_) { reject(new Error('返回格式异常')); }
      } else {
        let msg = 'HTTP ' + xhr.status;
        try { const j = JSON.parse(xhr.responseText); if (j && j.detail) msg = j.detail; } catch (_) {}
        reject(new Error(msg));
      }
    };
    xhr.send(blob);
  });
}

async function jbReadLocalItems() {
  const db = await jbOpenDb();
  const items = await new Promise((resolve, reject) => {
    const tx = db.transaction('slots', 'readonly');
    const st = tx.objectStore('slots');
    const out = [];
    const cur = st.openCursor();
    cur.onsuccess = () => {
      const c = cur.result;
      if (c) { out.push({ mask: Number(c.key), val: c.value }); c.continue(); }
      else resolve(out);
    };
    cur.onerror = () => reject(cur.error);
  });
  db.close();
  return items;
}

async function jbLoadPiSlots() {
  try {
    const r = await fetch(jbApiUrl('/api/audio_slots'));
    if (!r.ok) return 0;
    const d = await r.json();
    const slots = (d && d.slots) || {};
    let cnt = 0;
    Object.keys(slots).forEach(k => {
      const info = slots[k];
      const m = Number(info.mask || k);
      if (!info || m < 1 || m > 7) return;
      jbRevokeIfBlob(JB_CUSTOM[m]);
      const fullTitle = info.title || info.name;
      JB_CUSTOM[m] = {
        url: jbApiUrl(info.url), name: info.name,
        title: info.title || '', artist: info.artist || '',
        has_lyrics: !!info.has_lyrics,
        has_cover: !!info.has_cover,
        cover_url: info.cover_url ? jbApiUrl(info.cover_url) : '',
        source: 'pi', size: info.size || 0,
      };
      jbPaintSlot(m, fullTitle, 'pi', info.size || 0);
      const lb = document.getElementById('jblrc-btn-' + m);
      if (lb) { lb.classList.toggle('has-lrc', !!info.has_lyrics); lb.textContent = info.has_lyrics ? 'LRC ✓' : '+ LRC'; }
      cnt++;
    });
    if (typeof updateVinylView === 'function' && typeof activeMask !== 'undefined') updateVinylView(activeMask, null);
    return cnt;
  } catch (_) { return 0; }
}

async function jbFetchLyrics(mask) {
  if (mask < 1 || mask > 7) return { loaded: true, has_lyrics: false, lines: [] };
  if (JB_LYRICS[mask] && JB_LYRICS[mask].loaded) return JB_LYRICS[mask];
  try {
    const r = await fetch(jbApiUrl('/api/audio_slots/' + mask + '/lyrics'));
    if (!r.ok) { JB_LYRICS[mask] = { loaded: true, has_lyrics: false, lines: [] }; return JB_LYRICS[mask]; }
    const d = await r.json();
    JB_LYRICS[mask] = { loaded: true, has_lyrics: !!d.has_lyrics, lines: Array.isArray(d.lines) ? d.lines : [] };
    return JB_LYRICS[mask];
  } catch (_) {
    return { loaded: false, has_lyrics: false, lines: [] };
  }
}

async function jbBindLrc(mask, inp) {
  const file = inp && inp.files && inp.files[0];
  if (!file) return;
  try {
    const text = await file.text();
    const r = await fetch(jbApiUrl('/api/audio_slots/' + mask + '/lyrics'), {
      method: 'POST', headers: { 'Content-Type': 'text/plain; charset=utf-8' }, body: text,
    });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
    JB_LYRICS[mask] = { loaded: true, has_lyrics: true, lines: Array.isArray(d.lines) ? d.lines : [] };
    if (JB_CUSTOM[mask]) JB_CUSTOM[mask].has_lyrics = true;
    const lb = document.getElementById('jblrc-btn-' + mask);
    if (lb) { lb.classList.add('has-lrc'); lb.textContent = 'LRC ✓'; }
    if (typeof toast === 'function') toast('歌词已绑定：' + (d.line_count || 0) + ' 句');
    if (typeof jbForceLyricsRender === 'function') jbForceLyricsRender(mask);
  } catch (e) {
    if (typeof toast === 'function') toast('歌词上传失败：' + e.message);
  } finally {
    if (inp) inp.value = '';
  }
}

async function jbLoadSaved() {
  let localCnt = 0;
  try {
    const items = await jbReadLocalItems();
    items.forEach(({ mask, val }) => {
      if (!val || !val.blob || !val.name) return;
      jbRevokeIfBlob(JB_CUSTOM[mask]);
      JB_CUSTOM[mask] = { url: URL.createObjectURL(val.blob), name: val.name, source: 'local', size: val.blob.size || 0 };
      jbPaintSlot(mask, val.name, 'local', val.blob.size || 0);
      localCnt++;
    });
  } catch (_) {}
  const piCnt = await jbLoadPiSlots();
  jbRefreshSummary('');
  if (typeof jukeboxOn !== 'undefined' && jukeboxOn && typeof jbStartCurrent === 'function') jbStartCurrent();
  if (piCnt && typeof addEvt === 'function') addEvt('已同步 ' + piCnt + ' 首树莓派音频');
  else if (localCnt && typeof addEvt === 'function') addEvt('已恢复 ' + localCnt + ' 首本地音频');
}

async function jbSyncLocalToPi() {
  let items = [];
  try { items = await jbReadLocalItems(); } catch (_) {}
  const valid = items.filter(it => it.val && it.val.blob && it.val.name).sort((a, b) => a.mask - b.mask);
  if (!valid.length) {
    jbRefreshSummary('当前浏览器没有本地待同步音频');
    if (typeof toast === 'function') toast('当前浏览器没有待同步的本地音频');
    return;
  }
  let ok = 0;
  const errs = [];
  for (let i = 0; i < valid.length; i++) {
    const { mask, val } = valid[i];
    const bin = mask.toString(2).padStart(3, '0');
    try {
      const ext = (val.blob.type && val.blob.type.includes('wav')) ? '.wav' : (val.blob.type && val.blob.type.includes('ogg')) ? '.ogg' : (val.blob.type && val.blob.type.includes('mp4')) ? '.m4a' : '.mp3';
      jbSetStatus('正在上传 [' + (i + 1) + '/' + valid.length + '] ' + bin + ' ' + val.name + '...', false, 2);
      const info = await jbUploadSlot(mask, val.blob, val.rawName || (val.name + ext), (loaded, total) => {
        const pct = total > 0 ? Math.round(loaded * 100 / total) : 0;
        jbSetStatus('正在上传 [' + (i + 1) + '/' + valid.length + '] ' + bin + ' ' + val.name + '：' + jbFmtBytes(loaded) + ' / ' + jbFmtBytes(total) + ' (' + pct + '%)', false, pct);
      });
      jbRevokeIfBlob(JB_CUSTOM[mask]);
      JB_CUSTOM[mask] = { url: jbApiUrl(info.url), name: info.name, source: 'pi', size: info.size || 0 };
      jbPaintSlot(mask, info.name, 'pi', info.size || 0);
      ok++;
    } catch (e) {
      errs.push(bin + '（' + e.message + '）');
    }
  }
  jbRefreshSummary(errs.length ? ('失败：' + errs.join('，')) : '');
  if (ok > 0 && jukeboxOn) jbStartCurrent();
  if (typeof addEvt === 'function') addEvt('同步完成 成功' + ok + ' 失败' + errs.length);
  if (typeof toast === 'function') {
    toast(errs.length ? ('成功 ' + ok + ' 首，失败 ' + errs.length + ' 首（详见抽屉状态栏）') : ('已全部同步 ' + ok + ' 首至树莓派'));
  }
}

async function jbClearAll() {
  Object.keys(JB_CUSTOM).forEach(k => {
    const m = Number(k);
    jbRevokeIfBlob(JB_CUSTOM[m]);
    delete JB_CUSTOM[m];
    jbPaintSlot(m, '', '', 0);
  });
  JB_POS = {};
  Object.keys(JB_SYNTH_POS).forEach(k => delete JB_SYNTH_POS[k]);
  jbPendingSeek = null;
  try { localStorage.removeItem('masterpi_jb_positions'); } catch (_) {}
  try { await fetch(jbApiUrl('/api/audio_slots/0'), { method: 'DELETE' }); } catch (_) {}
  try {
    const db = await jbOpenDb();
    await new Promise(resolve => {
      const tx = db.transaction('slots', 'readwrite');
      tx.objectStore('slots').clear();
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    });
    db.close();
  } catch (_) {}
  jbRefreshSummary('');
  if (jukeboxOn) jbStartCurrent();
  if (typeof toast === 'function') toast('已清空树莓派和本机音频槽位');
}

async function jbBindFile(mask, inp) {
  const f = inp && inp.files && inp.files[0];
  if (!f) return;
  const bin = mask.toString(2).padStart(3, '0');
  const name = f.name.replace(/\.[^.]+$/, '').slice(0, 24);
  jbRevokeIfBlob(JB_CUSTOM[mask]);
  delete JB_POS[String(mask)];
  jbSavePositions(true);
  JB_CUSTOM[mask] = { url: URL.createObjectURL(f), name, source: 'local', size: f.size || 0 };
  jbPaintSlot(mask, name, 'local', f.size || 0);
  jbSaveSlot(mask, f, name);
  if (jukeboxOn && activeMask === mask) jbStartCurrent();
  try {
    jbSetStatus('正在上传 ' + bin + ' ' + name + '（' + jbFmtBytes(f.size) + '）...', false, 2);
    const info = await jbUploadSlot(mask, f, f.name, (loaded, total) => {
      const pct = total > 0 ? Math.round(loaded * 100 / total) : 0;
      jbSetStatus('正在上传 ' + bin + ' ' + name + '：' + jbFmtBytes(loaded) + ' / ' + jbFmtBytes(total) + ' (' + pct + '%)', false, pct);
    });
    jbRevokeIfBlob(JB_CUSTOM[mask]);
    JB_CUSTOM[mask] = { url: jbApiUrl(info.url), name: info.name, source: 'pi', size: info.size || 0 };
    jbPaintSlot(mask, info.name, 'pi', info.size || 0);
    jbRefreshSummary('');
    if (typeof addEvt === 'function') addEvt('已上传 ' + bin + ' ' + info.name);
    if (typeof toast === 'function') toast('已上传至树莓派：' + info.name);
  } catch (e) {
    jbRefreshSummary(bin + ' 上传失败：' + e.message);
    if (typeof toast === 'function') toast(bin + ' 上传失败（已暂存本机）：' + e.message);
  }
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', jbLoadSaved);
else jbLoadSaved();
"""
