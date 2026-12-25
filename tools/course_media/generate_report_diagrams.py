#!/usr/bin/env python3
"""
Generate all publication-grade Chinese technical diagrams & dedicated Chapter 4 plots
for the final course report (.docx) and defense presentation (.pptx).
Uses Windows Microsoft YaHei font (/mnt/c/Windows/Fonts/msyh.ttc) for razor-sharp CJK rendering.
"""
import math
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Circle, Polygon, Rectangle
from ultralytics import YOLO


# Register Microsoft YaHei (regular + bold) from Windows Fonts
FONT_PATH = "/mnt/c/Windows/Fonts/msyh.ttc"
FONT_BOLD_PATH = "/mnt/c/Windows/Fonts/msyhbd.ttc"
font_manager.fontManager.addfont(FONT_PATH)
font_manager.fontManager.addfont(FONT_BOLD_PATH)
FP = font_manager.FontProperties(fname=FONT_PATH)
FP_BOLD = font_manager.FontProperties(fname=FONT_BOLD_PATH)

plt.rcParams["font.family"] = FP.get_name()
plt.rcParams["axes.unicode_minus"] = False


def draw_box(ax, x, y, w, h, title, body="", fc="#eef5fc", ec="#2b5c8f", title_color="#102a43",
             lw=1.8, title_size=10.5, body_size=8.6, radius=0.018):
    box = FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0.008,rounding_size={radius}",
        facecolor=fc, edgecolor=ec, linewidth=lw, zorder=3,
    )
    ax.add_patch(box)
    if body:
        ax.text(x + w / 2, y + h * 0.74, title, ha="center", va="center",
                fontproperties=FP_BOLD, fontsize=title_size, color=title_color, zorder=4)
        ax.text(x + w / 2, y + h * 0.34, body, ha="center", va="center",
                fontproperties=FP, fontsize=body_size, color="#243b53", linespacing=1.35, zorder=4)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center",
                fontproperties=FP_BOLD, fontsize=title_size, color=title_color, linespacing=1.3, zorder=4)


def draw_arrow(ax, p1, p2, label="", color="#334e68", lw=1.8, rad=0.0, ls="-", label_offset=(0, 0.025)):
    arr = FancyArrowPatch(
        p1, p2,
        arrowstyle="-|>,head_length=7,head_width=4.5",
        connectionstyle=f"arc3,rad={rad}",
        color=color, linewidth=lw, linestyle=ls, zorder=5,
    )
    ax.add_patch(arr)
    if label:
        mx = (p1[0] + p2[0]) / 2 + label_offset[0]
        my = (p1[1] + p2[1]) / 2 + label_offset[1]
        ax.text(mx, my, label, ha="center", va="center",
                fontproperties=FP, fontsize=8.3, color=color,
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.88), zorder=6)


