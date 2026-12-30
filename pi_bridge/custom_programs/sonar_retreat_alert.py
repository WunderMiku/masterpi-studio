"""超声波近距 + 摄像头俯视识色联动（带实时检测框叠画）。

姿态: 默认俯视车头前方 {1:-20, 3:85, 4:-80, 5:20, 6:0} (可通过 obs_s3/obs_s4/obs_s5 微调)
触发条件: 0.5 < 超声波距离 < trigger_cm (默认 22cm)
  - 绿色大色块 -> 前进 + 绿灯
  - 红色大色块 -> 后退 + 红灯闪 + 蜂鸣
  - 蓝色大色块 -> 原地转动使蓝色居中 + 蓝灯
  - 未见大色块 -> 红灯闪 + 蜂鸣 + 后退 + 摆动底座(默认 ID6)
"""

import importlib
import threading
from PIL import ImageDraw
import pi_bridge.vision as _vis
importlib.reload(_vis)
RobustBlockDetector = _vis.RobustBlockDetector
get_external_detections = _vis.get_external_detections
import pi_bridge.cube_pose as _cp
importlib.reload(_cp)
estimate_cube_pose = _cp.estimate_cube_pose
import pi_bridge.motor_synth as _ms
importlib.reload(_ms)
MotorSynth = _ms.MotorSynth
MOTOR_SONGS = _ms.MOTOR_SONGS
import pi_bridge.optical_flow_yaw as _ofy
importlib.reload(_ofy)
OpticalFlowYawTracker = _ofy.OpticalFlowYawTracker

s = {
    "alarm": False, "tick": 0, "beep_ts": 0.0, "ang": 0, "dir": 1,
    "obs": {}, "det": None, "vision_only": False,
    "track_s3": False, "use_s4": True, "use_s6": False, "use_s1": False,
    "tilt": None, "elbow": None, "pan": None, "pan_home": None,
    "s6_last_ts": 0.0, "s3_last_ts": 0.0, "x_locked": False, "ema_x": None,
    "use_chassis": False, "follow_me": False, "z_locked": False, "follow_state": "idle",
    "yaw_active": False, "yaw_pulse_timer": None, "yaw_pulse_busy": False, "yaw_next_ts": 0.0,
    "prev_err_x": None, "prev_err_sz": None, "prev_ch_ts": 0.0,
    "vx_ema": 0.0, "vsz_ema": 0.0, "last_pose": None,
    "grip_last": None, "last_rgb": None,
    "ema_y": None, "prev_err_y": 0.0, "prev_ts": 0.0,
    "y_locked": False, "last_dir": 1, "scan_dir": 1, "lost_since": None,
    "scan_stage": "", "scan_revs": 0, "scan_stage_ts": 0.0,
    "s6_scan_dir": 1, "s6_scan_revs": 0, "alert_beep_ts": 0.0, "alert_led_on": False,
    "alert_since": 0.0, "alert_muted": False,
    "prev_stable_mask": None, "grip_snap_ts": 0.0, "grip_timer": None,
    "lock_color": "", "lock_xy": None, "lock_ts": 0.0,
    "mask_raw": 0, "mask_since": 0.0, "mask_stable": 0, "buzz_on": False,
    "buzz_stop": None, "buzz_robot": None,
    "hand_until": 0.0, "last_tc": "",
    "grasp_seq": 0, "grasp_stage": "", "grasp_color": "", "grasp_ts": 0.0,
    "grasp_stage_ts": 0.0, "grasp_lock_ts": 0.0, "grasp_step_ts": 0.0,
    "grasp_pulse_until": 0.0, "grasp_retry": 0, "grasp_seen_desk": 0,
    "grasp_msg": "", "grasp_cancel_seq": 0, "grasp_s3": 68.0, "grasp_s4": -48.0,
    "grasp_timer": None,
    "col_cache": {}, "prev_grp_n": 0, "ch_ema_x": None,
    "yaw_pend_dir": 0, "yaw_pend_since": 0.0,
    "last_yaw_dir": 0, "last_yaw_ts": 0.0,
    "track_action": False, "act_stage": "", "act_phase": "", "act_ts": 0.0, "act_step": -1,
    "act_lock_since": 0.0, "act_unlock_since": 0.0, "x_dead_since": 0.0,
    "act_lost_since": 0.0, "act_rgb": (34, 197, 94),
    "act_orig_pose": None, "act_orig_s5": 66, "attempt_s5": False, "act_grasp_y": 13.5,
    "act_align_ts": 0.0, "act_align_lock_ts": 0.0, "act_align_seen_ts": 0.0,
    "act_pulse_timer": None, "act_pulse_until": 0.0, "act_msg": "",
    "act_song_id": 4, "act_synth": None, "act_music_started": False,
    "act_yaw": None, "act_spin_ts": 0.0, "act_spin_done_ts": 0.0, "act_spin_stat": {},
    "act_timer_logged": False, "act_music_done_logged": False,
    "avoid_stage": "", "avoid_ts": 0.0,
}
COL = {"red": (239, 68, 68), "green": (34, 197, 94), "blue": (59, 130, 246)}
# RPi 4B 板载是有源单音高蜂鸣器（只能通断），循环播 7 段高辨识度节奏型 (on_ms, off_ms)
MASK_RHYTHM = {
    1: [(140, 240), (140, 240), (140, 240), (140, 240), (140, 240), (140, 240), (340, 420)],  # 小星星
    2: [(160, 140), (160, 140), (160, 140), (160, 140), (260, 120), (90, 110), (340, 380)],   # 欢乐颂
    3: [(100, 95), (100, 95), (270, 170), (100, 95), (100, 95), (270, 170), (100, 85), (100, 85), (170, 85), (85, 80), (340, 420)],  # 铃儿响叮当
    4: [(290, 150), (290, 150), (290, 150), (185, 85), (75, 85), (290, 150), (185, 85), (75, 85), (420, 480)],  # 帝国进行曲
    5: [(110, 70), (60, 80), (200, 120), (200, 120), (200, 120), (350, 340)],                 # 生日快乐
    6: [(130, 110), (130, 110), (130, 110), (130, 110), (130, 110), (130, 110), (290, 240)],  # 两只老虎
    7: [(95, 75), (95, 175), (95, 175), (85, 75), (120, 155), (180, 200), (180, 420)],        # 超级马里奥
}


def _buzz_worker(stop_evt):
    cur_mask = -1
    idx = 0
    was_on = False
    while not stop_evt.is_set():
        rb = s.get("buzz_robot")
        on = bool(s.get("buzz_on")) and bool(s.get("vision_only")) and rb is not None
        mask = int(s.get("mask_stable") or 0)
        seq = MASK_RHYTHM.get(mask) if on else None
        if not seq:
            if was_on and rb is not None:
                try:
                    rb.set_buzzer("off", 2200, 30)
                except Exception:
                    pass
                was_on = False
            cur_mask = mask
            idx = 0
            stop_evt.wait(0.08)
            continue
        if mask != cur_mask:
            cur_mask = mask
            idx = 0
        was_on = True
        on_ms, off_ms = seq[idx % len(seq)]
        idx += 1
        try:
            rb.set_buzzer("custom", 2200, on_ms)
        except Exception:
            pass
        if stop_evt.wait((on_ms + off_ms) / 1000.0):
            break
    rb = s.get("buzz_robot")
    if was_on and rb is not None:
        try:
            rb.set_buzzer("off", 2200, 30)
        except Exception:
            pass


def _stop_act_synth():
    sy = s.get("act_synth")
    if sy is not None:
        try:
            sy.stop()
        except Exception:
            pass
    s["act_music_started"] = False


def _cancel_act_pulse():
    old_t = s.get("act_pulse_timer")
    if old_t is not None:
        old_t.cancel()
        s["act_pulse_timer"] = None
    s["act_pulse_until"] = 0.0


def _act_pulse(robot, vy, omega, dur_s, speed, now):
    _cancel_act_pulse()
    robot.set_velocity(0.0, vy, omega, speed)
    s["yaw_active"] = True
    # 留足 0.46s 等车彻底刹停且新帧经过 PC YOLO 闭环回传，防止用旧帧连发脉冲导致来回跳
    s["act_pulse_until"] = now + dur_s + 0.46

    def _stop(rb=robot):
        try:
            rb.stop_motors()
        except Exception:
            pass
        s["yaw_active"] = False

    tm = threading.Timer(dur_s, _stop)
    tm.daemon = True
    s["act_pulse_timer"] = tm
    tm.start()


def _ensure_act_synth(robot):
    sy = s.get("act_synth")
    if sy is None:
        enabled = True
        try:
            enabled = (getattr(getattr(robot, "hal", None), "mode", "") != "simulator")
        except Exception:
            enabled = True
        sy = MotorSynth(enabled=enabled)
        s["act_synth"] = sy
    return sy


def _obs_pose(p, pan=0):
    return {
        1: -20,
        3: int(p.get("obs_s3", 48)),
        4: int(p.get("obs_s4", -54)),
        5: int(p.get("obs_s5", 20)),
        6: int(pan),
    }


def setup(robot, params):
    vo = bool(params.get("vision_only", False))
    ts3 = bool(params.get("track_s3", False))
    det = None
    vmode = str(params.get("vision_mode", "robust"))
    if vmode in ("robust", "yolo_pc"):
        det = RobustBlockDetector(skin_near_frac=1.0) if ts3 else RobustBlockDetector()
    use_s1 = bool(params.get("use_s1", False))
    use_s6 = bool(params.get("use_s6", False))
    s.update({
        "alarm": False, "tick": 0, "beep_ts": 0.0, "ang": 0, "dir": 1,
        "obs": _obs_pose(params), "vision_only": vo, "track_s3": ts3,
        "use_s4": bool(params.get("use_s4", True)),
        "use_s6": use_s6,
        "use_s1": use_s1,
        "tilt": None, "elbow": None, "pan": None, "pan_home": None,
        "s6_last_ts": 0.0, "s3_last_ts": 0.0, "x_locked": False, "ema_x": None,
        "use_chassis": bool(params.get("use_chassis", False)),
        "follow_me": bool(params.get("follow_me", False)),
        "z_locked": False, "follow_state": "idle",
        "yaw_active": False, "yaw_pulse_timer": None, "yaw_pulse_busy": False, "yaw_next_ts": 0.0,
        "prev_err_x": None, "prev_err_sz": None, "prev_ch_ts": time.time(),
        "vx_ema": 0.0, "vsz_ema": 0.0,
        "grip_last": None, "last_rgb": None,
        "ema_y": None, "prev_err_y": 0.0, "prev_ts": time.time(),
        "y_locked": False, "last_dir": 1, "scan_dir": 1, "lost_since": None,
        "scan_stage": "", "scan_revs": 0, "scan_stage_ts": 0.0,
        "s6_scan_dir": 1, "s6_scan_revs": 0, "alert_beep_ts": 0.0, "alert_led_on": False,
        "alert_since": 0.0, "alert_muted": False,
        "prev_stable_mask": None, "grip_snap_ts": 0.0, "grip_timer": None,
        "lock_color": "", "lock_xy": None, "lock_ts": 0.0,
        "mask_raw": 0, "mask_since": 0.0, "mask_stable": 0, "buzz_on": bool(params.get("board_song", False)),
        "buzz_robot": robot,
        "hand_until": 0.0, "last_tc": str(params.get("track_color", "")).strip().lower(),
        "det": det,
        "col_cache": {}, "prev_grp_n": 0, "ch_ema_x": None,
        "yaw_pend_dir": 0, "yaw_pend_since": 0.0,
        "last_yaw_dir": 0, "last_yaw_ts": 0.0,
        "track_action": bool(params.get("track_action", False)),
        "act_stage": "", "act_phase": "", "act_ts": 0.0, "act_step": -1,
        "act_lock_since": 0.0, "act_unlock_since": 0.0, "x_dead_since": 0.0,
        "act_lost_since": 0.0, "act_rgb": (34, 197, 94),
        "act_orig_pose": None, "act_orig_s5": 66,
        "attempt_s5": bool(params.get("attempt_s5", False)),
        "act_grasp_y": 13.5,
        "act_align_ts": 0.0, "act_align_lock_ts": 0.0, "act_align_seen_ts": 0.0,
        "act_pulse_timer": None, "act_pulse_until": 0.0, "act_msg": "",
        "act_song_id": max(0, min(7, int(params.get("action_song_id", 4)))),
        "act_music_started": False,
        "act_yaw": None, "act_spin_ts": 0.0, "act_spin_done_ts": 0.0, "act_spin_stat": {},
        "act_timer_logged": False, "act_music_done_logged": False,
        "avoid_stage": "", "avoid_ts": 0.0,
    })
    _stop_act_synth()
    _cancel_act_pulse()
    old_stop = s.get("buzz_stop")
    if old_stop is not None:
        old_stop.set()
    new_stop = threading.Event()
    s["buzz_stop"] = new_stop
    threading.Thread(target=_buzz_worker, args=(new_stop,), daemon=True).start()
    robot.stop_motors()
    if not vo:
        robot.set_pwm_servos(s["obs"], 650)
        robot.set_sonar_rgb(0, 180, 255)
        robot.set_board_rgb(-1, 0, 180, 255)
        robot.log(f"俯视位就绪: {s['obs']}")
    else:
        # 前方超声波灯常亮纯白补光；追踪初始摆到手动设定的「正常探测位」（attempt_s5 开启时同步摆 ID 5）
        robot.set_sonar_rgb(255, 255, 255)
        if ts3:
            s_s3 = float(params.get("probe_s3", params.get("scan_s3", 48)))
            s_s4 = float(params.get("probe_s4", params.get("scan_s4", -54)))
            init_pose = {3: round(s_s3, 1)}
            s["tilt"] = s_s3
            if bool(params.get("use_s4", True)):
                init_pose[4] = round(s_s4, 1)
                s["elbow"] = s_s4
            if bool(params.get("attempt_s5", False)):
                init_pose[5] = max(-88, min(76, int(params.get("probe_s5", -18))))
            robot.set_pwm_servos(init_pose, 480)
        joints = "ID3+ID4" + ("+ID6(慢速)" if use_s6 else "") + ("+ID1" if use_s1 else "")
        tag = f"（5V {joints} + 白光补光 + 扩展板RGB混色）" if ts3 else "（白光补光 + 扩展板RGB混色）"
        robot.log(f"纯视觉识别模式已启动{tag}")


