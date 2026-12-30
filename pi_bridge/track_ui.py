"""Fullscreen Optical HUD + Feathered Edge Blur + 3-Layer View Stack console for MasterPi.

Supports three themes via `theme="hud"` (default Lab aperture frame), `theme="hud_blur"`
(feathered blur Optical HUD), and `theme="workbench"` (Swiss Archival Workbench).
"""

from __future__ import annotations

from .console_design import CONSOLE_BLUR_CSS, CONSOLE_CSS
from .jukebox_ui import JUKEBOX_ENGINE_JS, JUKEBOX_JS


def _slot_card_html(mask: int, code: str, fallback: str) -> str:
    return (
        f'<div class="slot-card" id="jbl-{mask}">'
        f'<label style="display:flex;flex-direction:column;gap:4px;cursor:pointer;min-width:0">'
        f'<div class="slot-card-top"><span class="slot-code num">{code}</span>'
        '<span class="slot-badge">DEFAULT</span></div>'
        f'<span class="slot-name">{fallback} · 点击上传</span>'
        f'<input type="file" accept="audio/*" hidden onchange="jbBindFile({mask},this)"/>'
        "</label>"
        '<div class="slot-card-foot">'
        '<span class="micro" style="font-size:9px;opacity:0.65">SYNCED LRC</span>'
        f'<label class="slot-lrc-btn" id="jblrc-btn-{mask}" title="上传 .lrc 逐句歌词">+ LRC'
        f'<input type="file" accept=".lrc,text/plain" hidden onchange="jbBindLrc({mask},this)"/></label>'
        "</div></div>"
    )


def _system_view_body(pc_hub: bool, pi_ip: str) -> str:
    if pc_hub:
        return (
            '<div class="sys-stats">'
            '<div class="sys-stat"><div class="micro">BATTERY / 电压</div><div class="sys-big num"><span id="battVal">--</span><span class="tm-u"> V</span></div></div>'
            '<div class="sys-stat"><div class="micro">DETECTION / 帧率</div><div class="sys-big num" id="pcFpsBadge">STANDBY</div></div>'
            "</div>"
            '<div class="opt-grp"><div class="micro">MODEL / 推理权重</div>'
            '<select class="line-select" id="pcModelSel" aria-label="推理权重"></select>'
            '<div class="sys-actions">'
            '<button type="button" class="sys-btn" id="pcYoloBtn" onclick="togglePcYolo()">启动推理</button>'
            '<button type="button" class="txt-action desktop-only" onclick="navSmooth(\'/studio\')">打开样本与训练 ↗</button>'
            "</div></div>"
            '<div class="opt-grp"><div class="micro">TARGET PI / 树莓派连接</div>'
            f'<input class="line-input" id="piIpInp" value="{pi_ip}" placeholder="树莓派 IP" aria-label="树莓派 IP"/>'
            '<div class="sys-actions">'
            '<button type="button" class="sys-btn ghost" onclick="savePiIp()">切换连接</button>'
            '<button type="button" class="txt-action" onclick="discoverPi()">自动搜索小车</button>'
            "</div></div>"
        )
    return (
        '<div class="sys-stats">'
        '<div class="sys-stat"><div class="micro">BATTERY / 电压</div><div class="sys-big num"><span id="battVal">--</span><span class="tm-u"> V</span></div></div>'
        '<div class="sys-stat"><div class="micro">MODE / 运行模式</div><div class="sys-big num" id="pcModalStat">PI</div></div>'
        "</div>"
        '<div class="opt-grp"><div class="micro">PC CO-PROCESSOR / 连接说明</div>'
        '<div style="font-size:13px;color:var(--ink-soft);line-height:1.65">'
        '电脑端运行 <span class="num" style="font-weight:700">python yolo_pc/pc_hub.py --pi '
        f'{pi_ip}</span> 后访问 <span class="num" style="font-weight:700">http://localhost:8090</span> 即可启用 PC YOLO。</div></div>'
    )


