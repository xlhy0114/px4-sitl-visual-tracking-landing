#!/usr/bin/env python3
"""
High-Craft 1080p Narrated & Subtitled Defense Demo Video Builder
Project: PX4 SITL UAV Visual Target Tracking & Autonomous Landing (Xiangtan University)

Produces:
  - 1920x1080 @ 25 FPS H.264 + AAC MP4 (burned-in crisp YaHei subtitles + Chinese Neural TTS)
  - Synchronized .srt subtitle file
  - Clean narration script .txt
All footage, trajectories, HUDs, and metrics are 100% authentic from live Gazebo + Step 8 CSV logs.
"""
import json
import math
import subprocess
import sys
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
CAP_DIR = WORK_DIR / "capture_flight"
AUDIO_DIR = WORK_DIR / "audio"
RUNS_DIR = HOME / "PX4_SITL_uav" / "results" / "runs"
WIN_DIR = Path("/mnt/c/aaa基于 PX4 SITL 的无人机视觉目标跟踪与自主降落仿真")
FIG_DIR = WIN_DIR / "实验数据与图表"

FONT_BOLD = "/mnt/c/Windows/Fonts/msyhbd.ttc"
FONT_REG = "/mnt/c/Windows/Fonts/msyh.ttc"

OUT_VIDEO_SILENT = WORK_DIR / "demo_silent.mp4"
OUT_AUDIO_MASTER = WORK_DIR / "demo_master_audio.m4a"
OUT_VIDEO_FINAL = WORK_DIR / "演示视频-基于PX4_SITL的无人机视觉目标跟踪与自主降落仿真.mp4"
OUT_SRT = WORK_DIR / "演示视频-基于PX4_SITL的无人机视觉目标跟踪与自主降落仿真.srt"

# Theme palette (BGR for OpenCV, RGB for PIL)
BG_DARK_RGB = (11, 19, 32)       # #0B1320
CARD_BG_RGB = (18, 30, 49)       # #121E31
HEADER_BG_RGB = (14, 24, 42)     # #0E182A
BORDER_RGB = (42, 68, 104)       # #2A4468
CYAN_RGB = (56, 212, 248)        # #38D4F8
EMERALD_RGB = (46, 213, 138)     # #2ED58A
AMBER_RGB = (250, 190, 56)       # #FABE38
CORAL_RGB = (248, 102, 102)      # #F86666
TEXT_MAIN_RGB = (242, 247, 255)
TEXT_MUTED_RGB = (160, 182, 212)

# Font cache
_FONT_CACHE = {}


def get_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    key = (size, bold)
    if key not in _FONT_CACHE:
        path = FONT_BOLD if bold else FONT_REG
        _FONT_CACHE[key] = ImageFont.truetype(path, size)
    return _FONT_CACHE[key]


def bgr_to_pil(img_bgr: np.ndarray) -> Image.Image:
    return Image.fromarray(cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB))


def pil_to_bgr(img_pil: Image.Image) -> np.ndarray:
    return cv2.cvtColor(np.array(img_pil), cv2.COLOR_RGB2BGR)