def step(robot, frame, sensors):
    now = time.time()
    p = sensors.get("params") or {}
    trig = float(p.get("trigger_cm", 22.0))
    clr = float(p.get("clear_cm", trig + 6.0))
    min_area = int(p.get("min_area", 1200))
    max_area = int(p.get("max_area", 18000))
    spd = max(20, min(100, int(p.get("speed", 38))))
    sid = int(p.get("servo_id", 6))

    vo = bool(p.get("vision_only", s.get("vision_only", False)))
    ts3 = bool(p.get("track_s3", s.get("track_s3", False)))
    use_s4 = bool(p.get("use_s4", s.get("use_s4", True)))
    use_s6 = bool(p.get("use_s6", s.get("use_s6", False)))
    use_chassis = bool(p.get("use_chassis", False))
    follow_me = bool(p.get("follow_me", False))
    track_action = bool(p.get("track_action", False))
    try:
        act_song_id = max(0, min(7, int(p.get("action_song_id", s.get("act_song_id", 4)))))
    except Exception:
        act_song_id = 4
    s["act_song_id"] = act_song_id
    attempt_s5 = bool(p.get("attempt_s5", s.get("attempt_s5", False)))
    s["attempt_s5"] = attempt_s5
    if act_song_id == 0:
        _stop_act_synth()
    if not track_action and (s.get("act_stage") or s.get("avoid_stage")):
        _stop_act_synth()
        _cancel_act_pulse()
        s["act_stage"] = ""
        s["act_phase"] = ""
        s["act_msg"] = ""
        s["act_lock_since"] = 0.0
        s["act_unlock_since"] = 0.0
        s["act_yaw"] = None
        s["act_spin_stat"] = {}
        s["avoid_stage"] = ""
    s["track_action"] = track_action
    ch_spd = max(58, min(78, int(p.get("chassis_speed", 62))))
    drv_spd = max(58, min(78, int(p.get("follow_speed", 62))))
    follow_dist_cm = max(12.0, min(60.0, float(p.get("follow_dist_cm", 22.0))))
    min_err_x = max(40.0, min(140.0, float(p.get("min_err_x", 78.0))))
    lock_err_x = max(28.0, min(min_err_x - 16.0, float(p.get("lock_err_x", 52.0))))
    tgt_sz = max(60.0, min(130.0, float(p.get("follow_size", 92.0))))
    chassis_en = use_chassis or follow_me
    if not chassis_en and s.get("yaw_active"):
        robot.stop_motors()
        s["yaw_active"] = False
    s["use_chassis"] = use_chassis
    s["follow_me"] = follow_me
    if not follow_me:
        s["follow_state"] = "idle"
        s["z_locked"] = False
    s6_range = max(5.0, min(40.0, float(p.get("s6_range", 22.0))))
    use_s1 = bool(p.get("use_s1", s.get("use_s1", False)))
    tc = str(p.get("track_color", "")).strip().lower()
    if tc not in ("red", "green", "blue"):
        tc = ""
    if tc != s["last_tc"]:
        s.update({
            "last_tc": tc, "ema_y": None, "ema_x": None, "prev_err_y": 0.0,
            "y_locked": False, "x_locked": False, "lost_since": None,
            "lock_color": "", "lock_xy": None, "lock_ts": 0.0,
            "col_cache": {}, "prev_grp_n": 0, "ch_ema_x": None,
            "prev_err_x": None, "vx_ema": 0.0,
            "yaw_pend_dir": 0, "yaw_pend_since": 0.0,
            "last_yaw_dir": 0, "last_yaw_ts": 0.0,
            "act_lock_since": 0.0, "act_unlock_since": 0.0, "x_dead_since": 0.0,
        })
    if use_s6 and not s["use_s6"]:
        raw_s6 = (sensors.get("servos") or {}).get("6", 0)
        s["pan"] = max(-85.0, min(85.0, float(raw_s6)))
        s["pan_home"] = s["pan"]
        s["ema_x"] = None
        s["x_locked"] = False
    s["vision_only"] = vo
    s["track_s3"] = ts3
    s["use_s4"] = use_s4
    s["use_s6"] = use_s6
    s["use_s1"] = use_s1
    if s["tilt"] is None:
        raw_s3 = (sensors.get("servos") or {}).get("3", 74)
        s["tilt"] = max(20.0, min(86.0, float(raw_s3)))
    if s["elbow"] is None:
        raw_s4 = (sensors.get("servos") or {}).get("4", -80)
        s["elbow"] = max(-86.0, min(-15.0, float(raw_s4)))
    if s["pan"] is None:
        raw_s6 = (sensors.get("servos") or {}).get("6", 0)
        s["pan"] = max(-85.0, min(85.0, float(raw_s6)))
        s["pan_home"] = s["pan"]
    d = float(sensors.get("distance_cm", 100.0))
    s["tick"] += 1
    flash = (s["tick"] % 4) < 2

    if not vo:
        if 0.5 < d < trig:
            s["alarm"] = True
        elif s["alarm"] and d >= clr:
            s["alarm"] = False
            s["ang"] = 0
            robot.stop_motors()
            robot.set_pwm_servos(_obs_pose(p, 0), 380)
            robot.set_sonar_rgb(0, 180, 255)
            robot.set_board_rgb(-1, 0, 180, 255)
    else:
        s["alarm"] = False

    # 始终检测并叠画色块位置，方便直观调试镜头视角与阈值
    img = ensure_pil_rgb(frame)
    blobs = []
    busy = False
    meta = {}
    det_src = "robust"
    vmode = str(p.get("vision_mode", "robust"))
    ext = get_external_detections(max_age_s=1.2)
    pc_yolo_online = ext is not None
    if vmode == "yolo_pc":
        if ext is not None:
            blobs = ext
            det_src = "yolo_pc"
        elif s["det"] is not None:
            blobs, meta = s["det"].detect(frame, colors=("red", "green", "blue"), min_pixels=16)
            busy = bool(meta.get("busy"))
            det_src = "fb:robust"
        else:
            blobs = detect_color_blobs(frame, colors=("red", "green", "blue"), min_pixels=16)
            det_src = "fb:color"
    elif s["det"] is not None:
        blobs, meta = s["det"].detect(frame, colors=("red", "green", "blue"), min_pixels=16)
        busy = bool(meta.get("busy"))
    else:
        blobs = detect_color_blobs(frame, colors=("red", "green", "blue"), min_pixels=16)
        det_src = "color"
    if det_src == "yolo_pc":
        # 微调 YOLO 过滤低置信度地板反光/阴影误检 (<0.65)，放宽近景大框上限避免贴近镜头被滤掉
        eff_min_area = min(min_area, 600)
        eff_max_area = max(max_area, 160000)
        min_conf = max(0.35, min(0.90, float(p.get("yolo_min_conf", 0.65))))
        valid = [b for b in blobs if eff_min_area <= b["area"] <= eff_max_area and float(b.get("conf", 1.0)) >= min_conf]
    else:
        eff_min_area = min_area
        eff_max_area = max_area
        valid = [b for b in blobs if eff_min_area <= b["area"] <= eff_max_area]
    per_col = {}
    for b in valid:
        col_k = b["color"]
        if col_k in COL and (col_k not in per_col or b["area"] > per_col[col_k]["area"]):
            per_col[col_k] = b
    col_cache = s.setdefault("col_cache", {})
    for col_k, b in per_col.items():
        col_cache[col_k] = {
            "color": col_k,
            "cx": b["cx"], "cy": b["cy"], "area": b["area"],
            "x0": b["x0"], "y0": b["y0"], "x1": b["x1"], "y1": b["y1"],
            "ts": now,
        }
    stale_cols = [ck for ck, cv in col_cache.items() if (now - float(cv.get("ts") or 0.0)) > 0.35]
    for ck in stale_cols:
        col_cache.pop(ck, None)
    candidates = [b for b in valid if b["color"] == tc] if tc else list(per_col.values())
    big = None
    all_center = None
    if not tc and not follow_me and len(per_col) >= 1:
        # 全部模式：对准所有可见色块几何中心的中心（质心均值），含 0.35s 掉帧缓存防单帧瞬移
        grp = list(col_cache.values()) if col_cache else list(per_col.values())
        mcx = int(round(sum(float(b["cx"]) for b in grp) / float(len(grp))))
        mcy = int(round(sum(float(b["cy"]) for b in grp) / float(len(grp))))
        w_ref = img.size[0] if img is not None else 640
        tot_a = sum(int(b["area"]) for b in grp)
        big = {
            "color": grp[0]["color"] if len(grp) == 1 else "all",
            "x0": min(b["x0"] for b in grp), "y0": min(b["y0"] for b in grp),
            "x1": max(b["x1"] for b in grp), "y1": max(b["y1"] for b in grp),
            "cx": mcx, "cy": mcy, "area": tot_a,
            "norm_x": round((mcx - w_ref * 0.5) / (w_ref * 0.5), 3),
            "is_group_center": len(grp) > 1,
        }
        all_center = (mcx, mcy, len(grp))
        s["lock_color"] = big["color"]
        s["lock_xy"] = (float(mcx), float(mcy))
        s["lock_ts"] = now
    elif candidates:
        lx = s.get("lock_xy")
        lc = s.get("lock_color") or ""
        fresh_lock = lx is not None and (now - float(s.get("lock_ts") or 0.0)) < 0.9
        if fresh_lock:
            best_d = 1e9
            for b in candidates:
                dist = ((b["cx"] - lx[0]) ** 2 + (b["cy"] - lx[1]) ** 2) ** 0.5
                penalty = 0.0 if (not lc or b["color"] == lc) else 110.0
                score = dist + penalty
                if score < best_d and dist < 170.0:
                    best_d = score
                    big = b
        if big is None:
            big = candidates[0]
        s["lock_color"] = big["color"]
        s["lock_xy"] = (float(big["cx"]), float(big["cy"]))
        s["lock_ts"] = now
    mode = "vision_only" if vo else "standby"
    color = big["color"] if big else None
    area = big["area"] if big else 0
    norm_x = big["norm_x"] if big else 0.0
    pose = None
    if big is not None and not big.get("is_group_center"):
        iw, ih = (img.size if img is not None else (640, 480))
        cur_sv = {
            "3": s["tilt"],
            "4": s["elbow"],
            "5": (sensors.get("servos") or {}).get("5", 66),
        }
        pose = estimate_cube_pose(big, img_w=iw, img_h=ih, servos=cur_sv)
    s["last_pose"] = pose

    seen = set(b["color"] for b in valid)
    mixed_rgb = (
        255 if "red" in seen else 0,
        255 if "green" in seen else 0,
        255 if "blue" in seen else 0,
    )
    cube_mask = (4 if "red" in seen else 0) | (2 if "green" in seen else 0) | (1 if "blue" in seen else 0)
    cube_order = [k for k, _ in sorted(per_col.items(), key=lambda kv: kv[1]["cx"])]
    s["buzz_on"] = bool(p.get("board_song", False))
    if cube_mask != s["mask_raw"]:
        s["mask_raw"] = cube_mask
        s["mask_since"] = now
    if cube_mask != s["mask_stable"] and (now - float(s.get("mask_since") or now)) >= 0.45:
        s["mask_stable"] = cube_mask
    # 每次稳定识别到新颜色方块入镜时，爪子 (ID 1) 轻快开合一次打招呼
    prev_sm = s.get("prev_stable_mask")
    cur_sm = int(s["mask_stable"])
    if prev_sm is None:
        s["prev_stable_mask"] = cur_sm
    elif cur_sm != prev_sm:
        added_bits = cur_sm & (~prev_sm)
        s["prev_stable_mask"] = cur_sm
        if vo and added_bits and bool(p.get("grip_greet", True)) and not use_s1 and not s.get("grasp_stage") and not s.get("act_stage") and not s.get("avoid_stage"):
            if (now - float(s.get("grip_snap_ts") or 0.0)) >= 0.7:
                s["grip_snap_ts"] = now
                old_gt = s.get("grip_timer")
                if old_gt is not None:
                    old_gt.cancel()
                robot.set_pwm_servos({1: -38}, 180)
                def _close_grip(rb=robot):
                    try:
                        rb.set_pwm_servos({1: -2}, 200)
                    except Exception:
                        pass
                gt = threading.Timer(0.24, _close_grip)
                gt.daemon = True
                s["grip_timer"] = gt
                gt.start()

    # 追踪模式不因手部入镜暂停，仅在像素层面排除肤色防止手被误判成红块
    if vo:
        # 前方超声波灯保持常亮纯白补光，仅用扩展板 RGB 显示混色避免彩色光干扰识别
        if (s.get("scan_stage") != "alert") and (not s.get("act_stage")) and (not s.get("avoid_stage")) and mixed_rgb != s["last_rgb"]:
            s["last_rgb"] = mixed_rgb
            robot.set_board_rgb(-1, *mixed_rgb)
        # Eye-in-Hand 漏斗式闭环抓取触发/取消（全程不碰 ID 5）
        g_seq = int(p.get("grasp_seq", 0) or 0)
        gc_seq = int(p.get("grasp_cancel_seq", 0) or 0)
        if gc_seq != int(s.get("grasp_cancel_seq") or 0):
            s["grasp_cancel_seq"] = gc_seq
            if s.get("grasp_stage"):
                _cancel_grasp(robot, "已取消抓取")
        if g_seq > int(s.get("grasp_seq") or 0):
            s["grasp_seq"] = g_seq
            _start_grasp(robot, p, valid, big, tc, now)
        if s.get("grasp_stage") == "done":
            mode = "grasp_done"
        elif s.get("grasp_stage") and s["grasp_stage"] != "fail":
            mode = _step_ibvs_grasp(robot, p, sensors, valid, img, pose, use_s6, ch_spd, now)
        elif s.get("act_stage") == "run":
            mode = _step_demo_action(robot, frame, img, sensors, per_col, big, pose, d, use_s6, act_song_id, attempt_s5, ch_spd, p, now)
        elif s.get("act_stage") == "done":
            mode = "act_done"
            sy = s.get("act_synth")
            music_playing = bool(sy is not None and sy.status().get("playing"))
            if big is None and not music_playing:
                if float(s.get("act_lost_since") or 0.0) <= 0.0:
                    s["act_lost_since"] = now
                elif (now - float(s["act_lost_since"])) >= 2.0:
                    _stop_act_synth()
                    _cancel_act_pulse()
                    s["act_stage"] = ""
                    s["act_phase"] = ""
                    s["act_msg"] = ""
                    s["act_lock_since"] = 0.0
                    s["act_unlock_since"] = 0.0
                    s["act_lost_since"] = 0.0
                    s["act_yaw"] = None
                    s["act_spin_stat"] = {}
                    s["act_music_done_logged"] = False
                    s["last_rgb"] = None
                    robot.log("目标移开，已重新武装「追踪动作」模式")
            else:
                s["act_lost_since"] = 0.0
        elif s.get("avoid_stage"):
            av_dt = now - float(s.get("avoid_ts") or now)
            if av_dt < 0.32:
                robot.set_board_rgb(-1, 239, 68, 68)
                robot.set_velocity(0.0, -1.0, 0.0, ch_spd)
                s["yaw_active"] = True
                mode = "avoid_back"
            elif av_dt < 0.84:
                robot.set_board_rgb(-1, 245, 158, 11)
                robot.set_velocity(0.0, 0.0, 1.0, ch_spd)
                s["yaw_active"] = True
                mode = "avoid_turn"
            else:
                robot.stop_motors()
                s["yaw_active"] = False
                s["avoid_stage"] = ""
                s["last_rgb"] = None
                mode = "hold"
        elif track_action and big is None and 1.0 < d < 18.0:
            old_ptm = s.get("yaw_pulse_timer")
            if old_ptm is not None:
                old_ptm.cancel()
                s["yaw_pulse_timer"] = None
            s["yaw_pulse_busy"] = False
            s["act_lock_since"] = 0.0
            s["avoid_stage"] = "back"
            s["avoid_ts"] = now
            robot.set_board_rgb(-1, 239, 68, 68)
            robot.set_velocity(0.0, -1.0, 0.0, ch_spd)
            s["yaw_active"] = True
            robot.log(f"超声避障触发 {d:.1f}cm")
            mode = "avoid_back"
        elif ts3 and big is not None and img is not None:
            if s.get("scan_stage") == "alert":
                robot.set_buzzer("off", 2200, 30)
                s["last_rgb"] = None
            s["lost_since"] = None
            s["scan_stage"] = ""
            s["scan_revs"] = 0
            s["s6_scan_revs"] = 0
            dt = max(0.03, min(0.25, now - float(s["prev_ts"] or now)))
            s["prev_ts"] = now
            _, h = img.size
            cy = float(big["cy"])
            is_ext = (det_src == "yolo_pc")
            # 实测闭环纯延迟约 0.25~0.30s、镜头增益约 9~11.4 px/deg：
            # 采用“发步→等待到位与新帧落地”节流周期 (0.30s)，消除延迟引起的等幅摇摆
            alpha_y = 0.70 if is_ext else 0.55
            s["ema_y"] = cy if s["ema_y"] is None else (alpha_y * cy + (1.0 - alpha_y) * s["ema_y"])
            err_y = s["ema_y"] - h * 0.5
            s["prev_err_y"] = err_y
            s["last_dir"] = 1 if err_y >= 0 else -1
            is_all_grp = bool(all_center is not None and all_center[2] > 1)
            lock_band = 26.0 if is_all_grp else (18.0 if is_ext else 16.0)
            unlock_band = 38.0 if is_all_grp else (28.0 if is_ext else 26.0)
            if s["y_locked"] and abs(err_y) > unlock_band:
                s["y_locked"] = False
            elif not s["y_locked"] and abs(err_y) < lock_band:
                s["y_locked"] = True
            cmd = {}
            # 重叠平滑滑动：dur(190ms) > ctrl_dt(140ms) 消除顿挫，单延迟周期累计增益 0.45 < 1 仍无过冲
            cmd_dur = 190
            ctrl_dt = 0.14 if is_ext else 0.14
            if not s["y_locked"]:
                if (now - float(s.get("s3_last_ts") or 0.0)) >= ctrl_dt:
                    kp_y = 0.020 if is_ext else 0.024
                    cap = 3.8
                    delta3 = max(-cap, min(cap, kp_y * err_y))
                    if abs(delta3) >= 0.3:
                        s["tilt"] = max(20.0, min(86.0, s["tilt"] + delta3))
                        cmd[3] = round(s["tilt"], 1)
                        s["s3_last_ts"] = now
                    if use_s4:
                        delta4 = 0.0
                        if err_y < 0 and s["tilt"] <= 32.0:
                            delta4 = min(2.4, max(0.6, abs(err_y) * 0.018))
                        elif err_y > 0 and s["tilt"] >= 74.0:
                            delta4 = -min(2.4, max(0.6, abs(err_y) * 0.018))
                        if abs(delta4) >= 0.3:
                            new_e = max(-86.0, min(-15.0, s["elbow"] + delta4))
                            if abs(new_e - s["elbow"]) >= 0.3:
                                s["elbow"] = new_e
                                cmd[4] = round(s["elbow"], 1)
                                s["s3_last_ts"] = now
                mode = "track_s3"
            else:
                mode = "track_s3_lock"
            if use_s1:
                g_tgt = -48 if mode == "track_s3_lock" else -24
                if g_tgt != s["grip_last"]:
                    s["grip_last"] = g_tgt
                    cmd[1] = g_tgt
            if cmd:
                robot.set_pwm_servos(cmd, cmd_dur)
            # ID 6 低压慢速小幅左右跟随（独立节流 >=0.22s、慢速 260ms、限幅 ±1.2°/步）
            if use_s6 and (now - s["s6_last_ts"]) >= 0.22:
                w_img = img.size[0]
                cx = float(big["cx"])
                s["ema_x"] = cx if s["ema_x"] is None else (0.35 * cx + 0.65 * s["ema_x"])
                err_x = s["ema_x"] - w_img * 0.5
                if s["x_locked"] and abs(err_x) > 36.0:
                    s["x_locked"] = False
                elif not s["x_locked"] and abs(err_x) < 22.0:
                    s["x_locked"] = True
                if not s["x_locked"]:
                    d6 = max(-1.2, min(1.2, 0.012 * err_x))
                    if abs(d6) >= 0.3:
                        lo6 = max(-85.0, s["pan_home"] - s6_range)
                        hi6 = min(85.0, s["pan_home"] + s6_range)
                        new_p = max(lo6, min(hi6, s["pan"] + d6))
                        if abs(new_p - s["pan"]) >= 0.2:
                            s["pan"] = new_p
                            s["s6_last_ts"] = now
                            robot.set_pwm_servos({6: round(s["pan"], 1)}, 260)
            # 连续平滑麦轮跟随 + 0.18s 超前制动（抵消相机延迟，告别一顿一顿，转向与前后同步混合）
            if chassis_en:
                w_img = img.size[0]
                raw_err_x = float(big["cx"]) - w_img * 0.5
                cur_grp_n = all_center[2] if all_center is not None else 1
                if cur_grp_n != int(s.get("prev_grp_n") or 0):
                    s["prev_grp_n"] = cur_grp_n
                    s["prev_err_x"] = None
                    s["vx_ema"] = 0.0
                    s["ch_ema_x"] = raw_err_x
                    s["yaw_pend_dir"] = 0
                    s["yaw_pend_since"] = 0.0
                if s.get("ch_ema_x") is None:
                    s["ch_ema_x"] = raw_err_x
                else:
                    s["ch_ema_x"] = 0.35 * raw_err_x + 0.65 * float(s["ch_ema_x"])
                err_x = float(s["ch_ema_x"])
                # 恒距跟随直接采用摄像头单目解算距离 (cm)，彻底摆脱超声波高度错位盲区
                use_cam_dist = (pose is not None)
                dist_est = float(pose["dist_cm"]) if use_cam_dist else None
                sz = float(big["area"]) ** 0.5
                err_sz = (dist_est - follow_dist_cm) if use_cam_dist else (tgt_sz - sz)
                dt_c = max(0.04, min(0.35, now - float(s.get("prev_ch_ts") or now)))
                s["prev_ch_ts"] = now
                if s["prev_err_x"] is not None:
                    raw_vx = max(-450.0, min(450.0, (err_x - s["prev_err_x"]) / dt_c))
                    s["vx_ema"] = 0.45 * raw_vx + 0.55 * float(s.get("vx_ema") or 0.0)
                else:
                    s["vx_ema"] = 0.0
                if s["prev_err_sz"] is not None:
                    raw_vsz = max(-120.0, min(120.0, (err_sz - s["prev_err_sz"]) / dt_c))
                    s["vsz_ema"] = 0.45 * raw_vsz + 0.55 * float(s.get("vsz_ema") or 0.0)
                else:
                    s["vsz_ema"] = 0.0
                s["prev_err_x"] = err_x
                s["prev_err_sz"] = err_sz

                pred_x = err_x + 0.14 * s["vx_ema"]
                pred_sz = err_sz + 0.16 * s["vsz_ema"]

                # 近距离 (<20cm) 视差放大，适度放宽水平死区；全色几何中心也略放宽防闪烁死锁
                close_pad = 18.0 if (use_cam_dist and dist_est < 20.0) else 0.0
                eff_lock_x = max(lock_err_x + close_pad, 66.0 if is_all_grp else 0.0)
                eff_min_x = max(min_err_x + close_pad, 92.0 if is_all_grp else 0.0)

                if s["x_locked"] and abs(err_x) > eff_min_x:
                    s["x_locked"] = False
                elif not s["x_locked"] and abs(err_x) < eff_lock_x:
                    s["x_locked"] = True

                want_omega = 0.0
                if not s["x_locked"]:
                    # 小偏移不启动电机（避免低于起转电压嗡鸣）；一旦启动即给足起转占空比 >=52
                    if abs(err_x) >= eff_min_x * 0.85 and abs(pred_x) >= (48.0 + close_pad * 0.5) and (pred_x * err_x > 0):
                        want_omega = 1.0 if pred_x > 0 else -1.0
                # 消除 [eff_lock_x, eff_min_x*0.85] 滞回死区：静止停留在允许带内 >=0.35s 视为水平已锁稳
                if (not s["x_locked"]) and want_omega == 0.0 and abs(err_x) <= eff_min_x:
                    if float(s.get("x_dead_since") or 0.0) <= 0.0:
                        s["x_dead_since"] = now
                    elif (now - float(s["x_dead_since"])) >= 0.35:
                        s["x_locked"] = True
                        s["x_dead_since"] = 0.0
                else:
                    s["x_dead_since"] = 0.0

                omega = 0.0
                if want_omega != 0.0:
                    wdir = 1 if want_omega > 0 else -1
                    if wdir != int(s.get("yaw_pend_dir") or 0):
                        s["yaw_pend_dir"] = wdir
                        s["yaw_pend_since"] = now
                    elif (now - float(s.get("yaw_pend_since") or now)) >= 0.18:
                        omega = want_omega
                else:
                    s["yaw_pend_dir"] = 0
                    s["yaw_pend_since"] = 0.0

                if omega != 0.0:
                    odir = 1 if omega > 0 else -1
                    if int(s.get("last_yaw_dir") or 0) == -odir and (now - float(s.get("last_yaw_ts") or 0.0)) < 0.45:
                        omega = 0.0

                vy = 0.0
                if follow_me:
                    lock_z = 3.0 if use_cam_dist else 14.0
                    unlock_z = 4.6 if use_cam_dist else 22.0
                    min_pred_z = 2.4 if use_cam_dist else 12.0
                    if s["z_locked"] and abs(err_sz) > unlock_z:
                        s["z_locked"] = False
                    elif not s["z_locked"] and abs(err_sz) < lock_z:
                        s["z_locked"] = True
                    # 视觉过近护盾 (<12.5cm) 主动退让；不再依赖不同高度的超声波
                    if use_cam_dist and dist_est < 12.5:
                        vy = -1.0
                        s["z_locked"] = False
                    elif not s["z_locked"] and abs(pred_sz) >= min_pred_z and (pred_sz * err_sz > 0):
                        vy = 1.0 if pred_sz > 0 else -1.0
                    if vy > 0:
                        s["follow_state"] = "follow_fwd"
                    elif vy < 0:
                        s["follow_state"] = "follow_back"
                    elif abs(omega) > 0.05:
                        s["follow_state"] = "follow_yaw"
                    else:
                        s["follow_state"] = "follow_hold"

                if abs(vy) > 0.05 or abs(omega) > 0.05:
                    # 四轮满额等幅驱动（duty >= 62），禁止 vy+omega 混控导致弱侧轮跌到 duty=20 干响不动！
                    # 若同时需要转向与前进/后退，优先纯转向对准，对齐后再纯直行。
                    if abs(omega) > 0.05 and abs(err_x) <= 230.0:
                        if (not s.get("yaw_pulse_busy")) and now >= float(s.get("yaw_next_ts") or 0.0):
                            pulse_s = min(0.095, max(0.068, 0.045 + 0.30 * abs(err_x) / 650.0))
                            robot.set_velocity(0.0, 0.0, omega, ch_spd)
                            s["last_yaw_dir"] = 1 if omega > 0 else -1
                            s["last_yaw_ts"] = now
                            s["yaw_active"] = True
                            s["yaw_pulse_busy"] = True
                            s["yaw_next_ts"] = now + pulse_s + 0.30
                            def _stop_nudge(rb=robot):
                                try:
                                    rb.stop_motors()
                                except Exception:
                                    pass
                                s["yaw_active"] = False
                                s["yaw_pulse_busy"] = False
                            ptm = threading.Timer(pulse_s, _stop_nudge)
                            ptm.daemon = True
                            s["yaw_pulse_timer"] = ptm
                            ptm.start()
                    elif abs(omega) > 0.05:
                        old_ptm = s.get("yaw_pulse_timer")
                        if old_ptm is not None:
                            old_ptm.cancel()
                            s["yaw_pulse_timer"] = None
                        s["yaw_pulse_busy"] = False
                        robot.set_velocity(0.0, 0.0, omega, ch_spd)
                        s["last_yaw_dir"] = 1 if omega > 0 else -1
                        s["last_yaw_ts"] = now
                        s["yaw_active"] = True
                    else:
                        old_ptm = s.get("yaw_pulse_timer")
                        if old_ptm is not None:
                            old_ptm.cancel()
                            s["yaw_pulse_timer"] = None
                        s["yaw_pulse_busy"] = False
                        robot.set_velocity(0.0, vy, 0.0, drv_spd)
                        s["yaw_active"] = True
                else:
                    old_ptm = s.get("yaw_pulse_timer")
                    if old_ptm is not None:
                        old_ptm.cancel()
                        s["yaw_pulse_timer"] = None
                    s["yaw_pulse_busy"] = False
                    if s["yaw_active"]:
                        robot.stop_motors()
                        s["yaw_active"] = False
            if track_action and s["x_locked"] and s["y_locked"]:
                s["act_unlock_since"] = 0.0
                if float(s.get("act_lock_since") or 0.0) <= 0.0:
                    s["act_lock_since"] = now
                elif (now - float(s["act_lock_since"])) >= 0.75:
                    old_ptm = s.get("yaw_pulse_timer")
                    if old_ptm is not None:
                        old_ptm.cancel()
                        s["yaw_pulse_timer"] = None
                    s["yaw_pulse_busy"] = False
                    _cancel_act_pulse()
                    robot.stop_motors()
                    s["yaw_active"] = False
                    s["act_stage"] = "run"
                    s["act_phase"] = "align"
                    s["act_ts"] = now
                    s["act_step"] = -1
                    s["act_align_ts"] = now
                    s["act_align_lock_ts"] = 0.0
                    s["act_align_seen_ts"] = now
                    s["act_msg"] = "麦轮对准正前方与调距中..."
                    s["act_lost_since"] = 0.0
                    s["act_rgb"] = mixed_rgb
                    s["act_music_started"] = False
                    s["act_music_done_logged"] = False
                    s["act_yaw"] = None
                    s["act_spin_ts"] = 0.0
                    s["act_spin_done_ts"] = 0.0
                    s["act_spin_stat"] = {}
                    s["act_orig_s5"] = int((sensors.get("servos") or {}).get("5", 66))
                    orig_pose = {
                        3: round(float(s["tilt"]), 1),
                        4: round(float(s["elbow"]), 1),
                        1: int(s["grip_last"] if s.get("grip_last") is not None else -2),
                    }
                    if use_s6:
                        orig_pose[6] = round(float(s["pan"]), 1)
                    s["act_orig_pose"] = orig_pose
                    s5_tag = "联动ID5" if attempt_s5 else "不动ID5"
                    robot.log(f"已锁稳目标，开始「麦轮对准调距→下探试夹({s5_tag})→抬臂夹两下→归位→光流转3圈→轮子音乐={act_song_id}」")
                    mode = _step_demo_action(robot, frame, img, sensors, per_col, big, pose, d, use_s6, act_song_id, attempt_s5, ch_spd, p, now)
            else:
                if float(s.get("act_lock_since") or 0.0) > 0.0:
                    if float(s.get("act_unlock_since") or 0.0) <= 0.0:
                        s["act_unlock_since"] = now
                    elif (now - float(s["act_unlock_since"])) >= 0.28:
                        s["act_lock_since"] = 0.0
                        s["act_unlock_since"] = 0.0
                else:
                    s["act_unlock_since"] = 0.0
        elif ts3 and big is None:
            old_ptm = s.get("yaw_pulse_timer")
            if old_ptm is not None:
                old_ptm.cancel()
                s["yaw_pulse_timer"] = None
            s["yaw_pulse_busy"] = False
            s["prev_err_x"] = None
            s["prev_err_sz"] = None
            s["ch_ema_x"] = None
            s["yaw_pend_dir"] = 0
            s["yaw_pend_since"] = 0.0
            s["prev_grp_n"] = 0
            if follow_me:
                s["follow_state"] = "follow_wait"
            if s["lost_since"] is None:
                s["lost_since"] = now
                s["scan_dir"] = s["last_dir"]
                s["scan_stage"] = "hold"
                s["scan_revs"] = 0
                s["s6_scan_revs"] = 0
                s["s6_scan_dir"] = 1
                s["scan_stage_ts"] = now
            lost_dt = now - s["lost_since"]
            hold_s = 0.45
            stage = s.get("scan_stage") or "hold"
            if stage in ("hold", "pursuit", "scan_pitch") and s.get("yaw_active"):
                robot.stop_motors()
                s["yaw_active"] = False
            if stage == "hold":
                if lost_dt >= hold_s:
                    s["scan_stage"] = "pursuit"
                    s["scan_stage_ts"] = now
                mode = "hold"
            elif stage == "pursuit":
                s["ema_y"] = None
                s["y_locked"] = False
                if (now - float(s.get("s3_last_ts") or 0.0)) >= 0.12:
                    s["s3_last_ts"] = now
                    nxt = s["tilt"] + s["scan_dir"] * 2.4
                    if nxt <= 20.0 or nxt >= 86.0:
                        s["tilt"] = max(20.0, min(86.0, nxt))
                        s["scan_dir"] = -s["scan_dir"]
                        s["scan_revs"] = 1
                        s["scan_stage"] = "scan_pitch"
                        s["scan_stage_ts"] = now
                    elif (now - float(s.get("scan_stage_ts") or now)) >= 0.95:
                        s["tilt"] = nxt
                        s["scan_stage"] = "scan_pitch"
                        s["scan_stage_ts"] = now
                    else:
                        s["tilt"] = nxt
                    robot.set_pwm_servos({3: round(s["tilt"], 1)}, 145)
                mode = "pursuit"
            elif stage == "scan_pitch":
                s["ema_y"] = None
                s["y_locked"] = False
                if (now - float(s.get("s3_last_ts") or 0.0)) >= 0.12:
                    s["s3_last_ts"] = now
                    cmd = {}
                    nxt = s["tilt"] + s["scan_dir"] * 2.4
                    if nxt >= 70.0:
                        nxt = 70.0
                        s["scan_dir"] = -1
                        s["scan_revs"] = int(s.get("scan_revs") or 0) + 1
                    elif nxt <= 20.0:
                        nxt = 20.0
                        s["scan_dir"] = 1
                        s["scan_revs"] = int(s.get("scan_revs") or 0) + 1
                    s["tilt"] = nxt
                    cmd[3] = round(s["tilt"], 1)
                    if use_s4:
                        # 俯仰协同：整体斜向前看（ID3 20°~70° 联动 ID4 -36°~-70°），显著拓宽视野
                        t_p = max(0.0, min(1.0, (nxt - 20.0) / 50.0))
                        new_e = -36.0 - t_p * 34.0
                        if abs(new_e - s["elbow"]) >= 0.4:
                            s["elbow"] = new_e
                            cmd[4] = round(s["elbow"], 1)
                    if use_s1 and s["grip_last"] != -8:
                        s["grip_last"] = -8
                        cmd[1] = -8
                    robot.set_pwm_servos(cmd, 150)
                if int(s.get("scan_revs") or 0) >= 2:
                    # 扫完一周：复位到「正常探测位」，转入环绕旋转搜索
                    reset_pose = {3: int(p.get("probe_s3", p.get("scan_s3", 48)))}
                    s["tilt"] = float(reset_pose[3])
                    if use_s4:
                        reset_pose[4] = int(p.get("probe_s4", p.get("scan_s4", -54)))
                        s["elbow"] = float(reset_pose[4])
                    if attempt_s5:
                        reset_pose[5] = max(-88, min(76, int(p.get("probe_s5", -18))))
                    robot.set_pwm_servos(reset_pose, 420)
                    s["scan_stage_ts"] = now
                    if use_s6 or use_chassis or follow_me:
                        s["scan_stage"] = "scan_yaw"
                        s["s6_scan_revs"] = 0
                        s["s6_scan_dir"] = 1
                    else:
                        s["scan_stage"] = "alert"
                        s["alert_since"] = now
                        s["alert_muted"] = False
                        s["alert_beep_ts"] = 0.0
                        s["last_rgb"] = None
                mode = "scan_pitch"
            elif stage == "scan_yaw":
                yaw_dt = now - float(s.get("scan_stage_ts") or now)
                if yaw_dt < 0.45:
                    # 先留 0.45s 等待机械臂复位到俯视姿态
                    if s.get("yaw_active"):
                        robot.stop_motors()
                        s["yaw_active"] = False
                elif use_s6:
                    if (now - s["s6_last_ts"]) >= 0.24:
                        lo6 = max(-85.0, s["pan_home"] - s6_range)
                        hi6 = min(85.0, s["pan_home"] + s6_range)
                        nxt6 = s["pan"] + s["s6_scan_dir"] * 1.6
                        if nxt6 >= hi6:
                            nxt6 = hi6
                            s["s6_scan_dir"] = -1
                            s["s6_scan_revs"] = int(s.get("s6_scan_revs") or 0) + 1
                        elif nxt6 <= lo6:
                            nxt6 = lo6
                            s["s6_scan_dir"] = 1
                            s["s6_scan_revs"] = int(s.get("s6_scan_revs") or 0) + 1
                        s["pan"] = nxt6
                        s["s6_last_ts"] = now
                        robot.set_pwm_servos({6: round(s["pan"], 1)}, 260)
                    if int(s.get("s6_scan_revs") or 0) >= 2:
                        robot.set_pwm_servos({6: round(s["pan_home"], 1)}, 420)
                        s["pan"] = s["pan_home"]
                        s["scan_stage"] = "alert"
                        s["alert_since"] = now
                        s["alert_muted"] = False
                        s["alert_beep_ts"] = 0.0
                        s["last_rgb"] = None
                else:
                    # 低压麦轮模式：步进停顿式环绕搜索（转 0.22s → 停稳看 0.42s，消除运动模糊让 YOLO 清晰识别）
                    yaw_scan_s = max(4.0, min(26.0, float(p.get("scan_yaw_s", 14.5))))
                    scan_t = yaw_dt - 0.45
                    if scan_t < yaw_scan_s:
                        step_on = max(0.14, min(0.35, float(p.get("scan_step_on", 0.22))))
                        step_hold = max(0.25, min(0.80, float(p.get("scan_step_hold", 0.42))))
                        cyc = scan_t % (step_on + step_hold)
                        if cyc < step_on:
                            robot.set_velocity(0.0, 0.0, 1.0, ch_spd)
                            s["yaw_active"] = True
                        else:
                            if s.get("yaw_active"):
                                robot.stop_motors()
                                s["yaw_active"] = False
                    else:
                        robot.stop_motors()
                        s["yaw_active"] = False
                        s["scan_stage"] = "alert"
                        s["alert_since"] = now
                        s["alert_muted"] = False
                        s["alert_beep_ts"] = 0.0
                        s["last_rgb"] = None
                mode = "scan_yaw"
            else:
                # 彻底未找到：停止一切动作，蜂鸣器警报 + 双红灯闪烁持续 5s 后自动静音待机
                if s.get("yaw_active"):
                    robot.stop_motors()
                    s["yaw_active"] = False
                robot.stop_motors()
                alert_s = max(1.0, min(15.0, float(p.get("alert_duration_s", 5.0))))
                alert_dt = now - float(s.get("alert_since") or now)
                if alert_dt < alert_s:
                    rgb = (255, 0, 0) if flash else (28, 0, 0)
                    robot.set_board_rgb(-1, *rgb)
                    if (now - float(s.get("alert_beep_ts") or 0.0)) >= 1.4:
                        robot.set_buzzer("alert", 2200, 140)
                        s["alert_beep_ts"] = now
                    mode = "not_found_alert"
                else:
                    if not s.get("alert_muted"):
                        robot.set_buzzer("off", 2200, 30)
                        robot.set_board_rgb(-1, 90, 0, 0)
                        s["alert_muted"] = True
                    mode = "not_found_idle"
    elif s["alarm"]:
        if busy:
            # 手入镜/画面在动：不信任色块结果，停车保持，等场景稳定
            mode = "scene_busy_hold"
            robot.stop_motors()
            robot.set_sonar_rgb(255, 165, 0)
            robot.set_board_rgb(-1, 255, 165, 0)
            big = None
            color, area, norm_x = None, 0, 0.0
        elif big:
            if color == "green":
                mode = "green_forward"
                robot.set_velocity(0.0, 0.65, 0.0, spd)
                robot.set_sonar_rgb(34, 197, 94)
                robot.set_board_rgb(-1, 34, 197, 94)
            elif color == "red":
                mode = "red_retreat"
                robot.set_velocity(0.0, -0.75, 0.0, spd)
                rgb = (255, 24, 36) if flash else (40, 0, 0)
                robot.set_sonar_rgb(*rgb)
                robot.set_board_rgb(-1, *rgb)
                if flash and now - s["beep_ts"] >= 0.32:
                    robot.set_buzzer("beep", 2400, 120)
                    s["beep_ts"] = now
            else:
                mode = "blue_align"
                robot.set_sonar_rgb(36, 130, 255)
                robot.set_board_rgb(-1, 36, 130, 255)
                if abs(norm_x) > 0.12:
                    robot.set_velocity(0.0, 0.0, max(-0.85, min(0.85, norm_x * 1.4)), spd)
                else:
                    robot.stop_motors()
        else:
            mode = "fallback_retreat"
            rgb = (255, 24, 36) if flash else (40, 0, 0)
            robot.set_sonar_rgb(*rgb)
            robot.set_board_rgb(-1, *rgb)
            if flash and now - s["beep_ts"] >= 0.32:
                robot.set_buzzer("beep", 2400, 120)
                s["beep_ts"] = now
            robot.set_velocity(0.0, -0.7, 0.0, spd)
            s["ang"] += s["dir"] * 12
            if abs(s["ang"]) >= 60:
                s["ang"] = max(-60, min(60, s["ang"]))
                s["dir"] *= -1
            robot.set_pwm_servos({sid: s["ang"]}, 130)

    if img is not None:
        draw = ImageDraw.Draw(img)
        w, h = img.size
        for b in blobs:
            is_big = (b is big)
            is_ign = bool(tc and b["color"] != tc)
            c = (148, 163, 184) if is_ign else COL.get(b["color"], (255, 255, 255))
            draw.rectangle([b["x0"], b["y0"], b["x1"], b["y1"]], outline=(255, 255, 255) if is_big else c, width=4 if is_big else (1 if is_ign else 2))
            if not is_ign:
                draw.ellipse([b["cx"] - 5, b["cy"] - 5, b["cx"] + 5, b["cy"] + 5], fill=(250, 204, 21))
            suffix = " [LOCK]" if is_big else (" [IGN]" if is_ign else "")
            cf_txt = f" {b['conf']:.2f}" if "conf" in b else ""
            draw.text((b["x0"] + 2, max(28, b["y0"] - 14)), f"{b['color'].upper()} {b['area']}px{cf_txt}{suffix}", fill=c)
        if all_center is not None and all_center[2] > 1:
            mcx, mcy, gcnt = all_center
            draw.ellipse([mcx - 10, mcy - 10, mcx + 10, mcy + 10], outline=(255, 255, 255), width=2)
            draw.line([(mcx - 14, mcy), (mcx + 14, mcy)], fill=(56, 189, 248), width=2)
            draw.line([(mcx, mcy - 14), (mcx, mcy + 14)], fill=(56, 189, 248), width=2)
            draw.text((mcx + 12, max(28, mcy - 12)), f"CENTER({gcnt})", fill=(255, 255, 255))
        elif pose is not None and big is not None:
            ptxt = f"{pose['dist_cm']:.1f}cm  az {pose['az_deg']:+.1f}  X{pose['lateral_cm']:+.1f} Y{pose['forward_cm']:.1f}"
            draw_hud_badge(img, ptxt, fg=(226, 232, 240), xy=(big["x0"], min(h - 24, big["y1"] + 6)))
        fg = (248, 113, 113) if s["alarm"] else ((52, 211, 153) if s["y_locked"] else ((245, 158, 11) if mode in ("pursuit", "scanning") else (56, 189, 248)))
        if s["det"] is not None and det_src != "yolo_pc":
            dbg_meta = dict(meta)
            if ts3:
                dbg_meta["busy"] = False
            s["det"].draw_debug(img, dbg_meta)
        s3_txt = f" | S3:{s['tilt']:.0f}{'L' if s['y_locked'] else ''} S4:{s['elbow']:.0f}" + (f" S6:{s['pan']:.0f}" if use_s6 else "") if ts3 else ""
        tgt_txt = (tc or "ALL").upper()
        src_tag = det_src.upper()
        badge_txt = f"{mode.upper()} [{src_tag}] | {tgt_txt} | {color or '-'}({area}px){s3_txt}"
        draw_hud_badge(img, badge_txt, fg=fg, xy=(10, 10))
        if vo:
            sw_x = 10 + max(80, len(badge_txt) * 6 + 16) + 14
            draw.ellipse([sw_x - 8, 12, sw_x + 8, 28], fill=mixed_rgb, outline=(226, 232, 240), width=1)

    center_locked = bool(all_center is not None and all_center[2] > 1)
    hud_boxes = []
    for b in blobs:
        hud_boxes.append({
            "color": b["color"],
            "x0": int(b["x0"]), "y0": int(b["y0"]),
            "x1": int(b["x1"]), "y1": int(b["y1"]),
            "cx": int(b["cx"]), "cy": int(b["cy"]),
            "area": int(b["area"]),
            "conf": round(float(b["conf"]), 2) if "conf" in b else None,
            "locked": bool((not center_locked) and (b is big)),
            "ignored": bool(tc and b["color"] != tc),
        })
    hud_center = (
        {"cx": int(all_center[0]), "cy": int(all_center[1]), "count": int(all_center[2]), "locked": True}
        if center_locked else None
    )
    hud_size = [int(img.size[0]), int(img.size[1])] if img is not None else [640, 480]

    _sy = s.get("act_synth")
    _sy_st = _sy.status() if _sy is not None else {}
    _sp = s.get("act_spin_stat") or {}
    _mus_playing = bool(_sy_st.get("playing"))
    _mus_state = "playing" if _mus_playing else ("done" if s.get("act_music_done_logged") else "idle")

    robot.set_telemetry({
        "phase": mode, "alarm": s["alarm"], "distance_cm": round(d, 1),
        "track_color": tc or "all", "color": color, "area": area, "norm_x": norm_x,
        "blobs": len(blobs), "seen_colors": sorted(seen), "mixed_rgb": list(mixed_rgb),
        "cube_mask": cube_mask, "cube_order": cube_order, "cube_count": len(cube_order),
        "det_source": det_src, "pc_yolo_online": pc_yolo_online, "target_pose": pose,
        "hud_boxes": hud_boxes, "hud_center": hud_center, "hud_size": hud_size,
        "tilt_deg": round(s["tilt"], 1), "elbow_deg": round(s["elbow"], 1),
        "pan_deg": round(s["pan"], 1), "pan_home": round(s["pan_home"], 1),
        "grip_deg": s["grip_last"], "y_locked": bool(s["y_locked"]), "x_locked": bool(s["x_locked"]),
        "use_s4": use_s4, "use_s6": use_s6, "use_chassis": use_chassis,
        "follow_me": follow_me, "follow_state": s.get("follow_state", "idle"),
        "track_action": track_action, "act_stage": s.get("act_stage", ""),
        "act_phase": s.get("act_phase", ""), "act_msg": s.get("act_msg", ""),
        "attempt_s5": attempt_s5,
        "action_song_id": act_song_id,
        "act_song_playing": _mus_playing,
        "act_music_state": _mus_state,
        "act_song_error": str(_sy_st.get("error") or ""),
        "spin_yaw_deg": float(_sp.get("cum_deg") or 0.0),
        "spin_target_deg": float(_sp.get("target_deg") or 1080.0),
        "spin_turns": float(_sp.get("turns") or 0.0),
        "spin_method": str(_sp.get("method") or ""),
        "spin_timer_mode": bool(_sp.get("timer_mode")),
        "spin_omega_dps": float(_sp.get("omega_dps") or 0.0),
        "spin_vis_ratio": float(_sp.get("vis_ratio") or 0.0),
        "yaw_active": bool(s.get("yaw_active")),
        "grasp_stage": s.get("grasp_stage", ""),
        "grasp_color": s.get("grasp_color", ""),
        "grasp_retry": int(s.get("grasp_retry") or 0),
        "grasp_msg": s.get("grasp_msg", ""),
    })
    return img


