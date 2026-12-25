#!/usr/bin/env python3
"""
High-Craft 1080p Side-by-Side Tracking Algorithm Comparison Video Builder
Compares: YOLO11n + ByteTrack  vs  YOLOv8n + KCF
Scenarios: Static Landing Platform + Circular Moving Platform (0.5 m/s, R=2.2 m)

Focuses on direct visual side-by-side comparison & algorithmic root-cause analysis:
  - Real 3D Gazebo overview + Real downward camera tracking HUD (side-by-side)
  - Synchronized real-time horizontal error e_xy(t) & inference latency infer_ms(t) curves
  - Broadcast Chinese Neural TTS voiceover + crisp burned-in YaHei subtitles + .srt file
"""
import json
import math
import subprocess
import time
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------
W, H = 1920, 1080
FPS = 25

HOME = Path.home()
WORK_DIR = HOME / "PX4_SITL_uav" / "video_work"
CMP_DIR = WORK_DIR / "tracker_cmp"
AUDIO_DIR = CMP_DIR / "audio"
RUNS_DIR = HOME / "PX4_SITL_uav" / "results" / "runs"
WIN_DIR = Path("/mnt/c/aaa基于 PX4 SITL 的无人机视觉目标跟踪与自主降落仿真")
FIG_DIR = WIN_DIR / "实验数据与图表"

FONT_BOLD = "/mnt/c/Windows/Fonts/msyhbd.ttc"
FONT_REG = "/mnt/c/Windows/Fonts/msyh.ttc"

OUT_NAME = "跟踪算法效果对比-YOLO11n_ByteTrack_vs_YOLOv8n_KCF"
OUT_VIDEO_SILENT = CMP_DIR / f"{OUT_NAME}_silent.mp4"
OUT_AUDIO_MASTER = CMP_DIR / f"{OUT_NAME}_audio.m4a"
OUT_VIDEO_FINAL = CMP_DIR / f"{OUT_NAME}.mp4"
OUT_SRT = CMP_DIR / f"{OUT_NAME}.srt"

# Theme palette (RGB for PIL)
BG_DARK_RGB = (11, 19, 32)
CARD_BG_RGB = (18, 30, 49)
BORDER_RGB = (44, 70, 106)
CYAN_RGB = (56, 212, 248)        # YOLO11n + ByteTrack
EMERALD_RGB = (46, 213, 138)     # YOLOv8n + KCF
AMBER_RGB = (250, 190, 56)       # +fine / highlights
CORAL_RGB = (248, 102, 102)      # Warnings / 50ms ceiling
TEXT_MAIN_RGB = (242, 247, 255)
TEXT_MUTED_RGB = (160, 182, 212)

_FONT_CACHE = {}


def get_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    key = (size, bold)
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)
    return _FONT_CACHE[key]


def bgr_to_pil(img_bgr: np.ndarray) -> Image.Image:
    return Image.fromarray(cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB))


def pil_to_bgr(img_pil: Image.Image) -> np.ndarray:
    return cv2.cvtColor(np.array(img_pil), cv2.COLOR_RGB2BGR)