def render_track_html(pc_hub: bool = False, pi_ip: str = "10.244.105.110", theme: str = "hud") -> str:
    if theme == "workbench":
        from .track_ui_workbench import render_track_html as _render_wb
        return _render_wb(pc_hub=pc_hub, pi_ip=pi_ip)

    api_base = "/pi" if pc_hub else ""
    studio_click = "navSmooth('/studio')" if pc_hub else "toast('样本与训练仅在 PC Hub (:8090) 下可用')"
    wizard_click = "navSmooth('/pi/wizard')" if pc_hub else "navSmooth('/wizard')"
    slots_html = "".join([
        _slot_card_html(1, "001", "小星星"),
        _slot_card_html(2, "010", "欢乐颂"),
        _slot_card_html(3, "011", "铃儿响叮当"),
        _slot_card_html(4, "100", "帝国进行曲"),
        _slot_card_html(5, "101", "生日快乐"),
        _slot_card_html(6, "110", "两只老虎"),
        _slot_card_html(7, "111", "超级马里奥"),
    ])
    sys_body = _system_view_body(pc_hub, pi_ip)

    is_blur = (theme == "hud_blur")
    page_css = CONSOLE_CSS + CONSOLE_BLUR_CSS if is_blur else CONSOLE_CSS
    act_hud = "" if is_blur else " active"
    act_blur = " active" if is_blur else ""
    cur_theme_name = "羽化模糊" if is_blur else "光学框线"
    on_hud = "" if is_blur else " on"
    on_blur = " on" if is_blur else ""
    tag_hud = "ACTIVE" if not is_blur else "SELECT"
    tag_blur = "ACTIVE" if is_blur else "SELECT"

    return (
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"/>'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"/>'
        "<title>MasterPi Lab — Optical HUD</title>"
        '<link rel="expect" href="#camStage" blocking="render"/>'
        f"<script>try{{const p=location.pathname,cur={'hud_blur' if is_blur else 'hud'!r},"
        "q=new URLSearchParams(location.search).get('theme');"
        "if(q==='hud'||q==='hud_blur'||q==='workbench'){localStorage.setItem('masterpi_ui_theme',q);"
        "document.cookie='masterpi_ui_theme='+q+'; path=/; max-age=31536000; SameSite=Lax';}"
        "else if(!/preview\\.html$/.test(p)){const s=localStorage.getItem('masterpi_ui_theme');"
        "if((s==='hud_blur'||s==='workbench'||s==='hud')&&s!==cur){"
        "document.cookie='masterpi_ui_theme='+s+'; path=/; max-age=31536000; SameSite=Lax';"
        "location.replace(p+'?theme='+s);}}}catch(_){}</script>"
        f"<style>{page_css}</style></head><body>"
        # L0: 100vw x 100vh Fullscreen Optical World + Warm Lab Standby + Centered Feathered 4:3 Stage
        '<div class="l0-world" id="l0World">'
        '<div class="l0-standby"><div class="l0-standby-grid"></div>'
        '<div class="l0-reticle"><div class="l0-reticle-ring"></div></div>'
        '<div class="l0-standby-stamp">OPTICAL FIELD // CAM-01 STANDBY · 640×480</div></div>'
        '<div class="cam-stage" id="camStage">'
        '<div class="optic-meta"><span>FIG.01 // CAM-01 · 640×480</span>'
        '<span class="om-live"><span class="sq ok"></span>4:3 OPTICAL</span></div>'
        f'<img class="cam-full" id="camFeed" src="{api_base}/raw_stream" alt="MasterPi 全屏光学视口" '
        'onload="onCamLoad()" '
        'onerror="onCamError()"/>'
        # Client-side crisp vector HUD overlay locked 1:1 to .cam-stage (xMidYMid meet)
        '<svg id="hudSvg" class="hud-svg" viewBox="0 0 640 480" preserveAspectRatio="xMidYMid meet" aria-hidden="true"></svg>'
        "</div></div>"
        # Static mist scrims & pre-baked standby blur crossfade (zero runtime blur!)
        '<div class="hud-fog-top" aria-hidden="true"></div>'
        '<div class="hud-fog-bottom" aria-hidden="true"></div>'
        '<div class="hud-fog-br" aria-hidden="true"></div>'
        '<div class="hud-dismiss" id="hudDismiss" onclick="closeViews()"></div>'
        '<div class="menu-blur-snap" aria-hidden="true"></div>'
        '<div class="hud-edge-blur-right" aria-hidden="true"></div>'
        # Layer 0: 4-Corner Restrained HUD Anchors
        '<header class="hud-tl">'
        '<div class="hud-brand"><span class="sq off" id="runDot"></span><span>MASTERPI LAB</span></div>'
        '<div class="hud-sub" id="hudSub">OPTICAL HUD // STANDBY</div></header>'
        '<button type="button" class="hud-batt num" id="battHud" onclick="openL1(\'system\')" title="电池电压（点击查看系统与算力）">'
        '<span class="sq off" id="battDot"></span><span id="battHudVal">--.--</span><span class="bu">V</span></button>'
        '<div class="hud-tr">'
        '<button type="button" class="hud-sys-btn" id="pcChip" onclick="openL1(\'system\')">'
        '<span class="sq off" id="pcDot"></span><span id="pcChipText">PC STANDBY</span></button>'
        '<button type="button" class="btn-estop" id="estopBtn" onclick="toggleEstop()">'
        '<span class="sq danger"></span><span id="estopTxt"><span class="desktop-only">EMERGENCY </span>STOP<span class="desktop-only"> [ESC]</span></span></button>'
        "</div>"
        '<section class="hud-bl" aria-label="实时遥测">'
        '<div class="tm-row">'
        '<div class="tm-stat"><span class="micro">DISTANCE / 目标距离</span>'
        '<div class="tm-val num"><span id="distBig">--.-</span><span class="tm-u">cm</span></div></div>'
        '<div class="tm-stat"><span class="micro">AZIMUTH / 偏角</span>'
        '<div class="tm-val num"><span id="azBig">--.-°</span></div></div>'
        '<div class="tm-stat"><span class="micro">STATE / <span id="stateMeta">静默待机 · 0/3</span></span>'
        '<div class="tm-val num"><span id="maskBig">000</span>'
        '<span class="tm-meta"><span class="swatch" id="rgbSwatch"></span><span class="tm-u" id="phasePill">已停止</span></span></div></div>'
        "</div>"
        '<div class="hud-evt" id="evtLine">等待连接或识别方块</div></section>'
        '<aside class="vinyl-dock" id="vinylDock" aria-label="当前播放曲目">'
        '<div class="vinyl-top">'
        '<div class="vinyl-disc-wrap">'
        '<div class="vinyl-ring-ticks" aria-hidden="true"></div>'
        '<div class="vinyl-ring" aria-hidden="true"></div>'
        '<div class="vinyl-disc" id="vinylDisc"><div class="vinyl-sheen"></div>'
        '<div class="vinyl-label" id="vinylLabel"><img class="vinyl-cover-img" id="vinylCoverImg" alt=""/><span class="vinyl-code num" id="vinylCode">000</span><span class="vinyl-hole"></span></div>'
        '</div>'
        '<div class="vinyl-arm" aria-hidden="true"><span class="arm-pivot"></span><span class="arm-rod"></span></div>'
        '</div>'
        '<div class="vinyl-meta" id="vinylMeta">'
        '<div class="vinyl-kicker"><span class="sq off" id="vinylDot"></span><span id="vinylKicker">STANDBY // 000</span></div>'
        '<div class="vinyl-title" id="vinylTitle">静默待机</div>'
        '<div class="vinyl-artist" id="vinylArtist">OPTICAL AUDIO · READY</div>'
        '<div class="vinyl-prog" aria-hidden="true"><div class="vinyl-prog-fill" id="vinylProgFill"></div></div>'
        '<div class="vinyl-time num"><span id="vinylCur">00:00</span><span id="vinylDur">--:--</span></div>'
        '</div></div>'
        '<div class="vinyl-lyrics" id="vinylLyrics" aria-hidden="true"><div class="lyr-track" id="lyrTrack"></div></div>'
        '<div class="lyr-offset-row" id="lyrOffsetRow" aria-label="歌词时间偏移调节">'
        '<span class="lyr-off-lbl">LRC OFFSET</span>'
        '<div class="lyr-off-btns">'
        '<button type="button" class="lyr-off-btn" onclick="nudgeLyrOffset(-0.5)" title="歌词延后 0.5 秒">−0.5</button>'
        '<button type="button" class="lyr-off-btn" onclick="nudgeLyrOffset(-0.1)" title="歌词延后 0.1 秒">−</button>'
        '<button type="button" class="lyr-off-val num" id="lyrOffsetVal" onclick="resetLyrOffset()" title="点击归零（+ 提前 / − 延后）">0.0s</button>'
        '<button type="button" class="lyr-off-btn" onclick="nudgeLyrOffset(0.1)" title="歌词提前 0.1 秒">+</button>'
        '<button type="button" class="lyr-off-btn" onclick="nudgeLyrOffset(0.5)" title="歌词提前 0.5 秒">+0.5</button>'
        '</div></div>'
        '</aside>'
        '<nav class="hud-br" aria-label="功能入口">'
        '<div class="dock-nav">'
        '<button type="button" class="dock-item" onclick="openL1(\'track\')"><span class="d-left"><span class="d-idx">01</span><span>追踪控制</span></span><span class="d-arr">→</span></button>'
        '<button type="button" class="dock-item" onclick="openL1(\'servo\')"><span class="d-left"><span class="d-idx">02</span><span>手动舵机</span></span><span class="d-arr">→</span></button>'
        '<button type="button" class="dock-item" onclick="openL1(\'audio\')"><span class="d-left"><span class="d-idx">03</span><span>互动与音频</span></span><span class="d-arr">→</span></button>'
        '<button type="button" class="dock-item" onclick="openL1(\'tasks\')"><span class="d-left"><span class="d-idx">04</span><span>训练与任务</span></span><span class="d-arr">→</span></button>'
        "</div>"
        '<button type="button" class="cta-bar" id="dockTrackBtn" onclick="toggleTrackRun()">'
        '<span class="en" id="dockTrackEn">+ START TRACKING</span><span><span id="dockTrackZh">开启追踪</span> <span class="arr">↗</span></span></button>'
        "</nav>"

        # Right Feathered View Stack (Layer 1 & Layer 2)
        '<aside class="hud-stage-right" aria-label="控制抽屉">'
        '<div class="view-stack">'
        # L1: 01 追踪控制
        '<div class="view" id="view-track">'
        '<div class="v-head">'
        '<button type="button" class="v-crumb" onclick="popView()">← ESC // 返回视口</button>'
        '<div class="v-title-row"><h2 class="v-title">追踪控制</h2><span class="v-idx">01</span></div></div>'
        '<div class="opt-grp"><div class="opt-head"><span class="micro">TARGET / 追踪目标</span>'
        '<span class="micro" id="colHint">[全色] 即多块几何中心</span></div>'
        '<div class="opt-bar" id="colSeg">'
        '<button type="button" class="opt-choice active" id="col-all" onclick="setColor(\'all\')"><span class="cdot all"></span>全色</button>'
        '<button type="button" class="opt-choice" id="col-red" onclick="setColor(\'red\')"><span class="cdot red"></span>红</button>'
        '<button type="button" class="opt-choice" id="col-green" onclick="setColor(\'green\')"><span class="cdot green"></span>绿</button>'
        '<button type="button" class="opt-choice" id="col-blue" onclick="setColor(\'blue\')"><span class="cdot blue"></span>蓝</button>'
        "</div></div>"
        '<div class="opt-grp"><span class="micro">TRACK MODE / 追踪方式</span>'
        '<div class="opt-bar">'
        '<button type="button" class="opt-choice active" id="tm-spot" onclick="setTrackBehavior(\'spot\')">原地追随</button>'
        '<button type="button" class="opt-choice" id="tm-follow" onclick="setTrackBehavior(\'follow\')">恒距跟随</button>'
        '<button type="button" class="opt-choice" id="tm-action" onclick="setTrackBehavior(\'action\')">追踪动作</button>'
        "</div></div>"
        '<div class="opt-grp" id="actSongGrp" style="display:none">'
        '<div class="opt-head"><span class="micro">ACTION MUSIC / 庆祝轮子音乐</span><span class="micro" id="actSongHint">帝国进行曲</span></div>'
        '<select class="line-select" id="actSongSel" onchange="setActionSong(this.value)">'
        '<option value="0">000 · 无音乐（仅动作）</option>'
        '<option value="1">001 · 小星星</option>'
        '<option value="2">010 · 欢乐颂</option>'
        '<option value="3">011 · 铃儿响叮当</option>'
        '<option value="4" selected>100 · 帝国进行曲（默认）</option>'
        '<option value="5">101 · 生日快乐</option>'
        '<option value="6">110 · 两只老虎</option>'
        '<option value="7">111 · 超级马里奥</option>'
        '</select></div>'
        '<div class="opt-grp" id="actS5Grp" style="display:none">'
        '<div class="opt-head"><span class="micro">ATTEMPT GRASP / 试夹序列</span><span class="micro" id="actS5Hint">不动 ID5</span></div>'
        '<div class="opt-bar">'
        '<button type="button" class="opt-choice active" id="s5-off" onclick="setAttemptS5(false)">仅腕肘极低下探</button>'
        '<button type="button" class="opt-choice" id="s5-on" onclick="setAttemptS5(true)">联动 ID5 真抓持握</button>'
        '</div></div>'
        '<div class="opt-pair">'
        '<div class="opt-grp"><span class="micro">POWER / 供电模式</span>'
        '<div class="opt-bar">'
        '<button type="button" class="opt-choice active" id="pw-low" onclick="setPowerMode(\'low\')">低压 · 麦轮</button>'
        '<button type="button" class="opt-choice" id="pw-high" onclick="setPowerMode(\'high\')">高压 · ID6</button>'
        "</div></div>"
        '<div class="opt-grp"><span class="micro">VISION / 视觉引擎</span>'
        '<div class="opt-bar">'
        '<button type="button" class="opt-choice" id="vm-yolo" onclick="setVisionMode(\'yolo_pc\')" disabled>PC YOLO</button>'
        '<button type="button" class="opt-choice active" id="vm-robust" onclick="setVisionMode(\'robust\')">本机规则</button>'
        "</div></div></div>"
        '<div class="track-ctas">'
        '<button type="button" class="grasp-bar" id="graspBtn" onclick="triggerGrasp()" hidden style="display:none">'
        '<span class="en" id="graspBtnEn">◎ IBVS GRASP</span><span id="graspBtnZh">对准并抓取</span></button>'
        '<button type="button" class="cta-bar" id="startBtn" onclick="toggleTrackRun()">'
        '<span class="en" id="startBtnEn">+ START TRACKING</span><span><span id="startBtnZh">开启追踪</span> <span class="arr">↗</span></span></button>'
        '</div>'
        "</div>"
        # L1: 02 手动舵机
        '<div class="view" id="view-servo">'
        '<div class="v-head">'
        '<button type="button" class="v-crumb" onclick="popView()">← ESC // 返回视口</button>'
        '<div class="v-title-row"><h2 class="v-title">手动舵机</h2><span class="v-idx">02</span></div></div>'
        '<div class="srv-list" id="servoPanel"></div>'
        '<div class="pose-presets">'
        '<div class="opt-head"><span class="micro">POSE PRESETS / 双姿态与抓距</span>'
        '<span class="pose-btns"><button type="button" class="txt-action" onclick="nudgeGraspDist(-1)">−</button>'
        '<span class="micro num" id="graspDistVal" title="尝试夹取停止距离">10.8cm</span>'
        '<button type="button" class="txt-action" onclick="nudgeGraspDist(1)">+</button>'
        '<button type="button" class="txt-action" onclick="resetPosePresets()">默认</button></span></div>'
        '<div class="pose-row">'
        '<div class="pose-meta"><span class="pose-title">正常探测位</span><span class="pose-val num" id="probePoseHint">S3:34° · S4:-36° · S5:-18°</span></div>'
        '<div class="pose-btns"><button type="button" class="txt-action" onclick="goPresetPose(\'probe\')">前往</button>'
        '<button type="button" class="txt-action strong" onclick="savePresetPose(\'probe\')">设为当前</button></div></div>'
        '<div class="pose-row">'
        '<div class="pose-meta"><span class="pose-title">下探夹取位</span><span class="pose-val num" id="graspPoseHint">S3:38° · S4:-10° · S5:-72°</span></div>'
        '<div class="pose-btns"><button type="button" class="txt-action" onclick="goPresetPose(\'grasp\')">前往</button>'
        '<button type="button" class="txt-action strong" onclick="savePresetPose(\'grasp\')">设为当前</button></div></div>'
        '</div>'
        "</div>"
        # L1: 03 互动与音频 (Pure Directory — ZERO inline sub-lists!)
        '<div class="view" id="view-audio">'
        '<div class="v-head">'
        '<button type="button" class="v-crumb" onclick="popView()">← ESC // 返回视口</button>'
        '<div class="v-title-row"><h2 class="v-title">互动与音频</h2><span class="v-idx">03</span></div></div>'
        '<div class="dir-list">'
        '<button type="button" class="dir-row" id="fn-song" onclick="toggleJukebox()">'
        '<span class="dir-main"><span class="dir-num">01</span><span class="dir-text"><span class="dir-title">点唱机</span><span class="dir-sub">8 态浏览器合成 / 共享音频</span></span></span>'
        '<span class="dir-right"><span id="st-song">OFF</span><span>→</span></span></button>'
        '<button type="button" class="dir-row" id="fn-wave" onclick="toggleWave()">'
        '<span class="dir-main"><span class="dir-num">02</span><span class="dir-text"><span class="dir-title">挥手切色</span><span class="dir-sub">超声 &lt;15cm 自动轮切目标颜色</span></span></span>'
        '<span class="dir-right"><span id="st-wave">OFF</span><span>→</span></span></button>'
        '<button type="button" class="dir-row" id="fn-bend" onclick="togglePitchBend()">'
        '<span class="dir-main"><span class="dir-num">03</span><span class="dir-text"><span class="dir-title">距离变调</span><span class="dir-sub">随目标距离实时调制音高与节奏</span></span></span>'
        '<span class="dir-right"><span id="st-bend">OFF</span><span>→</span></span></button>'
        '<button type="button" class="dir-row" id="fn-buzz" onclick="pushL2(\'motor\')">'
        '<span class="dir-main"><span class="dir-num">04</span><span class="dir-text"><span class="dir-title">麦轮唱曲</span><span class="dir-sub" id="motorSub">7 首经典电机线圈旋律</span></span></span>'
        '<span class="dir-right"><span>ENTER</span><span>→</span></span></button>'
        '<button type="button" class="dir-row" id="fn-local" onclick="pushL2(\'slots\')">'
        '<span class="dir-main"><span class="dir-num">05</span><span class="dir-text"><span class="dir-title">共享音频槽位管理</span><span class="dir-sub" id="audioSlotsSub">正在读取树莓派槽位...</span></span></span>'
        '<span class="dir-right"><span>ENTER</span><span>→</span></span></button>'
        '<button type="button" class="dir-row" id="fn-meta" onclick="openMetaSearch()">'
        '<span class="dir-main"><span class="dir-num">06</span><span class="dir-text"><span class="dir-title">歌词与封面检索</span><span class="dir-sub">iTunes 封面/元数据 · LRCLIB 同步歌词 · 勾选替换</span></span></span>'
        '<span class="dir-right"><span>ENTER</span><span>→</span></span></button>'
        "</div>"
        '<div class="opt-grp" style="margin-top:6px"><div class="opt-head"><span class="micro">SWITCH HOLD / 切歌防抖阈值</span>'
        '<span class="micro" id="holdValHint">1.2s</span></div>'
        '<div class="opt-bar">'
        '<button type="button" class="opt-choice" id="hold-500" onclick="setSwitchHold(500)">0.5s</button>'
        '<button type="button" class="opt-choice active" id="hold-1200" onclick="setSwitchHold(1200)">1.2s</button>'
        '<button type="button" class="opt-choice" id="hold-2000" onclick="setSwitchHold(2000)">2.0s</button>'
        '<button type="button" class="opt-choice" id="hold-3000" onclick="setSwitchHold(3000)">3.0s</button>'
        "</div></div></div>"
        # L1: 04 训练与任务
        '<div class="view" id="view-tasks">'
        '<div class="v-head">'
        '<button type="button" class="v-crumb" onclick="popView()">← ESC // 返回视口</button>'
        '<div class="v-title-row"><h2 class="v-title">训练与任务</h2><span class="v-idx">04</span></div></div>'
        '<div class="dir-list">'
        f'<button type="button" class="dir-row desktop-only" onclick="{studio_click}">'
        '<span class="dir-main"><span class="dir-num">01</span><span class="dir-text"><span class="dir-title">样本与训练</span><span class="dir-sub">正/负样本连拍、拖拽标注与 YOLO11n 微调</span></span></span>'
        '<span class="dir-right"><span>/STUDIO</span><span>↗</span></span></button>'
        f'<button type="button" class="dir-row" onclick="{wizard_click}">'
        '<span class="dir-main"><span class="dir-num">02</span><span class="dir-text"><span class="dir-title">向导与任务</span><span class="dir-sub">四步视觉引导标定与预设任务</span></span></span>'
        '<span class="dir-right"><span>/WIZARD</span><span>↗</span></span></button>'
        '<button type="button" class="dir-row" onclick="pushL2(\'theme\')">'
        f'<span class="dir-main"><span class="dir-num">03</span><span class="dir-text"><span class="dir-title">界面主题</span><span class="dir-sub">当前：{cur_theme_name} · 光学框线 / 羽化模糊 / 工程台</span></span></span>'
        '<span class="dir-right"><span>THEME</span><span>→</span></span></button>'
        "</div></div>"
        # L2: 03 界面主题 (Drills in from 04 训练与任务)
        '<div class="view" id="view-theme">'
        '<div class="v-head">'
        '<button type="button" class="v-crumb" onclick="popView()">← 训练与任务 // 03 界面主题</button>'
        '<div class="v-title-row"><h2 class="v-title">界面主题</h2><span class="v-idx">L2</span></div></div>'
        '<div class="dir-list">'
        f'<button type="button" class="dir-row{on_hud}" onclick="switchUiTheme(\'hud\')">'
        '<span class="dir-main"><span class="dir-num">01</span><span class="dir-text"><span class="dir-title">光学框线</span><span class="dir-sub">直角精密框 + 四角定位标 + 无菜单模糊（默认）</span></span></span>'
        f'<span class="dir-right"><span>{tag_hud}</span><span>→</span></span></button>'
        f'<button type="button" class="dir-row{on_blur}" onclick="switchUiTheme(\'hud_blur\')">'
        '<span class="dir-main"><span class="dir-num">02</span><span class="dir-text"><span class="dir-title">羽化模糊</span><span class="dir-sub">全屏渐进羽化边缘 + 柔和雾面背景（三页同步）</span></span></span>'
        f'<span class="dir-right"><span>{tag_blur}</span><span>→</span></span></button>'
        '<button type="button" class="dir-row" onclick="switchUiTheme(\'workbench\')">'
        '<span class="dir-main"><span class="dir-num">03</span><span class="dir-text"><span class="dir-title">工程台</span><span class="dir-sub">双栏毛玻璃工作台（Archival Workbench）</span></span></span>'
        '<span class="dir-right"><span>SELECT</span><span>→</span></span></button>'
        "</div></div>"
        # L1: 系统与算力
        '<div class="view" id="view-system">'
        '<div class="v-head">'
        '<button type="button" class="v-crumb" onclick="popView()">← ESC // 返回视口</button>'
        '<div class="v-title-row"><h2 class="v-title">系统与算力</h2><span class="v-idx">SYS</span></div></div>'
        f"{sys_body}"
        '<div class="opt-grp"><span class="micro">INTERFACE THEME / 界面主题</span>'
        '<div class="opt-bar">'
        f'<button type="button" class="opt-choice{act_hud}" onclick="switchUiTheme(\'hud\')">光学框线</button>'
        f'<button type="button" class="opt-choice{act_blur}" onclick="switchUiTheme(\'hud_blur\')">羽化模糊</button>'
        '<button type="button" class="opt-choice" onclick="switchUiTheme(\'workbench\')">工程台</button>'
        "</div></div>"
        "</div>"
        # L2: 04 麦轮唱曲 (Drills in from 03 互动与音频)
        '<div class="view" id="view-motor">'
        '<div class="v-head">'
        '<button type="button" class="v-crumb" onclick="popView()">← 互动与音频 // 04 麦轮唱曲</button>'
        '<div class="v-title-row"><h2 class="v-title">麦轮唱曲</h2><span class="v-idx">L2</span></div></div>'
        '<div class="motor-hero">'
        '<div style="display:flex;align-items:flex-end;gap:14px">'
        '<div class="motor-code-xl num" id="motorHeroCode">000</div>'
        '<div class="motor-meta"><span class="micro">ACTIVE MELODY</span><span class="motor-title" id="motorHeroName">待机未播放</span></div></div>'
        '<button type="button" class="txt-action danger" onclick="stopMotorSong()">■ 停止</button></div>'
        '<div class="motor-list">'
        '<button type="button" class="motor-item" id="ms-1" onclick="playMotorSong(1)"><span>小星星</span><span class="m-code">001 · QUAD</span></button>'
        '<button type="button" class="motor-item" id="ms-2" onclick="playMotorSong(2)"><span>欢乐颂</span><span class="m-code">010 · QUAD</span></button>'
        '<button type="button" class="motor-item" id="ms-3" onclick="playMotorSong(3)"><span>铃儿响叮当</span><span class="m-code">011 · QUAD</span></button>'
        '<button type="button" class="motor-item" id="ms-4" onclick="playMotorSong(4)"><span>帝国进行曲</span><span class="m-code">100 · DUAL</span></button>'
        '<button type="button" class="motor-item" id="ms-5" onclick="playMotorSong(5)"><span>生日快乐</span><span class="m-code">101 · QUAD</span></button>'
        '<button type="button" class="motor-item" id="ms-6" onclick="playMotorSong(6)"><span>两只老虎</span><span class="m-code">110 · QUAD</span></button>'
        '<button type="button" class="motor-item" id="ms-7" onclick="playMotorSong(7)"><span>超级马里奥</span><span class="m-code">111 · SOLO</span></button>'
        "</div></div>"
        # L2: 05 共享音频槽位管理 (Drills in from 03 互动与音频)
        '<div class="view" id="view-slots">'
        '<div class="v-head">'
        '<button type="button" class="v-crumb" onclick="popView()">← 互动与音频 // 05 音频槽位</button>'
        '<div class="v-title-row"><h2 class="v-title">音频槽位</h2><span class="v-idx">L2</span></div></div>'
        '<div class="jb-head" id="jbStatusWrap">'
        '<div class="jb-status-line" id="jbStatusText">正在读取树莓派槽位...</div>'
        '<div class="jb-prog-track" id="jbProgTrack"><div class="jb-prog-bar" id="jbProgBar"></div></div>'
        '<div class="jb-act-row">'
        '<button type="button" class="cta-bar" style="height:44px;flex:1" onclick="jbSyncLocalToPi()">'
        '<span class="en">+ SYNC TO PI</span><span>同步至树莓派 <span class="arr">↗</span></span></button>'
        '<button type="button" class="txt-action danger" onclick="jbClearAll()">清空已存</button>'
        "</div></div>"
        f'<div class="slot-grid">{slots_html}</div>'
        "</div>"
        # L2: 06 歌词与封面检索 (Drills in from 03 互动与音频)
        '<div class="view" id="view-meta">'
        '<div class="v-head">'
        '<button type="button" class="v-crumb" onclick="popView()">← 互动与音频 // 06 歌词与封面检索</button>'
        '<div class="v-title-row"><h2 class="v-title">歌词与封面检索</h2><span class="v-idx">L2</span></div></div>'
        '<div class="meta-search-row">'
        '<input type="text" class="line-input" id="metaQuery" placeholder="输入歌名或歌手（回车搜索）" style="flex:1;min-width:0" onkeydown="if(event.key===\'Enter\')runMetaSearch()"/>'
        '<select class="line-select" id="metaCountry" style="width:68px;flex-shrink:0"><option value="JP">JP</option><option value="CN">CN</option><option value="US">US</option></select>'
        '<button type="button" class="sys-btn" id="metaSearchBtn" onclick="runMetaSearch()">搜索</button>'
        '</div>'
        '<div class="meta-links" id="metaLinks" style="display:none"></div>'
        '<div class="meta-sec" id="metaItunesSec" style="display:none">'
        '<span class="micro">COVER &amp; META / 选择封面与信息</span>'
        '<div class="meta-list" id="metaItunesList"></div></div>'
        '<div class="meta-sec" id="metaLrcSec" style="display:none">'
        '<span class="micro">SYNCED LRC / 选择同步歌词</span>'
        '<div class="meta-list" id="metaLrcList"></div></div>'
        '<div class="meta-bundle" id="metaBundle">'
        '<div class="opt-head"><span class="micro">UPLOAD CONFIG / 替换至树莓派</span>'
        '<select class="line-select" id="metaSlotSel" onchange="refreshMetaConfig()" style="max-width:190px"></select></div>'
        '<div class="meta-chk-row is-disabled" id="metaRowAudio">'
        '<label class="meta-chk-lbl"><input type="checkbox" id="metaChkAudio" disabled onchange="refreshMetaConfig()"/><span>替换音频文件</span></label>'
        '<span class="meta-chk-sub" id="metaSubAudio">未选择</span>'
        '<label class="meta-pick-btn">选择音频<input type="file" id="metaAudioFile" accept="audio/*" hidden onchange="onMetaPickAudio(this)"/></label>'
        '</div>'
        '<div class="meta-chk-row is-disabled" id="metaRowLrc">'
        '<label class="meta-chk-lbl"><input type="checkbox" id="metaChkLrc" disabled onchange="refreshMetaConfig()"/><span>同步歌词 (.lrc)</span></label>'
        '<span class="meta-chk-sub" id="metaSubLrc">未检索</span></div>'
        '<div class="meta-chk-row is-disabled" id="metaRowCover">'
        '<label class="meta-chk-lbl"><input type="checkbox" id="metaChkCover" disabled onchange="refreshMetaConfig()"/><span>专辑封面 (600px)</span></label>'
        '<span class="meta-chk-sub" id="metaSubCover">未检索</span></div>'
        '<div class="meta-chk-row is-disabled" id="metaRowMeta">'
        '<label class="meta-chk-lbl"><input type="checkbox" id="metaChkMeta" disabled onchange="refreshMetaConfig()"/><span>标题与作者</span></label>'
        '<span class="meta-chk-sub" id="metaSubMeta">未检索</span></div>'
        '<div class="meta-summary" id="metaSummary">请先检索元数据或选择本地音频文件</div>'
        '<button type="button" class="cta-bar" id="metaApplyBtn" style="height:46px" disabled onclick="applyMetaBundle()">'
        '<span class="en">+ APPLY TO PI</span><span>应用选中项至树莓派 <span class="arr">↗</span></span></button>'
        '</div></div>'
        "</div></aside>"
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
  { id: 1, name: 'ID 1 夹爪开合', min: -68, max: 4, dur: 180, step: 5 },
  { id: 3, name: 'ID 3 腕部俯仰', min: -45, max: 88, dur: 140, step: 4 },
  { id: 4, name: 'ID 4 肘部接力', min: -88, max: 45, dur: 180, step: 4 },
  { id: 5, name: 'ID 5 肩部俯仰', min: -88, max: 76, dur: 320, step: 4 },
  { id: 6, name: 'ID 6 底座偏航', min: -80, max: 80, dur: 420, step: 5 },
];
const MOTOR_META = {
  1: ['001', '小星星'], 2: ['010', '欢乐颂'], 3: ['011', '铃儿响叮当'],
  4: ['100', '帝国进行曲'], 5: ['101', '生日快乐'], 6: ['110', '两只老虎'], 7: ['111', '超级马里奥'],
};
const COLOR_NAME = { red: '红', green: '绿', blue: '蓝' };
const PHASE_MAP = {
  track_s3: ['追踪中', ''], track_s3_lock: ['已锁稳', 'ok'],
  pursuit: ['找回中', 'warn'], scanning: ['扫视中', 'warn'],
  scan_pitch: ['上下扫视', 'warn'], scan_yaw: ['环绕搜索', 'warn'],
  not_found_alert: ['未找到 · 警报', 'warn'], not_found_idle: ['未找到 · 待机', ''],
  vision_only: ['待命', ''], vision_busy: ['手部入镜', 'warn'],
  grasp_align: ['闭环对齐中', 'warn'],
  grasp_descend: ['下探纠偏中', 'warn'],
  grasp_close: ['合爪夹持', 'warn'],
  grasp_lift: ['抬臂中', 'warn'],
  grasp_verify: ['视觉复检', 'warn'],
  grasp_retry: ['自动重试', 'warn'],
  grasp_done: ['抓取成功', 'ok'],
  grasp_fail: ['抓取未成', 'danger'],
  hold: ['防抖保持', 'warn'],
  avoid_back: ['避障后退', 'warn'],
  avoid_turn: ['避障转向', 'warn'],
  act_align: ['尝试夹取 · 对准调距', 'warn'],
  act_reach: ['尝试夹取 · 下探张爪', 'ok'],
  act_pinch: ['尝试夹取 · 试夹一次', 'ok'],
  act_salute: ['动作 · 抬臂', 'ok'],
  act_wave: ['动作 · 夹两下', 'ok'],
  act_bow: ['动作 · 鞠躬', 'ok'],
  act_restore: ['动作 · 归位', 'ok'],
  act_spin: ['动作 · 光流转圈', 'ok'],
  act_music: ['轮子音乐', 'ok'],
  act_wiggle: ['动作 · 庆祝', 'ok'],
  act_done: ['动作完成', 'ok'],
};
const FM_MAP = {
  follow_fwd: '前进', follow_back: '后退', follow_yaw: '转向',
  follow_hold: '恒距', follow_shield: '防撞停', follow_wait: '等目标',
};