def _grasp_pulse(robot, vy, omega, dur_s, speed, now):
    old_t = s.get("grasp_timer")
    if old_t is not None:
        old_t.cancel()
    robot.set_velocity(0.0, vy, omega, speed)
    s["yaw_active"] = True
    s["grasp_pulse_until"] = now + dur_s + 0.28

    def _stop(rb=robot):
        try:
            rb.stop_motors()
        except Exception:
            pass
        s["yaw_active"] = False

    tm = threading.Timer(dur_s, _stop)
    tm.daemon = True
    s["grasp_timer"] = tm
    tm.start()


def _cancel_grasp(robot, msg=""):
    old_t = s.get("grasp_timer")
    if old_t is not None:
        old_t.cancel()
        s["grasp_timer"] = None
    robot.stop_motors()
    s["yaw_active"] = False
    s["grasp_stage"] = ""
    s["grasp_msg"] = msg
    if msg:
        robot.log(msg)


def _start_grasp(robot, p, valid, big, tc, now):
    old_t = s.get("grasp_timer")
    if old_t is not None:
        old_t.cancel()
        s["grasp_timer"] = None
    robot.stop_motors()
    s["yaw_active"] = False
    target_col = tc
    if not target_col and big is not None and not big.get("is_group_center"):
        target_col = big.get("color", "")
    if not target_col and valid:
        target_col = max(valid, key=lambda b: b["area"])["color"]
    s["grasp_color"] = target_col or ""
    s["grasp_s3"] = max(35.0, min(86.0, float(p.get("grasp_s3", 68.0))))
    s["grasp_s4"] = max(-84.0, min(15.0, float(p.get("grasp_s4", -48.0))))
    s["grasp_retry"] = 0
    s["grasp_ts"] = now
    s["grasp_stage_ts"] = now
    s["grasp_lock_ts"] = 0.0
    s["grasp_step_ts"] = now
    s["grasp_pulse_until"] = 0.0
    s["grasp_seen_desk"] = 0
    if not s["grasp_color"]:
        s["grasp_stage"] = "fail"
        s["grasp_msg"] = "视野内未检测到可抓取方块"
        robot.log(s["grasp_msg"])
        return
    s["grasp_stage"] = "align"
    s["grasp_msg"] = f"对准 {s['grasp_color'].upper()} 方块中..."
    robot.log(f"[IBVS抓取] 开始闭环对准 {s['grasp_color']} (底位 S3={s['grasp_s3']:.0f} S4={s['grasp_s4']:.0f}, 不动ID5)")