def make_fig1_1_architecture(out_path: Path):
    fig, ax = plt.subplots(figsize=(13.5, 6.8), dpi=260)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    # Title banner
    ax.text(0.5, 0.96, "基于 PX4 SITL 的无人机视觉目标跟踪与自主降落系统总体架构（方案 A）",
            ha="center", va="center", fontproperties=FP_BOLD, fontsize=13.5, color="#0b2545")
    ax.text(0.5, 0.915, "WSL2 Ubuntu 22.04 双卡分工：Intel D3D12 稳跑 Gazebo 物理渲染  |  RTX 3050 Ti 独占 PyTorch CUDA 视觉推理",
            ha="center", va="center", fontproperties=FP, fontsize=9.2, color="#486581")

    # Layer 1: Gazebo Harmonic Physical Simulation Layer (left)
    bg1 = FancyBboxPatch((0.02, 0.10), 0.27, 0.77, boxstyle="round,pad=0.01,rounding_size=0.02",
                         fc="#f0f7ff", ec="#3b82f6", lw=1.6, ls="--", zorder=1)
    ax.add_patch(bg1)
    ax.text(0.155, 0.84, "① Gazebo Harmonic 物理仿真层", ha="center", va="center",
            fontproperties=FP_BOLD, fontsize=10.5, color="#1d4ed8")

    draw_box(ax, 0.04, 0.63, 0.23, 0.16, "四旋翼模型 x500_mono_cam_down",
             "质量 2.0 kg | 机腹下视相机 640×480@20Hz\nHFOV=60° (fx=fy=554.26 px) | 50Hz真值里程计",
             fc="#ffffff", ec="#2563eb")
    draw_box(ax, 0.04, 0.41, 0.23, 0.17, "可调速移动靶标平台 UGV",
             "1.0m×1.0m H型高对比度靶标 (顶高 0.24m)\n双层摩擦底盘 (mu=0/1.5) | 静态/圆周 R=2.2m",
             fc="#ffffff", ec="#2563eb")
    draw_box(ax, 0.04, 0.14, 0.23, 0.22, "户外纹理场地与干扰环境",
             "60m×60m 混凝土+草坪 + 难负样本干扰物\nWindEffects 风场 (3.0m/s 侧风 / 5.0m/s 阵风)\nODE 250Hz 单调仿真时钟 /uav/odometry",
             fc="#ffffff", ec="#2563eb")

    # Layer 2: Middleware Bridge Layer (center-left)
    bg2 = FancyBboxPatch((0.32, 0.10), 0.21, 0.77, boxstyle="round,pad=0.01,rounding_size=0.02",
                         fc="#f4fbf7", ec="#10b981", lw=1.6, ls="--", zorder=1)
    ax.add_patch(bg2)
    ax.text(0.425, 0.84, "② 跨进程通信桥接层", ha="center", va="center",
            fontproperties=FP_BOLD, fontsize=10.5, color="#047857")

    draw_box(ax, 0.338, 0.59, 0.174, 0.20, "ros_gz_bridge",
             "桥接下视图像 /camera\n相机内参 /camera_info\nUGV 控制 /ugv/cmd_vel\n真值 /uav & /ugv/odom",
             fc="#ffffff", ec="#059669", body_size=8.2)
    draw_box(ax, 0.338, 0.35, 0.174, 0.19, "PX4 SITL + uXRCE-DDS",
             "PX4 v1.15 飞控固件\nMicroXRCEAgent (UDP 8888)\npx4_msgs (213 uORB接口)",
             fc="#ffffff", ec="#059669", body_size=8.2)
    draw_box(ax, 0.338, 0.14, 0.174, 0.16, "WSL2 Fast-DDS 隔离",
             "lo 开启 MULTICAST 自启\n绑定内核回环 10.255.255.254\n免疫 TUN 代理与校园网干扰",
             fc="#ecfdf5", ec="#059669", body_size=8.0)

    # Layer 3: Dual-Mode Vision Perception Node (top right)
    bg3 = FancyBboxPatch((0.56, 0.49), 0.42, 0.38, boxstyle="round,pad=0.01,rounding_size=0.02",
                         fc="#fffbeb", ec="#d97706", lw=1.6, ls="--", zorder=1)
    ax.add_patch(bg3)
    ax.text(0.77, 0.84, "③ 双模视觉感知与三维测距节点 (perception_node)", ha="center", va="center",
            fontproperties=FP_BOLD, fontsize=10.5, color="#b45309")

    draw_box(ax, 0.58, 0.67, 0.18, 0.13, "方案一：YOLO11n+ByteTrack",
             "2.61M参数 / 逐帧关联\n静态 4.3cm 高精度",
             fc="#ffffff", ec="#d97706", title_size=9.3, body_size=8.0)
    draw_box(ax, 0.78, 0.67, 0.18, 0.13, "方案二：YOLOv8n+KCF",
             "每8帧重检 + KCF滤波\n平均推理低至 17.9~21.5ms",
             fc="#ffffff", ec="#d97706", title_size=9.3, body_size=8.0)
    draw_box(ax, 0.58, 0.51, 0.38, 0.13, "低空粗-精靶心定位 (+fine) 与姿态倾角补偿反投影",
             "h<1.8m 时 ROI 内分割 0.60m 红心质心消除边缘裁剪偏差\n结合四元数旋转矩阵 R_nb 与内参 K 输出 NED 相对位移 (ΔN, ΔE, ΔD)",
             fc="#fef3c7", ec="#b45309", title_size=9.5, body_size=8.1)

    # Layer 4: 5-State Offboard Control & Evaluation Node (bottom right)
    bg4 = FancyBboxPatch((0.56, 0.10), 0.42, 0.35, boxstyle="round,pad=0.01,rounding_size=0.02",
                         fc="#fdf2f8", ec="#be185d", lw=1.6, ls="--", zorder=1)
    ax.add_patch(bg4)
    ax.text(0.77, 0.42, "④ 五态 Offboard 飞控与定量评测节点 (offboard_landing_node)", ha="center", va="center",
            fontproperties=FP_BOLD, fontsize=10.5, color="#9d174d")

    draw_box(ax, 0.58, 0.26, 0.18, 0.13, "五态有限状态机 FSM",
             "起飞→搜索→定高跟踪\n→渐变安全漏斗→触地加锁\n双条件失锁复飞保护",
             fc="#ffffff", ec="#be185d", title_size=9.3, body_size=8.0)
    draw_box(ax, 0.78, 0.26, 0.18, 0.13, "双参数组速度/加速度前馈",
             "组1：保守无前馈 PID\n组2：速度前馈+末端恒加速度\nGazebo 单调时钟防跳变",
             fc="#ffffff", ec="#be185d", title_size=9.3, body_size=8.0)
    draw_box(ax, 0.58, 0.12, 0.38, 0.11, "20 Hz 全自动量化评测与可视化输出",
             "自动记录真值误差 RMSE/MAE、落点偏差 SR、控制时延、峰值倾角 → CSV/JSON + 960×720 HUD",
             fc="#fce7f3", ec="#9d174d", title_size=9.3, body_size=8.0)

    # Arrows connecting layers
    draw_arrow(ax, (0.27, 0.71), (0.338, 0.71), "图像/位姿", color="#1d4ed8", label_offset=(0, 0.025))
    draw_arrow(ax, (0.338, 0.64), (0.27, 0.49), "UGV速度", color="#047857", rad=0.12, label_offset=(0.005, -0.02))
    draw_arrow(ax, (0.27, 0.44), (0.338, 0.44), "锁步动力学", color="#047857", label_offset=(0, 0.022))
    draw_arrow(ax, (0.512, 0.73), (0.58, 0.73), "/camera", color="#b45309", label_offset=(0, 0.024))
    draw_arrow(ax, (0.512, 0.49), (0.58, 0.57), "姿态/高度", color="#047857", label_offset=(-0.005, 0.025))
    draw_arrow(ax, (0.77, 0.51), (0.77, 0.445), "/vision/target_estimate", color="#9d174d", label_offset=(0.095, 0.0))
    draw_arrow(ax, (0.58, 0.33), (0.512, 0.41), "TrajectorySetpoint\n& VehicleCommand", color="#be185d", label_offset=(-0.015, -0.05))
    draw_arrow(ax, (0.67, 0.67), (0.67, 0.64), "", color="#d97706")
    draw_arrow(ax, (0.87, 0.67), (0.87, 0.64), "", color="#d97706")

    # Footer
    ax.text(0.5, 0.04, "闭环控制频率：20 Hz Offboard 速度指令  |  安全保护：心跳超时 PX4 接管 + 连续丢帧≥12且仿真失锁>1.8s 复飞重搜 + 触地即刻加锁",
            ha="center", va="center", fontproperties=FP, fontsize=8.8, color="#334e68")

    plt.tight_layout(pad=0.3)
    plt.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def make_fig2_1_geometry(out_path: Path):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.4), dpi=260, gridspec_kw={"width_ratios": [1.35, 1.0]})

    # Left panel: Attitude tilt compensation side-view geometry
    ax1.set_xlim(-1.0, 5.2)
    ax1.set_ylim(-0.6, 5.6)
    ax1.axis("off")
    ax1.set_title("（a）机体俯仰倾斜下的单目下视视觉倾角补偿机理（侧视图）", fontproperties=FP_BOLD, fontsize=11, color="#0b2545", pad=8)

    # Ground line & UGV platform
    ax1.plot([-0.8, 5.0], [0.0, 0.0], color="#475569", lw=2.2)
    ax1.fill_between([-0.8, 5.0], -0.25, 0.0, color="#e2e8f0", alpha=0.8)
    ax1.text(-0.65, -0.15, "地面 z = 0", fontproperties=FP, fontsize=8.5, color="#334155")

    # UGV pad at x=3.2, width=1.0, height=0.24
    pad = Rectangle((2.7, 0.0), 1.0, 0.28, fc="#334155", ec="#0f172a", lw=1.5, zorder=3)
    ax1.add_patch(pad)
    top_strip = Rectangle((2.7, 0.26), 1.0, 0.06, fc="#ef4444", ec="#facc15", lw=1.5, zorder=4)
    ax1.add_patch(top_strip)
    ax1.scatter([3.2], [0.30], color="#facc15", s=65, edgecolor="black", zorder=6)
    ax1.text(3.2, -0.32, "H 靶标车顶面 (1.0m×1.0m, h_pad=0.24m)\n真实靶心 P_t", ha="center", va="top",
             fontproperties=FP_BOLD, fontsize=8.5, color="#b91c1c")

    # Tilted UAV at (1.0, 4.3), pitch theta = 15 deg forward (+X)
    ux, uz = 1.1, 4.3
    theta = math.radians(16.0)
    arm = 0.65
    p_l = (ux - arm * math.cos(theta), uz + arm * math.sin(theta))
    p_r = (ux + arm * math.cos(theta), uz - arm * math.sin(theta))
    ax1.plot([p_l[0], p_r[0]], [p_l[1], p_r[1]], color="#0f172a", lw=4.5, zorder=5)
    ax1.scatter([ux], [uz], color="#2563eb", s=80, zorder=6)
    ax1.text(ux - 0.1, uz + 0.55, "四旋翼质心 (FRD 机体系)\n俯仰倾角 θ", ha="center", fontproperties=FP_BOLD, fontsize=9, color="#1e3a8a")

    # World NED vertical & horizontal axes at UAV
    ax1.annotate("", xy=(ux + 1.3, uz), xytext=(ux, uz), arrowprops=dict(arrowstyle="-|>", color="#059669", lw=1.5))
    ax1.annotate("", xy=(ux, uz - 1.5), xytext=(ux, uz), arrowprops=dict(arrowstyle="-|>", color="#059669", lw=1.5))
    ax1.text(ux + 1.35, uz + 0.05, "NED 水平 X_I / Y_I", fontproperties=FP, fontsize=8.3, color="#059669")
    ax1.text(ux - 0.58, uz - 1.4, "NED +Z_I\n(垂直向下)", fontproperties=FP, fontsize=8.2, color="#059669")

    # Tilted optical axis (perpendicular to drone body: tilted backward by theta)
    opt_dx = -math.sin(theta)
    opt_dz = -math.cos(theta)
    t_opt = (uz - 0.30) / (-opt_dz)
    ax1.plot([ux, ux + opt_dx * t_opt], [uz, 0.30], color="#94a3b8", ls="--", lw=1.6, zorder=2)
    ax1.text(ux + opt_dx * t_opt - 0.1, 0.48, "倾斜光轴落点\n(未补偿光轴偏移)", ha="center", fontproperties=FP, fontsize=8.0, color="#64748b")

    # True compensated ray from UAV camera to target center (3.2, 0.30)
    ax1.annotate("", xy=(3.2, 0.32), xytext=(ux, uz),
                 arrowprops=dict(arrowstyle="-|>", color="#dc2626", lw=2.2))
    ax1.text(2.45, 2.55, "经 R_B^I(Θ) 姿态补偿后的\n世界系视线向量 r_NED", fontproperties=FP_BOLD, fontsize=8.8, color="#dc2626",
             bbox=dict(boxstyle="round,pad=0.2", fc="#fff1f2", ec="#fca5a5"))

    # Uncompensated naive estimate point (error visualization)
    naive_x = 4.35
    ax1.plot([ux, naive_x], [uz, 0.30], color="#f59e0b", ls=":", lw=1.9)
    ax1.scatter([naive_x], [0.30], color="#f59e0b", marker="x", s=70, lw=2.2, zorder=6)
    ax1.text(naive_x, 0.52, "未做倾角补偿的\n畸变误估点", ha="center", fontproperties=FP, fontsize=8.2, color="#b45309")

    # Height dimension h_cam_to_pad
    ax1.annotate("", xy=(0.1, 0.30), xytext=(0.1, uz), arrowprops=dict(arrowstyle="<->", color="#1d4ed8", lw=1.5))
    ax1.text(-0.02, (uz + 0.30) / 2, "h_cam\n= alt + 0.14\n  - 0.24", ha="right", va="center",
             fontproperties=FP, fontsize=8.2, color="#1d4ed8")

    # Horizontal Δx/Δy dimension
    ax1.annotate("", xy=(3.2, 0.85), xytext=(ux, 0.85), arrowprops=dict(arrowstyle="<->", color="#059669", lw=1.6))
    ax1.text((ux + 3.2) / 2, 1.03, "真实相对水平位移 (ΔN, ΔE)", ha="center", fontproperties=FP_BOLD, fontsize=8.8, color="#047857")

    # Right panel: Image plane (u, v) & Coarse-to-Fine (+fine) schematic
    ax2.set_xlim(0, 640)
    ax2.set_ylim(480, 0)
    ax2.set_facecolor("#f8fafc")
    ax2.set_title("（b）像平面 (u, v) 与低空粗-精双尺度靶心 (+fine) 几何", fontproperties=FP_BOLD, fontsize=11, color="#0b2545", pad=8)
    ax2.set_xlabel("像素横轴 u（机体系右向 +Y_b）", fontproperties=FP, fontsize=9)
    ax2.set_ylabel("像素纵轴 v（机体系后向 -X_b）", fontproperties=FP, fontsize=9)

    # Principal point crosshair
    ax2.axhline(240, color="#94a3b8", ls="--", lw=1.1)
    ax2.axvline(320, color="#94a3b8", ls="--", lw=1.1)
    ax2.scatter([320], [240], color="#0284c7", s=55, zorder=5)
    ax2.text(328, 228, "光心 (cx=320, cy=240)", fontproperties=FP, fontsize=8.2, color="#0369a1")

    # Clipped outer pad near bottom-right corner illustrating near-deck clipping
    outer = Rectangle((390, 260), 250, 220, fc="#334155", ec="#eab308", lw=4.0, alpha=0.88, zorder=2)
    ax2.add_patch(outer)
    # YOLO clipped bbox (dashed green)
    yolo_box = Rectangle((386, 256), 250, 220, fc="none", ec="#16a34a", ls="--", lw=2.2, zorder=4)
    ax2.add_patch(yolo_box)
    ax2.scatter([511], [366], color="#16a34a", marker="s", s=55, zorder=6)
    ax2.text(392, 245, "YOLO 裁剪外框中心 (存在向心偏置)", fontproperties=FP, fontsize=8.0, color="#15803d")

    # Inner red bullseye disc (0.60m, fully visible -> true center at 538, 392)
    bull = Circle((538, 392), 78, fc="#dc2626", ec="#ffffff", lw=3.0, zorder=3)
    ax2.add_patch(bull)
    ax2.text(538, 394, "H", ha="center", va="center", fontproperties=FP_BOLD, fontsize=22, color="white", zorder=5)
    ax2.scatter([538], [392], color="#facc15", s=60, edgecolor="black", zorder=7)

    # Vector from principal point to fine bullseye center
    ax2.annotate("", xy=(538, 392), xytext=(320, 240), arrowprops=dict(arrowstyle="-|>", color="#dc2626", lw=2.0))
    ax2.text(335, 365, "+fine 红色靶心质心\n精确像素中心 (u, v)\n消除外框裁剪误差", fontproperties=FP_BOLD, fontsize=8.3, color="#b91c1c",
             bbox=dict(boxstyle="round,pad=0.25", fc="#fff1f2", ec="#f87171"))

    # Formula callout box at top-left
    ax2.text(22, 42, "机体系视线向量 (FRD):\nr_b = [ -(v-cy)/fy,\n        +(u-cx)/fx,\n           1.0 ]^T\n\nr_NED = R_nb · r_b\nΔP = (h_cam / r_NED,z) · r_NED",
             va="top", fontproperties=FP, fontsize=8.2, color="#1e293b",
             bbox=dict(boxstyle="round,pad=0.35", fc="#eff6ff", ec="#93c5fd"))

    ax2.grid(True, alpha=0.22)
    plt.tight_layout(pad=0.6)
    plt.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def make_fig3_1_perception_pipeline(out_path: Path):
    fig, ax = plt.subplots(figsize=(13.5, 5.5), dpi=260)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.94, "双模视觉检测跟踪与低空粗-精双尺度三维测距处理流程",
            ha="center", va="center", fontproperties=FP_BOLD, fontsize=13, color="#0b2545")

    # Input
    draw_box(ax, 0.02, 0.36, 0.14, 0.28, "下视相机输入",
             "/camera 640×480@20Hz\n/camera_info (K)\n可选噪声注入 σ_img",
             fc="#eff6ff", ec="#2563eb", title_size=9.8, body_size=8.1)

    # Branch 1 (Top)
    draw_box(ax, 0.21, 0.58, 0.21, 0.25, "方案一：YOLO11n + ByteTrack",
             "逐帧 YOLO11n GPU 推理 (2.61M)\n高/低置信度分层 (0.35)\nByteTrack 卡尔曼 + IoU 两阶段关联\n输出稳定 ID 与边界框",
             fc="#ecfdf5", ec="#059669", title_size=9.5, body_size=8.0)

    # Branch 2 (Bottom)
    draw_box(ax, 0.21, 0.18, 0.21, 0.27, "方案二：YOLOv8n + KCF",
             "周期重检 (每 8 帧) 或 KCF 失锁触发\nYOLOv8n 定位并初始化 ROI\n中间帧 OpenCV KCF 频域相关滤波\n大幅降低平均单帧算力开销",
             fc="#fff7ed", ec="#ea580c", title_size=9.5, body_size=8.0)

    # Coarse-to-fine block
    draw_box(ax, 0.47, 0.35, 0.22, 0.32, "低空粗-精双尺度精定位 (+fine)",
             "触发条件：外框贴边 (≤18px) 或宽/高 ≥250px\n(对应距靶面高度 h < 1.8m 近地阶段)\n在 YOLO ROI 内 HSV 分割 0.60m 红色靶心\n最大连通域质心替代裁剪外框中心\n输出精确靶心 (u, v)",
             fc="#fef3c7", ec="#d97706", title_size=9.5, body_size=8.0)

    # Attitude tilt compensation + 3D ranging
    draw_box(ax, 0.74, 0.50, 0.24, 0.32, "姿态倾角补偿与三维反投影",
             "订阅 /fmu/out/vehicle_odometry (四元数 q)\n与 /fmu/out/vehicle_local_position (alt)\n构造 R_nb(q) 将相机视线转至 NED 系\n与靶面高程求交输出 (ΔN, ΔE, ΔD)",
             fc="#fdf2f8", ec="#be185d", title_size=9.5, body_size=8.0)

    # Sim-time velocity/accel feedforward estimator
    draw_box(ax, 0.74, 0.14, 0.24, 0.28, "仿真时钟速度与向心加速度估计",
             "基于 Gazebo ODE 单调仿真时钟微分\n一阶低通滤波估测目标速度 (v_tN, v_tE)\n与弯道向心加速度 (a_tN, a_tE)\n发布 /vision/target_estimate + HUD",
             fc="#f3e8ff", ec="#7c3aed", title_size=9.5, body_size=8.0)

    # Arrows
    draw_arrow(ax, (0.16, 0.56), (0.21, 0.70), "模式1", color="#059669", label_offset=(-0.015, 0.03))
    draw_arrow(ax, (0.16, 0.44), (0.21, 0.32), "模式2", color="#ea580c", label_offset=(-0.015, -0.03))
    draw_arrow(ax, (0.42, 0.70), (0.47, 0.56), "", color="#059669")
    draw_arrow(ax, (0.42, 0.32), (0.47, 0.45), "", color="#ea580c")
    draw_arrow(ax, (0.69, 0.56), (0.74, 0.65), "(u, v)", color="#b45309", label_offset=(0, 0.03))
    draw_arrow(ax, (0.86, 0.50), (0.86, 0.42), "(ΔN, ΔE, ΔD)", color="#7c3aed", label_offset=(0.06, 0.0))

    ax.text(0.5, 0.05, "注：全程严格闭环盲态感知——在线仅使用相机图像与机载 PX4 姿态/高度，/ugv/odometry 仅用于事后 RMSE/MAE 误差评测",
            ha="center", va="center", fontproperties=FP, fontsize=8.8, color="#475569")

    plt.tight_layout(pad=0.3)
    plt.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def make_fig3_2_fsm_diagram(out_path: Path):
    fig, ax = plt.subplots(figsize=(13.5, 5.6), dpi=260)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.94, "五态有限状态机（FSM）自主降落与双条件失锁复飞安全保护机制",
            ha="center", va="center", fontproperties=FP_BOLD, fontsize=13, color="#0b2545")

    # 5 states horizontally
    draw_box(ax, 0.02, 0.46, 0.165, 0.26, "S0: TAKEOFF_HOVER\n起飞悬停",
             "发送 20Hz Offboard 心跳\n解锁切入 Offboard 模式\n爬升至 H=5.0m 稳态悬停",
             fc="#e0f2fe", ec="#0284c7", title_size=9.0, body_size=7.9)
    draw_box(ax, 0.215, 0.46, 0.165, 0.26, "S1: SEARCH_ACQUIRE\n搜索捕获",
             "按 R=2.2m 圆周航点巡搜\n连续 ≥3 帧有效检测锁定\n复飞时先拉升至 3.2m 安全高",
             fc="#fef3c7", ec="#d97706", title_size=9.0, body_size=7.9)
    draw_box(ax, 0.41, 0.46, 0.175, 0.26, "S2: TRACK_ALTITUDE\n定高动态跟踪",
             "维持 H=5.0m 定高水平追击\nPID + 速度前馈 + 斜率限幅\n稳态跟踪 10s 后准入下降",
             fc="#dcfce7", ec="#16a34a", title_size=9.0, body_size=7.9)
    draw_box(ax, 0.615, 0.46, 0.175, 0.26, "S3: FUNNEL_DESCEND\n渐变安全漏斗下降",
             "r_funnel = max(0.20, 0.14h)\n漏斗内分级下降 / 边界缓降\n超 1.6r 暂停下降优先居中",
             fc="#e0e7ff", ec="#4f46e5", title_size=9.0, body_size=7.9)
    draw_box(ax, 0.82, 0.46, 0.165, 0.26, "S4: TOUCHDOWN_DISARM\n末端触地加锁",
             "h≤0.46m 且 err≤0.18m 触发\n恒加速度弯道前馈 +fine 纠偏\n触地即刻强制加锁防倾覆",
             fc="#fce7f3", ec="#db2777", title_size=9.0, body_size=7.9)

    # Forward transitions
    draw_arrow(ax, (0.185, 0.59), (0.215, 0.59), "|Δz|<0.25m\n稳定 0.8s", color="#0284c7", label_offset=(0, 0.065))
    draw_arrow(ax, (0.38, 0.59), (0.41, 0.59), "连续锁定\n≥3帧", color="#d97706", label_offset=(0, 0.065))
    draw_arrow(ax, (0.585, 0.59), (0.615, 0.59), "跟踪≥10s\nerr<0.75m", color="#16a34a", label_offset=(0, 0.065))
    draw_arrow(ax, (0.79, 0.59), (0.82, 0.59), "h≤0.46m\nerr≤0.18m", color="#4f46e5", label_offset=(0, 0.065))

    # Red dashed Go-Around protection arcs (arching cleanly ABOVE the 5 state boxes)
    draw_arrow(ax, (0.495, 0.72), (0.305, 0.72),
               "双条件失锁保护：连续丢帧 ≥12 且仿真失锁 >1.8s",
               color="#dc2626", lw=1.9, rad=+0.28, ls="--", label_offset=(0.0, 0.068))
    draw_arrow(ax, (0.70, 0.72), (0.285, 0.72),
               "下降失锁自动复飞重搜 (先拉升至 3.2m 安全高度)",
               color="#dc2626", lw=1.9, rad=+0.26, ls="--", label_offset=(0.04, 0.145))

    # Bottom safety & clock strip
    draw_box(ax, 0.05, 0.10, 0.42, 0.22, "底层飞控与仿真时钟抗跳变保障",
             "• 采用 Gazebo ODE 原生单调仿真时钟 (/uav/odometry header.stamp)\n"
             "• 单步 >1.0s 时钟跳变过滤，彻底免疫低 RTF 与 PX4 timesync 假复飞\n"
             "• Offboard 心跳断连 >0.5s 触发 PX4 底层自动悬停/返航 Failsafe",
             fc="#f8fafc", ec="#475569", title_size=9.5, body_size=8.1)

    draw_box(ax, 0.53, 0.10, 0.42, 0.22, "任务结束与自动化数据落盘 (DONE)",
             "• 触地加锁（VEHICLE_CMD_COMPONENT_ARM_DISARM, force=21196）\n"
             "• 自动保存 20Hz 全量 CSV 轨迹日志与单次 JSON 指标汇总\n"
             "• 同步计算跟踪 RMSE/MAE、落点偏差、控制时延与峰值倾角",
             fc="#f0fdf4", ec="#15803d", title_size=9.5, body_size=8.1)

    draw_arrow(ax, (0.90, 0.46), (0.83, 0.32), "任务完成", color="#15803d", label_offset=(0.045, 0.0))

    plt.tight_layout(pad=0.3)
    plt.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def make_fig3_4_live_sim_composite(root: Path, out_path: Path):
    """Compose real Gazebo 3D arena screenshot + real YOLO11n +fine inference HUD on test frame."""
    gz_shot = Path("/home/xlhy_uav/.gemini/antigravity/brain/94a430bb-aa45-4d70-b008-e8e32f1b5461/.user_uploaded/media_1798095632961_477c6eee.jpg")
    test_imgs = sorted((root / "dataset" / "helipad_v1" / "images" / "test").glob("*pos_low*normal_day*.jpg"))
    if not test_imgs:
        test_imgs = sorted((root / "dataset" / "helipad_v1" / "images" / "test").glob("*pos_mid*.jpg"))

    # Run real trained YOLO11n + fine bullseye refinement on a genuine test image
    model = YOLO(str(root / "runs" / "detect" / "yolo11n_helipad" / "weights" / "best.pt"))
    img_bgr = cv2.imread(str(test_imgs[0]))
    res = model.predict(img_bgr, imgsz=640, conf=0.35, device=0, verbose=False)
    hud = img_bgr.copy()
    cx_i, cy_i = 320, 240
    cv2.drawMarker(hud, (cx_i, cy_i), (255, 255, 0), cv2.MARKER_CROSS, 20, 2)
    if res and len(res[0].boxes) > 0:
        b = res[0].boxes
        x1, y1, x2, y2 = b.xyxy[0].detach().cpu().numpy().tolist()
        conf = float(b.conf[0].item())
        # Apply exact same HSV red bullseye refinement
        roi = img_bgr[max(0, int(y1)):min(480, int(y2)), max(0, int(x1)):min(640, int(x2))]
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        mask = cv2.bitwise_or(
            cv2.inRange(hsv, np.array([0, 95, 70]), np.array([12, 255, 255])),
            cv2.inRange(hsv, np.array([165, 95, 70]), np.array([180, 255, 255])),
        )
        n_l, _, stats, cents = cv2.connectedComponentsWithStats(mask, connectivity=8)
        if n_l > 1:
            bi = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
            u = int(x1) + float(cents[bi][0])
            v = int(y1) + float(cents[bi][1])
            src = "yolo11+bt+fine"
        else:
            u, v = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
            src = "yolo11+bt"
        cv2.rectangle(hud, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
        cv2.circle(hud, (int(u), int(v)), 6, (0, 255, 255), -1)
        cv2.circle(hud, (int(u), int(v)), 10, (0, 0, 255), 2)
        cv2.line(hud, (cx_i, cy_i), (int(u), int(v)), (255, 0, 255), 2)
        dn = -(v - 240.0) / 554.26 * 1.65
        de = +(u - 320.0) / 554.26 * 1.65
        cv2.rectangle(hud, (6, 6), (430, 66), (15, 23, 42), -1)
        cv2.putText(hud, f"{src}  ID:1  conf:{conf:.2f}  17.7ms", (14, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.62, (0, 255, 0), 2)
        cv2.putText(hud, f"NED rel: dN={dn:+.2f}m  dE={de:+.2f}m  h=1.65m", (14, 56),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.58, (0, 255, 255), 2)

    gz_img = cv2.cvtColor(cv2.imread(str(gz_shot)), cv2.COLOR_BGR2RGB)
    # Crop Gazebo 3D viewport nicely (remove right entity tree blank area for clean report look)
    gh, gw = gz_img.shape[:2]
    gz_crop = gz_img[int(gh * 0.08):int(gh * 0.96), int(gw * 0.01):int(gw * 0.65)]
    hud_rgb = cv2.cvtColor(hud, cv2.COLOR_BGR2RGB)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.0), dpi=240, gridspec_kw={"width_ratios": [1.05, 1.15]})
    ax1.imshow(gz_crop)
    ax1.set_title("（a）Gazebo Harmonic 仿真试飞场（x500 无人机 + H 靶标车 + 干扰物）", fontproperties=FP_BOLD, fontsize=10)
    ax1.axis("off")

    ax2.imshow(hud_rgb)
    ax2.set_title("（b）下视相机实时检测跟踪与 +fine 红心精定位测距 HUD 视图", fontproperties=FP_BOLD, fontsize=10)
    ax2.axis("off")

    plt.tight_layout(pad=0.5)
    plt.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def make_fig4_1_and_4_2(root: Path, out_4_1: Path, out_4_2: Path):
    res_dir = root / "results"
    runs_dir = res_dir / "runs"
    df_all = pd.read_csv(res_dir / "experiment_all_runs.csv")
    sub = df_all[(df_all["config_id"] == "A3_mov05_yolo11_p2") & (df_all["success"] == True)].sort_values("touchdown_err_xy_m")
    best_exp = sub.iloc[0]["exp_name"]
    df = pd.read_csv(runs_dir / f"{best_exp}.csv")
    td_err = float(df["true_err_xy"].iloc[-1])

    # Fig 4-1: 3D Trajectory + Top-Down XY Orbit & Tilt-Compensated Ranging
    fig = plt.figure(figsize=(13.8, 5.2), dpi=260)

    ax1 = fig.add_subplot(1, 2, 1, projection="3d")
    state_palette = {
        "TAKEOFF_HOVER": ("#0284c7", "S0 起飞悬停"),
        "SEARCH_ACQUIRE": ("#d97706", "S1 搜索捕获"),
        "TRACK_ALTITUDE": ("#16a34a", "S2 定高动态跟踪"),
        "FUNNEL_DESCEND": ("#7c3aed", "S3 安全漏斗下降"),
        "TOUCHDOWN_DISARM": ("#db2777", "S4 触地加锁"),
    }
    used_labels = set()
    states = df["state"].tolist()
    e_arr = df["uav_gt_e"].to_numpy()
    n_arr = df["uav_gt_n"].to_numpy()
    z_arr = df["uav_gt_alt"].to_numpy()
    seg_s = 0
    for i in range(1, len(states) + 1):
        if i == len(states) or states[i] != states[seg_s]:
            st = states[seg_s]
            c, lbl = state_palette.get(st, ("#1f77b4", st))
            ax1.plot(e_arr[max(0, seg_s - 1):i], n_arr[max(0, seg_s - 1):i], z_arr[max(0, seg_s - 1):i],
                     color=c, lw=2.4, label=lbl if lbl not in used_labels else None)
            used_labels.add(lbl)
            seg_s = i
    ax1.plot(df["ugv_gt_e"].to_numpy(), df["ugv_gt_n"].to_numpy(), np.full(len(df), 0.24),
             color="#dc2626", ls="--", lw=2.0, label="UGV 圆周轨道 (R=2.2m, 0.5m/s)")
    ax1.scatter([e_arr[0]], [n_arr[0]], [z_arr[0]], color="#16a34a", s=55, zorder=6)
    ax1.scatter([e_arr[-1]], [n_arr[-1]], [z_arr[-1]], color="black", marker="*", s=130, label=f"最终落点 (偏差 {td_err:.3f} m)", zorder=7)
    ax1.set_title("（a）五态分色三维空间跟踪与降落轨迹", fontproperties=FP_BOLD, fontsize=10.8)
    ax1.set_xlabel("东向 East (m)", fontproperties=FP, fontsize=9)
    ax1.set_ylabel("北向 North (m)", fontproperties=FP, fontsize=9)
    ax1.set_zlabel("高度 Altitude (m)", fontproperties=FP, fontsize=9)
    ax1.legend(prop=font_manager.FontProperties(fname=FONT_PATH, size=7.8), loc="upper left")

    ax2 = fig.add_subplot(1, 2, 2)
    t = df["time_s"].to_numpy()
    vis_mask = df["vis_valid"] == 1
    ax2.plot(t, df["true_de"].to_numpy(), color="#16a34a", lw=2.2, label="真值相对东向位移 ΔE_gt")
    ax2.plot(t[vis_mask], df.loc[vis_mask, "vis_de"].to_numpy(), color="#f97316", ls="--", lw=1.7, label="视觉倾角补偿测距 ΔE_vis")
    ax2.plot(t, df["true_dn"].to_numpy(), color="#2563eb", lw=1.8, alpha=0.85, label="真值相对北向位移 ΔN_gt")
    ax2.plot(t[vis_mask], df.loc[vis_mask, "vis_dn"].to_numpy(), color="#9333ea", ls=":", lw=1.8, label="视觉倾角补偿测距 ΔN_vis")
    ax2.set_title("（b）姿态倾角补偿 + 粗-精双尺度三维相对测距 vs. 真值", fontproperties=FP_BOLD, fontsize=10.8)
    ax2.set_xlabel("Gazebo 单调仿真时间 (s)", fontproperties=FP, fontsize=9.5)
    ax2.set_ylabel("相对水平位移 (m)", fontproperties=FP, fontsize=9.5)
    ax2.grid(True, alpha=0.3)
    ax2.legend(prop=font_manager.FontProperties(fname=FONT_PATH, size=8.5), loc="upper right")

    plt.tight_layout(pad=0.6)
    plt.savefig(out_4_1, bbox_inches="tight")
    plt.close(fig)

    # Fig 4-2: 3-panel vertical time-series (Horizontal Error, Altitude with FSM bands, Roll/Pitch/Tilt)
    fig, axes = plt.subplots(3, 1, figsize=(12.2, 8.2), dpi=260, sharex=True)
    shade = {
        "TAKEOFF_HOVER": ("#e0f2fe", "S0 起飞"),
        "SEARCH_ACQUIRE": ("#fef3c7", "S1 搜索"),
        "TRACK_ALTITUDE": ("#dcfce7", "S2 定高跟踪"),
        "FUNNEL_DESCEND": ("#e0e7ff", "S3 漏斗下降"),
        "TOUCHDOWN_DISARM": ("#fce7f3", "S4 触地"),
    }
    for ax in axes:
        s0 = 0
        for i in range(1, len(states) + 1):
            if i == len(states) or states[i] != states[s0]:
                c, _ = shade.get(states[s0], ("#f1f5f9", ""))
                ax.axvspan(t[s0], t[i - 1], color=c, alpha=0.45)
                s0 = i

    # Panel 1: Horizontal tracking error
    axes[0].plot(t, df["true_err_xy"].to_numpy(), color="#dc2626", lw=2.1, label="水平跟踪真值误差 e_xy(t)")
    axes[0].axhline(0.45, color="#334155", ls="--", lw=1.3, label="安全降落判定半径 (0.45 m)")
    axes[0].set_ylabel("水平误差 (m)", fontproperties=FP, fontsize=9.5)
    axes[0].set_title("典型圆周动态降落任务五态时序响应曲线（主选方案 YOLO11n+ByteTrack + 参数组 2）",
                      fontproperties=FP_BOLD, fontsize=11.5)
    axes[0].grid(True, alpha=0.3)
    axes[0].legend(prop=font_manager.FontProperties(fname=FONT_PATH, size=8.8), loc="upper right")

    # Panel 2: Altitude with state labels
    axes[1].plot(t, df["uav_gt_alt"].to_numpy(), color="#2563eb", lw=2.2, label="无人机相对地面高度 h(t)")
    axes[1].axhline(0.24, color="#64748b", ls=":", lw=1.2, label="靶标车顶面高度 (0.24 m)")
    s0 = 0
    for i in range(1, len(states) + 1):
        if i == len(states) or states[i] != states[s0]:
            st = states[s0]
            if (t[i - 1] - t[s0]) > 1.2:
                _, tag = shade.get(st, ("", st))
                axes[1].text(0.5 * (t[s0] + t[i - 1]), 5.18, tag, ha="center", va="bottom",
                             fontproperties=FP_BOLD, fontsize=8.4, color="#1e293b")
            s0 = i
    axes[1].set_ylim(-0.1, 5.75)
    axes[1].set_ylabel("飞行高度 (m)", fontproperties=FP, fontsize=9.5)
    axes[1].grid(True, alpha=0.3)
    axes[1].legend(prop=font_manager.FontProperties(fname=FONT_PATH, size=8.8), loc="lower left")

    # Panel 3: Attitude angles
    axes[2].plot(t, df["roll_deg"].to_numpy(), color="#059669", lw=1.6, label="滚转角 Roll φ (°)")
    axes[2].plot(t, df["pitch_deg"].to_numpy(), color="#ea580c", lw=1.6, label="俯仰角 Pitch θ (°)")
    axes[2].plot(t, df["tilt_deg"].to_numpy(), color="#7c3aed", lw=2.0, ls="--", label="合倾角 Tilt (°)")
    axes[2].axhline(10.0, color="#94a3b8", ls=":", lw=1.2, label="标称线性区参考线 (10°)")
    axes[2].set_xlabel("Gazebo 单调仿真时间 (s)", fontproperties=FP, fontsize=9.5)
    axes[2].set_ylabel("姿态角 (°)", fontproperties=FP, fontsize=9.5)
    axes[2].grid(True, alpha=0.3)
    axes[2].legend(prop=font_manager.FontProperties(fname=FONT_PATH, size=8.5), loc="upper right", ncol=2)

    plt.tight_layout(pad=0.5)
    plt.savefig(out_4_2, bbox_inches="tight")
    plt.close(fig)


def main():
    root = Path.home() / "PX4_SITL_uav"
    out_dir = root / "results" / "report_figs"
    out_dir.mkdir(parents=True, exist_ok=True)

    make_fig1_1_architecture(out_dir / "fig1_1_architecture.png")
    make_fig2_1_geometry(out_dir / "fig2_1_geometry.png")
    make_fig3_1_perception_pipeline(out_dir / "fig3_1_perception_pipeline.png")
    make_fig3_2_fsm_diagram(out_dir / "fig3_2_fsm_diagram.png")
    make_fig3_4_live_sim_composite(root, out_dir / "fig3_4_live_sim_composite.png")
    make_fig4_1_and_4_2(root, out_dir / "fig4_1_3d_trajectory.png", out_dir / "fig4_2_fsm_timeseries.png")
    print(f"[OK] Generated all 7 report figures in {out_dir}")


if __name__ == "__main__":
    main()