let cfg = { vision_mode: 'yolo_pc', track_color: 'all', power_mode: 'low', follow_me: false, track_action: false, action_song_id: 4, attempt_s5: false, board_song: false };
let curServos = { 1: -2, 3: 48, 4: -54, 5: -18, 6: 0 };
let isRunning = false, isEstop = false, dragging = null, syncedInit = false;
let pcOnline = false, pcRunning = false, userPinnedRobust = false, lastDetChk = 0;
let jukeboxOn = false, waveOn = false, bendOn = false, motorSongId = 0, switchHoldMs = 1200;
let audioCtx = null, noteTimer = null, songIdx = 0, activeMask = 0, activeRgb = [0, 0, 0], rawMask = 0, rawMaskTs = 0;
let lastWaveTs = 0, lastOrderKey = '', lastDistCm = 30, events = [];
let autoStoppingServo = false;
const DEF_PROBE_POSE = { s3: 34, s4: -36, s5: -18 };
const DEF_GRASP_POSE = { s3: 38, s4: -10, s5: -72 };
const DEF_GRASP_DIST = 10.8;
let graspSeq = 0, graspCancelSeq = 0, graspStage = '', graspMsg = '';
let probePose = { ...DEF_PROBE_POSE }, graspPose = { ...DEF_GRASP_POSE }, graspDistCm = DEF_GRASP_DIST;
let actSongPlaying = false, actSongPlayId = 4, lastActPhase = '';
function saveUiState() {
  try {
    localStorage.setItem('masterpi_console_state', JSON.stringify({
      cfg: cfg, userPinnedRobust: userPinnedRobust,
      jukeboxOn: jukeboxOn, waveOn: waveOn, bendOn: bendOn,
      switchHoldMs: switchHoldMs,
      probePose: probePose, graspPose: graspPose, graspDistCm: graspDistCm,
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
      if (typeof s.cfg.track_action === 'boolean') cfg.track_action = s.cfg.track_action;
      if (typeof s.cfg.action_song_id === 'number' && Number.isFinite(s.cfg.action_song_id)) {
        cfg.action_song_id = Math.max(0, Math.min(7, Math.round(s.cfg.action_song_id)));
      }
      if (typeof s.cfg.attempt_s5 === 'boolean') cfg.attempt_s5 = s.cfg.attempt_s5;
      if (typeof s.cfg.board_song === 'boolean') cfg.board_song = s.cfg.board_song;
    }
    if (typeof s.userPinnedRobust === 'boolean') userPinnedRobust = s.userPinnedRobust;
    if (typeof s.jukeboxOn === 'boolean') jukeboxOn = s.jukeboxOn;
    if (typeof s.waveOn === 'boolean') waveOn = s.waveOn;
    if (typeof s.bendOn === 'boolean') bendOn = s.bendOn;
    if (typeof s.switchHoldMs === 'number' && Number.isFinite(s.switchHoldMs)) {
      switchHoldMs = Math.max(200, Math.min(5000, Math.round(s.switchHoldMs)));
    }
    if (s.probePose && typeof s.probePose.s3 === 'number' && typeof s.probePose.s4 === 'number') {
      probePose = {
        s3: Math.max(-45, Math.min(88, Math.round(s.probePose.s3))),
        s4: Math.max(-88, Math.min(45, Math.round(s.probePose.s4))),
        s5: typeof s.probePose.s5 === 'number' ? Math.max(-88, Math.min(76, Math.round(s.probePose.s5))) : DEF_PROBE_POSE.s5,
      };
    }
    if (s.graspPose && typeof s.graspPose.s3 === 'number' && typeof s.graspPose.s4 === 'number') {
      graspPose = {
        s3: Math.max(-45, Math.min(88, Math.round(s.graspPose.s3))),
        s4: Math.max(-88, Math.min(45, Math.round(s.graspPose.s4))),
        s5: typeof s.graspPose.s5 === 'number' ? Math.max(-88, Math.min(76, Math.round(s.graspPose.s5))) : DEF_GRASP_POSE.s5,
      };
    }
    if (typeof s.graspDistCm === 'number' && Number.isFinite(s.graspDistCm)) {
      graspDistCm = Math.max(7.5, Math.min(20.0, Math.round(s.graspDistCm * 10) / 10));
    }
    if (cfg.follow_me && cfg.track_color === 'all') cfg.track_color = 'green';
  } catch (_) {}
}
loadUiState();

/* ---- Camera Load/Error State (backdrop blur is pre-baked static WebP, 0% runtime cost!) ---- */
function onCamLoad() {
  const w = document.getElementById('l0World');
  const f = document.getElementById('camFeed');
  if (w) w.classList.add('has-stream');
  if (f) f.classList.remove('is-offline');
}
function onCamError() {
  const w = document.getElementById('l0World');
  const f = document.getElementById('camFeed');
  if (w) w.classList.remove('has-stream');
  if (f) f.classList.add('is-offline');
  const svg = document.getElementById('hudSvg');
  if (svg) svg.innerHTML = '';
}

/* ---- 3-Layer View Stack Navigation ---- */
let viewStack = [];
function renderStack() {
  const open = viewStack.length > 0;
  document.body.classList.toggle('panel-open', open);
  const top = open ? viewStack[viewStack.length - 1] : null;
  document.body.classList.toggle('view-servo', top === 'servo');
  const prev = viewStack.length > 1 ? viewStack[viewStack.length - 2] : null;
  document.querySelectorAll('.view').forEach(el => {
    const id = el.id.replace('view-', '');
    el.classList.toggle('active', id === top);
    el.classList.toggle('behind', id === prev);
  });
  if (top === 'slots' && typeof jbRefreshSummary === 'function') jbRefreshSummary('');
}
function openL1(id) {
  if (viewStack.length === 1 && viewStack[0] === id) { closeViews(); return; }
  viewStack = [id];
  renderStack();
}
function pushL2(id) {
  if (!viewStack.length) viewStack = ['audio'];
  if (viewStack[viewStack.length - 1] !== id) viewStack.push(id);
  renderStack();
}
function popView() {
  if (viewStack.length > 0) viewStack.pop();
  renderStack();
}
function closeViews() {
  viewStack = [];
  renderStack();
}
window.addEventListener('pagereveal', e => {
  if (e.viewTransition) {
    e.viewTransition.ready.catch(() => {});
    e.viewTransition.finished.catch(() => {});
  }
});
function navSmooth(url) {
  if ('onpagereveal' in window || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    location.href = url; return;
  }
  document.body.classList.add('nav-leaving');
  setTimeout(() => { location.href = url; }, 170);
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

function fmtDeg(v) {
  const n = Math.round(v);
  return (n < 0 ? '-' : '') + String(Math.abs(n)).padStart(3, '0') + '°';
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

function onServoDragEnd() { dragging = null; }
window.addEventListener('pointerup', onServoDragEnd);
window.addEventListener('pointercancel', onServoDragEnd);
function buildServos() {
  document.getElementById('servoPanel').innerHTML = SERVOS.map(s => `
    <div>
      <div class="srv-top">
        <span class="srv-name">${s.name}</span>
        <span class="srv-val" id="sv${s.id}">${fmtDeg(curServos[s.id])}</span>
      </div>
      <div class="srv-ctrl">
        <button type="button" class="nudge-btn" aria-label="${s.name} 减小" onclick="nudge(${s.id},-${s.step})">−</button>
        <input class="caliper" type="range" id="sr${s.id}" min="${s.min}" max="${s.max}" value="${curServos[s.id]}"
          aria-label="${s.name}" aria-valuetext="${fmtDeg(curServos[s.id])}"
          onpointerdown="dragging=${s.id}" onpointerup="onServoDragEnd()" onpointercancel="onServoDragEnd()"
          oninput="onSlide(${s.id},this.value)"/>
        <button type="button" class="nudge-btn" aria-label="${s.name} 增大" onclick="nudge(${s.id},${s.step})">+</button>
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
    vision_mode: vmode, vision_only: true, track_s3: true, use_s4: true,
    use_s6: (!cfg.follow_me) && highV, use_chassis: (!cfg.follow_me) && (!highV),
    follow_me: !!cfg.follow_me, track_action: !!cfg.track_action,
    action_song_id: Number.isFinite(Number(cfg.action_song_id)) ? Number(cfg.action_song_id) : 4,
    attempt_s5: !!cfg.attempt_s5,
    s6_range: 22, use_s1: false, track_color: tc,
    board_song: !!cfg.board_song, chassis_speed: 62, follow_speed: 62, follow_size: 92, max_area: 22000,
    grasp_seq: graspSeq, grasp_cancel_seq: graspCancelSeq,
    probe_s3: probePose.s3, probe_s4: probePose.s4, probe_s5: probePose.s5,
    scan_s3: probePose.s3, scan_s4: probePose.s4,
    grasp_s3: graspPose.s3, grasp_s4: graspPose.s4, grasp_s5: graspPose.s5,
    attempt_dist_cm: graspDistCm,
  };
}
function savePresetPose(kind) {
  const s3 = Math.max(-45, Math.min(88, Math.round(curServos[3] != null ? curServos[3] : (kind === 'probe' ? DEF_PROBE_POSE.s3 : DEF_GRASP_POSE.s3))));
  const s4 = Math.max(-88, Math.min(45, Math.round(curServos[4] != null ? curServos[4] : (kind === 'probe' ? DEF_PROBE_POSE.s4 : DEF_GRASP_POSE.s4))));
  const s5 = Math.max(-88, Math.min(76, Math.round(curServos[5] != null ? curServos[5] : (kind === 'probe' ? DEF_PROBE_POSE.s5 : DEF_GRASP_POSE.s5))));
  if (kind === 'probe') {
    probePose = { s3, s4, s5 };
    toast(`已设为正常探测位：S3:${s3}° · S4:${s4}° · S5:${s5}°`);
    addEvt(`更新正常探测位 S3:${s3} S4:${s4} S5:${s5}`);
  } else {
    graspPose = { s3, s4, s5 };
    toast(`已设为下探夹取位：S3:${s3}° · S4:${s4}° · S5:${s5}°`);
    addEvt(`更新下探夹取位 S3:${s3} S4:${s4} S5:${s5}`);
  }
  saveUiState(); paintControls(); pushParams();
}
async function goPresetPose(kind) {
  const p = (kind === 'probe') ? probePose : graspPose;
  await ensureStopForManualServo();
  const cmd = { '3': p.s3, '4': p.s4 };
  if (cfg.attempt_s5) cmd['5'] = p.s5;
  try {
    await api('/api/arm/servos', 'POST', { servos: cmd, duration_ms: 520 });
    curServos[3] = p.s3; curServos[4] = p.s4;
    if (cfg.attempt_s5) curServos[5] = p.s5;
    [3, 4, 5].forEach(id => {
      const r = document.getElementById('sr' + id), l = document.getElementById('sv' + id);
      if (r && curServos[id] != null) { r.value = curServos[id]; r.setAttribute('aria-valuetext', fmtDeg(curServos[id])); }
      if (l && curServos[id] != null) l.textContent = fmtDeg(curServos[id]);
    });
    const tag = cfg.attempt_s5 ? `S3:${p.s3}° S4:${p.s4}° S5:${p.s5}°` : `S3:${p.s3}° S4:${p.s4}°（未开启ID5联动）`;
    toast(`已前往${kind === 'probe' ? '正常探测位' : '下探夹取位'}：${tag}`);
  } catch (e) { toast('回位失败：' + e.message); }
}
function nudgeGraspDist(delta) {
  graspDistCm = Math.max(7.5, Math.min(20.0, Math.round((graspDistCm + delta) * 10) / 10));
  saveUiState(); paintControls(); pushParams();
  toast(`目标抓距：${graspDistCm.toFixed(1)} cm（范围 ${(graspDistCm - 2.4).toFixed(1)}–${(graspDistCm + 2.0).toFixed(1)} cm）`);
}
function resetPosePresets() {
  probePose = { ...DEF_PROBE_POSE };
  graspPose = { ...DEF_GRASP_POSE };
  graspDistCm = DEF_GRASP_DIST;
  saveUiState(); paintControls(); pushParams();
  toast('已恢复标准探测位、下探夹取位与默认抓距 10.8cm');
}
async function triggerGrasp() {
  if (graspStage && !['done', 'fail'].includes(graspStage)) {
    graspCancelSeq += 1;
    try { await api('/api/programs/params', 'POST', { params: buildParams() }); } catch (_) {}
    graspStage = ''; paintControls(); toast('已取消闭环抓取');
    return;
  }
  graspSeq += 1;
  const p = buildParams();
  try {
    if (!isRunning) {
      await api('/api/programs/sonar_retreat_alert/start', 'POST', { params: p });
      isRunning = true;
    } else {
      await api('/api/programs/params', 'POST', { params: p });
    }
    graspStage = 'align';
    paintControls();
    addEvt('触发 Eye-in-Hand 闭环抓取');
    toast('开始闭环对准并抓取…');
  } catch (e) { toast('抓取启动失败：' + e.message); }
}

function paintControls() {
  document.getElementById('pw-low').classList.toggle('active', cfg.power_mode !== 'high');
  document.getElementById('pw-high').classList.toggle('active', cfg.power_mode === 'high');
  document.getElementById('tm-spot').classList.toggle('active', !cfg.follow_me && !cfg.track_action);
  document.getElementById('tm-follow').classList.toggle('active', !!cfg.follow_me);
  const tma = document.getElementById('tm-action');
  if (tma) tma.classList.toggle('active', !!cfg.track_action);
  const ag = document.getElementById('actSongGrp');
  if (ag) ag.style.display = cfg.track_action ? '' : 'none';
  const s5g = document.getElementById('actS5Grp');
  if (s5g) s5g.style.display = cfg.track_action ? '' : 'none';
  const s5off = document.getElementById('s5-off'), s5on = document.getElementById('s5-on'), s5h = document.getElementById('actS5Hint');
  if (s5off) s5off.classList.toggle('active', !cfg.attempt_s5);
  if (s5on) s5on.classList.toggle('active', !!cfg.attempt_s5);
  if (s5h) s5h.textContent = cfg.attempt_s5 ? `ID5: ${probePose.s5}°→${graspPose.s5}° 夹取持握` : `不动 ID5 · S3:${graspPose.s3}° S4:${graspPose.s4}°`;
  const asel = document.getElementById('actSongSel'), ah = document.getElementById('actSongHint');
  const sid = Number.isFinite(Number(cfg.action_song_id)) ? Number(cfg.action_song_id) : 4;
  if (asel) asel.value = String(sid);
  if (ah) {
    if (actSongPlaying) {
      const pn = (MOTOR_META[actSongPlayId] && MOTOR_META[actSongPlayId][1]) || '帝国进行曲';
      ah.textContent = '♪ 播放中 · ' + pn;
      ah.style.color = '#141414';
    } else {
      ah.textContent = sid === 0 ? '静音' : ((MOTOR_META[sid] && MOTOR_META[sid][1]) || '帝国进行曲');
      ah.style.color = '';
    }
  }

  const colAll = document.getElementById('col-all');
  if (cfg.follow_me) {
    colAll.style.display = 'none';
    if (cfg.track_color === 'all') cfg.track_color = 'green';
  } else {
    colAll.style.display = '';
  }
  document.getElementById('colHint').textContent = cfg.follow_me ? '单色目标' : '[全色] 即多块几何中心';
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

  const setToggleRow = (rowId, stId, on) => {
    const r = document.getElementById(rowId), s = document.getElementById(stId);
    if (r) r.classList.toggle('on', !!on);
    if (s) s.textContent = on ? 'ON' : 'OFF';
  };
  setToggleRow('fn-song', 'st-song', jukeboxOn);
  setToggleRow('fn-wave', 'st-wave', waveOn);
  setToggleRow('fn-bend', 'st-bend', bendOn);
  const hh = document.getElementById('holdValHint');
  if (hh) hh.textContent = (switchHoldMs / 1000).toFixed(1) + 's';
  [500, 1200, 2000, 3000].forEach(ms => {
    const hb = document.getElementById('hold-' + ms);
    if (hb) hb.classList.toggle('active', switchHoldMs === ms);
  });

  const mm = MOTOR_META[motorSongId];
  const gd = document.getElementById('graspDistVal');
  if (gd) gd.textContent = graspDistCm.toFixed(1) + 'cm';
  const ph = document.getElementById('probePoseHint');
  if (ph) ph.textContent = `S3:${probePose.s3}° · S4:${probePose.s4}° · S5:${probePose.s5}°`;
  const gh = document.getElementById('graspPoseHint');
  if (gh) gh.textContent = `S3:${graspPose.s3}° · S4:${graspPose.s4}° · S5:${graspPose.s5}°`;
  const gb = document.getElementById('graspBtn'), ge = document.getElementById('graspBtnEn'), gz = document.getElementById('graspBtnZh');
  if (gb && ge && gz) {
    const busy = !!(graspStage && !['done', 'fail'].includes(graspStage));
    gb.className = 'grasp-bar' + (busy ? ' active' : (graspStage === 'done' ? ' done' : ''));
    if (busy) { ge.textContent = '■ CANCEL GRASP'; gz.textContent = graspMsg || '闭环抓取中…'; }
    else if (graspStage === 'done') { ge.textContent = '✓ GRASPED'; gz.textContent = '抓取成功 · 再抓一次'; }
    else { ge.textContent = '◎ IBVS GRASP'; gz.textContent = '对准并抓取'; }
  }
  const hc = document.getElementById('motorHeroCode');
  const hn = document.getElementById('motorHeroName');
  const ms = document.getElementById('motorSub');
  if (hc) hc.textContent = mm ? mm[0] : '000';
  if (hn) hn.textContent = mm ? mm[1] : '待机未播放';
  if (ms) ms.textContent = mm ? ('正在播放：' + mm[0] + ' ' + mm[1]) : '7 首经典电机线圈旋律';
  for (let i = 1; i <= 7; i++) {
    const btn = document.getElementById('ms-' + i);
    if (btn) btn.classList.toggle('active', motorSongId === i);
  }
  for (let m = 1; m <= 7; m++) {
    const card = document.getElementById('jbl-' + m);
    if (card) card.classList.toggle('playing', jukeboxOn && activeMask === m);
  }

  const de = document.getElementById('dockTrackEn'), dz = document.getElementById('dockTrackZh');
  const se = document.getElementById('startBtnEn'), sz = document.getElementById('startBtnZh');
  if (de) de.textContent = isRunning ? '■ STOP TRACKING' : '+ START TRACKING';
  if (dz) dz.textContent = isRunning ? '停止追踪' : '开启追踪';
  if (se) se.textContent = isRunning ? '■ STOP TRACKING' : '+ START TRACKING';
  if (sz) sz.textContent = isRunning ? '停止追踪' : '开启追踪';
}

async function pushParams() {
  if (!isRunning) return;
  try { await api('/api/programs/params', 'POST', { params: buildParams() }); }
  catch (e) { toast('参数更新失败：' + e.message); }
}
async function setColor(c) {
  if (cfg.follow_me && c === 'all') return;
  cfg.track_color = c; saveUiState(); paintControls(); await pushParams();
  toast('目标：' + (c === 'all' ? '全色几何中心' : COLOR_NAME[c]));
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
async function setActionSong(val) {
  cfg.action_song_id = Math.max(0, Math.min(7, Math.round(Number(val) || 0)));
  saveUiState(); paintControls(); await pushParams();
  const nm = cfg.action_song_id === 0 ? '无音乐（仅动作）' : ((MOTOR_META[cfg.action_song_id] && MOTOR_META[cfg.action_song_id][1]) || '帝国进行曲');
  toast('庆祝轮子音乐：' + nm);
}
async function setAttemptS5(on) {
  cfg.attempt_s5 = !!on;
  saveUiState(); paintControls(); await pushParams();
  toast(cfg.attempt_s5 ? '已切换：联动 ID5（ArmIK 真抓并持握）' : '已切换：不动 ID5（腕肘极低下探试夹）');
}
async function setTrackBehavior(b) {
  cfg.follow_me = (b === 'follow');
  cfg.track_action = (b === 'action');
  if (cfg.follow_me && cfg.track_color === 'all') cfg.track_color = 'green';
  saveUiState(); paintControls(); await pushParams();
  toast(b === 'follow' ? '已切换恒距跟随' : (b === 'action' ? '已切换追踪动作（锁稳后播放动作，含避障）' : '已切换原地追随'));
}
async function startTrack() {
  try {
    await api('/api/programs/sonar_retreat_alert/start', 'POST', { params: buildParams() });
    isRunning = true; paintControls(); toast('已开启追踪');
  } catch (e) { toast('启动失败：' + e.message); }
}
async function stopTrack() {
  try { await api('/api/programs/stop', 'POST', {}); isRunning = false; paintControls(); toast('已停止追踪'); }
  catch (e) { toast('停止失败：' + e.message); }
}
function toggleTrackRun() { return isRunning ? stopTrack() : startTrack(); }
async function toggleEstop() {
  try {
    await api(isEstop ? '/api/estop/clear' : '/api/estop', 'POST', {});
    toast(isEstop ? '已解除急停' : '已触发急停');
  } catch (e) { toast(e.message); }
}
"""

_TRACK_RUNTIME_JS += r"""
function addEvt(txt) {
  const tm = new Date().toTimeString().slice(0, 8);
  events.unshift(tm + '  ' + txt);
  if (events.length > 3) events.pop();
  const el = document.getElementById('evtLine');
  if (el) el.textContent = events[0];
}
function playTone(freq, durS, gainVal) { jbEnsureAudio(); jbPlayVoice(freq, durS, 'triangle', gainVal || 0.06); }
function toggleJukebox() {
  jbEnsureAudio(); jukeboxOn = !jukeboxOn; saveUiState(); paintControls();
  if (jukeboxOn) { jbStartCurrent(); addEvt('开启点唱机'); } else jbStopTimers();
}
function toggleWave() { waveOn = !waveOn; saveUiState(); paintControls(); toast(waveOn ? '挥手切色已开启' : '挥手切色已关闭'); }
function setSwitchHold(ms) {
  switchHoldMs = Math.max(200, Math.min(5000, Math.round(Number(ms) || 1200)));
  rawMaskTs = Date.now();
  saveUiState(); paintControls();
  toast('切歌防抖阈值：' + (switchHoldMs / 1000).toFixed(1) + 's');
}
function togglePitchBend() {
  bendOn = !bendOn;
  if (jbAudioEl) jbAudioEl.playbackRate = bendOn ? jbBend() : 1.0;
  saveUiState(); paintControls(); toast(bendOn ? '距离变调已开启' : '距离变调已关闭');
}
if (jukeboxOn) {
  const _unlockJb = () => { if (jukeboxOn) { jbEnsureAudio(); jbStartCurrent(); } };
  window.addEventListener('pointerdown', _unlockJb, { once: true });
  window.addEventListener('keydown', _unlockJb, { once: true });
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
      btn.textContent = pcRunning ? '停止推理' : '启动推理';
      btn.classList.toggle('ghost', pcRunning);
    }
    const fb = document.getElementById('pcFpsBadge');
    if (fb) fb.textContent = pcRunning ? `${d.yolo.fps.toFixed(1)} FPS` : 'STANDBY';
    const sel = document.getElementById('pcModelSel');
    if (sel && d.models && sel.options.length !== d.models.length) {
      sel.innerHTML = d.models.map(m => `<option value="${m.path}"${m.path === d.yolo.model ? ' selected' : ''}>${m.label}</option>`).join('');
    }
    const chip = document.getElementById('pcChip'), dot = document.getElementById('pcDot');
    chip.className = 'hud-sys-btn' + (pcRunning ? ' ok' : '');
    if (dot) dot.className = 'sq ' + (pcRunning ? 'ok live' : 'off');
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
async function discoverPi() {
  toast('正在局域网搜索小车...');
  try {
    const d = await (await fetch('/pc/discover', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })).json();
    if (d && d.found && d.pi_ip) {
      const inp = document.getElementById('piIpInp');
      if (inp) inp.value = d.pi_ip;
      toast('已自动连接小车：' + d.pi_ip);
      if (typeof jbLoadPiSlots === 'function') jbLoadPiSlots().then(() => jbRefreshSummary(''));
    } else {
      toast('未搜到小车，请确认在同一热点下');
    }
  } catch (_) { toast('搜索失败'); }
}
async function savePiIp() {
  const inp = document.getElementById('piIpInp');
  const pi = inp ? inp.value.trim() : '';
  if (!pi) return;
  await fetch('/pc/config', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pi }) });
  document.getElementById('camFeed').src = '/pi/raw_stream?t=' + Date.now();
  toast('已切换树莓派：' + pi);
}

const HUD_COL = { red: '#C83E2B', green: '#2E7D4F', blue: '#2F5D8A' };
function renderHudOverlay(mt) {
  const svg = document.getElementById('hudSvg');
  if (!svg) return;
  const world = document.getElementById('l0World');
  if (world && !world.classList.contains('has-stream')) { svg.innerHTML = ''; return; }
  const boxes = Array.isArray(mt && mt.hud_boxes) ? mt.hud_boxes : [];
  const ctr = mt && mt.hud_center;
  const sz = Array.isArray(mt && mt.hud_size) && mt.hud_size.length === 2 ? mt.hud_size : [640, 480];
  svg.setAttribute('viewBox', `0 0 ${sz[0]} ${sz[1]}`);
  const stg = document.getElementById('camStage');
  if (stg && sz[0] > 0 && sz[1] > 0) {
    stg.style.setProperty('--cam-ar-w', String(sz[0]));
    stg.style.setProperty('--cam-ar-h', String(sz[1]));
  }
  if (!boxes.length && !ctr) { svg.innerHTML = ''; return; }
  const parts = [];
  if (ctr && ctr.count > 1) {
    boxes.forEach(b => {
      if (b.ignored) return;
      parts.push(`<line x1="${b.cx}" y1="${b.cy}" x2="${ctr.cx}" y2="${ctr.cy}" stroke="rgba(20,20,20,0.34)" stroke-width="1" stroke-dasharray="3 3"/>`);
    });
  }
  boxes.forEach((b, idx) => {
    const x0 = b.x0, y0 = b.y0, x1 = b.x1, y1 = b.y1;
    const arm = Math.max(10, Math.min(20, Math.round(Math.min(x1 - x0, y1 - y0) * 0.24)));
    const col = b.ignored ? 'rgba(20,20,20,0.28)' : (HUD_COL[b.color] || '#141414');
    const sw = b.locked ? 2.2 : 1.75;
    const op = b.ignored ? 0.44 : 1.0;
    const d = [
      `M ${x0} ${y0 + arm} L ${x0} ${y0} L ${x0 + arm} ${y0}`,
      `M ${x1 - arm} ${y0} L ${x1} ${y0} L ${x1} ${y0 + arm}`,
      `M ${x0} ${y1 - arm} L ${x0} ${y1} L ${x0 + arm} ${y1}`,
      `M ${x1 - arm} ${y1} L ${x1} ${y1} L ${x1} ${y1 - arm}`,
    ].join(' ');
    parts.push(`<g opacity="${op}">`);
    // Crisp single-layer inner bracket in cube's true color (NO ugly white halo!)
    parts.push(`<path d="${d}" fill="none" stroke="${col}" stroke-width="${sw}" stroke-linecap="square"/>`);
    // Minimalist Rhine Lab outer LOCK frame (offset 7px outside, crisp charcoal line + ticks)
    if (b.locked && !b.ignored) {
      const p = 7;
      const ox0 = x0 - p, oy0 = y0 - p, ow = (x1 - x0) + p * 2, oh = (y1 - y0) + p * 2;
      const mx = Math.round(ox0 + ow / 2), my = Math.round(oy0 + oh / 2);
      parts.push(`<rect x="${ox0}" y="${oy0}" width="${ow}" height="${oh}" fill="none" stroke="#141414" stroke-width="1.15" stroke-dasharray="6 4"/>`);
      parts.push(`<rect x="${mx - 2}" y="${oy0 - 1.5}" width="4" height="3" fill="#141414"/>`);
      parts.push(`<rect x="${mx - 2}" y="${oy0 + oh - 1.5}" width="4" height="3" fill="#141414"/>`);
      parts.push(`<rect x="${ox0 - 1.5}" y="${my - 2}" width="3" height="4" fill="#141414"/>`);
      parts.push(`<rect x="${ox0 + ow - 1.5}" y="${my - 2}" width="3" height="4" fill="#141414"/>`);
    }
    if (!b.ignored) {
      parts.push(`<line x1="${b.cx - 4}" y1="${b.cy}" x2="${b.cx + 4}" y2="${b.cy}" stroke="${col}" stroke-width="1.2"/>`);
      parts.push(`<line x1="${b.cx}" y1="${b.cy - 4}" x2="${b.cx}" y2="${b.cy + 4}" stroke="${col}" stroke-width="1.2"/>`);
    }
    const shortMap = { red: 'RED', green: 'GRN', blue: 'BLU' };
    const tag = `${shortMap[b.color] || (b.color || '').toUpperCase()}${typeof b.conf === 'number' ? ' ' + b.conf.toFixed(2) : ''}`;
    const tw = tag.length * 5.6 + 13;
    const baseY = b.locked ? (y0 - 27) : (y0 - 19);
    const ty = (b.color === 'green' && y0 > 60) ? Math.min(sz[1] - 18, y1 + (b.locked ? 13 : 5)) : Math.max(10, baseY);
    const tx = b.locked ? (x0 - 7) : x0;
    parts.push(`<rect x="${tx}" y="${ty}" width="${tw}" height="15" fill="rgba(240,237,230,0.92)"/>`);
    parts.push(`<rect x="${tx}" y="${ty}" width="3" height="15" fill="${col}"/>`);
    parts.push(`<text x="${tx + 7}" y="${ty + 10.6}" font-size="8.5" font-weight="700" letter-spacing="0.06em" fill="#141414">${tag}</text>`);
    if (b.locked && !b.ignored) {
      const lx = tx + tw + 3;
      parts.push(`<rect x="${lx}" y="${ty}" width="31" height="15" fill="#141414"/>`);
      parts.push(`<text x="${lx + 5}" y="${ty + 10.6}" font-size="8" font-weight="700" letter-spacing="0.08em" fill="#F4F1EA">LOCK</text>`);
    }
    parts.push('</g>');
  });
  if (ctr && ctr.count > 1) {
    const cx = ctr.cx, cy = ctr.cy;
    const isCtrLock = !!ctr.locked;
    parts.push('<g>');
    if (isCtrLock) {
      // Minimalist Rhine Lab outer LOCK frame around CENTER(N) centroid (zero white halo)
      const p = 17;
      const ox0 = cx - p, oy0 = cy - p, ow = p * 2, oh = p * 2;
      parts.push(`<rect x="${ox0}" y="${oy0}" width="${ow}" height="${oh}" fill="none" stroke="#141414" stroke-width="1.15" stroke-dasharray="5 3"/>`);
      parts.push(`<rect x="${cx - 2}" y="${oy0 - 1.5}" width="4" height="3" fill="#141414"/>`);
      parts.push(`<rect x="${cx - 2}" y="${oy0 + oh - 1.5}" width="4" height="3" fill="#141414"/>`);
      parts.push(`<rect x="${ox0 - 1.5}" y="${cy - 2}" width="3" height="4" fill="#141414"/>`);
      parts.push(`<rect x="${ox0 + ow - 1.5}" y="${cy - 2}" width="3" height="4" fill="#141414"/>`);
    }
    parts.push(`<rect x="${cx - 7}" y="${cy - 7}" width="14" height="14" fill="none" stroke="#141414" stroke-width="1.25"/>`);
    parts.push(`<line x1="${cx - 12}" y1="${cy}" x2="${cx + 12}" y2="${cy}" stroke="#141414" stroke-width="1.1"/>`);
    parts.push(`<line x1="${cx}" y1="${cy - 12}" x2="${cx}" y2="${cy + 12}" stroke="#141414" stroke-width="1.1"/>`);
    const clbl = isCtrLock ? `CENTER(${ctr.count}) · LOCK` : `CENTER(${ctr.count})`;
    const cw = clbl.length * 5.6 + 14;
    const lx = cx + (isCtrLock ? 22 : 14);
    parts.push(`<rect x="${lx}" y="${cy - 8}" width="${cw}" height="15" fill="#141414"/>`);
    parts.push(`<text x="${lx + 7}" y="${cy + 2.5}" font-size="8.2" font-weight="700" letter-spacing="0.08em" fill="#F4F1EA">${clbl}</text>`);
    parts.push('</g>');
  }
  svg.innerHTML = parts.join('');
}

async function poll() {
  try {
    const t = await api('/api/telemetry');
    const wasRun = isRunning;
    isRunning = t.active_program === 'sonar_retreat_alert' && t.program_state === 'running';
    isEstop = !!t.estop;
    if (wasRun !== isRunning) paintControls();
    document.getElementById('runDot').className = 'sq ' + (isRunning ? 'ok live' : 'off');
    const bv = document.getElementById('battVal');
    const bhv = document.getElementById('battHudVal'), bh = document.getElementById('battHud'), bd = document.getElementById('battDot');
    const hasV = typeof t.battery_v === 'number';
    const vTxt = hasV ? t.battery_v.toFixed(2) : '--';
    if (bv) bv.textContent = vTxt;
    if (bhv) bhv.textContent = hasV ? vTxt : '--.--';
    if (bh && bd) {
      const isCrit = !!t.battery_low || (hasV && t.battery_v < 7.0);
      const isWarn = !isCrit && hasV && t.battery_v < 7.4;
      bh.className = 'hud-batt num' + (isCrit ? ' low' : (isWarn ? ' warn' : ''));
      bd.className = 'sq ' + (isCrit ? 'crit' : (isWarn ? 'warn' : (hasV ? 'ok' : 'off')));
    }
    const eb = document.getElementById('estopBtn'), et = document.getElementById('estopTxt');
    eb.className = 'btn-estop' + (isEstop ? ' active' : '');
    if (et) et.innerHTML = isEstop
      ? 'UNLOCK<span class="desktop-only"> [CLEAR ESTOP]</span>'
      : '<span class="desktop-only">EMERGENCY </span>STOP<span class="desktop-only"> [ESC]</span>';

    if (typeof t.ultrasonic_cm === 'number') {
      lastDistCm = t.ultrasonic_cm;
      const nowMs = Date.now();
      if (waveOn && isRunning && t.ultrasonic_cm > 1.0 && t.ultrasonic_cm < 15.0 && (nowMs - lastWaveTs) > 1400) {
        lastWaveTs = nowMs;
        const seq = cfg.follow_me ? ['red', 'green', 'blue'] : ['all', 'red', 'green', 'blue'];
        const nxt = seq[(seq.indexOf(cfg.track_color) + 1) % seq.length];
        setColor(nxt); addEvt('挥手切至 ' + (nxt === 'all' ? '全色' : COLOR_NAME[nxt]));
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
      try { const d = await api('/api/vision/detections'); nextPc = (typeof d.age_s === 'number' && d.age_s < 1.2); } catch (_) {}
    } else if (!isRunning && !pcRunning) { nextPc = pcOnline; }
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
      cfg.track_action = !!mt.track_action;
      if (typeof mt.action_song_id === 'number') cfg.action_song_id = mt.action_song_id;
      if (typeof mt.attempt_s5 === 'boolean') cfg.attempt_s5 = mt.attempt_s5;
      if (mt.track_color) cfg.track_color = mt.track_color;
      if (typeof s.graspDistCm === 'number' && Number.isFinite(s.graspDistCm)) {
      graspDistCm = Math.max(7.5, Math.min(20.0, Math.round(s.graspDistCm * 10) / 10));
    }
    if (cfg.follow_me && cfg.track_color === 'all') cfg.track_color = 'green';
      if (mt.det_source === 'yolo_pc') { cfg.vision_mode = 'yolo_pc'; userPinnedRobust = false; }
      else if (mt.det_source === 'robust') { cfg.vision_mode = 'robust'; userPinnedRobust = true; }
      paintControls();
    }
    if (!IS_PC_HUB) {
      const chip = document.getElementById('pcChip'), dot = document.getElementById('pcDot');
      chip.className = 'hud-sys-btn' + (pcOnline ? ' ok' : '');
      if (dot) dot.className = 'sq ' + (pcOnline ? 'ok live' : 'off');
      document.getElementById('pcChipText').textContent = pcOnline ? 'PC ONLINE' : 'STANDALONE';
      const ms = document.getElementById('pcModalStat');
      if (ms) ms.textContent = pcOnline ? 'YOLO' : 'PI';
    }
    const nextGs = String(mt.grasp_stage || '');
    const nextGm = String(mt.grasp_msg || '');
    if (nextGs !== graspStage || nextGm !== graspMsg) {
      if (nextGs === 'done' && graspStage !== 'done') { toast(nextGm || '抓取成功 ✓'); addEvt(nextGm || '抓取成功'); }
      else if (nextGs === 'fail' && graspStage !== 'fail' && nextGm) { toast(nextGm); addEvt(nextGm); }
      graspStage = nextGs; graspMsg = nextGm; paintControls();
    }
    const srcLabel = mt.det_source === 'yolo_pc' ? 'PC YOLO' : (mt.det_source === 'fb:robust' ? '回退本机' : '本机规则');
    const ss = document.getElementById('srcSub');
    if (ss) ss.textContent = srcLabel;
    const hs = document.getElementById('hudSub');
    if (hs) hs.textContent = mt.det_source === 'yolo_pc' ? 'OPTICAL HUD // YOLO11N' : 'OPTICAL HUD // ROBUST';

    const rgb = Array.isArray(mt.mixed_rgb) && mt.mixed_rgb.length === 3 ? mt.mixed_rgb : (t.sonar_rgb || [0, 0, 0]);
    document.getElementById('rgbSwatch').style.background = `rgb(${rgb[0]},${rgb[1]},${rgb[2]})`;
    const tp = mt.target_pose;
    document.getElementById('distBig').textContent = (tp && typeof tp.dist_cm === 'number') ? tp.dist_cm.toFixed(1) : (typeof t.ultrasonic_cm === 'number' ? t.ultrasonic_cm.toFixed(1) : '--.-');
    document.getElementById('azBig').textContent = (tp && typeof tp.az_deg === 'number') ? ((tp.az_deg >= 0 ? '+' : '') + tp.az_deg.toFixed(1) + '°') : '--.-°';
    const nextActPlay = Boolean(isRunning && mt.act_song_playing);
    const nextActSid = (typeof mt.action_song_id === 'number') ? mt.action_song_id : cfg.action_song_id;
    if (nextActPlay !== actSongPlaying || (nextActPlay && nextActSid !== actSongPlayId)) {
      actSongPlaying = nextActPlay;
      actSongPlayId = nextActSid;
      paintControls();
    }
    const curPh = isRunning ? String(mt.phase || '') : '';
    if (curPh !== lastActPhase) {
      if (curPh === 'act_align') addEvt('锁稳目标 → 麦轮对准正前方与调距');
      else if (curPh === 'act_reach') addEvt('对准完成 → 张爪下探尝试夹取');
      else if (curPh === 'act_pinch') addEvt('合爪尝试夹取一次');
      else if (curPh === 'act_spin') addEvt('开始光流闭环转 3 圈（目标 1080°）');
      else if (curPh === 'act_music') {
        const mn = (MOTOR_META[nextActSid] && MOTOR_META[nextActSid][1]) || '帝国进行曲';
        addEvt('♪ 播放轮子音乐：' + mn);
      } else if (curPh === 'act_done' && (lastActPhase === 'act_music' || lastActPhase === 'act_spin')) {
        addEvt(mt.act_music_state === 'done' ? '庆祝完成 · 轮子音乐已播完' : '庆祝动作完成');
      }
      lastActPhase = curPh;
    }

    const pill = document.getElementById('phasePill');
    if (isRunning && mt.phase) {
      const info = PHASE_MAP[mt.phase] || [mt.phase, ''];
      const fm = mt.follow_me && FM_MAP[mt.follow_state] ? ` · ${FM_MAP[mt.follow_state]}` : '';
      if (mt.phase === 'act_align' || mt.phase === 'act_reach' || mt.phase === 'act_pinch') {
        const am = String(mt.act_msg || '').trim();
        pill.textContent = am ? `${info[0]} · ${am}` : info[0];
      } else if (mt.phase === 'act_spin') {
        const deg = Number(mt.spin_yaw_deg) || 0;
        const tgt = Number(mt.spin_target_deg) || 1080;
        const trn = (deg / 360).toFixed(1);
        const tot = (tgt / 360).toFixed(0);
        const mtag = mt.spin_method === 'timer' ? 'TMR' : (mt.spin_method === 'loop' ? 'LOOP' : (mt.spin_method === 'lk' ? 'LK' : (mt.spin_method === 'phase' ? 'PC' : (mt.spin_method === 'ema' ? 'EMA' : ''))));
        pill.textContent = `转圈 ${trn}/${tot}圈 · ${Math.round(deg)}°${mtag ? ' [' + mtag + ']' : ''}`;
      } else if (mt.phase === 'act_music' || mt.act_song_playing) {
        const mn = (MOTOR_META[nextActSid] && MOTOR_META[nextActSid][1]) || '帝国进行曲';
        pill.textContent = `♪ 轮子音乐 · ${mn}`;
      } else if (mt.phase === 'act_done' && mt.act_music_state === 'done') {
        pill.textContent = '动作完成 · 音乐已播完';
      } else {
        pill.textContent = info[0] + fm;
      }
    } else { pill.textContent = isEstop ? '急停锁定' : '已停止'; }

    const order = Array.isArray(mt.cube_order) ? mt.cube_order : [];
    const cnt = typeof mt.cube_count === 'number' ? mt.cube_count : order.length;
    const mask = typeof mt.cube_mask === 'number' ? mt.cube_mask : 0;
    const bin = mask.toString(2).padStart(3, '0');
    document.getElementById('maskBig').textContent = bin;
    const ordTxt = order.length ? order.map(c => COLOR_NAME[c] || c).join('/') + ' ' + cnt + '/3' : cnt + '/3';
    const isVinylWide = document.body.classList.contains('vinyl-wide') && !document.body.classList.contains('panel-open');
    document.getElementById('stateMeta').textContent = isVinylWide ? ordTxt : (jbSongName(mask) + ' · ' + ordTxt);
    renderHudOverlay(mt);
    if (jukeboxOn && jbAudioEl && !jbAudioEl.paused) jbAudioEl.playbackRate = jbBend();
    const okKey = order.join(',');
    if (isRunning && okKey !== lastOrderKey) {
      if (lastOrderKey !== '') addEvt('排位 ' + (order.length ? order.map(c => COLOR_NAME[c]).join('/') : '空台'));
      lastOrderKey = okKey;
    }
    if (mask !== rawMask) { rawMask = mask; rawMaskTs = Date.now(); }
    if (mask === activeMask) {
      activeRgb = rgb;
    } else if ((Date.now() - rawMaskTs) >= switchHoldMs) {
      activeMask = mask;
      activeRgb = rgb;
      if (jukeboxOn) { addEvt(`切曲 ${bin} ${jbSongName(mask)}`); jbStartCurrent(); }
      paintControls();
    }
    updateVinylView(activeMask, activeRgb);
    if (motorSongId > 0) {
      const ms = await api('/api/motor_songs');
      if (!ms.playing && motorSongId > 0) { motorSongId = 0; paintControls(); }
    }
  } catch (_) {}
}

/* ---- Adaptive Minimalist Vinyl Player (migrates to right blank space when freeH >= 230px) ---- */
let _vinylLastKey = '';
function _fmtMMSS(sec) {
  if (!Number.isFinite(sec) || sec < 0) return '--:--';
  const s = Math.floor(sec), m = Math.floor(s / 60);
  return String(m).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
}
function _splitTrackMeta(mask) {
  const bin = mask.toString(2).padStart(3, '0');
  const custom = (typeof JB_CUSTOM !== 'undefined') ? JB_CUSTOM[mask] : null;
  if (!custom) {
    const sg = (typeof JB_SONGS !== 'undefined' && JB_SONGS[mask]) || { name: '静默待机', bpm: 0 };
    return {
      bin, isCustom: false, bpm: sg.bpm || 0,
      title: sg.name || '静默待机',
      artist: mask === 0 ? 'OPTICAL AUDIO · READY' : 'WEB AUDIO SYNTH · 8-STATE',
      tag: mask === 0 ? 'STANDBY' : 'SYNTH',
    };
  }
  const srcTag = custom.source === 'pi' ? 'PI STREAM' : 'LOCAL AUDIO';
  if (custom.title) {
    return {
      bin, isCustom: true, bpm: 0,
      title: custom.title,
      artist: custom.artist || (srcTag + ' · SLOT ' + bin),
      tag: srcTag,
    };
  }
  const raw = String(custom.name || '').trim();
  const parts = raw.split(/\s+[-–—]\s+/);
  if (parts.length >= 2 && parts[0].trim() && parts.slice(1).join(' - ').trim()) {
    return { bin, isCustom: true, bpm: 0, artist: parts[0].trim(), title: parts.slice(1).join(' - ').trim(), tag: srcTag };
  }
  return { bin, isCustom: true, bpm: 0, title: raw || ('槽位 ' + bin), artist: srcTag + ' · SLOT ' + bin, tag: srcTag };
}
function updateVinylSpace() {
  const br = document.querySelector('.hud-br');
  const tr = document.querySelector('.hud-tr');
  const vd = document.getElementById('vinylDock');
  if (!br || !vd || window.innerWidth < 1024) {
    document.body.classList.remove('vinyl-wide', 'vinyl-has-lyrics');
    return;
  }
  const rBr = br.getBoundingClientRect();
  const rTr = tr ? tr.getBoundingClientRect() : { bottom: 80 };
  const topBound = Math.max(96, rTr.bottom + 16);
  const botBound = Math.max(topBound, rBr.top - 22);
  const freeH = botBound - topBound;
  if (freeH >= 200 && rBr.width >= 300) {
    document.body.classList.add('vinyl-wide');
    document.body.classList.toggle('vinyl-has-lyrics', freeH >= 295);
    vd.style.top = topBound + 'px';
    vd.style.bottom = (window.innerHeight - botBound) + 'px';
    vd.style.width = rBr.width + 'px';
  } else {
    document.body.classList.remove('vinyl-wide', 'vinyl-has-lyrics');
  }
}
/* ---- Synced LRC Lyrics Renderer & Smooth Spring-Scroll Cue Engine ---- */
let _lyrMask = -1, _lyrLines = [], _lyrIdx = -1, _lyrLoading = false;
let _lyrOffsets = {};
try { const _ro = JSON.parse(localStorage.getItem('masterpi_lrc_offsets') || '{}'); if (_ro && typeof _ro === 'object') _lyrOffsets = _ro; } catch (_) {}
function _getLyrOffset(mask) {
  const v = Number(_lyrOffsets[String(mask)]);
  return Number.isFinite(v) ? v : 0;
}
function _fmtLyrOffset(v) {
  const r = Math.round(v * 10) / 10;
  return (r > 0 ? '+' : '') + r.toFixed(1) + 's';
}
function _paintLyrOffset(mask) {
  const el = document.getElementById('lyrOffsetVal');
  if (!el) return;
  const v = _getLyrOffset(mask);
  el.textContent = _fmtLyrOffset(v);
  el.classList.toggle('nonzero', Math.abs(v) >= 0.05);
}
function _saveLyrOffsets() {
  try { localStorage.setItem('masterpi_lrc_offsets', JSON.stringify(_lyrOffsets)); } catch (_) {}
}
function nudgeLyrOffset(delta) {
  const m = _lyrMask > 0 ? _lyrMask : activeMask;
  if (m < 1 || m > 7) return;
  const next = Math.max(-15, Math.min(15, Math.round((_getLyrOffset(m) + delta) * 10) / 10));
  _lyrOffsets[String(m)] = next;
  _saveLyrOffsets();
  _paintLyrOffset(m);
  _syncLyricsAt(jbAudioEl ? jbAudioEl.currentTime : 0, true);
}
function resetLyrOffset() {
  const m = _lyrMask > 0 ? _lyrMask : activeMask;
  if (m < 1 || m > 7) return;
  _lyrOffsets[String(m)] = 0;
  _saveLyrOffsets();
  _paintLyrOffset(m);
  _syncLyricsAt(jbAudioEl ? jbAudioEl.currentTime : 0, true);
  if (typeof toast === 'function') toast('歌词偏移已归零');
}
function _escHtml(s) {
  return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
function _renderLyricsEmpty(kicker, sub) {
  const offRow = document.getElementById('lyrOffsetRow');
  if (offRow) offRow.classList.remove('has-lrc');
  const box = document.getElementById('vinylLyrics');
  const tr = document.getElementById('lyrTrack');
  if (!tr || !box) return;
  tr.style.transform = 'translateY(0px)';
  tr.innerHTML = '';
  let emp = box.querySelector('.lyr-empty');
  if (!emp) { emp = document.createElement('div'); emp.className = 'lyr-empty'; box.appendChild(emp); }
  emp.innerHTML = '<span>' + _escHtml(kicker) + '</span><span class="sub">' + _escHtml(sub) + '</span>';
}
function _renderLyricsLines(lines) {
  const offRow = document.getElementById('lyrOffsetRow');
  if (offRow) offRow.classList.add('has-lrc');
  _paintLyrOffset(_lyrMask);
  const box = document.getElementById('vinylLyrics');
  const tr = document.getElementById('lyrTrack');
  if (!tr || !box) return;
  const emp = box.querySelector('.lyr-empty');
  if (emp) emp.remove();
  tr.innerHTML = lines.map((ln, i) =>
    `<div class="lyr-line" data-i="${i}">${_escHtml(ln.text)}${ln.trans ? `<span class="lyr-trans">${_escHtml(ln.trans)}</span>` : ''}</div>`
  ).join('');
  _lyrIdx = -1;
  _syncLyricsAt(jbAudioEl ? jbAudioEl.currentTime : 0, true);
}
function _syncLyricsAt(curSec, force) {
  if (!_lyrLines.length) return;
  const effSec = curSec + _getLyrOffset(_lyrMask);
  let idx = 0;
  for (let i = 0; i < _lyrLines.length; i++) {
    if (_lyrLines[i].t <= effSec + 0.08) idx = i;
    else break;
  }
  if (!force && idx === _lyrIdx) return;
  _lyrIdx = idx;
  const box = document.getElementById('vinylLyrics');
  const tr = document.getElementById('lyrTrack');
  if (!box || !tr) return;
  const nodes = tr.children;
  for (let i = 0; i < nodes.length; i++) {
    const d = Math.abs(i - idx);
    nodes[i].className = 'lyr-line' + (d === 0 ? ' active' : (d === 1 ? ' near-1' : (d === 2 ? ' near-2' : '')));
  }
  const active = nodes[idx];
  if (active) {
    const mid = box.clientHeight * 0.44;
    const offset = active.offsetTop + active.offsetHeight * 0.5 - mid;
    tr.style.transform = `translateY(${-offset.toFixed(1)}px)`;
  }
}
async function jbEnsureLyricsForMask(mask, force) {
  if (!force && mask === _lyrMask) return;
  _lyrMask = mask;
  const info = _splitTrackMeta(mask);
  if (mask === 0) {
    _lyrLines = [];
    _renderLyricsEmpty('STANDBY // 000', '放入红/绿/蓝方块切换曲目');
    return;
  }
  if (!info.isCustom) {
    _lyrLines = [];
    _renderLyricsEmpty('SYNTH // ' + info.bin, `${info.title} · ${info.bpm || 120} BPM · 合成旋律`);
    return;
  }
  if (_lyrLoading && !force) return;
  _lyrLoading = true;
  const res = await jbFetchLyrics(mask);
  _lyrLoading = false;
  if (_lyrMask !== mask) return;
  if (res && res.has_lyrics && res.lines && res.lines.length) {
    _lyrLines = res.lines;
    _renderLyricsLines(_lyrLines);
  } else {
    _lyrLines = [];
    _renderLyricsEmpty('INSTRUMENTAL // NO .LRC', '可在「03 互动与音频 → 05 音频槽位」点击 + LRC 挂载');
  }
}
function jbForceLyricsRender(mask) {
  if (mask === activeMask) jbEnsureLyricsForMask(mask, true);
}
function updateVinylView(mask, rgb) {
  const vd = document.getElementById('vinylDock');
  if (!vd) return;
  const info = _splitTrackMeta(mask);
  const playing = !!(jukeboxOn && mask > 0);
  const elPlaying = playing && info.isCustom && jbAudioEl && !jbAudioEl.paused;
  vd.classList.toggle('is-playing', playing);
  vd.classList.toggle('is-synth', !info.isCustom);
  const dot = document.getElementById('vinylDot');
  if (dot) dot.className = 'sq ' + (playing ? 'ok live' : 'off');
  const codeEl = document.getElementById('vinylCode');
  if (codeEl) codeEl.textContent = info.bin;
  const kickEl = document.getElementById('vinylKicker');
  if (kickEl) kickEl.textContent = (playing ? 'NOW PLAYING' : info.tag) + ' // ' + info.bin;
  const lbl = document.getElementById('vinylLabel');
  const covImg = document.getElementById('vinylCoverImg');
  const cObj = (typeof JB_CUSTOM !== 'undefined') ? JB_CUSTOM[mask] : null;
  if (lbl && covImg) {
    const showCov = !!(mask > 0 && cObj && cObj.has_cover && cObj.cover_url);
    lbl.classList.toggle('has-cover', showCov);
    if (showCov && covImg.getAttribute('src') !== cObj.cover_url) covImg.setAttribute('src', cObj.cover_url);
    if (!showCov && covImg.getAttribute('src')) covImg.removeAttribute('src');
  }
  if (lbl && Array.isArray(rgb) && rgb.length === 3) {
    if (mask === 0 || (rgb[0] + rgb[1] + rgb[2] < 24)) {
      lbl.style.backgroundColor = '#ECE7DE'; lbl.style.color = '#141414';
      vd.classList.remove('has-color');
      vd.style.setProperty('--vinyl-rgb', '20, 20, 20');
    } else {
      // Soften raw cube RGB 45% toward warm alabaster for center label, richer tone for outer color ring
      const mr = Math.round(rgb[0] * 0.55 + 236 * 0.45);
      const mg = Math.round(rgb[1] * 0.55 + 231 * 0.45);
      const mb = Math.round(rgb[2] * 0.55 + 222 * 0.45);
      const lum = 0.299 * mr + 0.587 * mg + 0.114 * mb;
      lbl.style.backgroundColor = `rgb(${mr},${mg},${mb})`;
      lbl.style.color = lum > 155 ? '#141414' : '#F4F1EA';
      const rr = Math.round(rgb[0] * 0.85 + 20 * 0.15);
      const rg = Math.round(rgb[1] * 0.85 + 20 * 0.15);
      const rb = Math.round(rgb[2] * 0.85 + 20 * 0.15);
      vd.classList.add('has-color');
      vd.style.setProperty('--vinyl-rgb', `${rr}, ${rg}, ${rb}`);
    }
  }
  const key = info.bin + '|' + info.title + '|' + info.artist;
  if (key !== _vinylLastKey) {
    _vinylLastKey = key;
    const tEl = document.getElementById('vinylTitle');
    const aEl = document.getElementById('vinylArtist');
    const mEl = document.getElementById('vinylMeta');
    if (tEl) tEl.textContent = info.title;
    if (aEl) aEl.textContent = info.artist;
    if (mEl) { mEl.classList.remove('swap'); void mEl.offsetWidth; mEl.classList.add('swap'); }
  }
  jbEnsureLyricsForMask(mask, false);
  const fill = document.getElementById('vinylProgFill');
  const curEl = document.getElementById('vinylCur');
  const durEl = document.getElementById('vinylDur');
  if (info.isCustom && jbAudioEl && Number.isFinite(jbAudioEl.duration) && jbAudioEl.duration > 0) {
    const pct = Math.max(0, Math.min(100, (jbAudioEl.currentTime / jbAudioEl.duration) * 100));
    if (fill) fill.style.width = pct.toFixed(1) + '%';
    if (curEl) curEl.textContent = _fmtMMSS(jbAudioEl.currentTime);
    if (durEl) durEl.textContent = _fmtMMSS(jbAudioEl.duration);
  } else if (!info.isCustom && playing) {
    if (curEl) curEl.textContent = 'SYNTH';
    if (durEl) durEl.textContent = 'LOOP';
  } else {
    if (fill) fill.style.width = '0%';
    if (curEl) curEl.textContent = elPlaying ? _fmtMMSS(jbAudioEl.currentTime) : '00:00';
    if (durEl) durEl.textContent = '--:--';
  }
}
window.addEventListener('resize', updateVinylSpace);
window.addEventListener('load', updateVinylSpace);
let _lyrRafLast = 0;
function _lyricsTick(ts) {
  if (ts - _lyrRafLast >= 70) {
    _lyrRafLast = ts;
    if (document.body.classList.contains('vinyl-wide') && !document.body.classList.contains('panel-open')) {
      if (jukeboxOn && jbAudioEl && !jbAudioEl.paused && !jbPendingSeek) {
        if (Number.isFinite(jbAudioEl.duration) && jbAudioEl.duration > 0) {
          const f = document.getElementById('vinylProgFill'), c = document.getElementById('vinylCur'), d = document.getElementById('vinylDur');
          if (f) f.style.width = Math.min(100, (jbAudioEl.currentTime / jbAudioEl.duration) * 100).toFixed(1) + '%';
          if (c) c.textContent = _fmtMMSS(jbAudioEl.currentTime);
          if (d) d.textContent = _fmtMMSS(jbAudioEl.duration);
        }
        if (_lyrLines.length) _syncLyricsAt(jbAudioEl.currentTime, false);
      }
    }
  }
  requestAnimationFrame(_lyricsTick);
}
requestAnimationFrame(_lyricsTick);

window.addEventListener('keydown', ev => {
  if (ev.key === 'Escape') {
    if (viewStack.length > 0) { ev.preventDefault(); popView(); }
    else if (ev.shiftKey) { ev.preventDefault(); toggleEstop(); }
  }
});

/* ---- L2: 06 Legal Metadata, Cover & Synced Lyrics Search + Selective Upload ---- */
let _metaItunes = [], _metaLrc = [], _metaItIdx = -1, _metaLrcIdx = -1, _metaFile = null, _metaBusy = false;
function _populateMetaSlots() {
  const sel = document.getElementById('metaSlotSel');
  if (!sel) return;
  const prev = sel.value || String(activeMask >= 1 && activeMask <= 7 ? activeMask : 1);
  let html = '';
  for (let m = 1; m <= 7; m++) {
    const bin = m.toString(2).padStart(3, '0');
    const c = (typeof JB_CUSTOM !== 'undefined') ? JB_CUSTOM[m] : null;
    const nm = c ? (c.title || c.name) : ((JB_SONGS[m] && JB_SONGS[m].name) || '空');
    html += `<option value="${m}">${bin} · ${_escHtml(String(nm).slice(0, 14))}</option>`;
  }
  sel.innerHTML = html;
  sel.value = prev;
}
function openMetaSearch() {
  if (!IS_PC_HUB) { toast('检索功能仅在 PC Hub (:8090) 下可用'); return; }
  _populateMetaSlots();
  refreshMetaConfig();
  pushL2('meta');
}
function _setMetaChkRow(rowId, chkId, subId, avail, subText, autoCheck) {
  const row = document.getElementById(rowId), chk = document.getElementById(chkId), sub = document.getElementById(subId);
  if (!row || !chk || !sub) return;
  row.classList.toggle('is-disabled', !avail);
  chk.disabled = !avail;
  if (!avail) chk.checked = false;
  else if (autoCheck) chk.checked = true;
  sub.textContent = subText;
}
function refreshMetaConfig() {
  const it = _metaItunes[_metaItIdx] || null;
  const lr = _metaLrc[_metaLrcIdx] || null;
  const hasLrc = !!(lr && lr.synced_lyrics);
  const hasCov = !!(it && it.cover_url);
  const hasMeta = !!(it && (it.title || it.artist));
  const hasAudio = !!_metaFile;
  const picked = [];
  if (hasAudio && document.getElementById('metaChkAudio')?.checked) picked.push('音频');
  if (hasLrc && document.getElementById('metaChkLrc')?.checked) picked.push('歌词');
  if (hasCov && document.getElementById('metaChkCover')?.checked) picked.push('封面');
  if (hasMeta && document.getElementById('metaChkMeta')?.checked) picked.push('标题/作者');
  const sel = document.getElementById('metaSlotSel');
  const m = Number((sel && sel.value) || 1);
  const bin = m.toString(2).padStart(3, '0');
  const sum = document.getElementById('metaSummary');
  const btn = document.getElementById('metaApplyBtn');
  if (sum) sum.textContent = picked.length ? `将替换槽位 ${bin}：${picked.join(' · ')}` : '请先检索或选择本地音频，并勾选至少一项';
  if (btn) btn.disabled = _metaBusy || !picked.length;
}
function onMetaPickAudio(inp) {
  _metaFile = (inp && inp.files && inp.files[0]) ? inp.files[0] : null;
  _setMetaChkRow('metaRowAudio', 'metaChkAudio', 'metaSubAudio', !!_metaFile, _metaFile ? `${_metaFile.name} · ${jbFmtBytes(_metaFile.size)}` : '未选择', !!_metaFile);
  refreshMetaConfig();
}
function pickMetaItunes(i) {
  _metaItIdx = i;
  document.querySelectorAll('#metaItunesList .meta-hit').forEach((el, k) => el.classList.toggle('sel', k === i));
  const it = _metaItunes[i];
  _setMetaChkRow('metaRowCover', 'metaChkCover', 'metaSubCover', !!(it && it.cover_url), it && it.cover_url ? 'iTunes 600px' : '无封面', !!(it && it.cover_url));
  _setMetaChkRow('metaRowMeta', 'metaChkMeta', 'metaSubMeta', !!(it && (it.title || it.artist)), it ? `${it.artist} - ${it.title}`.slice(0, 22) : '无结果', !!(it && (it.title || it.artist)));
  refreshMetaConfig();
}
function pickMetaLrc(i) {
  _metaLrcIdx = i;
  document.querySelectorAll('#metaLrcList .meta-hit').forEach((el, k) => el.classList.toggle('sel', k === i));
  const lr = _metaLrc[i];
  const ok = !!(lr && lr.synced_lyrics);
  _setMetaChkRow('metaRowLrc', 'metaChkLrc', 'metaSubLrc', ok, ok ? `${lr.artist} - ${lr.title}`.slice(0, 22) : '无同步歌词', ok);
  refreshMetaConfig();
}
async function runMetaSearch() {
  const qEl = document.getElementById('metaQuery'), cEl = document.getElementById('metaCountry'), bEl = document.getElementById('metaSearchBtn');
  const q = (qEl && qEl.value || '').trim();
  if (!q) { toast('请输入歌名或歌手'); return; }
  if (bEl) { bEl.disabled = true; bEl.textContent = '检索中...'; }
  try {
    const r = await fetch(`/api/meta/search?q=${encodeURIComponent(q)}&country=${encodeURIComponent((cEl && cEl.value) || 'JP')}`);
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || ('HTTP ' + r.status));
    const links = document.getElementById('metaLinks');
    if (links && d.links) {
      links.style.display = 'flex';
      links.innerHTML = `<a href="${_escHtml(d.links.netease)}" target="_blank" rel="noopener">网易云官方 ↗</a>`
        + `<a href="${_escHtml(d.links.musicbrainz)}" target="_blank" rel="noopener">MusicBrainz ↗</a>`
        + `<a href="${_escHtml(d.links.lrclib)}" target="_blank" rel="noopener">LRCLIB ↗</a>`;
    }
    _metaItunes = Array.isArray(d.itunes) ? d.itunes : [];
    const itSec = document.getElementById('metaItunesSec'), itList = document.getElementById('metaItunesList');
    if (itSec && itList) {
      itSec.style.display = _metaItunes.length ? 'flex' : 'none';
      itList.innerHTML = _metaItunes.map((it, i) => `<button type="button" class="meta-hit" onclick="pickMetaItunes(${i})">`
        + `<img class="meta-cov" src="${_escHtml(it.cover_url)}" alt="" loading="lazy"/>`
        + `<span class="meta-info"><span class="meta-t">${_escHtml(it.title)}</span><span class="meta-s">${_escHtml(it.artist)} · ${it.duration_s || 0}s</span></span></button>`).join('');
    }
    _metaLrc = Array.isArray(d.lrclib) ? d.lrclib : [];
    const lrSec = document.getElementById('metaLrcSec'), lrList = document.getElementById('metaLrcList');
    if (lrSec && lrList) {
      lrSec.style.display = _metaLrc.length ? 'flex' : 'none';
      lrList.innerHTML = _metaLrc.map((lr, i) => `<button type="button" class="meta-hit" onclick="pickMetaLrc(${i})">`
        + `<span class="meta-tag${lr.synced_lyrics ? ' synced' : ''}">${lr.synced_lyrics ? 'SYNCED' : 'PLAIN'}</span>`
        + `<span class="meta-info"><span class="meta-t">${_escHtml(lr.title)}</span><span class="meta-s">${_escHtml(lr.artist)} · ${Math.round(lr.duration_s || 0)}s</span></span></button>`).join('');
    }
    if (_metaItunes.length) pickMetaItunes(0);
    else { _metaItIdx = -1; _setMetaChkRow('metaRowCover', 'metaChkCover', 'metaSubCover', false, '无封面', false); _setMetaChkRow('metaRowMeta', 'metaChkMeta', 'metaSubMeta', false, '无结果', false); }
    const sIdx = _metaLrc.findIndex(x => !!x.synced_lyrics);
    if (sIdx >= 0) pickMetaLrc(sIdx);
    else { _metaLrcIdx = -1; _setMetaChkRow('metaRowLrc', 'metaChkLrc', 'metaSubLrc', false, '无同步歌词', false); }
    refreshMetaConfig();
    if (!_metaItunes.length && !_metaLrc.length) toast((d.errors && d.errors.join(' / ')) || '未找到匹配结果');
  } catch (e) { toast('检索失败：' + e.message); }
  finally { if (bEl) { bEl.disabled = false; bEl.textContent = '搜索'; } }
}
async function applyMetaBundle() {
  const mask = Number((document.getElementById('metaSlotSel') || {}).value || 0);
  if (mask < 1 || mask > 7) return;
  const doAudio = !!document.getElementById('metaChkAudio')?.checked && !!_metaFile;
  const doLrc = !!document.getElementById('metaChkLrc')?.checked;
  const doCov = !!document.getElementById('metaChkCover')?.checked;
  const doMeta = !!document.getElementById('metaChkMeta')?.checked;
  const it = _metaItunes[_metaItIdx] || null, lr = _metaLrc[_metaLrcIdx] || null;
  _metaBusy = true; refreshMetaConfig();
  try {
    const done = [];
    if (doAudio) {
      await jbUploadSlot(mask, _metaFile, _metaFile.name, (l, t) => {
        const s = document.getElementById('metaSummary');
        if (s && t > 0) s.textContent = `正在上传音频：${Math.round(l * 100 / t)}%`;
      });
      delete JB_POS[String(mask)]; jbSavePositions(true); done.push('音频');
    }
    const body = { mask };
    if (doMeta && it) { body.title = it.title || ''; body.artist = it.artist || ''; }
    if (doLrc && lr && lr.synced_lyrics) body.lrc = lr.synced_lyrics;
    if (doCov && it && it.cover_url) body.cover_url = it.cover_url;
    if (Object.keys(body).length > 1) {
      const r = await fetch('/api/meta/apply_to_pi', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      const d = await r.json().catch(() => ({}));
      if (d.results) {
        if (d.results.meta) done.push('标题/作者');
        if (d.results.lyrics) { delete JB_LYRICS[mask]; done.push('歌词'); }
        if (d.results.cover) done.push('封面');
      }
      if (d.errors && d.errors.length) toast('部分失败：' + d.errors.join('；'));
    }
    await jbLoadPiSlots();
    jbForceLyricsRender(mask);
    updateVinylView(activeMask, activeRgb);
    _populateMetaSlots();
    if (done.length) { toast(`已更新槽位 ${mask.toString(2).padStart(3, '0')}：${done.join(' · ')}`); addEvt(`元数据更新 ${mask.toString(2).padStart(3, '0')} ${done.join('/')}`); }
  } catch (e) { toast('应用失败：' + e.message); }
  finally { _metaBusy = false; refreshMetaConfig(); }
}

buildServos();
paintControls();
updateVinylSpace();
updateVinylView(activeMask, [0, 0, 0]);
poll();
setInterval(poll, 280);
if (IS_PC_HUB) { pollPcHub(); setInterval(pollPcHub, 1200); }
"""

TRACK_HTML: str = render_track_html(pc_hub=False, theme="hud")