def _step_ibvs_grasp(robot, p, sensors, valid, img, pose_unused, use_s6, ch_spd, now):
    stage = s["grasp_stage"]
    gcol = s["grasp_color"]
    cands = [b for b in valid if b["color"] == gcol]
    box = max(cands, key=lambda b: b["area"]) if cands else None
    iw, ih = (img.size if img is not None else (640, 480))
    b_pose = None
    if box is not None:
        cur_sv = {"3": s["tilt"], "4": s["elbow"], "5": (sensors.get("servos") or {}).get("5", 66)}
        b_pose = estimate_cube_pose(box, img_w=iw, img_h=ih, servos=cur_sv)
    stage_ts = float(s.get("grasp_stage_ts") or now)
    if now < stage_ts:
        return "grasp_" + stage
    elapsed = now - stage_ts

    if stage == "align":
        if elapsed > 16.0:
            robot.stop_motors()
            s["grasp_stage"] = "fail"
            s["grasp_msg"] = "对齐超时，未锁定到抓取距"
            robot.set_pwm_servos({1: -20, 3: 74, 4: -80}, 450)
            return "grasp_fail"
        if box is None:
            if (now - float(s.get("grasp_lock_ts") or now)) > 3.5 and elapsed > 4.0:
                robot.stop_motors()
                s["grasp_stage"] = "fail"
                s["grasp_msg"] = "对齐时目标丢失"
                return "grasp_fail"
            return "grasp_align"
        err_x = float(box["cx"]) - iw * 0.5
        err_y = float(box["cy"]) - ih * 0.58
        dist_cm = float(b_pose["dist_cm"]) if b_pose is not None else None
        if abs(err_y) > 22.0 and (now - float(s.get("s3_last_ts") or 0.0)) >= 0.16:
            d3 = max(-3.2, min(3.2, 0.020 * err_y))
            s["tilt"] = max(28.0, min(86.0, s["tilt"] + d3))
            s["s3_last_ts"] = now
            robot.set_pwm_servos({3: round(s["tilt"], 1)}, 190)
        busy = now < float(s.get("grasp_pulse_until") or 0.0)
        if not busy:
            if abs(err_x) > 30.0:
                s["grasp_lock_ts"] = 0.0
                ps = min(0.095, max(0.068, 0.045 + 0.28 * abs(err_x) / 640.0))
                _grasp_pulse(robot, 0.0, 1.0 if err_x > 0 else -1.0, ps, ch_spd, now)
                s["grasp_msg"] = f"水平对中 {err_x:+.0f}px"
            elif dist_cm is not None and dist_cm > 17.5:
                s["grasp_lock_ts"] = 0.0
                ps = min(0.14, max(0.09, 0.06 + (dist_cm - 16.0) * 0.008))
                _grasp_pulse(robot, 1.0, 0.0, ps, ch_spd, now)
                s["grasp_msg"] = f"前移逼近 {dist_cm:.1f}cm"
            elif dist_cm is not None and dist_cm < 13.0:
                s["grasp_lock_ts"] = 0.0
                _grasp_pulse(robot, -1.0, 0.0, 0.09, ch_spd, now)
                s["grasp_msg"] = f"过近微退 {dist_cm:.1f}cm"
            else:
                if not s.get("grasp_lock_ts"):
                    s["grasp_lock_ts"] = now
                if (now - float(s["grasp_lock_ts"])) >= 0.42:
                    robot.stop_motors()
                    robot.set_pwm_servos({1: -65}, 280)
                    s["grip_last"] = -65
                    s["grasp_stage"] = "descend"
                    s["grasp_stage_ts"] = now
                    s["grasp_step_ts"] = now + 0.34
                    s["grasp_msg"] = "张爪并闭环下探..."
                    robot.log("[IBVS抓取] Stage A 锁定完成 -> 张爪闭环下探")
                    return "grasp_descend"
                s["grasp_msg"] = "稳态锁定中..."
        return "grasp_align"

    if stage == "descend":
        tgt_s3 = float(s.get("grasp_s3", 68.0))
        tgt_s4 = float(s.get("grasp_s4", -48.0))
        if elapsed > 10.0:
            s["grasp_stage"] = "close"
            s["grasp_stage_ts"] = now
            return "grasp_close"
        if now < float(s.get("grasp_step_ts") or 0.0):
            return "grasp_descend"
        # 每步下探前先用 live YOLO 框微修水平误差（真正 Eye-in-Hand 闭环）
        if box is not None:
            err_x = float(box["cx"]) - iw * 0.5
            if abs(err_x) > 22.0 and now >= float(s.get("grasp_pulse_until") or 0.0):
                if use_s6:
                    d6 = max(-1.8, min(1.8, 0.015 * err_x))
                    s["pan"] = max(-85.0, min(85.0, s["pan"] + d6))
                    robot.set_pwm_servos({6: round(s["pan"], 1)}, 200)
                    s["grasp_step_ts"] = now + 0.24
                else:
                    _grasp_pulse(robot, 0.0, 1.0 if err_x > 0 else -1.0, 0.068, ch_spd, now)
                    s["grasp_step_ts"] = now + 0.34
                s["grasp_msg"] = f"下探纠偏 {err_x:+.0f}px"
                return "grasp_descend"
            if float(box["cy"]) >= 405.0 or int(box["area"]) >= 24000:
                s["grasp_stage"] = "close"
                s["grasp_stage_ts"] = now
                s["grasp_msg"] = "进入爪内盲区，闭合夹爪..."
                return "grasp_close"
        diff4 = tgt_s4 - float(s["elbow"])
        diff3 = tgt_s3 - float(s["tilt"])
        if abs(diff4) <= 2.5 and abs(diff3) <= 2.5:
            s["grasp_stage"] = "close"
            s["grasp_stage_ts"] = now
            s["grasp_msg"] = "抵达底位，闭合夹爪..."
            return "grasp_close"
        step4 = max(-3.8, min(3.8, diff4))
        step3 = max(-3.2, min(3.2, diff3))
        s["elbow"] = max(-86.0, min(15.0, float(s["elbow"]) + step4))
        s["tilt"] = max(28.0, min(86.0, float(s["tilt"]) + step3))
        robot.set_pwm_servos({3: round(s["tilt"], 1), 4: round(s["elbow"], 1)}, 220)
        s["grasp_step_ts"] = now + 0.24
        s["grasp_msg"] = f"下探 S3:{s['tilt']:.0f}° S4:{s['elbow']:.0f}°"
        return "grasp_descend"

    if stage == "close":
        if elapsed < 0.14:
            robot.stop_motors()
            return "grasp_close"
        if s.get("grip_last") != 4:
            robot.set_pwm_servos({1: 4}, 380)
            s["grip_last"] = 4
            s["grasp_msg"] = "闭合夹爪夹持..."
        if elapsed >= 0.72:
            robot.set_pwm_servos({3: 74, 4: -80}, 560)
            s["tilt"] = 74.0
            s["elbow"] = -80.0
            s["grasp_stage"] = "lift"
            s["grasp_stage_ts"] = now
            s["grasp_msg"] = "抬起机械臂..."
        return "grasp_close"

    if stage == "lift":
        if elapsed >= 0.85:
            s["grasp_stage"] = "verify"
            s["grasp_stage_ts"] = now
            s["grasp_seen_desk"] = 0
            s["grasp_msg"] = "视觉复检是否抓牢..."
        return "grasp_lift"

    if stage == "verify":
        if box is not None and (b_pose is None or float(b_pose["dist_cm"]) >= 13.0) and int(box["area"]) >= 2000:
            s["grasp_seen_desk"] = int(s.get("grasp_seen_desk") or 0) + 1
        if elapsed >= 0.65:
            if int(s.get("grasp_seen_desk") or 0) >= 2:
                if int(s.get("grasp_retry") or 0) < 2:
                    s["grasp_retry"] = int(s.get("grasp_retry") or 0) + 1
                    robot.set_pwm_servos({1: -65}, 260)
                    s["grip_last"] = -65
                    _grasp_pulse(robot, -1.0, 0.0, 0.20, ch_spd, now)
                    s["grasp_stage"] = "align"
                    s["grasp_stage_ts"] = now + 0.55
                    s["grasp_lock_ts"] = 0.0
                    s["grasp_msg"] = f"桌面仍有方块，自动重试 {s['grasp_retry']}/2"
                    robot.log(f"[IBVS抓取] 复检仍在桌面，自动重试 {s['grasp_retry']}/2")
                    return "grasp_retry"
                robot.set_pwm_servos({1: -20, 3: 74, 4: -80}, 450)
                s["grip_last"] = -20
                s["grasp_stage"] = "fail"
                s["grasp_msg"] = "重试 2 次未抓到，请在 02 手动舵机微调底位"
                robot.set_buzzer("custom", 1800, 260)
                robot.log(s["grasp_msg"])
                return "grasp_fail"
            s["grasp_stage"] = "done"
            s["grasp_msg"] = f"抓取成功 ✓（已持握 {gcol.upper()}）"
            robot.set_buzzer("custom", 2600, 120)
            robot.log(s["grasp_msg"])
            return "grasp_done"
        return "grasp_verify"

    return "grasp_" + stage