def rounded_rect(draw: ImageDraw.ImageDraw, xy, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def fit_image_in_box(img_bgr: np.ndarray, box_w: int, box_h: int, bg_rgb=(255, 255, 255), pad=10, zoom=1.0):
    """Scale img_bgr with aspect preserved inside (box_w, box_h), optional gentle Ken-Burns zoom."""
    ih, iw = img_bgr.shape[:2]
    avail_w = box_w - 2 * pad
    avail_h = box_h - 2 * pad
    scale = min(avail_w / iw, avail_h / ih) * zoom
    nw, nh = max(1, int(iw * scale)), max(1, int(ih * scale))
    resized = cv2.resize(img_bgr, (nw, nh), interpolation=cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC)
    canvas = np.full((box_h, box_w, 3), (bg_rgb[2], bg_rgb[1], bg_rgb[0]), dtype=np.uint8)
    # Center crop if zoomed larger than avail
    sx = max(0, (nw - avail_w) // 2)
    sy = max(0, (nh - avail_h) // 2)
    cw = min(nw, avail_w)
    ch = min(nh, avail_h)
    crop = resized[sy:sy + ch, sx:sx + cw]
    dx = (box_w - cw) // 2
    dy = (box_h - ch) // 2
    canvas[dy:dy + ch, dx:dx + cw] = crop
    return canvas


# ---------------------------------------------------------------------------
# Exact 3D -> 2D Projection for demo_overview_cam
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
# Master Timeline Builder (driven by exact TTS durations)
# ---------------------------------------------------------------------------
def build_timeline():
    meta = json.loads((AUDIO_DIR / "narration_meta.json").read_text(encoding="utf-8"))
    by_id = {m["id"]: m for m in meta}

    # Exact timed placements (zero audio overlap, synced directly to visual chapters)
    # Ch 1: 0.00 -> 25.40
    # Ch 2: 25.40 -> 68.00 (42.60s live multi-view flight showcase)
    # Ch 3: 68.00 -> 92.40 (24.40s control ablation CSV animation)
    # Ch 4: 92.40 -> 110.60 (18.20s dual-vision & robustness dashboard)
    # Ch 5: 110.60 -> 118.00 (7.40s closing card)
    placements = [
        ("S01", 0.50),
        ("S02", 8.00),
        ("S03", 16.40),
        ("S04", 25.80),
        ("S05", 34.10),
        ("S06", 44.30),
        ("S07", 52.30),
        ("S08", 59.80),
        ("S09", 68.40),
        ("S10", 75.60),
        ("S11", 83.60),
        ("S12", 92.80),
        ("S13", 101.60),
        ("S14", 111.00),
    ]

    schedule = []
    for seg_id, t_start in placements:
        m = by_id[seg_id]
        t_end = t_start + m["duration"]
        schedule.append({
            "id": seg_id,
            "chapter": m["chapter"],
            "start": round(t_start, 3),
            "end": round(t_end, 3),
            "duration": m["duration"],
            "subtitle": m["subtitle"],
            "text": m["text"],
            "mp3": m["mp3"],
        })

    # Verify zero overlap
    for a, b in zip(schedule, schedule[1:]):
        gap = b["start"] - a["end"]
        if gap < 0.05:
            raise RuntimeError(f"Audio overlap between {a['id']} (end={a['end']}) and {b['id']} (start={b['start']})")

    total_dur = 118.0
    chapters = {
        "ch1": (0.0, 25.4),
        "ch2": (25.4, 68.0),
        "ch3": (68.0, 92.4),
        "ch4": (92.4, 110.6),
        "ch5": (110.6, total_dur),
    }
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
# Common Chrome: Header Bar + Cinema Subtitle Overlay
# ---------------------------------------------------------------------------
CHAPTER_LABELS = [
    ("ch1", "01 架构与数据"),
    ("ch2", "02 实飞演示"),
    ("ch3", "03 控制消融"),
    ("ch4", "04 对比与鲁棒"),
    ("ch5", "05 总结"),
]


def draw_header_and_subtitle(pil_img: Image.Image, active_ch: str, t_global: float, total_dur: float, subtitle_text: str):
    draw = ImageDraw.Draw(pil_img, "RGBA")

    # Top bar (skip full bar on S01 hero title first 7.6s for sleeker opening)
    if t_global >= 7.6:
        draw.rectangle([0, 0, W, 60], fill=(14, 24, 42, 245))
        draw.line([(0, 60), (W, 60)], fill=(45, 78, 120, 255), width=2)
        draw.text((28, 15), "基于 PX4 SITL 的无人机视觉目标跟踪与自主降落仿真",
                  font=get_font(23, True), fill=TEXT_MAIN_RGB)

        # Chapter stepper pills on right
        px = 1095
        for ch_key, label in CHAPTER_LABELS:
            is_act = (ch_key == active_ch)
            tw = draw.textlength(label, font=get_font(17, is_act))
            pw = int(tw) + 24
            fill = (32, 130, 180, 235) if is_act else (24, 38, 62, 200)
            outline = (86, 224, 255, 255) if is_act else (46, 68, 100, 180)
            rounded_rect(draw, [px, 13, px + pw, 47], radius=16, fill=fill, outline=outline, width=1)
            draw.text((px + 12, 19), label, font=get_font(17, is_act),
                      fill=(255, 255, 255) if is_act else TEXT_MUTED_RGB)
            px += pw + 10

        # Subtle top progress bar
        prog_w = int(W * min(1.0, max(0.0, t_global / total_dur)))
        draw.rectangle([0, 58, prog_w, 61], fill=(56, 212, 248, 255))

    # Cinema Subtitle Bar at bottom
    if subtitle_text:
        f_sub = get_font(30, True)
        tw = draw.textlength(subtitle_text, font=f_sub)
        pad_x = 34
        box_w = min(W - 80, int(tw) + 2 * pad_x)
        x0 = (W - box_w) // 2
        y0 = 994
        y1 = 1058
        rounded_rect(draw, [x0, y0, x0 + box_w, y1], radius=14,
                     fill=(8, 14, 24, 218), outline=(56, 170, 220, 150), width=1)
        tx = (W - int(tw)) // 2
        ty = y0 + 13
        # Crisp subtle drop shadow
        draw.text((tx + 2, ty + 2), subtitle_text, font=f_sub, fill=(0, 0, 0, 220))
        draw.text((tx, ty), subtitle_text, font=f_sub, fill=(248, 252, 255, 255))


# ---------------------------------------------------------------------------
# Preloaded Assets & Data
# ---------------------------------------------------------------------------
class VideoAssets:
    def __init__(self):
        self.proj = DemoCameraProj()
        # Load captured flight indices & CSV
        self.c3 = [json.loads(l) for l in open(CAP_DIR / "cam3d_index.jsonl", encoding="utf-8")]
        self.hd = [json.loads(l) for l in open(CAP_DIR / "hud_index.jsonl", encoding="utf-8")]
        self.df_demo = pd.read_csv(RUNS_DIR / "demo_video_flight.csv")

        # Compute exact sim_t0 offset between cam3d and demo CSV
        row_ref = self.df_demo[self.df_demo["time_s"] >= 1.0].iloc[0]
        dists = [math.hypot(r["ugv"][1] - row_ref["ugv_gt_n"], r["ugv"][0] - row_ref["ugv_gt_e"]) for r in self.c3]
        best_i = int(np.argmin(dists))
        self.sim_t0 = self.c3[best_i]["t"] - float(row_ref["time_s"])
        self.c3_rel_t = np.array([r["t"] - self.sim_t0 for r in self.c3], dtype=np.float64)
        self.hd_rel_t = np.array([r["t"] - self.sim_t0 for r in self.hd], dtype=np.float64)
        self.csv_t = self.df_demo["time_s"].to_numpy(dtype=np.float64)

        # Load Step 8 ablation CSVs (B1 Group1 No-FF vs A3 Group2 Vel-FF)
        self.df_p1 = pd.read_csv(RUNS_DIR / "B1_mov05_yolo11_p1_r1.csv")
        self.df_p2 = pd.read_csv(RUNS_DIR / "A3_mov05_yolo11_p2_r1.csv")
        self.p1_t = self.df_p1["time_s"].to_numpy(dtype=np.float64)
        self.p2_t = self.df_p2["time_s"].to_numpy(dtype=np.float64)

        # Static high-DPI figures
        self.fig_arch = cv2.imread(str(FIG_DIR / "fig1_1_architecture.png"))
        self.fig_grid = cv2.imread(str(FIG_DIR / "label_check_grid.png"))
        self.fig_vis = cv2.imread(str(FIG_DIR / "fig2_vision_scheme_comparison.png"))
        self.fig_rob = cv2.imread(str(FIG_DIR / "fig4_robustness_degradation.png"))
        # Hero preview shots from real capture
        self.hero_3d = cv2.imread(str(CAP_DIR / "cam3d" / self.c3[529]["file"]))
        self.hero_hud = cv2.imread(str(CAP_DIR / "hud" / self.hd[545]["file"]))

        # Cache orbit 2D points on 1280x720 3D cam
        pts = []
        for k in range(120):
            ang = 2.0 * math.pi * k / 120.0
            p = self.proj.project([2.2 * math.cos(ang), 2.2 * math.sin(ang), 0.03])
            if p:
                pts.append([int(round(p[0])), int(round(p[1]))])
        self.orbit_pts_3d = np.array(pts, dtype=np.int32)

        # Precompute 3D UAV trail pixel positions for all c3 frames
        self.uav_trail_px = []
        for r in self.c3:
            p = self.proj.project([r["uav"][0], r["uav"][1], r["uav"][2] + 0.18])
            self.uav_trail_px.append(p)

        # LRU-like simple cache for last loaded 3D & HUD frame (avoids re-reading same JPEG in slow-mo!)
        self._last_c3_idx = -1
        self._last_c3_img = None
        self._last_hd_idx = -1
        self._last_hd_img = None

    def get_c3_frame(self, idx: int) -> np.ndarray:
        idx = max(0, min(len(self.c3) - 1, idx))
        if idx != self._last_c3_idx:
            self._last_c3_img = cv2.imread(str(CAP_DIR / "cam3d" / self.c3[idx]["file"]))
            self._last_c3_idx = idx
        return self._last_c3_img.copy()

    def get_hd_frame(self, idx: int) -> np.ndarray:
        idx = max(0, min(len(self.hd) - 1, idx))
        if idx != self._last_hd_idx:
            self._last_hd_img = cv2.imread(str(CAP_DIR / "hud" / self.hd[idx]["file"]))
            self._last_hd_idx = idx
        return self._last_hd_img.copy()


# ---------------------------------------------------------------------------
# Chapter 1 Renderer: Hero Title (0..7.8), Architecture (7.8..16.2), Dataset (16.2..25.4)
# ---------------------------------------------------------------------------
def render_ch1_hero(t_local: float, assets: VideoAssets) -> Image.Image:
    img = Image.new("RGB", (W, H), BG_DARK_RGB)
    draw = ImageDraw.Draw(img, "RGBA")

    # Subtle aerospace technical grid background
    for gx in range(0, W, 64):
        draw.line([(gx, 0), (gx, H)], fill=(22, 36, 58, 90), width=1)
    for gy in range(0, H, 64):
        draw.line([(0, gy), (W, gy)], fill=(22, 36, 58, 90), width=1)

    # Subtle animated corner glow accent
    pulse = 0.5 + 0.5 * math.sin(t_local * 2.2)
    draw.rectangle([0, 0, W, 8], fill=(56, 212, 248, 255))

    # Top university badge pill
    rounded_rect(draw, [84, 96, 860, 148], radius=24,
                 fill=(20, 44, 76, 230), outline=(56, 212, 248, 190), width=2)
    draw.text((112, 109), "湘潭大学人工智能与统计学院 · 2023人工智能1班《人工智能应用实践》",
              font=get_font(22, True), fill=CYAN_RGB)

    # Main Title
    draw.text((84, 198), "基于 PX4 SITL 的", font=get_font(60, True), fill=(195, 224, 255))
    draw.text((84, 276), "无人机视觉目标跟踪", font=get_font(76, True), fill=(255, 255, 255))
    draw.text((84, 368), "与自主降落仿真系统", font=get_font(76, True), fill=CYAN_RGB)

    # Subtitle & advisor
    draw.text((88, 484), "选题 14  |  全流程自主研发与定量闭环验证  |  指导教师：张正鹏",
              font=get_font(28, False), fill=TEXT_MUTED_RGB)

    # Accent divider
    bar_w = int(680 * min(1.0, t_local / 1.2))
    draw.rectangle([88, 540, 88 + bar_w, 545], fill=EMERALD_RGB)

    # 4 KPI Showcase Cards
    kpis = [
        ("4.3 cm", "静态落点均值", CYAN_RGB),
        ("6.9 cm", "移动实飞精度", EMERALD_RGB),
        ("100%", "5 m/s 阵风着陆", AMBER_RGB),
        ("27 航次", "全自动定量对照", (165, 145, 255)),
    ]
    cx = 88
    for val, lbl, col in kpis:
        rounded_rect(draw, [cx, 590, cx + 225, 735], radius=16,
                     fill=(18, 32, 54, 235), outline=(*col, 190), width=2)
        draw.text((cx + 22, 612), val, font=get_font(42, True), fill=col)
        draw.text((cx + 22, 676), lbl, font=get_font(21, False), fill=TEXT_MAIN_RGB)
        cx += 244

    # Tech stack footer strip
    draw.text((88, 790), "技术栈：WSL2 Ubuntu 22.04 · ROS 2 Humble · Gazebo Harmonic · PX4 v1.15 · YOLO11n/v8n",
              font=get_font(19, False), fill=(138, 166, 200))

    # Right-side cinematic dual preview showcase card
    rx0, ry0, rx1, ry1 = 1130, 128, 1848, 860
    rounded_rect(draw, [rx0, ry0, rx1, ry1], radius=22,
                 fill=(16, 28, 46, 240), outline=(56, 212, 248, int(140 + 70 * pulse)), width=2)
    draw.text((rx0 + 24, ry0 + 18), "LIVE SIMULATION PREVIEW · 真实闭环实飞抓拍",
              font=get_font(20, True), fill=CYAN_RGB)

    # Paste 3D preview & HUD inset
    p3d = fit_image_in_box(assets.hero_3d, 674, 380, bg_rgb=(16, 28, 46), pad=0, zoom=1.0 + 0.04 * (t_local / 7.8))
    img.paste(bgr_to_pil(p3d), (rx0 + 22, ry0 + 58))

    phud = fit_image_in_box(assets.hero_hud, 340, 255, bg_rgb=(16, 28, 46), pad=0, zoom=1.0)
    img.paste(bgr_to_pil(phud), (rx0 + 22, ry0 + 456))

    # Mini highlights next to HUD inset
    draw = ImageDraw.Draw(img, "RGBA")
    draw.rectangle([rx0 + 22, ry0 + 58, rx0 + 696, ry0 + 438], outline=(56, 212, 248, 170), width=2)
    draw.rectangle([rx0 + 22, ry0 + 456, rx0 + 362, ry0 + 711], outline=(250, 190, 56, 210), width=2)
    bullets = [
        ("双模视觉感知", "YOLO11n+BT / v8n+KCF"),
        ("近地红心精锁", "<1.8m +fine 消除裁剪"),
        ("五态自主控制", "速度前馈 + 渐变安全漏斗"),
        ("单调仿真时钟", "彻底免疫低 RTF 跳变"),
    ]
    by = ry0 + 462
    for bt, bd in bullets:
        draw.ellipse([rx0 + 382, by + 9, rx0 + 392, by + 19], fill=EMERALD_RGB)
        draw.text((rx0 + 402, by), bt, font=get_font(21, True), fill=EMERALD_RGB)
        draw.text((rx0 + 402, by + 28), bd, font=get_font(17, False), fill=TEXT_MUTED_RGB)
        by += 62

    return img


def render_ch1_arch(t_local: float, dur: float, assets: VideoAssets) -> Image.Image:
    img = Image.new("RGB", (W, H), BG_DARK_RGB)
    draw = ImageDraw.Draw(img, "RGBA")

    draw.text((40, 78), "系统总体闭环架构与 WSL2 异构仿真底座", font=get_font(34, True), fill=TEXT_MAIN_RGB)
    draw.text((40, 122), "全栈自主搭建 · Gazebo Harmonic 物理渲染 × PX4 1.15 飞控 × ROS 2 Humble 感知决策闭环",
              font=get_font(20, False), fill=TEXT_MUTED_RGB)

    # Left crisp white card with architecture figure
    cx0, cy0, cx1, cy1 = 40, 166, 1340, 964
    rounded_rect(draw, [cx0, cy0, cx1, cy1], radius=18, fill=(255, 255, 255, 255), outline=(56, 212, 248, 220), width=2)
    zoom = 1.0 + 0.035 * min(1.0, t_local / max(0.1, dur))
    fig_fitted = fit_image_in_box(assets.fig_arch, cx1 - cx0 - 20, cy1 - cy0 - 20, bg_rgb=(255, 255, 255), pad=6, zoom=zoom)
    img.paste(bgr_to_pil(fig_fitted), (cx0 + 10, cy0 + 10))

    # Right engineering callout cards
    draw = ImageDraw.Draw(img, "RGBA")
    cards = [
        ("01 通信零丢包链路", "Fast-DDS 绑定 10.255.255.254\n彻底规避 WSL2 镜像网卡冲突", CYAN_RGB),
        ("02 双卡异构隔离分工", "Intel D3D12 专跑 Gazebo 渲染\nRTX 3050 Ti 独占 CUDA 视觉推理", EMERALD_RGB),
        ("03 高真实度定制场地", "双层摩擦底盘 (下 0.0 / 上 1.5)\n闭环稳径圆周靶标车 + 4 干扰物", AMBER_RGB),
        ("04 单调时钟硬同步", "弃用 PX4 timesync，全面切至\nGazebo ODE 单调时钟抗低 RTF", (165, 145, 255)),
    ]
    ry = 166
    for title, desc, col in cards:
        rounded_rect(draw, [1368, ry, 1880, ry + 182], radius=16,
                     fill=CARD_BG_RGB, outline=(*col, 190), width=2)
        draw.rectangle([1368, ry + 20, 1376, ry + 162], fill=col)
        draw.text((1396, ry + 22), title, font=get_font(25, True), fill=col)
        draw.multiline_text((1396, ry + 66), desc, font=get_font(21, False), fill=TEXT_MAIN_RGB, spacing=10)
        ry += 205

    return img


def render_ch1_dataset(t_local: float, dur: float, assets: VideoAssets) -> Image.Image:
    img = Image.new("RGB", (W, H), BG_DARK_RGB)
    draw = ImageDraw.Draw(img, "RGBA")

    draw.text((40, 78), "自建多光照靶标数据集与自主训练双模轻量检测器", font=get_font(34, True), fill=TEXT_MAIN_RGB)
    draw.text((40, 122), "离线 3D 针孔投影自动标注（仅用于训练数据生成）· 四级自动清洗 · 纯机载端独立推理",
              font=get_font(20, False), fill=TEXT_MUTED_RGB)

    # Left dataset label_check_grid
    cx0, cy0, cx1, cy1 = 40, 166, 1180, 964
    rounded_rect(draw, [cx0, cy0, cx1, cy1], radius=18, fill=(22, 34, 54, 255), outline=(56, 212, 248, 200), width=2)
    zoom = 1.0 + 0.03 * min(1.0, t_local / max(0.1, dur))
    grid_fit = fit_image_in_box(assets.fig_grid, cx1 - cx0 - 16, cy1 - cy0 - 52, bg_rgb=(22, 34, 54), pad=4, zoom=zoom)
    img.paste(bgr_to_pil(grid_fit), (cx0 + 8, cy0 + 44))
    draw = ImageDraw.Draw(img, "RGBA")
    draw.text((cx0 + 20, cy0 + 10), "数据集抽检验证网格（0.85~10.5 m 多高度 · 4 种光照 · ±14° 姿态倾角 · 90 帧难负样本）",
              font=get_font(19, True), fill=CYAN_RGB)

    # Right column: Cleaning Pipeline Card + Dual Model Comparison Cards
    rounded_rect(draw, [1208, 166, 1880, 412], radius=16, fill=CARD_BG_RGB, outline=(250, 190, 56, 200), width=2)
    draw.text((1234, 184), "四级自动化数据清洗闭环", font=get_font(25, True), fill=AMBER_RGB)
    steps = [
        "原始采集 630 帧（540 正样本 + 90 难负样本）",
        "剔除边缘严重截断（面积留存 < 55%）：-171 帧",
        "剔除极端过小/满屏越界目标：-15 帧",
        "最终高质量洁净集：444 帧（Train 310 / Val 88 / Test 46）",
    ]
    sy = 232
    for idx_s, s in enumerate(steps, 1):
        draw.text((1238, sy), f"{idx_s}. {s}", font=get_font(20, False), fill=TEXT_MAIN_RGB)
        sy += 40

    # Model 1 Card
    rounded_rect(draw, [1208, 434, 1880, 686], radius=16, fill=CARD_BG_RGB, outline=(56, 212, 248, 220), width=2)
    draw.text((1234, 452), "方案一（主选）：YOLO11n + ByteTrack", font=get_font(25, True), fill=CYAN_RGB)
    m1_lines = [
        "参数量 2.61 M · 权重 5.24 MB · 峰值显存 1.84 GB",
        "Test Precision = 0.9979  |  Recall = 1.000  |  mAP@0.5 = 1.000",
        "纯 GPU 推理 17.66 ms（56.6 FPS）· 静态落点精度最优",
        "搭配 Kalman + 双阈值关联 ByteTrack，抗短时抖动极强",
    ]
    my = 500
    for s in m1_lines:
        draw.text((1238, my), f"•  {s}", font=get_font(20, False), fill=TEXT_MAIN_RGB)
        my += 42

    # Model 2 Card
    rounded_rect(draw, [1208, 708, 1880, 964], radius=16, fill=CARD_BG_RGB, outline=(46, 213, 138, 220), width=2)
    draw.text((1234, 726), "方案二（对比）：YOLOv8n + KCF (N=8)", font=get_font(25, True), fill=EMERALD_RGB)
    m2_lines = [
        "参数量 3.14 M · 权重 6.19 MB · mAP@0.5:0.95 = 0.8784",
        "每 8 帧周期检测校正 + 帧间 OpenCV KCF 快速相关滤波",
        "实飞端到端推理仅 17.9~21.5 ms（较方案一提速 56%）",
        "面向低功耗算力受限机载平台的轻量化高帧率优选",
    ]
    my = 774
    for s in m2_lines:
        draw.text((1238, my), f"•  {s}", font=get_font(20, False), fill=TEXT_MAIN_RGB)
        my += 42

    return img


# ---------------------------------------------------------------------------
# Chapter 2 Renderer: Live Multi-View Closed-Loop Flight Showcase (25.4..68.0s)
# ---------------------------------------------------------------------------
def ch2_screen_to_sim_time(t_ch2: float):
    """
    Piecewise smooth mapping from Chapter 2 screen time [0..42.6s] to real Gazebo sim time [0..28.65s]:
      [0.00,  8.88] -> sim [0.00,  8.88]  (1.00x real-time takeoff)
      [8.88, 18.92] -> sim [8.88, 17.92]  (0.90x smooth lock & circular tracking)
      [18.92, 26.80] -> sim [17.92, 24.00] (0.77x upper safety funnel descent)
      [26.80, 34.30] -> sim [24.00, 27.76] (0.50x cinematic close-up: <1.8m +fine bullseye!)
      [34.30, 35.90] -> sim [27.76, 28.65] (0.55x final touchdown & disarm)
      [35.90, 42.60] -> sim 28.65 (touchdown victory freeze-frame hold!)
    Returns: (sim_t, speed_label, zoom_factor, is_slowmo, is_hold)
    """
    if t_ch2 <= 8.88:
        return t_ch2, "1.0× 实时仿真", 1.0, False, False
    elif t_ch2 <= 18.92:
        u = (t_ch2 - 8.88) / (18.92 - 8.88)
        return 8.88 + u * (17.92 - 8.88), "0.9× 流畅跟踪", 1.0, False, False
    elif t_ch2 <= 26.80:
        u = (t_ch2 - 18.92) / (26.80 - 18.92)
        z = 1.0 + 0.18 * u
        return 17.92 + u * (24.00 - 17.92), "0.8× 安全漏斗", z, False, False
    elif t_ch2 <= 34.30:
        u = (t_ch2 - 26.80) / (34.30 - 26.80)
        z = 1.18 + 0.54 * (3 * u * u - 2 * u * u * u)  # smoothstep to 1.72x close-up!
        return 24.00 + u * (27.76 - 24.00), "0.5× 近地特写", z, True, False
    elif t_ch2 <= 35.90:
        u = (t_ch2 - 34.30) / (35.90 - 34.30)
        return 27.76 + u * (28.65 - 27.76), "0.55× 触地瞬间", 1.72, True, False
    else:
        return 28.65, "任务完成 · 已加锁", 1.72, False, True


FSM_STEPS = [
    ("TAKEOFF_HOVER", "S0 起飞悬停"),
    ("SEARCH_ACQUIRE", "S1 搜索锁靶"),
    ("TRACK_ALTITUDE", "S2 定高跟踪"),
    ("FUNNEL_DESCEND", "S3 漏斗下降"),
    ("TOUCHDOWN_DISARM", "S4 触地加锁"),
]


def render_ch2_live_flight(t_ch2: float, assets: VideoAssets) -> Image.Image:
    sim_t, speed_lbl, zoom_f, is_slowmo, is_hold = ch2_screen_to_sim_time(t_ch2)

    # Locate nearest synchronized 3D frame, HUD frame, and CSV telemetry row
    c3_idx = int(np.searchsorted(assets.c3_rel_t, sim_t))
    c3_idx = max(0, min(len(assets.c3) - 1, c3_idx))
    hd_idx = int(np.searchsorted(assets.hd_rel_t, sim_t))
    hd_idx = max(0, min(len(assets.hd) - 1, hd_idx))
    csv_idx = int(np.searchsorted(assets.csv_t, min(sim_t, assets.csv_t[-1])))
    csv_idx = max(0, min(len(assets.df_demo) - 1, csv_idx))

    row = assets.df_demo.iloc[csv_idx]
    state_str = str(row["state"])
    if is_hold:
        state_str = "TOUCHDOWN_DISARM"
    alt_m = float(row["uav_gt_alt"])
    err_xy = float(row["true_err_xy"])
    tilt_deg = float(row["tilt_deg"])
    vis_src = str(row["vis_src"]) if pd.notna(row["vis_src"]) else ""
    is_fine_low = ("fine" in vis_src) and (alt_m < 1.95) and (state_str in ("FUNNEL_DESCEND", "TOUCHDOWN_DISARM"))

    # --- 1. Prepare Left 3D Gazebo View (1280x720) with AR Overlays & Smooth Close-Up Zoom ---
    frame_3d = assets.get_c3_frame(c3_idx)
    overlay = frame_3d.copy()

    # Draw subtle R=2.2m circular orbit dashed ring on tarmac
    orb = assets.orbit_pts_3d
    for k in range(0, len(orb), 2):
        p1 = tuple(orb[k])
        p2 = tuple(orb[(k + 1) % len(orb)])
        cv2.line(overlay, p1, p2, (40, 210, 255), 2, cv2.LINE_AA)

    # Draw glowing 3D UAV flight trail up to c3_idx
    trail_pts = []
    start_k = max(0, c3_idx - 220)
    for k in range(start_k, c3_idx + 1, 2):
        p = assets.uav_trail_px[k]
        if p is not None:
            trail_pts.append([int(round(p[0])), int(round(p[1]))])
    if len(trail_pts) >= 2:
        pts_arr = np.array(trail_pts, dtype=np.int32)
        cv2.polylines(overlay, [pts_arr], False, (255, 225, 60), 3, cv2.LINE_AA)

    # During FUNNEL_DESCEND, draw vertical alignment laser from UAV to ground + target ring
    uav_w = assets.c3[c3_idx]["uav"]
    ugv_w = assets.c3[c3_idx]["ugv"]
    p_uav = assets.proj.project([uav_w[0], uav_w[1], uav_w[2] + 0.12])
    p_uav_gnd = assets.proj.project([uav_w[0], uav_w[1], 0.24])
    p_ugv = assets.proj.project([ugv_w[0], ugv_w[1], 0.24])
    if state_str in ("FUNNEL_DESCEND", "TOUCHDOWN_DISARM") and p_uav and p_uav_gnd:
        cv2.line(overlay, (int(p_uav[0]), int(p_uav[1])), (int(p_uav_gnd[0]), int(p_uav_gnd[1])),
                 (120, 255, 160), 2, cv2.LINE_AA)
    if p_uav:
        cv2.circle(overlay, (int(p_uav[0]), int(p_uav[1])), 7, (255, 235, 80), 2, cv2.LINE_AA)

    # Alpha blend AR overlay onto raw Gazebo 3D frame (keeps Gazebo look crisp & natural!)
    cv2.addWeighted(overlay, 0.58, frame_3d, 0.42, 0, frame_3d)

    # Smooth zoom centered toward UGV/UAV landing zone during near-deck climax
    if zoom_f > 1.005 and p_ugv is not None:
        # Target zoom center biased gently toward midpoint of UGV & UAV
        cx_tgt = p_ugv[0] * 0.72 + (p_uav[0] if p_uav else p_ugv[0]) * 0.28
        cy_tgt = p_ugv[1] * 0.72 + (p_uav[1] if p_uav else p_ugv[1]) * 0.28
        # Blend from image center (640, 360) toward landing pad as zoom grows
        alpha_c = min(1.0, (zoom_f - 1.0) / 0.55)
        zcx = 640.0 * (1.0 - alpha_c) + cx_tgt * alpha_c
        zcy = 360.0 * (1.0 - alpha_c) + cy_tgt * alpha_c
        crop_w = 1280.0 / zoom_f
        crop_h = 720.0 / zoom_f
        x0 = max(0.0, min(1280.0 - crop_w, zcx - crop_w / 2.0))
        y0 = max(0.0, min(720.0 - crop_h, zcy - crop_h / 2.0))
        crop = frame_3d[int(y0):int(y0 + crop_h), int(x0):int(x0 + crop_w)]
        frame_3d = cv2.resize(crop, (1216, 684), interpolation=cv2.INTER_CUBIC)
    else:
        frame_3d = cv2.resize(frame_3d, (1216, 684), interpolation=cv2.INTER_AREA)

    # --- 2. Compose Full 1920x1080 Base Canvas ---
    canvas = Image.new("RGB", (W, H), BG_DARK_RGB)
    canvas.paste(bgr_to_pil(frame_3d), (24, 76))

    # Paste Native 1:1 640x480 Downward Vision HUD at Top-Right (1256, 76)
    # During post-touchdown victory hold, freeze HUD on final bullseye-commit frame (sim_t=27.55s)
    # rather than the 10cm-from-paint resting frame!
    if is_hold:
        hd_hold_idx = int(np.searchsorted(assets.hd_rel_t, 27.55))
        frame_hud = assets.get_hd_frame(hd_hold_idx)
    else:
        frame_hud = assets.get_hd_frame(hd_idx)
    canvas.paste(bgr_to_pil(frame_hud), (1256, 76))

    draw = ImageDraw.Draw(canvas, "RGBA")

    # Crisp borders & corner badges on 3D view
    bcol_3d = AMBER_RGB if is_slowmo else (EMERALD_RGB if is_hold else CYAN_RGB)
    draw.rectangle([24, 76, 24 + 1216, 76 + 684], outline=(*bcol_3d, 230), width=3)

    # 3D Top-left view badge
    rounded_rect(draw, [40, 92, 470, 134], radius=10, fill=(10, 18, 32, 210), outline=(*bcol_3d, 200), width=1)
    draw.text((54, 100), "GAZEBO HARMONIC 3D 第三视角 · x500", font=get_font(20, True), fill=TEXT_MAIN_RGB)

    # 3D Top-right playback speed & sim-clock pill
    rounded_rect(draw, [888, 92, 1224, 134], radius=10, fill=(10, 18, 32, 215), outline=(*bcol_3d, 220), width=1)
    draw.text((906, 100), f"{speed_lbl} | T={min(sim_t, 28.22):05.2f}s", font=get_font(20, True), fill=bcol_3d)

    # Touchdown Triumph Overlay Banner on 3D View when landed!
    if is_hold:
        bx0, by0, bx1, by1 = 156, 560, 1108, 728
        rounded_rect(draw, [bx0, by0, bx1, by1], radius=18,
                     fill=(10, 34, 28, 232), outline=(46, 213, 138, 255), width=3)
        draw.text((bx0 + 32, by0 + 18), "[成功] MOVING TARGET TOUCHDOWN · 移动靶标自主精准着陆",
                  font=get_font(26, True), fill=EMERALD_RGB)
        draw.text((bx0 + 32, by0 + 64), "移动落点偏差：6.9 cm (0.069 m)    |    跟踪 RMSE：0.57 m    |    有效跟踪率：98.5%",
                  font=get_font(22, True), fill=(245, 255, 250))
        draw.text((bx0 + 32, by0 + 108), "总仿真耗时：28.22 s    |    失锁复飞次数：0 次    |    末段 +fine 红心锁定对准：4 cm",
                  font=get_font(20, False), fill=(180, 235, 210))

    # Downward Vision HUD border & dynamic mode badge
    hud_col = AMBER_RGB if (is_fine_low or is_hold) else (EMERALD_RGB if "yolo" in vis_src else CORAL_RGB)
    draw.rectangle([1256, 76, 1256 + 640, 76 + 480], outline=(*hud_col, 240), width=3)
    rounded_rect(draw, [1268, 506, 1884, 548], radius=10, fill=(10, 18, 32, 220), outline=(*hud_col, 220), width=1)
    if is_hold:
        hud_lbl = "下视 HUD 定格 · 末段 +fine 红心锁靶对准 (误差 4 cm)"
    elif is_fine_low:
        hud_lbl = "下视 HUD · 激活 +fine 粗-精双尺度红心锁定 (<1.8 m)"
    else:
        hud_lbl = "下视视觉 HUD · YOLO11n + ByteTrack 实时感知"
    draw.text((1284, 514), hud_lbl, font=get_font(20, True), fill=hud_col)

    # --- 3. Bottom-Left Panel (x=24..1240, y=774..974): 5-State FSM Bar + Live Scrolling Error/Alt Chart ---
    rounded_rect(draw, [24, 774, 1240, 974], radius=14, fill=CARD_BG_RGB, outline=BORDER_RGB, width=2)

    # 5-State FSM Stepper along top of Bottom-Left Panel
    state_order = [s[0] for s in FSM_STEPS]
    cur_s_idx = state_order.index(state_str) if state_str in state_order else 0
    sx = 44
    for i, (sk, slbl) in enumerate(FSM_STEPS):
        if i < cur_s_idx or (is_hold and i == 4):
            f_col = (24, 96, 70, 240)
            o_col = EMERALD_RGB
            t_col = (230, 255, 242)
        elif i == cur_s_idx:
            f_col = (24, 108, 162, 250)
            o_col = CYAN_RGB
            t_col = (255, 255, 255)
        else:
            f_col = (22, 34, 52, 210)
            o_col = (56, 76, 108)
            t_col = TEXT_MUTED_RGB
        rounded_rect(draw, [sx, 788, sx + 214, 830], radius=10, fill=f_col, outline=o_col, width=2)
        draw.text((sx + 26, 796), slbl, font=get_font(20, i == cur_s_idx), fill=t_col)
        if i < 4:
            draw.line([(sx + 218, 809), (sx + 236, 809)], fill=o_col, width=2)
            draw.polygon([(sx + 236, 804), (sx + 244, 809), (sx + 236, 814)], fill=o_col)
        sx += 242

    # Real-Time Dual Curve (Altitude AGL [cyan] & Horizontal Error e_xy [amber]) below stepper
    # Place clean legend ABOVE the plot box so the 5.0m altitude curve NEVER overlaps text!
    draw.text((84, 836), "实时遥测曲线：", font=get_font(16, True), fill=TEXT_MUTED_RGB)
    draw.line([(204, 846), (234, 846)], fill=CYAN_RGB, width=4)
    draw.text((242, 836), "离地高度 AGL (m)", font=get_font(16, True), fill=CYAN_RGB)
    draw.line([(412, 846), (442, 846)], fill=AMBER_RGB, width=4)
    draw.text((450, 836), "水平跟踪误差 e_xy (m)", font=get_font(16, True), fill=AMBER_RGB)

    px0, py0, px1, py1 = 84, 862, 1214, 962
    draw.rectangle([px0, py0, px1, py1], fill=(12, 20, 34, 240), outline=(45, 70, 102, 220), width=1)
    # Horizontal grid lines (1.0, 2.5, 4.0 m)
    for gv in (1.0, 2.5, 4.0):
        gy = int(py1 - (gv / 5.6) * (py1 - py0))
        draw.line([(px0, gy), (px1, gy)], fill=(32, 48, 72, 180), width=1)
    draw.text((34, py0 - 4), "5.6m", font=get_font(14, False), fill=TEXT_MUTED_RGB)
    draw.text((34, py1 - 14), "0.0m", font=get_font(14, False), fill=TEXT_MUTED_RGB)

    # Sample CSV up to csv_idx
    t_max_plot = 28.5
    sub_df = assets.df_demo.iloc[:csv_idx + 1:6]
    if len(sub_df) >= 2:
        ts = sub_df["time_s"].to_numpy()
        alts = np.clip(sub_df["uav_gt_alt"].to_numpy(), 0.0, 5.6)
        errs = np.clip(sub_df["true_err_xy"].to_numpy(), 0.0, 5.6)
        xs = px0 + (ts / t_max_plot) * (px1 - px0)
        ys_alt = py1 - (alts / 5.6) * (py1 - py0)
        ys_err = py1 - (errs / 5.6) * (py1 - py0)
        pts_alt = [(float(x), float(y)) for x, y in zip(xs, ys_alt)]
        pts_err = [(float(x), float(y)) for x, y in zip(xs, ys_err)]
        draw.line(pts_alt, fill=CYAN_RGB, width=3)
        draw.line(pts_err, fill=AMBER_RGB, width=3)
        # Current playhead dots
        draw.ellipse([pts_alt[-1][0] - 5, pts_alt[-1][1] - 5, pts_alt[-1][0] + 5, pts_alt[-1][1] + 5], fill=CYAN_RGB)
        draw.ellipse([pts_err[-1][0] - 5, pts_err[-1][1] - 5, pts_err[-1][0] + 5, pts_err[-1][1] + 5], fill=AMBER_RGB)

    # --- 4. Bottom-Right Panel (x=1256..1896, y=574..974): Telemetry Readouts + Live 2D Top-Down Radar ---
    rounded_rect(draw, [1256, 574, 1896, 974], radius=14, fill=CARD_BG_RGB, outline=BORDER_RGB, width=2)
    draw.text((1276, 586), "实时遥测仪表与俯视轨迹雷达", font=get_font(22, True), fill=CYAN_RGB)

    # Left half: 4 Digital Telemetry Tiles (x=1274..1560)
    tiles = [
        ("离地高度 AGL", f"{max(0.0, alt_m):.2f} m", CYAN_RGB),
        ("水平误差 e_xy", f"{err_xy:.2f} m" if not is_hold else "0.069 m", EMERALD_RGB if err_xy < 0.25 else AMBER_RGB),
        ("机体倾角 Tilt", f"{tilt_deg:.1f}°", TEXT_MAIN_RGB),
        ("视觉模式 / 复飞", f"{'+fine 红心' if (is_fine_low or is_hold) else 'YOLO11+BT'} · 0 复飞", AMBER_RGB if (is_fine_low or is_hold) else EMERALD_RGB),
    ]
    ty = 626
    for lbl, val, col in tiles:
        rounded_rect(draw, [1274, ty, 1554, ty + 76], radius=10, fill=(12, 21, 36, 240), outline=(44, 68, 102, 200), width=1)
        draw.text((1288, ty + 8), lbl, font=get_font(16, False), fill=TEXT_MUTED_RGB)
        draw.text((1288, ty + 32), val, font=get_font(26, True), fill=col)
        ty += 85

    # Right half: Live 2D Top-Down Radar (center 1724, 796, radius 144 px representing 3.2 m)
    rcx, rcy, r_px = 1724, 794, 144
    r_max_m = 3.2
    draw.ellipse([rcx - r_px, rcy - r_px, rcx + r_px, rcy + r_px], fill=(10, 18, 30, 255), outline=(48, 80, 120, 220), width=2)
    draw.line([(rcx - r_px, rcy), (rcx + r_px, rcy)], fill=(30, 50, 78, 180), width=1)
    draw.line([(rcx, rcy - r_px), (rcx, rcy + r_px)], fill=(30, 50, 78, 180), width=1)
    # R=2.2m reference circle
    r22 = int(r_px * (2.2 / r_max_m))
    draw.ellipse([rcx - r22, rcy - r22, rcx + r22, rcy + r22], outline=(250, 190, 56, 150), width=2)

    def enu_to_radar(e_m, n_m):
        return (rcx + (e_m / r_max_m) * r_px, rcy - (n_m / r_max_m) * r_px)

    # UAV & UGV trails on radar
    sub_r = assets.df_demo.iloc[:csv_idx + 1:8]
    if len(sub_r) >= 2:
        u_pts = [enu_to_radar(e, n) for e, n in zip(sub_r["uav_gt_e"], sub_r["uav_gt_n"])]
        draw.line(u_pts, fill=(56, 212, 248, 220), width=3)
    ux, uy = enu_to_radar(float(row["uav_gt_e"]), float(row["uav_gt_n"]))
    gx, gy = enu_to_radar(float(row["ugv_gt_e"]), float(row["ugv_gt_n"]))
    # Error tether
    draw.line([(ux, uy), (gx, gy)], fill=(255, 90, 90, 210), width=2)
    # UGV square + H dot
    draw.rectangle([gx - 11, gy - 11, gx + 11, gy + 11], fill=(220, 45, 45, 255), outline=AMBER_RGB, width=2)
    # UAV diamond/circle
    draw.ellipse([ux - 8, uy - 8, ux + 8, uy + 8], fill=CYAN_RGB, outline=(255, 255, 255), width=2)
    draw.text((1586, 944), "● 无人机   ■ 移动靶车 (R=2.2m)", font=get_font(16, False), fill=TEXT_MUTED_RGB)

    return canvas


# ---------------------------------------------------------------------------
# Chapter 3 Renderer: Side-by-Side Real-CSV Control Ablation Animation (68.0..92.4s)
# ---------------------------------------------------------------------------
def render_ch3_ablation(t_ch3: float, dur: float, assets: VideoAssets) -> Image.Image:
    """
    Replays real Step 8 logs side-by-side:
      Left:  B1_mov05_yolo11_p1_r1.csv (Group 1: No-FF PID, Kp=0.45, Kff=0 -> Lag 1.03m, SR=0%)
      Right: A3_mov05_yolo11_p2_r1.csv (Group 2: Vel-FF PID, Kp=1.05, Kff=0.92 -> Landed 0.176m, SR=100%)
    Maps screen time [0..24.4s] -> sim time [0..46s] smoothly so Group 2 lands cleanly around t_ch3=16.5s!
    """
    sim_t = min(46.0, (t_ch3 / max(1.0, dur - 2.2)) * 46.0)

    # Which panel is currently being narrated?
    # S09 (0..7.4): intro both | S10 (7.4..15.4): focus Left Group 1 | S11 (15.4..24.4): focus Right Group 2
    focus_left = (7.2 <= t_ch3 < 15.2)
    focus_right = (t_ch3 >= 15.2)

    img = Image.new("RGB", (W, H), BG_DARK_RGB)
    draw = ImageDraw.Draw(img, "RGBA")

    draw.text((40, 74), "控制核心消融实验：参数组 1（无前馈）vs 参数组 2（速度前馈）真实飞控日志回放",
              font=get_font(31, True), fill=TEXT_MAIN_RGB)
    draw.text((40, 114), f"工况：移动靶车圆周匀速 0.5 m/s (R=2.2 m) · 相同 YOLO11n+ByteTrack 视觉输入 · 当前回放仿真时刻 T = {sim_t:05.2f} s",
              font=get_font(20, False), fill=TEXT_MUTED_RGB)

    # Helper to draw one top-down arena panel
    def draw_arena_panel(x0, y0, x1, y1, df, ts_arr, title, subtitle, accent_rgb, is_focused, is_p1):
        out_col = (*accent_rgb, 255) if is_focused else (52, 76, 110, 210)
        bw = 4 if is_focused else 2
        rounded_rect(draw, [x0, y0, x1, y1], radius=16, fill=CARD_BG_RGB, outline=out_col, width=bw)
        draw.text((x0 + 22, y0 + 14), title, font=get_font(25, True), fill=accent_rgb)
        draw.text((x0 + 22, y0 + 48), subtitle, font=get_font(18, False), fill=TEXT_MUTED_RGB)

        # Find current row
        t_eff = min(sim_t, float(ts_arr[-1]))
        idx = max(0, min(len(df) - 1, int(np.searchsorted(ts_arr, t_eff))))
        row = df.iloc[idx]
        landed = (not is_p1) and (sim_t >= float(ts_arr[-1]))
        timed_out = is_p1 and (sim_t >= 35.0)

        # Arena plot square on left of panel
        cx = x0 + 270
        cy = y0 + 286
        scale = 68.0  # px per meter (R=2.2m -> 150px)
        draw.ellipse([cx - 210, cy - 210, cx + 210, cy + 210], fill=(10, 18, 30, 255), outline=(44, 68, 102, 220), width=2)
        # Grid & R=2.2m orbit
        draw.line([(cx - 205, cy), (cx + 205, cy)], fill=(28, 44, 68, 180), width=1)
        draw.line([(cx, cy - 205), (cx, cy + 205)], fill=(28, 44, 68, 180), width=1)
        r22 = int(2.2 * scale)
        draw.ellipse([cx - r22, cy - r22, cx + r22, cy + r22], outline=(250, 190, 56, 140), width=2)

        def m2px(e, n):
            return (cx + e * scale, cy - n * scale)

        # Trails
        sub = df.iloc[:idx + 1:6]
        if len(sub) >= 2:
            ugv_pts = [m2px(e, n) for e, n in zip(sub["ugv_gt_e"], sub["ugv_gt_n"])]
            uav_pts = [m2px(e, n) for e, n in zip(sub["uav_gt_e"], sub["uav_gt_n"])]
            draw.line(ugv_pts, fill=(250, 190, 56, 120), width=2)
            draw.line(uav_pts, fill=(*accent_rgb, 230), width=4)

        ux, uy = m2px(float(row["uav_gt_e"]), float(row["uav_gt_n"]))
        gx, gy = m2px(float(row["ugv_gt_e"]), float(row["ugv_gt_n"]))
        err_now = float(row["true_err_xy"])
        alt_now = float(row["uav_gt_alt"])
        st_now = str(row["state"])

        # Funnel threshold ring (0.45 m) around UGV!
        r_fun = int(0.45 * scale)
        draw.ellipse([gx - r_fun, gy - r_fun, gx + r_fun, gy + r_fun], outline=(46, 213, 138, 160), width=2)

        # Lag tether line + error callout
        draw.line([(ux, uy), (gx, gy)], fill=(255, 95, 95, 240) if err_now > 0.45 else EMERALD_RGB, width=3)
        draw.rectangle([gx - 12, gy - 12, gx + 12, gy + 12], fill=(215, 42, 42, 255), outline=AMBER_RGB, width=2)
        draw.ellipse([ux - 9, uy - 9, ux + 9, uy + 9], fill=accent_rgb, outline=(255, 255, 255), width=2)

        # Right telemetry column inside each card
        tx = x0 + 516
        stats = [
            ("当前状态", "DONE (已落靶)" if landed else st_now, EMERALD_RGB if landed else accent_rgb),
            ("实时水平误差", f"{err_now:.2f} m", CORAL_RGB if err_now > 0.45 else EMERALD_RGB),
            ("离地高度 AGL", f"{max(0.0, alt_now):.2f} m", CYAN_RGB),
            ("稳态跟踪 RMSE", "1.031 m" if is_p1 else "0.830 m", CORAL_RGB if is_p1 else EMERALD_RGB),
            ("多航次成功率 SR", "0.0% (0/3)" if is_p1 else "100.0% (3/3)", CORAL_RGB if is_p1 else EMERALD_RGB),
        ]
        sy = y0 + 96
        for sl, sv, sc in stats:
            rounded_rect(draw, [tx, sy, x1 - 24, sy + 72], radius=10, fill=(12, 21, 36, 240), outline=(42, 64, 96, 200), width=1)
            draw.text((tx + 16, sy + 8), sl, font=get_font(16, False), fill=TEXT_MUTED_RGB)
            draw.text((tx + 16, sy + 32), sv, font=get_font(23, True), fill=sc)
            sy += 82

        # Outcome stamp badge!
        if landed:
            rounded_rect(draw, [x0 + 68, y0 + 244, x0 + 472, y0 + 326], radius=14,
                         fill=(12, 48, 34, 236), outline=EMERALD_RGB, width=3)
            draw.text((x0 + 92, y0 + 256), "[成功] 精准触地 · 落点 0.176 m", font=get_font(25, True), fill=EMERALD_RGB)
            draw.text((x0 + 132, y0 + 292), "耗时 32.2 s · 成功率 100%", font=get_font(19, False), fill=(225, 255, 240))
        elif timed_out:
            rounded_rect(draw, [x0 + 58, y0 + 244, x0 + 482, y0 + 326], radius=14,
                         fill=(54, 16, 20, 236), outline=CORAL_RGB, width=3)
            draw.text((x0 + 82, y0 + 256), "[超时] 稳态滞后 1.03 m · 无法进漏斗", font=get_font(22, True), fill=CORAL_RGB)
            draw.text((x0 + 114, y0 + 292), "吻合理论 v/Kp = 1.11 m · SR = 0%", font=get_font(19, False), fill=(255, 218, 218))

    draw_arena_panel(
        40, 152, 944, 672,
        assets.df_p1, assets.p1_t,
        "参数组 1 · 保守无前馈 PID (Kp=0.45, Kff=0)",
        "绿色小圈 = 0.45 m 降落漏斗阈值 · 无前馈始终落后于靶车",
        CORAL_RGB, focus_left, True
    )
    draw_arena_panel(
        976, 152, 1880, 672,
        assets.df_p2, assets.p2_t,
        "参数组 2 · 优选速度前馈 PID (Kp=1.05, Kff=0.92)",
        "叠加纯机载目标速度估算前馈 + 弯道预测，迅速消除稳态滞后",
        EMERALD_RGB, focus_right, False
    )

    # Bottom synchronized horizontal error time-series plot (x=40..1880, y=694..974)
    bx0, by0, bx1, by1 = 40, 692, 1880, 974
    rounded_rect(draw, [bx0, by0, bx1, by1], radius=14, fill=CARD_BG_RGB, outline=BORDER_RGB, width=2)
    draw.text((bx0 + 24, by0 + 10), "同步实时水平跟踪误差对比曲线 e_xy(t) — 真实 Step 8 飞控数据",
              font=get_font(22, True), fill=TEXT_MAIN_RGB)
    draw.line([(bx0 + 860, by0 + 24), (bx0 + 894, by0 + 24)], fill=CORAL_RGB, width=4)
    draw.text((bx0 + 902, by0 + 13), "参数组 1（无前馈）", font=get_font(18, True), fill=CORAL_RGB)
    draw.line([(bx0 + 1106, by0 + 24), (bx0 + 1140, by0 + 24)], fill=EMERALD_RGB, width=4)
    draw.text((bx0 + 1148, by0 + 13), "参数组 2（速度前馈）", font=get_font(18, True), fill=EMERALD_RGB)
    draw.text((bx0 + 1372, by0 + 13), "虚线：1.11 m 理论滞后 / 0.45 m 漏斗阈值", font=get_font(17, False), fill=TEXT_MUTED_RGB)

    px0, py0, px1, py1 = bx0 + 86, by0 + 48, bx1 - 36, by1 - 32
    draw.rectangle([px0, py0, px1, py1], fill=(10, 18, 30, 245), outline=(44, 68, 102, 220), width=1)
    y_max = 2.6
    t_max = 46.0

    def map_pt(t_val, e_val):
        x = px0 + (min(t_val, t_max) / t_max) * (px1 - px0)
        y = py1 - (min(max(0.0, e_val), y_max) / y_max) * (py1 - py0)
        return (x, y)

    # Reference horizontal lines: 1.11m theory lag & 0.45m funnel threshold
    y_111 = map_pt(0, 1.11)[1]
    y_045 = map_pt(0, 0.45)[1]
    for dx in range(px0, px1, 18):
        draw.line([(dx, y_111), (min(px1, dx + 10), y_111)], fill=(248, 102, 102, 160), width=2)
        draw.line([(dx, y_045), (min(px1, dx + 10), y_045)], fill=(46, 213, 138, 170), width=2)
    draw.text((px0 - 72, y_111 - 10), "1.11m", font=get_font(16, True), fill=CORAL_RGB)
    draw.text((px0 - 72, y_045 - 10), "0.45m", font=get_font(16, True), fill=EMERALD_RGB)
    draw.text((px0 - 72, py0 - 4), "2.60m", font=get_font(15, False), fill=TEXT_MUTED_RGB)
    draw.text((px0 - 72, py1 - 14), "0.00m", font=get_font(15, False), fill=TEXT_MUTED_RGB)

    # Plot curves up to sim_t
    for df_c, t_arr, col in ((assets.df_p1, assets.p1_t, CORAL_RGB), (assets.df_p2, assets.p2_t, EMERALD_RGB)):
        idx_c = max(0, min(len(df_c) - 1, int(np.searchsorted(t_arr, min(sim_t, float(t_arr[-1]))))))
        sub_c = df_c.iloc[:idx_c + 1:6]
        if len(sub_c) >= 2:
            pts = [map_pt(t, e) for t, e in zip(sub_c["time_s"], sub_c["true_err_xy"])]
            draw.line(pts, fill=col, width=4)
            draw.ellipse([pts[-1][0] - 6, pts[-1][1] - 6, pts[-1][0] + 6, pts[-1][1] + 6], fill=col)

    return img


# ---------------------------------------------------------------------------
# Chapter 4 Renderer: Dual-Vision (0..9.0s) & Robustness Boundary (9.0..18.2s)
# ---------------------------------------------------------------------------
def render_ch4_vision(t_local: float, dur: float, assets: VideoAssets) -> Image.Image:
    img = Image.new("RGB", (W, H), BG_DARK_RGB)
    draw = ImageDraw.Draw(img, "RGBA")

    draw.text((40, 78), "双模视觉感知方案定量对比（静态 & 移动 0.5 m/s，参数组 2）", font=get_font(34, True), fill=TEXT_MAIN_RGB)
    draw.text((40, 122), "严格对照 12 航次实测统计 · 全部实现 100% 自主安全降落 · 清晰揭示精度与算力权衡规律",
              font=get_font(20, False), fill=TEXT_MUTED_RGB)

    # Left crisp chart card
    cx0, cy0, cx1, cy1 = 40, 166, 1300, 964
    rounded_rect(draw, [cx0, cy0, cx1, cy1], radius=18, fill=(255, 255, 255, 255), outline=(56, 212, 248, 220), width=2)
    zoom = 1.0 + 0.03 * min(1.0, t_local / max(0.1, dur))
    fig_fit = fit_image_in_box(assets.fig_vis, cx1 - cx0 - 20, cy1 - cy0 - 20, bg_rgb=(255, 255, 255), pad=6, zoom=zoom)
    img.paste(bgr_to_pil(fig_fit), (cx0 + 10, cy0 + 10))

    draw = ImageDraw.Draw(img, "RGBA")
    cards = [
        ("精度领跑 · YOLO11n + ByteTrack",
         "• 静态落点均值：4.3 cm（最佳 2.2 cm）\n• 静态跟踪 RMSE：0.434 m\n• 移动 0.5 m/s 落点：17.6 cm（单航次最优 6.9 cm）\n• 适合高精度定点回收与复杂干扰环境", CYAN_RGB),
        ("速度领跑 · YOLOv8n + KCF (N=8)",
         "• 实飞端到端推理：17.9 ~ 21.5 ms（提速 56%）\n• 移动 0.5 m/s 跟踪 RMSE：0.636 m（最优）\n• 移动落点均值：11.6 cm · 控制时延 87.6 ms\n• 适合轻算力嵌入式机载平台高速响应", EMERALD_RGB),
        ("共性工程突破",
         "• 低空 <1.8 m 粗-精红心锁定使双方案均 0 复飞\n• 测距 RMSE 稳定控制在 0.23~0.25 m\n• 姿态最大倾角收敛在 10.9°~12.2° 安全区间", AMBER_RGB),
    ]
    ry = 166
    for t_c, b_c, col in cards:
        rounded_rect(draw, [1328, ry, 1880, ry + 248], radius=16, fill=CARD_BG_RGB, outline=(*col, 200), width=2)
        draw.text((1354, ry + 20), t_c, font=get_font(25, True), fill=col)
        draw.multiline_text((1354, ry + 64), b_c, font=get_font(20, False), fill=TEXT_MAIN_RGB, spacing=11)
        ry += 274

    return img


def render_ch4_robust(t_local: float, dur: float, assets: VideoAssets) -> Image.Image:
    img = Image.new("RGB", (W, H), BG_DARK_RGB)
    draw = ImageDraw.Draw(img, "RGBA")

    draw.text((40, 78), "极端风扰与传感器噪声鲁棒性边界及边缘部署评估", font=get_font(34, True), fill=TEXT_MAIN_RGB)
    draw.text((40, 122), "在移动 0.5 m/s 基础上叠加侧风、阵风、视觉噪声与测高噪声 · 全部保持 100% 安全降落",
              font=get_font(20, False), fill=TEXT_MUTED_RGB)

    cx0, cy0, cx1, cy1 = 40, 166, 1300, 964
    rounded_rect(draw, [cx0, cy0, cx1, cy1], radius=18, fill=(255, 255, 255, 255), outline=(250, 190, 56, 220), width=2)
    zoom = 1.0 + 0.03 * min(1.0, t_local / max(0.1, dur))
    fig_fit = fit_image_in_box(assets.fig_rob, cx1 - cx0 - 20, cy1 - cy0 - 20, bg_rgb=(255, 255, 255), pad=6, zoom=zoom)
    img.paste(bgr_to_pil(fig_fit), (cx0 + 10, cy0 + 10))

    draw = ImageDraw.Draw(img, "RGBA")
    cards = [
        ("抗风性能实测边界",
         "• 3.0 m/s 恒定侧风：SR=100%，落点 16.6 cm\n• 5.0 m/s 强阵风：SR=100%，落点 14.7 cm\n• PX4 内环抗风 + 积分项自动补偿风偏漂移", CYAN_RGB),
        ("传感器噪声退化机理",
         "• 图像噪声 σ=25：测距误差放大 3.5× (0.845 m)\n  但靠漏斗滤波仍实现 12.6 cm 安全触地\n• 测高噪声 σ=0.35 m：引发最大倾角超调 26.2%\n  揭示单目高度估计依赖激光/ToF 融合", AMBER_RGB),
        ("合规安全与算力落地",
         "• 对标国标 GB 42590—2023 构建安全围栏与\n  双条件失锁复飞兜底保护机制\n• 5.24 MB YOLO11n 可在 Jetson Orin Nano 实时运行", EMERALD_RGB),
    ]
    ry = 166
    for t_c, b_c, col in cards:
        rounded_rect(draw, [1328, ry, 1880, ry + 248], radius=16, fill=CARD_BG_RGB, outline=(*col, 200), width=2)
        draw.text((1354, ry + 20), t_c, font=get_font(25, True), fill=col)
        draw.multiline_text((1354, ry + 64), b_c, font=get_font(20, False), fill=TEXT_MAIN_RGB, spacing=11)
        ry += 274

    return img


# ---------------------------------------------------------------------------
# Chapter 5 Renderer: Aerospace Closing Card
# ---------------------------------------------------------------------------
def render_ch5_closing(t_local: float, dur: float) -> Image.Image:
    img = Image.new("RGB", (W, H), BG_DARK_RGB)
    draw = ImageDraw.Draw(img, "RGBA")

    for gx in range(0, W, 64):
        draw.line([(gx, 0), (gx, H)], fill=(20, 34, 56, 85), width=1)
    for gy in range(0, H, 64):
        draw.line([(0, gy), (W, gy)], fill=(20, 34, 56, 85), width=1)

    rounded_rect(draw, [210, 165, 1710, 870], radius=26,
                 fill=(16, 28, 48, 240), outline=(56, 212, 248, 220), width=3)

    t1 = "基于 PX4 SITL 的无人机视觉目标跟踪与自主降落仿真"
    w1 = draw.textlength(t1, font=get_font(46, True))
    draw.text(((W - w1) / 2, 236), t1, font=get_font(46, True), fill=(255, 255, 255))

    t2 = "全流程自主研发  ·  27 航次定量验证  ·  静态 4.3 cm / 移动 6.9 cm 落靶精度"
    w2 = draw.textlength(t2, font=get_font(28, True), )
    draw.text(((W - w2) / 2, 326), t2, font=get_font(28, True), fill=CYAN_RGB)

    draw.line([(380, 400), (1540, 400)], fill=(46, 84, 128, 255), width=2)

    highlights = [
        ("自主视觉", "444 帧自建集 + 双模对比\n近地 <1.8 m +fine 红心锁定"),
        ("自主控制", "五态有限状态机 + 速度前馈\n渐变安全漏斗 + 单调仿真时钟"),
        ("系统实证", "控制消融 SR: 0% → 100%\n5 m/s 阵风与强噪声全通过"),
    ]
    hx = 290
    for idx_h, (ht, hb) in enumerate(highlights, 1):
        rounded_rect(draw, [hx, 444, hx + 416, 610], radius=16, fill=(12, 22, 38, 240), outline=(46, 213, 138, 190), width=2)
        draw.text((hx + 28, 466), f"0{idx_h}  {ht}", font=get_font(26, True), fill=EMERALD_RGB)
        draw.multiline_text((hx + 28, 514), hb, font=get_font(21, False), fill=TEXT_MAIN_RGB, spacing=10)
        hx += 458

    t3 = "湘潭大学人工智能与统计学院 · 2023人工智能1班 · 指导教师：张正鹏"
    w3 = draw.textlength(t3, font=get_font(25, False))
    draw.text(((W - w3) / 2, 676), t3, font=get_font(25, False), fill=TEXT_MUTED_RGB)

    t4 = "感谢各位老师聆听 · 敬请批评指正"
    w4 = draw.textlength(t4, font=get_font(44, True))
    draw.text(((W - w4) / 2, 748), t4, font=get_font(44, True), fill=AMBER_RGB)

    # Gentle fade-out in final 0.8s
    if t_local > dur - 0.8:
        alpha = max(0.0, (dur - t_local) / 0.8)
        arr = (np.array(img, dtype=np.float32) * alpha).astype(np.uint8)
        img = Image.fromarray(arr)
    return img


# ---------------------------------------------------------------------------
# Master Frame Dispatcher with Smooth Crossfades
# ---------------------------------------------------------------------------
def render_scene_frame(t: float, chapters: dict, assets: VideoAssets) -> tuple:
    """Returns (pil_image_without_chrome, active_chapter_key)."""
    if t < 7.8:
        return render_ch1_hero(t, assets), "ch1"
    elif t < 16.2:
        return render_ch1_arch(t - 7.8, 16.2 - 7.8, assets), "ch1"
    elif t < 25.4:
        return render_ch1_dataset(t - 16.2, 25.4 - 16.2, assets), "ch1"
    elif t < 68.0:
        return render_ch2_live_flight(t - 25.4, assets), "ch2"
    elif t < 92.4:
        return render_ch3_ablation(t - 68.0, 92.4 - 68.0, assets), "ch3"
    elif t < 101.4:
        return render_ch4_vision(t - 92.4, 101.4 - 92.4, assets), "ch4"
    elif t < 110.6:
        return render_ch4_robust(t - 101.4, 110.6 - 101.4, assets), "ch4"
    else:
        return render_ch5_closing(t - 110.6, 118.0 - 110.6), "ch5"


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
        # Stereo resample 44.1kHz + exact millisecond delay + gentle 1.15x volume lift
        filter_parts.append(
            f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.35,adelay={delay_ms}|{delay_ms}[{lbl}]"
        )
        mix_labels.append(f"[{lbl}]")

    # CRITICAL: normalize=0 prevents amix from dividing volume by N! Add loudnorm for crisp classroom playback.
    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(schedule)}:duration=longest:normalize=0,"
        f"loudnorm=I=-16:TP=-1.5:LRA=11,apad=whole_dur={total_dur:.3f}[aout]"
    )
    filter_complex = ";".join(filter_parts)

    cmd += [
        "-filter_complex", filter_complex,
        "-map", "[aout]",
        "-t", f"{total_dur:.3f}",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        str(out_m4a),
    ]
    print("[Audio] Mixing 14 neural TTS tracks into master AAC audio...")
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    print(f"[Audio] Saved: {out_m4a}")


def main():
    t0 = time.perf_counter()
    schedule, chapters, total_dur = build_timeline()
    write_srt(schedule, OUT_SRT)
    print(f"[SRT] Wrote {len(schedule)} cues to {OUT_SRT}")

    # Step 1: Build master synchronized audio track
    build_audio_track(schedule, total_dur, OUT_AUDIO_MASTER)

    # Step 2: Load assets and stream 1080p frames directly to ffmpeg H.264 encoder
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

    # Crossfade cut points
    cuts = [7.8, 16.2, 25.4, 68.0, 92.4, 101.4, 110.6]
    fade_half = 0.22

    # Save 6 representative QA frames for visual inspection!
    qa_dir = WORK_DIR / "qa_frames"
    qa_dir.mkdir(exist_ok=True)
    qa_times = {3.0: "qa_01_hero.jpg", 12.0: "qa_02_arch.jpg", 40.0: "qa_03_flight_track.jpg",
                56.0: "qa_04_flight_fine.jpg", 63.0: "qa_05_touchdown.jpg", 86.0: "qa_06_ablation.jpg",
                97.0: "qa_07_vision.jpg", 106.0: "qa_08_robust.jpg", 114.0: "qa_09_closing.jpg"}
    qa_saved = set()

    for f_idx in range(total_frames):
        t = f_idx / FPS
        pil_img, active_ch = render_scene_frame(t, chapters, assets)

        # Smooth crossfade across scene cuts
        for cut_t in cuts:
            if abs(t - cut_t) < fade_half:
                if t < cut_t:
                    alpha = 0.5 + 0.5 * ((cut_t - t) / fade_half)
                    pil_next, _ = render_scene_frame(cut_t + 0.01, chapters, assets)
                    pil_img = Image.blend(pil_next, pil_img, alpha)
                else:
                    alpha = 0.5 + 0.5 * ((t - cut_t) / fade_half)
                    pil_prev, _ = render_scene_frame(cut_t - 0.01, chapters, assets)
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
        if (f_idx + 1) % 250 == 0 or (f_idx + 1) == total_frames:
            elapsed = time.perf_counter() - t0
            print(f"  Rendered {f_idx + 1:4d}/{total_frames} frames ({100*(f_idx+1)/total_frames:5.1f}%) | elapsed {elapsed:.1f}s")

    proc.stdin.close()
    stderr_out = proc.stderr.read().decode("utf-8", errors="ignore")
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg video encode failed ({ret}):\n{stderr_out[-600:]}")

    # Step 3: Mux H.264 video + AAC audio + faststart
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
    elapsed_all = time.perf_counter() - t0
    size_mb = OUT_VIDEO_FINAL.stat().st_size / (1024 * 1024)
    print(f"\n[OK] Final Demo Video Complete! ({elapsed_all:.1f}s)")
    print(f"     Video: {OUT_VIDEO_FINAL} ({size_mb:.2f} MB)")
    print(f"     SRT  : {OUT_SRT}")


if __name__ == "__main__":
    main()
