"""Fullscreen Optical HUD + Feathered Edge Blur + 3-Layer View Stack console for MasterPi.

Supports three themes via `theme="hud"` (default Lab aperture frame), `theme="hud_blur"`
(feathered blur Optical HUD), and `theme="workbench"` (Swiss Archival Workbench).
"""

from __future__ import annotations

from .console_design import CONSOLE_BLUR_CSS, CONSOLE_CSS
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
        "</div></div>"
        '<div class="opt-grp"><span class="micro">POWER / 供电模式</span>'
        '<div class="opt-bar">'
        '<button type="button" class="opt-choice active" id="pw-low" onclick="setPowerMode(\'low\')">低压 · 麦轮</button>'
        '<button type="button" class="opt-choice" id="pw-high" onclick="setPowerMode(\'high\')">高压 · ID6</button>'
        "</div></div>"
        '<div class="opt-grp"><span class="micro">VISION / 视觉引擎</span>'
        '<div class="opt-bar">'
        '<button type="button" class="opt-choice" id="vm-yolo" onclick="setVisionMode(\'yolo_pc\')" disabled>PC YOLO</button>'
        '<button type="button" class="opt-choice active" id="vm-robust" onclick="setVisionMode(\'robust\')">本机规则</button>'
        "</div></div>"
        '<button type="button" class="cta-bar" id="startBtn" style="margin-top:auto" onclick="toggleTrackRun()">'
        '<span class="en" id="startBtnEn">+ START TRACKING</span><span><span id="startBtnZh">开启追踪</span> <span class="arr">↗</span></span></button>'
        "</div>"
        # L1: 02 手动舵机
        '<div class="view" id="view-servo">'
        '<div class="v-head">'
        '<button type="button" class="v-crumb" onclick="popView()">← ESC // 返回视口</button>'
        '<div class="v-title-row"><h2 class="v-title">手动舵机</h2><span class="v-idx">02</span></div></div>'
        '<div class="srv-list" id="servoPanel"></div>'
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
        "</div></div>"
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
  { id: 1, name: 'ID 1 夹爪开合', min: -65, max: 4, dur: 180, step: 5 },
  { id: 3, name: 'ID 3 腕部俯仰', min: 15, max: 88, dur: 140, step: 4 },
  { id: 4, name: 'ID 4 肘部接力', min: -86, max: -15, dur: 180, step: 4 },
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
    follow_me: !!cfg.follow_me, s6_range: 22, use_s1: false, track_color: tc,
    board_song: !!cfg.board_song, chassis_speed: 62, follow_speed: 62, follow_size: 92, max_area: 22000,
  };
}

function paintControls() {
  document.getElementById('pw-low').classList.toggle('active', cfg.power_mode !== 'high');
  document.getElementById('pw-high').classList.toggle('active', cfg.power_mode === 'high');
  document.getElementById('tm-spot').classList.toggle('active', !cfg.follow_me);
  document.getElementById('tm-follow').classList.toggle('active', !!cfg.follow_me);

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

  const mm = MOTOR_META[motorSongId];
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
async function setTrackBehavior(b) {
  cfg.follow_me = (b === 'follow');
  if (cfg.follow_me && cfg.track_color === 'all') cfg.track_color = 'green';
  saveUiState(); paintControls(); await pushParams();
  toast(cfg.follow_me ? '已切换恒距跟随' : '已切换原地追随');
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
function togglePitchBend() { bendOn = !bendOn; saveUiState(); paintControls(); toast(bendOn ? '距离变调已开启' : '距离变调已关闭'); }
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
      if (mt.track_color) cfg.track_color = mt.track_color;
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
    const pill = document.getElementById('phasePill');
    if (isRunning && mt.phase) {
      const info = PHASE_MAP[mt.phase] || [mt.phase, ''];
      const fm = mt.follow_me && FM_MAP[mt.follow_state] ? ` · ${FM_MAP[mt.follow_state]}` : '';
      pill.textContent = info[0] + fm;
    } else { pill.textContent = isEstop ? '急停锁定' : '已停止'; }

    const order = Array.isArray(mt.cube_order) ? mt.cube_order : [];
    const cnt = typeof mt.cube_count === 'number' ? mt.cube_count : order.length;
    const mask = typeof mt.cube_mask === 'number' ? mt.cube_mask : 0;
    const bin = mask.toString(2).padStart(3, '0');
    document.getElementById('maskBig').textContent = bin;
    const ordTxt = order.length ? order.map(c => COLOR_NAME[c] || c).join('/') + ' ' + cnt + '/3' : cnt + '/3';
    document.getElementById('stateMeta').textContent = jbSongName(mask) + ' · ' + ordTxt;
    renderHudOverlay(mt);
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

window.addEventListener('keydown', ev => {
  if (ev.key === 'Escape') {
    if (viewStack.length > 0) { ev.preventDefault(); popView(); }
    else if (ev.shiftKey) { ev.preventDefault(); toggleEstop(); }
  }
});

buildServos();
paintControls();
poll();
setInterval(poll, 280);
if (IS_PC_HUB) { pollPcHub(); setInterval(pollPcHub, 1200); }
"""

TRACK_HTML: str = render_track_html(pc_hub=False, theme="hud")