def _step_demo_align(robot, img, sensors, per_col, big, pose, d, ch_spd, p, now):
    """Phase 0: Mecanum align target dead-ahead + smoothly approach touchable distance (~13.8 cm)."""
    if int(-1 if s.get("act_step") is None else s["act_step"]) < 0:
        s["act_step"] = 0
        s["act_align_ts"] = now
        s["act_align_lock_ts"] = 0.0
        s["act_align_seen_ts"] = now
        s["act_last_dist"] = None
        s["act_last_yaw_dir"] = 0
        s["act_last_yaw_ts"] = 0.0
        s["act_last_vy_dir"] = 0
        s["act_last_vy_ts"] = 0.0
        s["act_ema_y"] = None
        # 若底座 ID6 之前有偏转，先回中保证机械臂正对车头方向
        if abs(float(s.get("pan") or 0.0)) > 2.5:
            s["pan"] = 0.0
            robot.set_pwm_servos({6: 0}, 320)
        robot.set_board_rgb(-1, 56, 189, 248)
    elapsed = now - float(s.get("act_align_ts") or now)
    iw, ih = (img.size if img is not None else (640, 480))
    tgt_dist = max(7.5, min(20.0, float(p.get("attempt_dist_cm", 10.8))))
    too_close_sonar = (1.0 < d < 7.5)
    if big is not None:
        s["act_align_seen_ts"] = now
    lost_dt = now - float(s.get("act_align_seen_ts") or now)

    # 计算距离：全色多块时取视野内最大单块估算单目距离
    dist_cm = float(pose["dist_cm"]) if (pose is not None and "dist_cm" in pose) else None
    if dist_cm is None and per_col:
        ref_b = max(per_col.values(), key=lambda b: b["area"])
        cur_sv = {"3": s["tilt"], "4": s["elbow"], "5": (sensors.get("servos") or {}).get("5", 66)}
        ref_pose = estimate_cube_pose(ref_b, img_w=iw, img_h=ih, servos=cur_sv)
        if ref_pose is not None:
            dist_cm = float(ref_pose["dist_cm"])
    if dist_cm is not None:
        s["act_last_dist"] = dist_cm
    last_d = s.get("act_last_dist")

    # 超时或丢失处理：只有在确实靠近方块（<=20.5cm 或超声近距）时才允许进入下探；远距绝不空夹！
    if elapsed >= 22.0 or (big is None and elapsed >= 1.2 and lost_dt >= 1.8):
        _cancel_act_pulse()
        robot.stop_motors()
        s["yaw_active"] = False
        near_enough = too_close_sonar or (last_d is not None and float(last_d) <= 20.5)
        if near_enough:
            s["act_grasp_y"] = max(11.5, min(15.5, round(float(last_d), 1))) if last_d is not None else 13.5
            s["act_phase"] = "try"
            s["act_ts"] = now
            s["act_step"] = -1
            s["act_msg"] = "已近距收尾 -> 下探试夹"
            robot.log(f"近距对准收尾 ({elapsed:.1f}s, dist={last_d}) -> 下探尝试夹一次")
            return "act_reach"
        # 仍在远处就超时/跟丢：放弃本次试夹，退回追踪继续寻回靠近
        s["act_stage"] = ""
        s["act_phase"] = ""
        s["act_lock_since"] = 0.0
        s["act_msg"] = ""
        robot.log(f"目标仍过远 ({last_d}cm) 或已丢失，取消空夹并退回追踪")
        return "hold"

    if big is None:
        if s.get("yaw_active") and now >= float(s.get("act_pulse_until") or 0.0):
            robot.stop_motors()
            s["yaw_active"] = False
        # 近距跟丢通常是方块贴底边滑出视野：先原地低头找回，避免马上丢失重扫
        if last_d is not None and float(last_d) <= 24.0 and (now - float(s.get("s3_last_ts") or 0.0)) >= 0.16:
            s["tilt"] = min(86.0, float(s["tilt"]) + 4.5)
            cmd_rec = {3: round(s["tilt"], 1)}
            if float(s["elbow"]) > -84.0:
                s["elbow"] = max(-86.0, float(s["elbow"]) - 4.0)
                cmd_rec[4] = round(s["elbow"], 1)
            s["s3_last_ts"] = now
            robot.set_pwm_servos(cmd_rec, 180)
            s["act_msg"] = "低头找回近距方块..."
        else:
            s["act_msg"] = "等待目标复现..."
        return "act_align"

    err_x = float(big["cx"]) - iw * 0.5
    # 延迟补偿云台跟锁：EMA 平滑 + 0.24s 节流 + 柔和增益 (kp=0.018, ±3.2°/步)，彻底消除 0.3s 视觉延迟引起的上下乱跳
    raw_cy = float(big["cy"])
    s["act_ema_y"] = raw_cy if s.get("act_ema_y") is None else (0.55 * raw_cy + 0.45 * float(s["act_ema_y"]))
    cy = float(s["act_ema_y"])
    err_y = cy - ih * 0.50
    if abs(err_y) > 24.0 and (now - float(s.get("s3_last_ts") or 0.0)) >= 0.24:
        d3 = max(-3.2, min(3.2, 0.018 * err_y))
        s["tilt"] = max(20.0, min(86.0, float(s["tilt"]) + d3))
        cmd_p = {3: round(s["tilt"], 1)}
        if err_y > 0 and s["tilt"] >= 70.0:
            new_e = max(-86.0, float(s["elbow"]) - min(2.2, max(0.8, abs(err_y) * 0.016)))
            if abs(new_e - float(s["elbow"])) >= 0.3:
                s["elbow"] = new_e
                cmd_p[4] = round(s["elbow"], 1)
        elif err_y < 0 and s["tilt"] <= 34.0:
            new_e = min(-25.0, float(s["elbow"]) + min(2.2, max(0.8, abs(err_y) * 0.016)))
            if abs(new_e - float(s["elbow"])) >= 0.3:
                s["elbow"] = new_e
                cmd_p[4] = round(s["elbow"], 1)
        s["s3_last_ts"] = now
        robot.set_pwm_servos(cmd_p, 210)

    if now < float(s.get("act_pulse_until") or 0.0):
        return "act_align"

    # 确保脉冲间隔外轮子处于停稳态，让摄像头每走一步都稳稳锁住方块
    if s.get("yaw_active"):
        robot.stop_motors()
        s["yaw_active"] = False

    # 摄像头垂直互锁：仅当方块真的贴近底边 (>78% 高度) 且云台还能压低时暂停前移，等云台拉回
    can_tilt_down = (float(s["tilt"]) < 84.5 or float(s["elbow"]) > -84.5)
    if cy > ih * 0.78 and can_tilt_down and dist_cm is not None and dist_cm > (tgt_dist + 2.0):
        s["act_align_lock_ts"] = 0.0
        s["act_msg"] = f"云台跟锁中 ({dist_cm:.0f}cm)"
        return "act_align"

    # 1. 方向优先（死区宽于单脉冲步幅防左右乒乓：远距 46px / 近距 38px，且含 0.55s 反向冷却）
    yaw_lim = 46.0 if (dist_cm is not None and dist_cm > 22.0) else 38.0
    if abs(err_x) > yaw_lim:
        ydir = 1 if err_x > 0 else -1
        if int(s.get("act_last_yaw_dir") or 0) == -ydir and (now - float(s.get("act_last_yaw_ts") or 0.0)) < 0.55:
            return "act_align"
        s["act_align_lock_ts"] = 0.0
        s["act_last_yaw_dir"] = ydir
        s["act_last_yaw_ts"] = now
        ps = min(0.088, max(0.064, 0.045 + 0.20 * abs(err_x) / 640.0))
        _act_pulse(robot, 0.0, float(ydir), ps, ch_spd, now)
        s["act_msg"] = f"麦轮对正 {err_x:+.0f}px"
        return "act_align"
    # 2. 步进锁定靠近（目标窗 [tgt_dist-2.4, tgt_dist+2.0] = 8.4..12.8cm，较此前再往前逼近 3~4cm！）
    if dist_cm is not None and dist_cm > (tgt_dist + 2.0) and not too_close_sonar:
        if int(s.get("act_last_vy_dir") or 0) == -1 and (now - float(s.get("act_last_vy_ts") or 0.0)) < 0.55:
            return "act_align"
        s["act_align_lock_ts"] = 0.0
        s["act_last_vy_dir"] = 1
        s["act_last_vy_ts"] = now
        if dist_cm > 30.0:
            ps = 0.16
        elif dist_cm > 20.0:
            ps = 0.12
        else:
            ps = 0.078
        _act_pulse(robot, 1.0, 0.0, ps, ch_spd, now)
        s["act_msg"] = f"步进锁近 {dist_cm:.1f}cm→{tgt_dist:.1f}cm"
        return "act_align"
    if dist_cm is not None and dist_cm < (tgt_dist - 2.4):
        if int(s.get("act_last_vy_dir") or 0) == 1 and (now - float(s.get("act_last_vy_ts") or 0.0)) < 0.55:
            return "act_align"
        s["act_align_lock_ts"] = 0.0
        s["act_last_vy_dir"] = -1
        s["act_last_vy_ts"] = now
        _act_pulse(robot, -1.0, 0.0, 0.072, ch_spd, now)
        s["act_msg"] = f"过近微退 {dist_cm:.1f}cm"
        return "act_align"
    # 3. ID 6 底座微调精对中（把爪尖中线对到 |err_x| <= 14px，约 ±0.3cm，彻底解决麦轮粗对不够正）
    if abs(err_x) > 14.0:
        cur_p6 = float(s.get("pan") or 0.0)
        step6 = max(-2.6, min(2.6, 0.045 * err_x))
        nxt_p6 = max(-14.0, min(14.0, cur_p6 + step6))
        if abs(nxt_p6 - cur_p6) >= 0.35:
            if (now - float(s.get("s6_last_ts") or 0.0)) >= 0.24:
                s["pan"] = nxt_p6
                s["s6_last_ts"] = now
                robot.set_pwm_servos({6: round(nxt_p6, 1)}, 200)
            s["act_align_lock_ts"] = 0.0
            s["act_msg"] = f"ID6 精对中 {err_x:+.0f}px ({nxt_p6:+.1f}°)"
            return "act_align"
    # 4. 方向与距离均已到位，稳态确认 0.35s（保留当前 ID 6 精对角度直接下探夹取）
    if float(s.get("act_align_lock_ts") or 0.0) <= 0.0:
        s["act_align_lock_ts"] = now
        s["act_msg"] = "正前方精对确认..."
    elif (now - float(s["act_align_lock_ts"])) >= 0.35:
        _cancel_act_pulse()
        robot.stop_motors()
        s["yaw_active"] = False
        s["act_grasp_y"] = max(11.5, min(15.5, round(dist_cm, 1))) if dist_cm is not None else 13.5
        s["act_phase"] = "try"
        s["act_ts"] = now
        s["act_step"] = -1
        s["act_msg"] = "下探尝试夹取..."
        d_txt = f"{dist_cm:.1f}cm" if dist_cm is not None else f"sonar {d:.1f}cm"
        robot.log(f"精对到位 (err_x={err_x:+.0f}px, S6={float(s.get('pan') or 0.0):+.1f}°, dist={d_txt}) -> 下探夹取")
        return "act_reach"
    return "act_align"


