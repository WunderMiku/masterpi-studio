"""Visual optical-flow yaw odometry for MasterPi spin-in-place control.

Estimates cumulative yaw angle (degrees) directly from consecutive RGB frames
using OpenCV sparse Lucas-Kanade flow (primary) with Hann-windowed phase
correlation (fallback) and calibrated angular-rate holdover on blank walls.

Compatible with Python 3.7+ and OpenCV 4.1+.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Optional, Tuple

try:
    import cv2
    import numpy as np
except Exception:  # pragma: no cover - graceful fallback when cv2 missing
    cv2 = None  # type: ignore
    np = None  # type: ignore


def _to_small_gray_roi(
    frame: Any,
    target_w: int = 160,
    target_h: int = 120,
    roi_top_frac: float = 0.02,
    roi_bot_frac: float = 0.56,
) -> Tuple[Optional[Any], float]:
    """Convert PIL Image or BGR ndarray into a downsampled grayscale upper ROI.

    Using the upper ROI minimizes near-field floor parallax from the camera's
    offset ahead of the chassis rotation axis.
    Returns (gray_roi, scaled_fx_px).
    """
    if frame is None or cv2 is None or np is None:
        return None, 145.0
    if hasattr(frame, "size") and not hasattr(frame, "shape"):
        # PIL Image (RGB)
        orig_w = float(frame.size[0])
        arr = np.asarray(frame)
        if arr.ndim == 3 and arr.shape[2] >= 3:
            gray_full = cv2.cvtColor(arr[:, :, :3], cv2.COLOR_RGB2GRAY)
        else:
            gray_full = arr
    elif hasattr(frame, "shape"):
        orig_w = float(frame.shape[1])
        if frame.ndim == 3 and frame.shape[2] >= 3:
            gray_full = cv2.cvtColor(frame[:, :, :3], cv2.COLOR_BGR2GRAY)
        else:
            gray_full = frame
    else:
        return None, 145.0
    small = cv2.resize(gray_full, (target_w, target_h), interpolation=cv2.INTER_AREA)
    y0 = max(0, int(round(target_h * roi_top_frac)))
    y1 = min(target_h, max(y0 + 24, int(round(target_h * roi_bot_frac))))
    roi = small[y0:y1, :]
    fx_small = 580.0 * (float(target_w) / max(1.0, orig_w))
    return roi, fx_small


def _roi_texture_score(roi: Any) -> Tuple[float, float]:
    """Return (mean_abs_dx_gradient, intensity_std) for featureless-surface detection."""
    if roi is None or np is None:
        return 0.0, 0.0
    arr = roi.astype(np.float32)
    gx = float(np.mean(np.abs(arr[:, 1:] - arr[:, :-1]))) if arr.shape[1] > 1 else 0.0
    sd = float(np.std(arr))
    return gx, sd


class OpticalFlowYawTracker:
    """Tracks cumulative yaw rotation in degrees while spinning in place."""

    def __init__(
        self,
        target_deg: float = 1080.0,
        spin_dir: float = 1.0,
        yaw_gain: float = 1.0,
        init_omega_dps: float = 66.0,
    ) -> None:
        self.target_deg = float(target_deg)
        self.spin_dir = 1.0 if spin_dir >= 0 else -1.0
        self.yaw_gain = max(0.5, min(2.0, float(yaw_gain)))
        self.cum_deg = 0.0
        self.omega_dps = float(init_omega_dps)
        self._prev_roi: Optional[Any] = None
        self._ref_roi: Optional[Any] = None
        self._prev_ts: Optional[float] = None
        self._hann: Optional[Any] = None
        self.last_method = ""
        self.last_conf = 0.0
        self.last_tex = 0.0
        self.frames = 0
        self.vis_frames = 0
        self.lk_frames = 0
        self.phase_frames = 0
        self.ema_frames = 0
        self.timer_frames = 0
        self.bad_streak = 0
        self.timer_mode = False
        self.timer_reason = ""
        self.laps_closed = 0
        self.last_lap_deg = 0.0
        self.loop_snapped = False
        self.last_ref_resp = 0.0
        self.target_laps = max(1, int(round(self.target_deg / 360.0)))

    def reset(self, spin_dir: float = 1.0, target_deg: float = 1080.0, yaw_gain: float = 1.0) -> None:
        self.target_deg = float(target_deg)
        self.spin_dir = 1.0 if spin_dir >= 0 else -1.0
        self.yaw_gain = max(0.5, min(2.0, float(yaw_gain)))
        self.cum_deg = 0.0
        self._prev_roi = None
        self._ref_roi = None
        self._prev_ts = None
        self.last_method = ""
        self.last_conf = 0.0
        self.last_tex = 0.0
        self.frames = 0
        self.vis_frames = 0
        self.lk_frames = 0
        self.phase_frames = 0
        self.ema_frames = 0
        self.timer_frames = 0
        self.bad_streak = 0
        self.timer_mode = False
        self.timer_reason = ""
        self.laps_closed = 0
        self.last_lap_deg = 0.0
        self.loop_snapped = False
        self.last_ref_resp = 0.0
        self.target_laps = max(1, int(round(self.target_deg / 360.0)))

    def _estimate_dx_lk(self, prev_roi: Any, cur_roi: Any) -> Tuple[Optional[float], float]:
        pts = cv2.goodFeaturesToTrack(
            prev_roi,
            maxCorners=64,
            qualityLevel=0.04,
            minDistance=7,
            blockSize=5,
        )
        if pts is None or len(pts) < 6:
            return None, 0.0
        nxt, st, err = cv2.calcOpticalFlowPyrLK(
            prev_roi,
            cur_roi,
            pts,
            None,
            winSize=(17, 17),
            maxLevel=3,
            criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 12, 0.05),
        )
        if nxt is None or st is None:
            return None, 0.0
        # Forward-backward check rejects aliased / occluded corner matches
        back, st_b, _ = cv2.calcOpticalFlowPyrLK(
            cur_roi,
            prev_roi,
            nxt,
            None,
            winSize=(17, 17),
            maxLevel=3,
            criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 12, 0.05),
        )
        if back is None or st_b is None:
            return None, 0.0
        fb_err = np.linalg.norm(pts.reshape(-1, 2) - back.reshape(-1, 2), axis=1)
        ok = (st.reshape(-1) == 1) & (st_b.reshape(-1) == 1) & (fb_err < 2.2)
        if err is not None:
            ok = ok & (err.reshape(-1) < 28.0)
        if int(np.count_nonzero(ok)) < 5:
            return None, 0.0
        dxs = nxt[ok, 0, 0] - pts[ok, 0, 0]
        dys = nxt[ok, 0, 1] - pts[ok, 0, 1]
        # Reject strong non-horizontal outliers (moving foreground / vertical bounce)
        med_dx = float(np.median(dxs))
        mad_dx = float(np.median(np.abs(dxs - med_dx)))
        inliers = (np.abs(dxs - med_dx) <= max(4.5, 2.8 * mad_dx)) & (np.abs(dys) <= max(8.0, abs(med_dx) * 0.8 + 4.0))
        cnt = int(np.count_nonzero(inliers))
        if cnt < 5:
            return None, 0.0
        dx = float(np.median(dxs[inliers]))
        conf = min(1.0, float(cnt) / 24.0)
        return dx, conf

    def _estimate_dx_phase(self, prev_roi: Any, cur_roi: Any) -> Tuple[Optional[float], float]:
        h, w = prev_roi.shape[:2]
        if self._hann is None or self._hann.shape != (h, w):
            self._hann = cv2.createHanningWindow((w, h), cv2.CV_32F)
        prev_f = prev_roi.astype(np.float32)
        cur_f = cur_roi.astype(np.float32)
        shift, resp = cv2.phaseCorrelate(prev_f, cur_f, self._hann)
        if float(resp) < 0.12 or not math.isfinite(float(shift[0])):
            return None, 0.0
        if abs(float(shift[1])) > max(10.0, abs(float(shift[0])) * 1.1 + 6.0):
            return None, 0.0
        return float(shift[0]), max(0.0, min(1.0, float(resp)))

    def _check_loop_closure(self, cur_roi: Any) -> Tuple[bool, float, float]:
        """Match current upper ROI against initial 0-deg reference frame."""
        ref = self._ref_roi
        if ref is None or ref.shape != cur_roi.shape:
            return False, 999.0, 0.0
        h, w = ref.shape[:2]
        if self._hann is None or self._hann.shape != (h, w):
            self._hann = cv2.createHanningWindow((w, h), cv2.CV_32F)
        ref_f = ref.astype(np.float32)
        cur_f = cur_roi.astype(np.float32)
        shift, resp = cv2.phaseCorrelate(ref_f, cur_f, self._hann)
        dx, dy = float(shift[0]), float(shift[1])
        resp_f = float(resp)
        self.last_ref_resp = resp_f
        if resp_f < 0.28 or not math.isfinite(dx) or abs(dx) > 13.0 or abs(dy) > 12.0:
            return False, dx, resp_f
        # Normalized zero-mean correlation on overlapping region prevents blank-wall false hits
        ix = int(round(dx))
        if ix >= 0:
            a = ref_f[:, : w - ix] if ix > 0 else ref_f
            b = cur_f[:, ix:] if ix > 0 else cur_f
        else:
            k = -ix
            a = ref_f[:, k:]
            b = cur_f[:, : w - k]
        if a.shape[1] < w // 2:
            return False, dx, resp_f
        a_z = a - float(np.mean(a))
        b_z = b - float(np.mean(b))
        denom = float(np.linalg.norm(a_z) * np.linalg.norm(b_z))
        if denom < 1e-3:
            return False, dx, resp_f
        ncc = float(np.sum(a_z * b_z)) / denom
        self.last_ref_resp = max(resp_f, ncc)
        return (ncc >= 0.50), dx, ncc

    def _apply_loop_closure(self, roi: Any) -> None:
        if self.loop_snapped or self._ref_roi is None:
            return
        lap_elapsed = self.cum_deg - self.last_lap_deg
        if lap_elapsed < 235.0:
            return
        matched, _dx, _ncc = self._check_loop_closure(roi)
        if not matched:
            return
        if self.cum_deg < self.target_deg - 125.0:
            next_lap = self.laps_closed + 1
            scale = 360.0 / max(235.0, lap_elapsed)
            new_gain = max(0.65, min(1.45, 0.65 * (self.yaw_gain * scale) + 0.35 * self.yaw_gain))
            self.yaw_gain = new_gain
            self.laps_closed = min(self.target_laps - 1, next_lap)
            self.cum_deg = float(self.laps_closed) * 360.0
            self.last_lap_deg = self.cum_deg
            self.last_method = "loop"
        else:
            self.laps_closed = self.target_laps
            self.cum_deg = float(self.target_laps) * 360.0
            self.last_lap_deg = self.cum_deg
            self.loop_snapped = True
            self.last_method = "loop"

    def update(self, frame: Any, now: float) -> Dict[str, Any]:
        """Process one camera frame and return updated yaw odometry status."""
        if self._prev_ts is None:
            dt = 0.0
        else:
            dt = max(0.0, min(0.35, float(now) - self._prev_ts))
        self._prev_ts = float(now)

        # Already switched to timer fallback (featureless floor / stalled optical flow)
        if self.timer_mode:
            if dt > 0.0:
                self.cum_deg += self.omega_dps * dt
                self.timer_frames += 1
                self.frames += 1
            self.last_method = "timer"
            self.last_conf = 0.0
            return self.status()

        roi, fx_small = _to_small_gray_roi(frame)
        if roi is None:
            # OpenCV unavailable: switch directly to calibrated timer mode
            self.timer_mode = True
            self.timer_reason = "no_cv2"
            if dt > 0.0:
                self.cum_deg += self.omega_dps * dt
                self.timer_frames += 1
                self.frames += 1
            self.last_method = "timer"
            self.last_conf = 0.0
            return self.status()

        gx, sd = _roi_texture_score(roi)
        self.last_tex = round(gx, 2)
        low_tex = (gx < 3.2) or (sd < 11.0)

        if self._prev_roi is None:
            self._prev_roi = roi
            self._ref_roi = None if low_tex else roi.copy()
            self.last_method = "init"
            self.last_conf = 0.0
            if low_tex:
                self.bad_streak = 1
            return self.status()

        self.frames += 1
        dx: Optional[float] = None
        conf = 0.0
        method = "phase"
        if not low_tex:
            # Global Hann-windowed phase correlation first: resilient to motion blur & large yaw jumps
            dx, conf = self._estimate_dx_phase(self._prev_roi, roi)
            if dx is None:
                dx, conf = self._estimate_dx_lk(self._prev_roi, roi)
                method = "lk"
        self._prev_roi = roi

        if dx is not None and dt > 0.005:
            # Clockwise spin (+1) shifts world features leftward (dx < 0)
            signed_dx = -self.spin_dir * float(dx)
            dpsi = math.degrees(math.atan2(signed_dx, fx_small)) * self.yaw_gain
            inst_dps = (max(0.0, dpsi) / max(0.02, dt)) if dpsi > 0.0 else 0.0
            # Reject vignette/fixed-pattern zero-shift lock while chassis is actively spinning
            stalled_flow = (dt >= 0.04 and inst_dps < 16.0)
            if (not stalled_flow) and (-4.0 <= dpsi <= 42.0):
                eff_dpsi = max(0.0, dpsi)
                if gx >= 4.2 and 38.0 <= inst_dps <= 160.0 and conf >= 0.22:
                    self.omega_dps = 0.22 * inst_dps + 0.78 * self.omega_dps
                self.cum_deg += eff_dpsi
                self.vis_frames += 1
                self.bad_streak = 0
                if method == "lk":
                    self.lk_frames += 1
                else:
                    self.phase_frames += 1
                self.last_method = method
                self.last_conf = round(conf, 2)
                if gx >= 3.5:
                    self._apply_loop_closure(roi)
                return self.status()

        # Featureless surface or stalled optical flow: hold over & switch to timer if persistent
        self.bad_streak += 1
        if dt > 0.0:
            self.cum_deg += self.omega_dps * dt
            self.ema_frames += 1
        vis_ratio_now = (float(self.vis_frames) / float(self.frames)) if self.frames > 0 else 0.0
        if self.bad_streak >= 4 or (self.frames >= 10 and vis_ratio_now < 0.50):
            self.timer_mode = True
            self.timer_reason = "low_texture" if low_tex else "stalled_flow"
            self.last_method = "timer"
            self.last_conf = 0.0
            return self.status()
        self.last_method = "ema"
        self.last_conf = 0.0
        if not low_tex and gx >= 3.5:
            self._apply_loop_closure(roi)
        return self.status()

    def status(self) -> Dict[str, Any]:
        vis_ratio = (float(self.vis_frames) / float(self.frames)) if self.frames > 0 else 0.0
        if self.timer_mode:
            done = bool(self.cum_deg >= self.target_deg)
        else:
            done = bool(self.loop_snapped or self.cum_deg >= self.target_deg + 45.0)
        return {
            "cum_deg": round(self.cum_deg, 1),
            "target_deg": round(self.target_deg, 1),
            "turns": round(self.cum_deg / 360.0, 2),
            "done": done,
            "method": self.last_method,
            "conf": round(self.last_conf, 2),
            "tex": round(self.last_tex, 2),
            "omega_dps": round(self.omega_dps, 1),
            "vis_ratio": round(vis_ratio, 2),
            "timer_mode": self.timer_mode,
            "timer_reason": self.timer_reason,
            "laps_closed": self.laps_closed,
            "loop_snapped": self.loop_snapped,
            "yaw_gain": round(self.yaw_gain, 3),
            "lk_frames": self.lk_frames,
            "phase_frames": self.phase_frames,
            "ema_frames": self.ema_frames,
            "timer_frames": self.timer_frames,
        }