def rounded_rect(draw: ImageDraw.ImageDraw, xy, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def fit_image_in_box(img_bgr: np.ndarray, box_w: int, box_h: int, bg_rgb=(12, 20, 34), pad=0, zoom=1.0):
    ih, iw = img_bgr.shape[:2]
    avail_w = box_w - 2 * pad
    avail_h = box_h - 2 * pad
    scale = min(avail_w / iw, avail_h / ih) * zoom
    nw, nh = max(1, int(iw * scale)), max(1, int(ih * scale))
    resized = cv2.resize(img_bgr, (nw, nh), interpolation=cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC)
    canvas = np.full((box_h, box_w, 3), (bg_rgb[2], bg_rgb[1], bg_rgb[0]), dtype=np.uint8)
    sx = max(0, (nw - avail_w) // 2)
    sy = max(0, (nh - avail_h) // 2)
    cw = min(nw, avail_w)
    ch = min(nh, avail_h)
    crop = resized[sy:sy + ch, sx:sx + cw]
    dx = (box_w - cw) // 2
    dy = (box_h - ch) // 2
    canvas[dy:dy + ch, dx:dx + cw] = crop
    return canvas


def cover_image_in_box(img_bgr: np.ndarray, box_w: int, box_h: int):
    """Aspect-preserving center crop to fill box cleanly."""
    ih, iw = img_bgr.shape[:2]
    scale = max(box_w / iw, box_h / ih)
    nw, nh = max(box_w, int(round(iw * scale))), max(box_h, int(round(ih * scale)))
    resized = cv2.resize(img_bgr, (nw, nh), interpolation=cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC)
    sx = (nw - box_w) // 2
    sy = (nh - box_h) // 2
    return resized[sy:sy + box_h, sx:sx + box_w]


# ---------------------------------------------------------------------------
# 3D -> 2D Camera Projection for demo_overview_cam
# ---------------------------------------------------------------------------
class DemoCameraProj:
    def __init__(self):
        self.w, self.h = 1280, 720
        hfov = 1.28
        self.fx = (self.w / 2.0) / math.tan(hfov / 2.0)
        self.fy = self.fx
        self.cx, self.cy = self.w / 2.0, self.h / 2.0
        self.cam_pos = np.array([-6.4, -6.4, 6.4], dtype=np.float64)
        pitch, yaw = 0.42, math.pi / 4.0
        cp, sp = math.cos(pitch), math.sin(pitch)
        cyaw, syaw = math.cos(yaw), math.sin(yaw)
        Rz = np.array([[cyaw, -syaw, 0], [syaw, cyaw, 0], [0, 0, 1]])
        Ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
        self.R_wc = Rz @ Ry

    def project(self, pt_w):
        p_c = self.R_wc.T @ (np.array(pt_w, dtype=np.float64) - self.cam_pos)
        if p_c[0] <= 0.1:
            return None
        u = self.cx + self.fx * (-p_c[1] / p_c[0])
        v = self.cy + self.fy * (-p_c[2] / p_c[0])
        return (u, v)


# ---------------------------------------------------------------------------
# Single Flight Capture Container (3D + HUD + CSV + Summary)
# ---------------------------------------------------------------------------
class FlightClip:
    def __init__(self, cap_dir: Path, csv_path: Path, summary_path: Path, proj: DemoCameraProj):
        self.cap_dir = cap_dir
        self.c3 = [json.loads(l) for l in open(cap_dir / "cam3d_index.jsonl", encoding="utf-8")]
        self.hd = [json.loads(l) for l in open(cap_dir / "hud_index.jsonl", encoding="utf-8")]
        self.df = pd.read_csv(csv_path)
        self.summary = json.loads(summary_path.read_text(encoding="utf-8"))
        self.csv_t = self.df["time_s"].to_numpy(dtype=np.float64)
        self.total_sim_t = float(self.csv_t[-1])

        # Universal time alignment via UAV climb crossing z >= 2.0 m (works for BOTH static & moving!)
        c3_alt_idx = next((i for i, r in enumerate(self.c3) if r["uav"][2] >= 2.0), None)
        csv_alt_rows = self.df[self.df["uav_gt_alt"] >= 2.0]
        if c3_alt_idx is not None and len(csv_alt_rows) > 0:
            self.sim_t0 = self.c3[c3_alt_idx]["t"] - float(csv_alt_rows.iloc[0]["time_s"])
        else:
            self.sim_t0 = self.c3[0]["t"]

        self.c3_rel_t = np.array([r["t"] - self.sim_t0 for r in self.c3], dtype=np.float64)
        self.hd_rel_t = np.array([r["t"] - self.sim_t0 for r in self.hd], dtype=np.float64)

        # Precompute 3D UAV trail pixels on 1280x720 frame
        self.uav_trail_px = []
        for r in self.c3:
            self.uav_trail_px.append(proj.project([r["uav"][0], r["uav"][1], r["uav"][2] + 0.18]))

        self._last_c3_i = -1
        self._last_c3_img = None
        self._last_hd_i = -1
        self._last_hd_img = None

    def row_at(self, sim_t: float):
        t_eff = min(sim_t, self.total_sim_t)
        idx = max(0, min(len(self.df) - 1, int(np.searchsorted(self.csv_t, t_eff))))
        return idx, self.df.iloc[idx]

    def c3_frame_at(self, sim_t: float, orbit_pts=None, accent_bgr=(248, 212, 56)) -> np.ndarray:
        idx = max(0, min(len(self.c3) - 1, int(np.searchsorted(self.c3_rel_t, sim_t))))
        if idx != self._last_c3_i:
            self._last_c3_img = cv2.imread(str(self.cap_dir / "cam3d" / self.c3[idx]["file"]))
            self._last_c3_i = idx
        frame = self._last_c3_img.copy()
        if orbit_pts is not None and len(orbit_pts) >= 2:
            cv2.polylines(frame, [orbit_pts], isClosed=True, color=(56, 190, 250), thickness=2, lineType=cv2.LINE_AA)
        # Draw subtle recent UAV 3D trajectory trail
        trail_pts = []
        start_i = max(0, idx - 220)
        for k in range(start_i, idx + 1, 3):
            p = self.uav_trail_px[k]
            if p is not None:
                trail_pts.append([int(round(p[0])), int(round(p[1]))])
        if len(trail_pts) >= 2:
            cv2.polylines(frame, [np.array(trail_pts, dtype=np.int32)], isClosed=False,
                          color=accent_bgr, thickness=3, lineType=cv2.LINE_AA)
        return frame

    def hud_frame_at(self, sim_t: float) -> np.ndarray:
        idx = max(0, min(len(self.hd) - 1, int(np.searchsorted(self.hd_rel_t, sim_t))))
        if idx != self._last_hd_i:
            self._last_hd_img = cv2.imread(str(self.cap_dir / "hud" / self.hd[idx]["file"]))
            self._last_hd_i = idx
        return self._last_hd_img.copy()


class VideoAssets:
    def __init__(self):
        self.proj = DemoCameraProj()

        self.st_yolo11 = FlightClip(
            CMP_DIR / "cmp_static_yolo11",
            RUNS_DIR / "cmp_static_yolo11.csv",
            RUNS_DIR / "cmp_static_yolo11_summary.json",
            self.proj,
        )
        self.st_kcf = FlightClip(
            CMP_DIR / "cmp_static_yolov8_kcf",
            RUNS_DIR / "cmp_static_yolov8_kcf.csv",
            RUNS_DIR / "cmp_static_yolov8_kcf_summary.json",
            self.proj,
        )
        self.mv_yolo11 = FlightClip(
            WORK_DIR / "capture_flight",
            RUNS_DIR / "demo_video_flight.csv",
            RUNS_DIR / "demo_video_flight_summary.json",
            self.proj,
        )
        self.mv_kcf = FlightClip(
            CMP_DIR / "cmp_mov05_yolov8_kcf",
            RUNS_DIR / "cmp_mov05_yolov8_kcf.csv",
            RUNS_DIR / "cmp_mov05_yolov8_kcf_summary.json",
            self.proj,
        )

        # Representative clean headless Step 8 CSVs (zero demo_cam GPU overhead, matching Report Table 4-2)
        self.csv_st_yolo11 = pd.read_csv(RUNS_DIR / "A1_static_yolo11_p2_r1.csv")
        self.csv_st_kcf = pd.read_csv(RUNS_DIR / "A2_static_yolov8_p2_r2.csv")
        self.csv_mv_yolo11 = pd.read_csv(RUNS_DIR / "A3_mov05_yolo11_p2_r2.csv")
        self.csv_mv_kcf = pd.read_csv(RUNS_DIR / "A4_mov05_yolov8_p2_r1.csv")

        # Static report figure for Chapter 4
        self.fig_vis = cv2.imread(str(FIG_DIR / "fig2_vision_scheme_comparison.png"))

        # Orbit points on 3D view for moving platform
        pts = []
        for k in range(120):
            ang = 2.0 * math.pi * k / 120.0
            p = self.proj.project([2.2 * math.cos(ang), 2.2 * math.sin(ang), 0.03])
            if p:
                pts.append([int(round(p[0])), int(round(p[1]))])
        self.orbit_pts_3d = np.array(pts, dtype=np.int32)

        # Representative preview frames for Ch 1 opening
        self.hero_left_hud = self.mv_yolo11.hud_frame_at(16.0)
        self.hero_right_hud = self.mv_kcf.hud_frame_at(16.0)


# ---------------------------------------------------------------------------
# Master Timeline Builder (auto-packed from exact TTS durations, zero overlap)
# ---------------------------------------------------------------------------
def build_timeline():
    meta = json.loads((AUDIO_DIR / "narration_meta.json").read_text(encoding="utf-8"))
    by_id = {m["id"]: m for m in meta}

    # Exact placements with clean breathing pauses between cues & chapters
    t = 0.50
    schedule = []
    chapters = {}

    def place_chapter(ch_key, seg_ids, pre_pad=0.35, inter_gap=0.45, post_pad=1.0):
        nonlocal t
        ch_start = 0.0 if ch_key == "ch1" else t
        if ch_key != "ch1":
            t += pre_pad
        for idx_s, sid in enumerate(seg_ids):
            m = by_id[sid]
            s_start = round(t, 3)
            s_end = round(t + m["duration"], 3)
            schedule.append({
                "id": sid,
                "chapter": ch_key,
                "start": s_start,
                "end": s_end,
                "duration": m["duration"],
                "subtitle": m["subtitle"],
                "text": m["text"],
                "mp3": m["mp3"],
            })
            t = s_end + (inter_gap if idx_s < len(seg_ids) - 1 else 0.0)
        t = round(t + post_pad, 3)
        chapters[ch_key] = (round(ch_start, 3), t)

    place_chapter("ch1", ["S01"], pre_pad=0.0, inter_gap=0.4, post_pad=0.9)
    place_chapter("ch2", ["S02", "S03", "S04"], pre_pad=0.4, inter_gap=0.55, post_pad=1.6)
    place_chapter("ch3", ["S05", "S06", "S07", "S08"], pre_pad=0.4, inter_gap=0.55, post_pad=1.8)
    place_chapter("ch4", ["S09", "S10"], pre_pad=0.4, inter_gap=0.55, post_pad=1.6)

    total_dur = round(t, 3)

    # Verify zero overlap
    for a, b in zip(schedule, schedule[1:]):
        if b["start"] - a["end"] < 0.05:
            raise RuntimeError(f"Overlap {a['id']} -> {b['id']}")

    return schedule, chapters, total_dur


def fmt_srt_time(sec: float) -> str:
    ms = int(round(sec * 1000))
    hh = ms // 3600000
    mm = (ms % 3600000) // 60000
    ss = (ms % 60000) // 1000
    rem = ms % 1000
    return f"{hh:02d}:{mm:02d}:{ss:02d},{rem:03d}"


def write_srt(schedule, srt_path: Path):
    lines = []
    for idx, item in enumerate(schedule, 1):
        lines.append(str(idx))
        lines.append(f"{fmt_srt_time(item['start'])} --> {fmt_srt_time(item['end'])}")
        lines.append(item["subtitle"])
        lines.append("")
    srt_path.write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------------------
# Chrome: Header Bar + Adaptive Subtitle Pill
# ---------------------------------------------------------------------------
CHAPTER_LABELS = [
    ("ch1", "01 对比概览"),
    ("ch2", "02 静止平台对比"),
    ("ch3", "03 移动平台对比"),
    ("ch4", "04 差异机理总结"),
]


def draw_header_and_subtitle(pil_img: Image.Image, active_ch: str, t_global: float, total_dur: float, subtitle_text: str):
    draw = ImageDraw.Draw(pil_img, "RGBA")

    if active_ch != "ch1":
        draw.rectangle([0, 0, W, 56], fill=(14, 24, 42, 248))
        draw.line([(0, 56), (W, 56)], fill=(45, 78, 120, 255), width=2)
        draw.text((28, 13), "视觉目标跟踪算法对比：YOLO11n + ByteTrack  vs  YOLOv8n + KCF",
                  font=get_font(23, True), fill=TEXT_MAIN_RGB)

        px = 1152
        for ch_key, label in CHAPTER_LABELS:
            is_act = (ch_key == active_ch)
            f_p = get_font(17, is_act)
            tw = draw.textlength(label, font=f_p)
            pw = int(tw) + 24
            fill = (32, 130, 180, 235) if is_act else (24, 38, 62, 200)
            outline = (86, 224, 255, 255) if is_act else (46, 68, 100, 180)
            rounded_rect(draw, [px, 11, px + pw, 45], radius=16, fill=fill, outline=outline, width=1)
            draw.text((px + 12, 17), label, font=f_p, fill=(255, 255, 255) if is_act else TEXT_MUTED_RGB)
            px += pw + 10

        prog_w = int(W * min(1.0, max(0.0, t_global / total_dur)))
        draw.rectangle([0, 54, prog_w, 57], fill=(56, 212, 248, 255))

    if subtitle_text:
        # Auto-fit subtitle font size so it never overflows 1840 px
        font_sz = 29
        f_sub = get_font(font_sz, True)
        tw = draw.textlength(subtitle_text, font=f_sub)
        while tw > W - 120 and font_sz > 22:
            font_sz -= 1
            f_sub = get_font(font_sz, True)
            tw = draw.textlength(subtitle_text, font=f_sub)
        pad_x = 32
        box_w = min(W - 60, int(tw) + 2 * pad_x)
        x0 = (W - box_w) // 2
        y0 = 996
        y1 = 1058
        rounded_rect(draw, [x0, y0, x0 + box_w, y1], radius=14,
                     fill=(8, 14, 24, 225), outline=(56, 170, 220, 165), width=1)
        tx = (W - int(tw)) // 2
        ty = y0 + (y1 - y0 - font_sz) // 2 - 2
        draw.text((tx + 2, ty + 2), subtitle_text, font=f_sub, fill=(0, 0, 0, 220))
        draw.text((tx, ty), subtitle_text, font=f_sub, fill=(248, 252, 255, 255))


# ---------------------------------------------------------------------------
# Chapter 1: Clean Opening Card (focused strictly on tracking comparison)
# ---------------------------------------------------------------------------
def render_ch1_opening(t_local: float, dur: float, assets: VideoAssets) -> Image.Image:
    img = Image.new("RGB", (W, H), BG_DARK_RGB)
    draw = ImageDraw.Draw(img, "RGBA")

    for gx in range(0, W, 64):
        draw.line([(gx, 0), (gx, H)], fill=(20, 34, 56, 85), width=1)
    for gy in range(0, H, 64):
        draw.line([(0, gy), (W, gy)], fill=(20, 34, 56, 85), width=1)

    draw.rectangle([0, 0, W, 8], fill=(56, 212, 248, 255))

    # Top centered title
    t1 = "视觉目标跟踪算法效果对比"
    w1 = draw.textlength(t1, font=get_font(62, True))
    draw.text(((W - w1) / 2, 56), t1, font=get_font(62, True), fill=(255, 255, 255))

    t2 = "YOLO11n + ByteTrack   VS   YOLOv8n + KCF"
    w2 = draw.textlength(t2, font=get_font(36, True))
    draw.text(((W - w2) / 2, 138), t2, font=get_font(36, True), fill=CYAN_RGB)

    t3 = "严格控制变量（相同参数组 2 速度前馈 PID · 起飞高度 H=5.0 m · 静止平台 & 圆周移动 0.5 m/s）"
    w3 = draw.textlength(t3, font=get_font(22, False))
    draw.text(((W - w3) / 2, 196), t3, font=get_font(22, False), fill=TEXT_MUTED_RGB)

    # Two side-by-side Algorithm Preview Cards
    # Left Card: YOLO11n + ByteTrack
    lx0, ly0, lx1, ly1 = 76, 254, 924, 836
    rounded_rect(draw, [lx0, ly0, lx1, ly1], radius=20, fill=CARD_BG_RGB, outline=CYAN_RGB, width=3)
    draw.text((lx0 + 28, ly0 + 20), "方案一（主选）：YOLO11n + ByteTrack", font=get_font(30, True), fill=CYAN_RGB)
    draw.text((lx0 + 28, ly0 + 62), "逐帧深度学习全尺度回归 + 卡尔曼滤波与二次关联（5.24 MB）",
              font=get_font(20, False), fill=TEXT_MUTED_RGB)

    left_prev = fit_image_in_box(assets.hero_left_hud, 460, 345, bg_rgb=(10, 18, 30), pad=0)
    img.paste(bgr_to_pil(left_prev), (lx0 + 28, ly0 + 108))

    # Right Card: YOLOv8n + KCF
    rx0, ry0, rx1, ry1 = 996, 254, 1844, 836
    draw = ImageDraw.Draw(img, "RGBA")
    rounded_rect(draw, [rx0, ry0, rx1, ry1], radius=20, fill=CARD_BG_RGB, outline=EMERALD_RGB, width=3)
    draw.text((rx0 + 28, ry0 + 20), "方案二（对比）：YOLOv8n + KCF", font=get_font(30, True), fill=EMERALD_RGB)
    draw.text((rx0 + 28, ry0 + 62), "每 8 帧 YOLO 重检校准 + 帧间频域 FFT 相关滤波（6.19 MB）",
              font=get_font(20, False), fill=TEXT_MUTED_RGB)

    right_prev = fit_image_in_box(assets.hero_right_hud, 460, 345, bg_rgb=(10, 18, 30), pad=0)
    img.paste(bgr_to_pil(right_prev), (rx0 + 28, ry0 + 108))

    draw = ImageDraw.Draw(img, "RGBA")
    draw.rectangle([lx0 + 28, ly0 + 108, lx0 + 488, ly0 + 453], outline=CYAN_RGB, width=2)
    draw.rectangle([rx0 + 28, ry0 + 108, rx0 + 488, ry0 + 453], outline=EMERALD_RGB, width=2)

    # Feature bullets right of each HUD preview
    l_bullets = [
        ("核心机制", "每帧全图重新回归外框\nByteTrack 跨帧保 ID 平滑"),
        ("核心优势", "下降时尺度自适应精准\n抗遮挡与抗光照突变强"),
        ("潜在瓶颈", "未量化 FP32 耗时 45~49 ms\n逼近 20 Hz 相机帧周期"),
    ]
    by = ly0 + 118
    for bt, bd in l_bullets:
        draw.text((lx0 + 510, by), f"● {bt}", font=get_font(22, True), fill=CYAN_RGB)
        draw.multiline_text((lx0 + 510, by + 32), bd, font=get_font(18, False), fill=TEXT_MAIN_RGB, spacing=6)
        by += 110

    r_bullets = [
        ("核心机制", "每 8 帧 YOLOv8n 检测校准\n其余 7 帧走 KCF 频域跟踪"),
        ("核心优势", "单帧耗时仅 18~22 ms\n较主选提速 56%，延迟极低"),
        ("潜在瓶颈", "固定模板窗口易尺度漂移\n重检刷新时存在轻微跳变"),
    ]
    by = ry0 + 118
    for bt, bd in r_bullets:
        draw.text((rx0 + 510, by), f"● {bt}", font=get_font(22, True), fill=EMERALD_RGB)
        draw.multiline_text((rx0 + 510, by + 32), bd, font=get_font(18, False), fill=TEXT_MAIN_RGB, spacing=6)
        by += 110

    # Bottom scenario badges inside cards
    rounded_rect(draw, [lx0 + 28, ly0 + 484, lx1 - 28, ly1 - 24], radius=12, fill=(12, 22, 38, 235), outline=(56, 212, 248, 130), width=1)
    draw.text((lx0 + 48, ly0 + 504), "基准表现（12 航次均值）：静态落点 4.3 cm · 移动 0.5 m/s 落点 17.6 cm · SR 100%",
              font=get_font(20, True), fill=TEXT_MAIN_RGB)

    rounded_rect(draw, [rx0 + 28, ry0 + 484, rx1 - 28, ry1 - 24], radius=12, fill=(12, 22, 38, 235), outline=(46, 213, 138, 130), width=1)
    draw.text((rx0 + 48, ry0 + 504), "基准表现（12 航次均值）：静态落点 9.6 cm · 移动 0.5 m/s 落点 11.6 cm · SR 100%",
              font=get_font(20, True), fill=TEXT_MAIN_RGB)

    # Center VS badge
    cx, cy = W // 2, 545
    draw.ellipse([cx - 38, cy - 38, cx + 38, cy + 38], fill=(22, 38, 66, 255), outline=AMBER_RGB, width=3)
    draw.text((cx - 21, cy - 20), "VS", font=get_font(30, True), fill=AMBER_RGB)

    # Bottom preview bar for the 2 scenarios
    rounded_rect(draw, [76, 868, 1844, 954], radius=16, fill=(16, 28, 48, 230), outline=BORDER_RGB, width=2)
    btxt = "接下来直接进入同步实飞对比：  ① 静止平台（解析尺度漂移与重检跳变）   →   ② 圆周移动 0.5 m/s（解析低时延反超机理）"
    bw = draw.textlength(btxt, font=get_font(24, True))
    draw.text(((W - bw) / 2, 896), btxt, font=get_font(24, True), fill=AMBER_RGB)

    return img


# ---------------------------------------------------------------------------
# Chapters 2 & 3: Synchronized Side-by-Side Real Flight Comparison Renderer
# ---------------------------------------------------------------------------
def format_src_tag(vis_src: str, landed: bool = False) -> tuple:
    """Return (Chinese tag string, badge RGB color) for live tracker source."""
    if landed:
        return ("已安全落靶加锁", EMERALD_RGB)
    if not vis_src or vis_src == "nan":
        return ("等待锁靶", TEXT_MUTED_RGB)
    if "+fine" in vis_src:
        if "kcf" in vis_src:
            return ("KCF + 红心精锁(+fine)", AMBER_RGB)
        elif "yolov8" in vis_src:
            return ("YOLOv8重检 + 红心(+fine)", AMBER_RGB)
        else:
            return ("YOLO11+BT + 红心(+fine)", AMBER_RGB)
    if vis_src == "kcf":
        return ("KCF 频域帧间跟踪", EMERALD_RGB)
    if vis_src == "yolov8_reinit":
        return ("YOLOv8n 第8帧重检校准", (120, 230, 255))
    if vis_src == "yolo11+bt":
        return ("YOLO11n + ByteTrack 逐帧", CYAN_RGB)
    if vis_src == "yolov8_miss":
        return ("近地贴靶/重检中", TEXT_MUTED_RGB)
    return (vis_src, TEXT_MUTED_RGB)


def render_side_by_side_flight(
    t_local: float,
    dur: float,
    clip_left: FlightClip,
    clip_right: FlightClip,
    df_curve_left: pd.DataFrame,
    df_curve_right: pd.DataFrame,
    is_moving: bool,
    focus_side: str,          # "both" | "left" | "right"
    bench_left: dict,
    bench_right: dict,
    orbit_pts=None,
) -> Image.Image:
    t_sim_start = 2.0
    t_sim_end = max(clip_left.total_sim_t, clip_right.total_sim_t)
    t_curve_end = max(float(df_curve_left["time_s"].iloc[-1]), float(df_curve_right["time_s"].iloc[-1]))
    hold_tail = 3.2
    active_dur = max(1.0, dur - hold_tail)
    frac = min(1.0, max(0.0, t_local / active_dur))
    sim_t = t_sim_start + frac * (t_sim_end - t_sim_start)
    curve_t = t_sim_start + frac * (t_curve_end - t_sim_start)

    img = Image.new("RGB", (W, H), BG_DARK_RGB)
    draw = ImageDraw.Draw(img, "RGBA")

    # Banner row (y=64..114)
    if is_moving:
        banner = "圆周移动平台同步实飞对比（0.5 m/s, R=2.2 m · 相同参数组 2 速度前馈 PID）"
    else:
        banner = "静止着陆平台同步实飞对比（目标静止 · 相同参数组 2 速度前馈 PID）"
    draw.text((32, 68), banner, font=get_font(29, True), fill=TEXT_MAIN_RGB)

    # Live sim clock badge on right
    clk_txt = f"同步仿真时刻  T = {curve_t:05.2f} s"
    rounded_rect(draw, [1578, 66, 1890, 108], radius=12, fill=(18, 34, 58, 240), outline=CYAN_RGB, width=2)
    draw.text((1602, 74), clk_txt, font=get_font(21, True), fill=CYAN_RGB)

    # Helper to draw one side (Left=YOLO11n+BT, Right=YOLOv8n+KCF)
    def draw_flight_column(x0, clip: FlightClip, df_curve: pd.DataFrame, title, accent_rgb, accent_bgr, is_focused, bench):
        x1 = x0 + 918
        y0, y1 = 118, 686
        out_col = (*accent_rgb, 255) if is_focused else (50, 74, 108, 210)
        bw = 4 if is_focused else 2
        rounded_rect(draw, [x0, y0, x1, y1], radius=16, fill=CARD_BG_RGB, outline=out_col, width=bw)

        _, row_vid = clip.row_at(sim_t)
        landed = (sim_t >= clip.total_sim_t - 0.05)
        alt_now = max(0.0, float(row_vid["uav_gt_alt"]))
        st_short = "已加锁" if landed else str(row_vid["state"]).split("_")[0]
        src_raw = str(row_vid["vis_src"]) if pd.notna(row_vid["vis_src"]) else ""
        src_lbl, src_col = format_src_tag(src_raw, landed=landed)

        # Clean Step 8 live telemetry at synced curve_t
        c_ts = df_curve["time_s"].to_numpy(dtype=np.float64)
        c_idx = max(0, min(len(df_curve) - 1, int(np.searchsorted(c_ts, min(curve_t, float(c_ts[-1]))))))
        row_c = df_curve.iloc[c_idx]
        err_now = float(row_c["true_err_xy"])
        infer_now = float(row_c["infer_ms"])

        # Column Header strip (y=124..166)
        draw.text((x0 + 20, y0 + 11), title, font=get_font(25, True), fill=accent_rgb)

        # Live tracker mode pill
        f_tag = get_font(17, True)
        tw_tag = draw.textlength(src_lbl, font=f_tag)
        pw_tag = int(tw_tag) + 22
        tx_tag = x1 - 150 - pw_tag
        rounded_rect(draw, [tx_tag, y0 + 10, tx_tag + pw_tag, y0 + 42], radius=12,
                     fill=(12, 24, 42, 240), outline=src_col, width=2)
        draw.text((tx_tag + 11, y0 + 15), src_lbl, font=f_tag, fill=src_col)

        # Live Step 8 inference latency pill
        inf_col = CORAL_RGB if infer_now >= 45.0 else (EMERALD_RGB if infer_now <= 26.0 else CYAN_RGB)
        rounded_rect(draw, [x1 - 138, y0 + 10, x1 - 16, y0 + 42], radius=12,
                     fill=(12, 24, 42, 240), outline=inf_col, width=2)
        draw.text((x1 - 124, y0 + 15), f"{infer_now:4.1f} ms", font=get_font(18, True), fill=inf_col)

        # 3D Overview frame (left inside column: 462 x 326) + Downward HUD frame (right: 416 x 326)
        f3d = clip.c3_frame_at(sim_t, orbit_pts=orbit_pts if is_moving else None, accent_bgr=accent_bgr)
        f3d_fit = cover_image_in_box(f3d, 462, 326)
        fhud = clip.hud_frame_at(sim_t)
        fhud_fit = fit_image_in_box(fhud, 416, 326, bg_rgb=(10, 16, 28), pad=0)

        img.paste(bgr_to_pil(f3d_fit), (x0 + 16, y0 + 52))
        img.paste(bgr_to_pil(fhud_fit), (x0 + 486, y0 + 52))

        d2 = ImageDraw.Draw(img, "RGBA")
        # Clean borders + corner labels on both video feeds
        d2.rectangle([x0 + 16, y0 + 52, x0 + 478, y0 + 378], outline=(62, 92, 134, 210), width=2)
        d2.rectangle([x0 + 486, y0 + 52, x0 + 902, y0 + 378], outline=(*src_col, 220), width=2)

        rounded_rect(d2, [x0 + 24, y0 + 60, x0 + 186, y0 + 88], radius=6, fill=(8, 16, 28, 200))
        d2.text((x0 + 34, y0 + 64), "3D 全局实时视角", font=get_font(16, True), fill=(235, 244, 255))

        # Place HUD label at bottom-left so top-left OpenCV tracking info is 100% unobstructed!
        rounded_rect(d2, [x0 + 494, y0 + 342, x0 + 686, y0 + 370], radius=6, fill=(8, 16, 28, 210))
        d2.text((x0 + 504, y0 + 346), "下视实时视觉跟踪 HUD", font=get_font(16, True), fill=src_col)

        # Highlight stamp if landed!
        if landed:
            rounded_rect(d2, [x0 + 30, y0 + 276, x0 + 464, y0 + 364], radius=12,
                         fill=(10, 44, 32, 235), outline=accent_rgb, width=3)
            d2.text((x0 + 48, y0 + 286), f"[安全触地加锁] 0 复飞 · 成功率 100%",
                    font=get_font(21, True), fill=EMERALD_RGB)
            d2.text((x0 + 48, y0 + 322), f"基准均值落点 {bench['td_cm']} · 均值耗时 {bench['infer']}",
                    font=get_font(18, True), fill=accent_rgb)

        # Bottom 4 Telemetry Tiles inside column
        tiles = [
            ("当前状态 / 高度", f"{st_short} · {alt_now:.2f}m", CYAN_RGB if not landed else EMERALD_RGB),
            ("实时水平误差", f"{err_now:.2f} m", EMERALD_RGB if err_now <= 0.45 else AMBER_RGB),
            ("基准单帧耗时", f"{infer_now:.1f} ms", inf_col),
            ("多航次落点均值", bench["td_cm"], accent_rgb),
        ]
        tx = x0 + 16
        ty = y0 + 390
        for lbl, val, col in tiles:
            rounded_rect(d2, [tx, ty, tx + 216, ty + 78], radius=10,
                         fill=(12, 21, 36, 245), outline=(44, 68, 102, 200), width=1)
            d2.text((tx + 12, ty + 8), lbl, font=get_font(15, False), fill=TEXT_MUTED_RGB)
            d2.text((tx + 12, ty + 35), val, font=get_font(21, True), fill=col)
            tx += 223

        # Benchmark summary strip at bottom of column
        rounded_rect(d2, [x0 + 16, y0 + 478, x1 - 16, y1 - 12], radius=10,
                     fill=(13, 24, 42, 245), outline=(*accent_rgb, 145), width=1)
        d2.text((x0 + 30, y0 + 488), bench["line1"], font=get_font(19, True), fill=accent_rgb)
        d2.text((x0 + 30, y0 + 518), bench["line2"], font=get_font(17, False), fill=TEXT_MAIN_RGB)

    draw_flight_column(
        28, clip_left, df_curve_left,
        "左 · YOLO11n + ByteTrack（逐帧检测）",
        CYAN_RGB, (248, 212, 56),
        focus_side in ("both", "left"),
        bench_left,
    )
    draw_flight_column(
        974, clip_right, df_curve_right,
        "右 · YOLOv8n + KCF（每8帧重检 + 频域滤波）",
        EMERALD_RGB, (138, 213, 46),
        focus_side in ("both", "right"),
        bench_right,
    )

    # -----------------------------------------------------------------------
    # Bottom Full-Width Dual Synchronized Real-Time Plots (Step 8 clean logs)
    # -----------------------------------------------------------------------
    draw = ImageDraw.Draw(img, "RGBA")
    by0, by1 = 696, 982

    # --- Plot 1 (Left): Synchronized Horizontal Tracking Error e_xy(t) ---
    lx0, lx1 = 28, 946
    rounded_rect(draw, [lx0, by0, lx1, by1], radius=14, fill=CARD_BG_RGB, outline=BORDER_RGB, width=2)
    draw.text((lx0 + 20, by0 + 10), "同步水平跟踪误差曲线 e_xy(t)（Step 8 标准实飞数据）",
              font=get_font(20, True), fill=TEXT_MAIN_RGB)
    draw.line([(lx0 + 548, by0 + 22), (lx0 + 578, by0 + 22)], fill=CYAN_RGB, width=4)
    draw.text((lx0 + 584, by0 + 11), "YOLO11+BT", font=get_font(16, True), fill=CYAN_RGB)
    draw.line([(lx0 + 706, by0 + 22), (lx0 + 736, by0 + 22)], fill=EMERALD_RGB, width=4)
    draw.text((lx0 + 742, by0 + 11), "YOLOv8+KCF", font=get_font(16, True), fill=EMERALD_RGB)

    px0, py0, px1, py1 = lx0 + 74, by0 + 44, lx1 - 24, by1 - 28
    draw.rectangle([px0, py0, px1, py1], fill=(10, 18, 30, 245), outline=(44, 68, 102, 220), width=1)
    e_max = 2.6
    t_span = max(t_curve_end, 30.0)

    def map_err(tv, ev):
        x = px0 + (min(tv, t_span) / t_span) * (px1 - px0)
        y = py1 - (min(max(0.0, ev), e_max) / e_max) * (py1 - py0)
        return (x, y)

    y045 = map_err(0, 0.45)[1]
    for dx in range(px0, px1, 16):
        draw.line([(dx, y045), (min(px1, dx + 9), y045)], fill=(250, 190, 56, 165), width=2)
    draw.text((px0 - 62, y045 - 9), "0.45m", font=get_font(15, True), fill=AMBER_RGB)
    draw.text((px0 - 62, py0 - 4), "2.60m", font=get_font(14, False), fill=TEXT_MUTED_RGB)
    draw.text((px0 - 62, py1 - 14), "0.00m", font=get_font(14, False), fill=TEXT_MUTED_RGB)
    draw.text((px1 - 165, y045 - 22), "0.45m 靶盘成功边界", font=get_font(14, False), fill=AMBER_RGB)

    for df_c, col in ((df_curve_left, CYAN_RGB), (df_curve_right, EMERALD_RGB)):
        ts_c = df_c["time_s"].to_numpy(dtype=np.float64)
        idx_c = max(0, min(len(df_c) - 1, int(np.searchsorted(ts_c, min(curve_t, float(ts_c[-1]))))))
        sub_c = df_c.iloc[:idx_c + 1:3]
        if len(sub_c) >= 2:
            pts = [map_err(float(t), float(e)) for t, e in zip(sub_c["time_s"], sub_c["true_err_xy"])]
            draw.line(pts, fill=col, width=3)
            draw.ellipse([pts[-1][0] - 5, pts[-1][1] - 5, pts[-1][0] + 5, pts[-1][1] + 5], fill=col)

    # --- Plot 2 (Right): Synchronized Single-Frame Inference Latency infer_ms(t) ---
    rx0, rx1 = 974, 1892
    rounded_rect(draw, [rx0, by0, rx1, by1], radius=14, fill=CARD_BG_RGB, outline=BORDER_RGB, width=2)
    draw.text((rx0 + 20, by0 + 10), "同步单帧视觉推理耗时曲线 infer_ms(t)（直击延迟差异）",
              font=get_font(20, True), fill=TEXT_MAIN_RGB)
    draw.text((rx0 + 628, by0 + 12), "红虚线：50 ms (20 Hz 帧周期上限)", font=get_font(16, True), fill=CORAL_RGB)

    qx0, qy0, qx1, qy1 = rx0 + 74, by0 + 44, rx1 - 24, by1 - 28
    draw.rectangle([qx0, qy0, qx1, qy1], fill=(10, 18, 30, 245), outline=(44, 68, 102, 220), width=1)
    ms_max = 95.0

    def map_ms(tv, mv):
        x = qx0 + (min(tv, t_span) / t_span) * (qx1 - qx0)
        y = qy1 - (min(max(0.0, mv), ms_max) / ms_max) * (qy1 - qy0)
        return (x, y)

    y50 = map_ms(0, 50.0)[1]
    for dx in range(qx0, qx1, 16):
        draw.line([(dx, y50), (min(qx1, dx + 9), y50)], fill=(248, 102, 102, 195), width=2)
    draw.text((qx0 - 62, y50 - 9), "50 ms", font=get_font(15, True), fill=CORAL_RGB)
    draw.text((qx0 - 62, qy0 - 4), "95 ms", font=get_font(14, False), fill=TEXT_MUTED_RGB)
    draw.text((qx0 - 58, qy1 - 14), "0 ms", font=get_font(14, False), fill=TEXT_MUTED_RGB)

    for df_c, col in ((df_curve_left, CYAN_RGB), (df_curve_right, EMERALD_RGB)):
        ts_c = df_c["time_s"].to_numpy(dtype=np.float64)
        idx_c = max(0, min(len(df_c) - 1, int(np.searchsorted(ts_c, min(curve_t, float(ts_c[-1]))))))
        sub_c = df_c.iloc[:idx_c + 1:2]
        sub_c = sub_c[sub_c["infer_ms"] > 0]
        if len(sub_c) >= 2:
            pts = [map_ms(float(t), float(m)) for t, m in zip(sub_c["time_s"], sub_c["infer_ms"])]
            draw.line(pts, fill=col, width=2)
            draw.ellipse([pts[-1][0] - 5, pts[-1][1] - 5, pts[-1][0] + 5, pts[-1][1] + 5], fill=col)

    return img


# ---------------------------------------------------------------------------
# Chapter 4: Quantitative Comparison & Mechanism Summary Dashboard
# ---------------------------------------------------------------------------
def render_ch4_summary(t_local: float, dur: float, assets: VideoAssets) -> Image.Image:
    img = Image.new("RGB", (W, H), BG_DARK_RGB)
    draw = ImageDraw.Draw(img, "RGBA")

    draw.text((36, 70), "12 航次定量对比汇总与差异机理总结（静准 vs 动快）",
              font=get_font(33, True), fill=TEXT_MAIN_RGB)
    draw.text((36, 112), "同一参数组 2 速度前馈 PID · 全部 12 架次降落成功率 SR = 100% · 清晰揭示两类跟踪算法的适用边界",
              font=get_font(19, False), fill=TEXT_MUTED_RGB)

    # Left Top: High-DPI quantitative comparison bar chart (x=36..1130, y=150..692)
    cx0, cy0, cx1, cy1 = 36, 150, 1130, 692
    rounded_rect(draw, [cx0, cy0, cx1, cy1], radius=16, fill=(255, 255, 255, 255), outline=CYAN_RGB, width=2)
    zoom = 1.0 + 0.025 * min(1.0, t_local / max(0.1, dur))
    fig_fit = fit_image_in_box(assets.fig_vis, cx1 - cx0 - 16, cy1 - cy0 - 16, bg_rgb=(255, 255, 255), pad=4, zoom=zoom)
    img.paste(bgr_to_pil(fig_fit), (cx0 + 8, cy0 + 8))

    # Left Bottom: Crisp 4-Row Summary Table (x=36..1130, y=710..972)
    draw = ImageDraw.Draw(img, "RGBA")
    tx0, ty0, tx1, ty1 = 36, 710, 1130, 972
    rounded_rect(draw, [tx0, ty0, tx1, ty1], radius=14, fill=CARD_BG_RGB, outline=BORDER_RGB, width=2)

    cols = [tx0 + 20, tx0 + 185, tx0 + 445, tx0 + 625, tx0 + 785, tx0 + 945]
    headers = ["测试场景", "视觉跟踪方案", "跟踪 RMSE", "落点均值", "推理耗时", "胜出维度"]
    draw.rectangle([tx0 + 2, ty0 + 2, tx1 - 2, ty0 + 48], fill=(24, 42, 72, 255))
    for cx_h, h_txt in zip(cols, headers):
        draw.text((cx_h, ty0 + 13), h_txt, font=get_font(18, True), fill=CYAN_RGB)

    rows = [
        ("静止平台", "YOLO11n + ByteTrack", "0.434 m", "4.3 cm", "45.0 ms", "静态精度完胜", CYAN_RGB),
        ("静止平台", "YOLOv8n + KCF (N=8)", "0.593 m", "9.6 cm", "17.9 ms", "低算力提速", TEXT_MUTED_RGB),
        ("圆周 0.5 m/s", "YOLO11n + ByteTrack", "0.830 m", "17.6 cm", "49.3 ms", "抗遮挡/保ID", TEXT_MUTED_RGB),
        ("圆周 0.5 m/s", "YOLOv8n + KCF (N=8)", "0.636 m", "11.6 cm", "21.5 ms", "动态低时延反超", EMERALD_RGB),
    ]
    ry = ty0 + 60
    for idx_r, (sc, alg, rmse, td, inf, win, col) in enumerate(rows):
        if idx_r % 2 == 1:
            draw.rectangle([tx0 + 6, ry - 6, tx1 - 6, ry + 40], fill=(14, 24, 42, 180))
        vals = [sc, alg, rmse, td, inf, win]
        for j, (cx_c, val) in enumerate(zip(cols, vals)):
            c_use = col if j in (1, 3, 5) else TEXT_MAIN_RGB
            draw.text((cx_c, ry), val, font=get_font(18, j in (1, 3, 5)), fill=c_use)
        ry += 50

    # Right Column: 3 Root-Cause & Selection Takeaway Cards (x=1158..1884, y=150..972)
    highlight_card = 2 if t_local >= dur * 0.50 else 0
    cards = [
        ("原因 1 · 为什么静态 YOLO11n+BT 完胜？",
         "• KCF 采用固定尺寸窗口，垂直下降时靶标放大\n  → 8 帧间隔内发生尺度漂移，重检瞬间产生跳变\n• YOLO11n 逐帧全尺度回归 + ByteTrack 卡尔曼平滑\n  → 静态落点 4.3 cm，误差仅为 KCF (9.6 cm) 的 45%",
         CYAN_RGB, highlight_card == 0),
        ("原因 2 · 为什么动态 0.5 m/s KCF 反而领先？",
         "• 未量化 FP32 下 YOLO11n 单帧 49.3 ms 贴近 50 ms\n  帧周期上限 → 追连续转弯靶车存在轻微相位滞后\n• KCF 频域 FFT 耗时骤降 56% (21.5 ms) 响应更快\n  叠加低空 +fine 红心精定位兜住末端漂移，11.6 cm 反超",
         EMERALD_RGB, highlight_card == 0),
        ("工程选型结论 · 为何实机仍首选 YOLO11n+BT？",
         "• KCF 遇真实室外遮挡、强反光极易锁死背景且无 ID 保持\n• YOLO11n 权重仅 5.24 MB（更轻），部署 Jetson 开启\n  TensorRT FP16 可将推理压至 5~8 ms\n• 彻底消除时延短板，兼得高精度、低延迟与强鲁棒性！",
         AMBER_RGB, highlight_card == 2),
    ]
    cy = 150
    for title_c, body_c, col, is_hi in cards:
        rounded_rect(draw, [1158, cy, 1884, cy + 258], radius=16, fill=CARD_BG_RGB,
                     outline=(*col, 255 if is_hi else 160), width=3 if is_hi else 2)
        draw.text((1182, cy + 18), title_c, font=get_font(24, True), fill=col)
        draw.multiline_text((1182, cy + 62), body_c, font=get_font(19, False), fill=TEXT_MAIN_RGB, spacing=12)
        cy += 282

    # Gentle fade-out in final 0.7s
    if t_local > dur - 0.7:
        alpha = max(0.0, (dur - t_local) / 0.7)
        img = Image.fromarray((np.array(img, dtype=np.float32) * alpha).astype(np.uint8))
    return img


# ---------------------------------------------------------------------------
# Master Frame Dispatcher
# ---------------------------------------------------------------------------
BENCH_STATIC_L = {
    "td_cm": "4.3 cm",
    "infer": "45.0 ms",
    "line1": "12 航次基准（静止）：落点 4.3 cm · 跟踪 RMSE 0.434 m · 胜出",
    "line2": "逐帧全尺度回归 + ByteTrack 卡尔曼平滑，下降放大无尺度漂移",
}
BENCH_STATIC_R = {
    "td_cm": "9.6 cm",
    "infer": "17.9 ms",
    "line1": "12 航次基准（静止）：落点 9.6 cm · 跟踪 RMSE 0.593 m",
    "line2": "固定窗口 KCF 下降放大时易轻微漂移，每 8 帧重检刷新产生跳变",
}
BENCH_MOV_L = {
    "td_cm": "17.6 cm",
    "infer": "49.3 ms",
    "line1": "12 航次基准（移动 0.5m/s）：落点 17.6 cm · 跟踪 RMSE 0.830 m",
    "line2": "未量化 FP32 耗时 49.3 ms 逼近 50 ms 帧周期，动态追弯略有相位滞后",
}
BENCH_MOV_R = {
    "td_cm": "11.6 cm",
    "infer": "21.5 ms",
    "line1": "12 航次基准（移动 0.5m/s）：落点 11.6 cm · RMSE 0.636 m · 反超",
    "line2": "频域 FFT 耗时低 56% 响应更快 + 低空 +fine 红心兜底末端漂移",
}


def render_scene_frame(t: float, chapters: dict, schedule: list, assets: VideoAssets):
    c1_0, c1_1 = chapters["ch1"]
    c2_0, c2_1 = chapters["ch2"]
    c3_0, c3_1 = chapters["ch3"]
    c4_0, c4_1 = chapters["ch4"]

    # Determine which side the active narration is highlighting
    active_id = ""
    for item in schedule:
        if item["start"] - 0.2 <= t <= item["end"] + 0.3:
            active_id = item["id"]
            break

    if t < c1_1:
        return render_ch1_opening(t - c1_0, c1_1 - c1_0, assets), "ch1"
    elif t < c2_1:
        focus = "right" if active_id == "S03" else ("left" if active_id == "S04" else "both")
        return render_side_by_side_flight(
            t - c2_0, c2_1 - c2_0,
            assets.st_yolo11, assets.st_kcf,
            assets.csv_st_yolo11, assets.csv_st_kcf,
            is_moving=False, focus_side=focus,
            bench_left=BENCH_STATIC_L, bench_right=BENCH_STATIC_R,
        ), "ch2"
    elif t < c3_1:
        focus = "left" if active_id == "S06" else ("right" if active_id == "S07" else "both")
        return render_side_by_side_flight(
            t - c3_0, c3_1 - c3_0,
            assets.mv_yolo11, assets.mv_kcf,
            assets.csv_mv_yolo11, assets.csv_mv_kcf,
            is_moving=True, focus_side=focus,
            bench_left=BENCH_MOV_L, bench_right=BENCH_MOV_R,
            orbit_pts=assets.orbit_pts_3d,
        ), "ch3"
    else:
        return render_ch4_summary(t - c4_0, c4_1 - c4_0, assets), "ch4"


def active_subtitle_at(t: float, schedule: list) -> str:
    for item in schedule:
        if item["start"] <= t <= item["end"] + 0.15:
            return item["subtitle"]
    return ""


def build_audio_track(schedule: list, total_dur: float, out_m4a: Path):
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [ffmpeg, "-y"]
    for item in schedule:
        cmd += ["-i", item["mp3"]]

    filter_parts = []
    mix_labels = []
    for idx, item in enumerate(schedule):
        delay_ms = int(round(item["start"] * 1000))
        lbl = f"a{idx}"
        filter_parts.append(
            f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.35,adelay={delay_ms}|{delay_ms}[{lbl}]"
        )
        mix_labels.append(f"[{lbl}]")

    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(schedule)}:duration=longest:normalize=0,"
        f"loudnorm=I=-16:TP=-1.5:LRA=11,apad=whole_dur={total_dur:.3f}[aout]"
    )
    cmd += [
        "-filter_complex", ";".join(filter_parts),
        "-map", "[aout]",
        "-t", f"{total_dur:.3f}",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        str(out_m4a),
    ]
    print(f"[Audio] Mixing {len(schedule)} neural TTS tracks into master AAC audio...")
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    print(f"[Audio] Saved: {out_m4a}")


def main():
    t0 = time.perf_counter()
    schedule, chapters, total_dur = build_timeline()
    print(f"[Timeline] Chapters: {chapters} | Total duration: {total_dur:.2f}s")
    write_srt(schedule, OUT_SRT)
    print(f"[SRT] Wrote {len(schedule)} cues to {OUT_SRT}")

    build_audio_track(schedule, total_dur, OUT_AUDIO_MASTER)

    assets = VideoAssets()
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    total_frames = int(round(total_dur * FPS))

    enc_cmd = [
        ffmpeg, "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "bgr24",
        "-s", f"{W}x{H}",
        "-r", str(FPS),
        "-i", "-",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        str(OUT_VIDEO_SILENT),
    ]
    print(f"[Video] Streaming {total_frames} frames (1920x1080 @ {FPS} FPS) to libx264...")
    proc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    cuts = [chapters["ch1"][1], chapters["ch2"][1], chapters["ch3"][1]]
    fade_half = 0.22

    qa_dir = CMP_DIR / "qa_frames"
    qa_dir.mkdir(exist_ok=True)
    qa_times = {
        3.5: "qa_01_opening.jpg",
        chapters["ch2"][0] + 14.0: "qa_02_static_mid.jpg",
        chapters["ch2"][1] - 1.5: "qa_03_static_landed.jpg",
        chapters["ch3"][0] + 18.0: "qa_04_moving_mid.jpg",
        chapters["ch3"][1] - 1.5: "qa_05_moving_landed.jpg",
        chapters["ch4"][0] + 6.0: "qa_06_summary_1.jpg",
        chapters["ch4"][1] - 4.0: "qa_07_summary_2.jpg",
    }
    qa_saved = set()

    for f_idx in range(total_frames):
        t = f_idx / FPS
        pil_img, active_ch = render_scene_frame(t, chapters, schedule, assets)

        for cut_t in cuts:
            if abs(t - cut_t) < fade_half:
                if t < cut_t:
                    alpha = 0.5 + 0.5 * ((cut_t - t) / fade_half)
                    pil_next, _ = render_scene_frame(cut_t + 0.02, chapters, schedule, assets)
                    pil_img = Image.blend(pil_next, pil_img, alpha)
                else:
                    alpha = 0.5 + 0.5 * ((t - cut_t) / fade_half)
                    pil_prev, _ = render_scene_frame(cut_t - 0.02, chapters, schedule, assets)
                    pil_img = Image.blend(pil_prev, pil_img, alpha)
                break

        sub_txt = active_subtitle_at(t, schedule)
        draw_header_and_subtitle(pil_img, active_ch, t, total_dur, sub_txt)
        bgr = pil_to_bgr(pil_img)

        for qt, qname in qa_times.items():
            if qname not in qa_saved and t >= qt:
                cv2.imwrite(str(qa_dir / qname), bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
                qa_saved.add(qname)

        proc.stdin.write(bgr.tobytes())
        if (f_idx + 1) % 300 == 0 or (f_idx + 1) == total_frames:
            elapsed = time.perf_counter() - t0
            print(f"  Rendered {f_idx + 1:4d}/{total_frames} frames ({100*(f_idx+1)/total_frames:5.1f}%) | elapsed {elapsed:.1f}s")

    proc.stdin.close()
    stderr_out = proc.stderr.read().decode("utf-8", errors="ignore")
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg video encode failed ({ret}):\n{stderr_out[-600:]}")

    print("[Mux] Combining 1080p H.264 video + master Chinese AAC audio...")
    mux_cmd = [
        ffmpeg, "-y",
        "-i", str(OUT_VIDEO_SILENT),
        "-i", str(OUT_AUDIO_MASTER),
        "-c:v", "copy",
        "-c:a", "copy",
        "-movflags", "+faststart",
        "-shortest",
        str(OUT_VIDEO_FINAL),
    ]
    subprocess.run(mux_cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    size_mb = OUT_VIDEO_FINAL.stat().st_size / (1024 * 1024)
    print(f"\n[OK] Tracking Comparison Video Complete! ({time.perf_counter() - t0:.1f}s)")
    print(f"     Video: {OUT_VIDEO_FINAL} ({size_mb:.2f} MB)")
    print(f"     SRT  : {OUT_SRT}")


if __name__ == "__main__":
    main()