def _step_demo_try_grasp(robot, attempt_s5, p, now):
    """Phase 1: Move to standard probe pose -> descend to standard grasp pose -> pinch (honors manual presets)."""
    dt = now - float(s.get("act_ts") or now)
    st = int(-1 if s.get("act_step") is None else s["act_step"])
    p_s3 = max(-45, min(88, int(p.get("probe_s3", 34))))
    p_s4 = max(-88, min(45, int(p.get("probe_s4", -36))))
    p_s5 = max(-88, min(76, int(p.get("probe_s5", p.get("s5_hover_deg", -18)))))
    g_s3 = max(-45, min(88, int(p.get("grasp_s3", 38))))
    g_s4 = max(-88, min(45, int(p.get("grasp_s4", -10))))
    g_s5 = max(-88, min(76, int(p.get("grasp_s5", p.get("s5_down_deg", -72)))))
    lift_s5 = max(-70, min(76, int(p.get("s5_lift_deg", min(70, p_s5 + 12)))))
    if attempt_s5:
        # 联动 ID5：先张大夹爪摆到「正常探测位」-> 保持张爪压低到「下探夹取位」(默认 ID5=-80°) -> 紧闭夹持 -> 抬起并全程不松爪
        if dt < 0.78:
            if st < 0:
                s["act_step"] = 0
                robot.stop_motors()
                s["yaw_active"] = False
                robot.set_pwm_servos({1: -68, 3: p_s3, 4: p_s4, 5: p_s5}, 560)
                s["grip_last"], s["tilt"], s["elbow"] = -68, float(p_s3), float(p_s4)
                s["act_msg"] = f"张爪至探测位 (S3:{p_s3} S4:{p_s4} S5:{p_s5})"
                robot.set_board_rgb(-1, 245, 158, 11)
            return "act_reach"
        if dt < 1.62:
            if st < 1:
                s["act_step"] = 1
                robot.set_pwm_servos({1: -68, 3: g_s3, 4: g_s4, 5: g_s5}, 680)
                s["grip_last"], s["tilt"], s["elbow"] = -68, float(g_s3), float(g_s4)
                s["act_msg"] = f"张爪下探夹取位 (S3:{g_s3} S4:{g_s4} S5:{g_s5})"
            return "act_reach"
        if dt < 2.28:
            if st < 2:
                s["act_step"] = 2
                robot.set_pwm_servos({1: 4}, 400)
                s["grip_last"] = 4
                s["act_msg"] = "紧闭夹爪夹住方块"
                robot.set_board_rgb(-1, 0, 229, 255)
                robot.log(f"[ID5真抓] 张爪下探({g_s3},{g_s4},{g_s5})→闭爪夹持")
            return "act_pinch"
        if dt < 3.10:
            if st < 3:
                s["act_step"] = 3
                robot.set_pwm_servos({3: p_s3, 4: p_s4, 5: lift_s5}, 680)
                s["tilt"], s["elbow"] = float(p_s3), float(p_s4)
                s["act_msg"] = f"持握抬起 (ID5:{lift_s5}°)"
                robot.set_board_rgb(-1, 168, 85, 247)
            return "act_pinch"
        s["act_phase"] = "celeb"
        s["act_ts"] = now
        s["act_step"] = -1
        s["act_msg"] = ""
        return "act_salute"

    # 不动 ID5（安全模式）：使用「下探夹取位」的腕肘角度（S3/S4）张爪下探尝试夹一次
    mid_s3 = round((float(s.get("tilt") or p_s3) + float(g_s3)) * 0.5, 1)
    mid_s4 = round((float(s.get("elbow") or p_s4) + float(g_s4)) * 0.5, 1)
    if dt < 0.60:
        if st < 0:
            s["act_step"] = 0
            robot.stop_motors()
            s["yaw_active"] = False
            robot.set_pwm_servos({1: -68, 3: mid_s3, 4: mid_s4}, 480)
            s["grip_last"], s["tilt"], s["elbow"] = -68, mid_s3, mid_s4
            s["act_msg"] = f"张爪下探中 (S3:{mid_s3:.0f} S4:{mid_s4:.0f})"
            robot.set_board_rgb(-1, 245, 158, 11)
        return "act_reach"
    if dt < 1.15:
        if st < 1:
            s["act_step"] = 1
            robot.set_pwm_servos({1: -68, 3: g_s3, 4: g_s4}, 420)
            s["grip_last"], s["tilt"], s["elbow"] = -68, float(g_s3), float(g_s4)
            s["act_msg"] = f"张爪下探夹取位 (S3:{g_s3} S4:{g_s4})"
        return "act_reach"
    if dt < 1.75:
        if st < 2:
            s["act_step"] = 2
            robot.set_pwm_servos({1: 4}, 320)
            s["grip_last"] = 4
            s["act_msg"] = "闭合夹爪尝试夹取"
            robot.set_board_rgb(-1, 0, 229, 255)
            robot.log(f"到达下探夹取位 (S3:{g_s3} S4:{g_s4})，尝试合爪一次（不动 ID5）")
        return "act_pinch"
    if dt < 2.32:
        if st < 3:
            s["act_step"] = 3
            robot.set_pwm_servos({3: p_s3, 4: p_s4}, 460)
            s["tilt"], s["elbow"] = float(p_s3), float(p_s4)
            s["act_msg"] = "试提回正常探测位"
            robot.set_board_rgb(-1, 168, 85, 247)
        return "act_pinch"
    if dt < 2.62:
        if st < 4:
            s["act_step"] = 4
            robot.set_pwm_servos({1: -48}, 220)
            s["grip_last"] = -48
        return "act_pinch"
    s["act_phase"] = "celeb"
    s["act_ts"] = now
    s["act_step"] = -1
    s["act_msg"] = ""
    return "act_salute"


def _step_demo_action(robot, frame, img, sensors, per_col, big, pose, d, use_s6, act_song_id, attempt_s5, ch_spd, p, now):
    """Align & attempt-grasp -> raise arm UP -> clip twice -> restore -> 3-turn optical-flow spin -> wheel music."""
    phase = s.get("act_phase") or "align"
    if phase == "align":
        return _step_demo_align(robot, img, sensors, per_col, big, pose, d, ch_spd, p, now)
    if phase == "try":
        return _step_demo_try_grasp(robot, attempt_s5, p, now)
    dt = now - float(s.get("act_ts") or now)
    st = int(-1 if s.get("act_step") is None else s["act_step"])
    # 0.00-0.55s: 停轮 + 庆祝上伸姿态（ID3:15°, ID4:-15°, 联动ID5时 ID5:0° 且保持 ID1 紧闭持握方块！）
    if dt < 0.55:
        if st < 0:
            s["act_step"] = 0
            robot.stop_motors()
            s["yaw_active"] = False
            if attempt_s5:
                robot.set_pwm_servos({3: 15, 4: -15, 5: 0, 6: 6}, 500)
                s["tilt"], s["elbow"], s["pan"] = 15.0, -15.0, 6.0
            else:
                robot.set_pwm_servos({3: 15, 4: -15, 1: -48}, 480)
                s["tilt"], s["elbow"], s["grip_last"] = 15.0, -15.0, -48
            rgb = s.get("act_rgb") or (34, 197, 94)
            robot.set_board_rgb(-1, int(rgb[0]), int(rgb[1]), int(rgb[2]))
        return "act_salute"
    # 0.55-1.60s: 统一在庆祝高位干脆开闭夹爪两下（开->闭->开->闭，不再点头）
    if dt < 0.82:
        if st < 1:
            s["act_step"] = 1
            robot.set_pwm_servos({1: -58}, 180)
            s["grip_last"] = -58
            robot.set_board_rgb(-1, 0, 229, 255)
        return "act_wave"
    if dt < 1.08:
        if st < 2:
            s["act_step"] = 2
            robot.set_pwm_servos({1: 2}, 180)
            s["grip_last"] = 2
            robot.set_board_rgb(-1, 236, 72, 153)
        return "act_wave"
    if dt < 1.34:
        if st < 3:
            s["act_step"] = 3
            robot.set_pwm_servos({1: -58}, 180)
            s["grip_last"] = -58
            robot.set_board_rgb(-1, 245, 158, 11)
        return "act_wave"
    if dt < 1.60:
        if st < 4:
            s["act_step"] = 4
            robot.set_pwm_servos({1: 2}, 180)
            s["grip_last"] = 2
            robot.set_board_rgb(-1, 59, 130, 246)
        return "act_wave"
    # 1.60-2.18s: 恢复到「正常探测位」并将 ID6 回中（attempt_s5 模式下不覆盖 ID1 保持夹紧方块）
    if dt < 2.18:
        if st < 5:
            s["act_step"] = 5
            p_s3 = max(-45, min(88, int(p.get("probe_s3", 34))))
            p_s4 = max(-88, min(45, int(p.get("probe_s4", -36))))
            p_s5 = max(-88, min(76, int(p.get("probe_s5", -18))))
            orig = dict(s.get("act_orig_pose") or {3: float(p_s3), 4: float(p_s4), 1: -2})
            orig[3] = float(p_s3)
            orig[4] = float(p_s4)
            orig[6] = 0.0
            if attempt_s5:
                orig.pop(1, None)
                orig[5] = p_s5
            robot.set_pwm_servos(orig, 480)
            s["tilt"] = float(orig.get(3, p_s3))
            s["elbow"] = float(orig.get(4, p_s4))
            s["pan"] = 0.0
            if 1 in orig:
                s["grip_last"] = int(orig[1])
            robot.set_board_rgb(-1, 34, 197, 94)
        return "act_restore"
    # 阶段 6: 光流闭环原地转 3 圈（目标 1080°，上限超时 28.0s 防止纯白墙死循环）
    if st < 7:
        spin_spd = min(76, max(70, int(ch_spd) + 8))
        target_deg = float(p.get("spin_target_deg", 1080.0))
        yaw_gain = float(p.get("spin_yaw_gain", 1.0))
        if st < 6:
            s["act_step"] = 6
            s["act_spin_ts"] = now
            s["act_timer_logged"] = False
            trk = OpticalFlowYawTracker(target_deg=target_deg, spin_dir=1.0, yaw_gain=yaw_gain)
            s["act_yaw"] = trk
            s["act_spin_stat"] = trk.update(frame, now)
            robot.set_velocity(0.0, 0.0, 1.0, spin_spd)
            s["yaw_active"] = True
            robot.set_board_rgb(-1, 0, 229, 255)
            robot.log(f"开始光流闭环转 3 圈（目标 {target_deg:.0f}°, spd={spin_spd}, gain={yaw_gain:.2f}）")
            return "act_spin"
        trk = s.get("act_yaw")
        st_y = trk.update(frame, now) if trk is not None else {"cum_deg": 0.0, "target_deg": target_deg, "turns": 0.0, "done": True, "vis_ratio": 0.0, "omega_dps": 0.0}
        s["act_spin_stat"] = st_y
        if st_y.get("timer_mode") and not s.get("act_timer_logged"):
            s["act_timer_logged"] = True
            robot.log(f"[光流] 画面特征不足 ({st_y.get('timer_reason')})，已自动切换计时器模式（均速 {st_y.get('omega_dps', 66):.0f}°/s）")
        spin_dt = now - float(s.get("act_spin_ts") or now)
        if st_y.get("done") or spin_dt >= 28.0:
            robot.stop_motors()
            s["yaw_active"] = False
            s["act_step"] = 7
            s["act_spin_done_ts"] = now
            tag = "计时器达标" if st_y.get("timer_mode") else ("回环锁正" if st_y.get("loop_snapped") else ("达标" if st_y.get("done") else "超时收尾"))
            robot.log(
                f"光流转圈{tag}：{st_y.get('cum_deg', 0):.0f}° ({st_y.get('turns', 0):.2f}圈, "
                f"回环{st_y.get('laps_closed', 0)}/3, gain={float(st_y.get('yaw_gain', 1.0)):.2f}, "
                f"视觉帧占比 {int(round(float(st_y.get('vis_ratio', 0.0)) * 100))}%, "
                f"均速 {st_y.get('omega_dps', 0):.0f}°/s, 用时 {spin_dt:.1f}s)"
            )
            return "act_music" if act_song_id > 0 else "act_done"
        robot.set_velocity(0.0, 0.0, 1.0, spin_spd)
        s["yaw_active"] = True
        if int(spin_dt * 4) % 2 == 0:
            robot.set_board_rgb(-1, 0, 229, 255)
        else:
            robot.set_board_rgb(-1, 245, 158, 11)
        return "act_spin"
    # 阶段 7: 停轮静置 0.25s 后播放轮子庆祝音乐（无竞争 I2C 写电机）
    after_spin = now - float(s.get("act_spin_done_ts") or now)
    if act_song_id > 0:
        if not s.get("act_music_started"):
            if after_spin < 0.25:
                return "act_music"
            s["act_music_started"] = True
            s["act_music_done_logged"] = False
            try:
                _ensure_act_synth(robot).play(act_song_id, loop=False)
                sn = (MOTOR_SONGS.get(act_song_id) or {}).get("name", str(act_song_id))
                robot.log(f"播放轮子庆祝音乐：{sn}")
            except Exception as exc:
                robot.log(f"轮子音乐启动失败：{exc}", level="warn")
                s["act_stage"] = "done"
                return "act_done"
            return "act_music"
        sy = s.get("act_synth")
        if sy is not None and sy.status().get("playing"):
            return "act_music"
        if after_spin < 0.65:
            return "act_music"
        if not s.get("act_music_done_logged"):
            s["act_music_done_logged"] = True
            err = sy.status().get("error") if sy is not None else ""
            if err:
                robot.log(f"轮子音乐结束（异常: {err}）", level="warn")
            else:
                robot.log("轮子庆祝音乐播完")
    if st < 8:
        s["act_step"] = 8
        s["act_stage"] = "done"
        s["act_lost_since"] = 0.0
        robot.set_board_rgb(-1, 34, 197, 94)
        robot.log("庆祝动作完成，移开目标 2s 后自动重置")
    return "act_done"


def teardown(robot):
    _stop_act_synth()
    _cancel_act_pulse()
    ev = s.get("buzz_stop")
    if ev is not None:
        ev.set()
    gt = s.get("grip_timer")
    if gt is not None:
        gt.cancel()
    grt = s.get("grasp_timer")
    if grt is not None:
        grt.cancel()
    ptm = s.get("yaw_pulse_timer")
    if ptm is not None:
        ptm.cancel()
    s["yaw_pulse_busy"] = False
    s["yaw_active"] = False
    s["grasp_stage"] = ""
    s["act_stage"] = ""
    s["act_phase"] = ""
    s["act_msg"] = ""
    s["act_yaw"] = None
    s["act_spin_stat"] = {}
    s["avoid_stage"] = ""
    robot.set_buzzer("off", 2200, 30)
    robot.stop_motors()
    if s.get("vision_only", False):
        robot.set_sonar_rgb(0, 0, 0)
        robot.set_board_rgb(-1, 0, 0, 0)
    else:
        robot.set_pwm_servos(s.get("obs") or _obs_pose({}), 500)
        robot.set_sonar_rgb(0, 180, 255)
        robot.set_board_rgb(-1, 0, 180, 255)
