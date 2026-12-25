#!/usr/bin/env python3
"""
Generate Widescreen (16:9) Defense Presentation (.pptx) for Topic 14
with clean Aerospace-Navy & White executive layout, embedded high-DPI figures,
concise visual data cards, and slide-by-slide speaker notes.
"""
from pathlib import Path
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt


# Color Palette (Aerospace Navy + Clean Academic White)
NAVY = RGBColor(0x0B, 0x1F, 0x3A)
BLUE = RGBColor(0x1D, 0x4E, 0xD8)
CYAN = RGBColor(0x02, 0x84, 0xC7)
TEAL = RGBColor(0x05, 0x96, 0x69)
AMBER = RGBColor(0xD9, 0x77, 0x06)
CRIMSON = RGBColor(0xDC, 0x26, 0x26)
SLATE = RGBColor(0x33, 0x4E, 0x68)
MUTED = RGBColor(0x64, 0x74, 0x8B)
LIGHT_BG = RGBColor(0xF8, 0xFA, 0xFC)
CARD_BG = RGBColor(0xEF, 0xF6, 0xFF)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GOLD = RGBColor(0xFA, 0xCC, 0x15)
BORDER = RGBColor(0xCB, 0xD5, 0xE1)

ZH_FONT = "Microsoft YaHei"


def set_bg(slide, color):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_header(slide, title, subtitle="", page_num=1, total_pages=13):
    set_bg(slide, LIGHT_BG)
    # Top slim navy bar
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.88))
    bar.fill.solid()
    bar.fill.fore_color.rgb = NAVY
    bar.line.fill.background()

    # Accent cyan strip
    acc = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0.88), Inches(13.333), Inches(0.05))
    acc.fill.solid()
    acc.fill.fore_color.rgb = CYAN
    acc.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(0.5), Inches(0.10), Inches(10.8), Inches(0.46))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = title
    r.font.name = ZH_FONT
    r.font.size = Pt(22)
    r.font.bold = True
    r.font.color.rgb = WHITE

    if subtitle:
        tb2 = slide.shapes.add_textbox(Inches(0.5), Inches(0.54), Inches(11.0), Inches(0.30))
        tf2 = tb2.text_frame
        p2 = tf2.paragraphs[0]
        r2 = p2.add_run()
        r2.text = subtitle
        r2.font.name = ZH_FONT
        r2.font.size = Pt(11.5)
        r2.font.color.rgb = RGBColor(0xBF, 0xDB, 0xFE)

    # Page badge right
    pb = slide.shapes.add_textbox(Inches(11.8), Inches(0.24), Inches(1.1), Inches(0.4))
    ptf = pb.text_frame
    pp = ptf.paragraphs[0]
    pp.alignment = PP_ALIGN.RIGHT
    pr = pp.add_run()
    pr.text = f"{page_num:02d} / {total_pages:02d}"
    pr.font.name = ZH_FONT
    pr.font.size = Pt(12)
    pr.font.bold = True
    pr.font.color.rgb = GOLD

    # Subtle bottom footer
    ft = slide.shapes.add_textbox(Inches(0.5), Inches(7.18), Inches(12.3), Inches(0.26))
    ftf = ft.text_frame
    fp = ftf.paragraphs[0]
    fr = fp.add_run()
    fr.text = "湘潭大学人工智能与统计学院 · 2023人工智能1班《人工智能应用实践》选题14 · 基于 PX4 SITL 的无人机视觉目标跟踪与自主降落仿真"
    fr.font.name = ZH_FONT
    fr.font.size = Pt(9.5)
    fr.font.color.rgb = MUTED


def add_card(slide, x, y, w, h, title, lines, title_bg=BLUE, body_bg=WHITE, title_size=13.5, body_size=11.0):
    card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    card.fill.solid()
    card.fill.fore_color.rgb = body_bg
    card.line.color.rgb = BORDER
    card.line.width = Pt(1.0)
    card.adjustments[0] = 0.04

    hdr = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(0.38))
    hdr.fill.solid()
    hdr.fill.fore_color.rgb = title_bg
    hdr.line.fill.background()
    htf = hdr.text_frame
    htf.vertical_anchor = MSO_ANCHOR.MIDDLE
    hp = htf.paragraphs[0]
    hp.alignment = PP_ALIGN.LEFT
    hr = hp.add_run()
    hr.text = "  " + title
    hr.font.name = ZH_FONT
    hr.font.size = Pt(title_size)
    hr.font.bold = True
    hr.font.color.rgb = WHITE

    tb = slide.shapes.add_textbox(Inches(x + 0.14), Inches(y + 0.44), Inches(w - 0.28), Inches(h - 0.50))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(4)
        p.line_spacing = 1.22
        if isinstance(line, tuple):
            lead, rest = line
            r1 = p.add_run()
            r1.text = lead
            r1.font.name = ZH_FONT
            r1.font.size = Pt(body_size)
            r1.font.bold = True
            r1.font.color.rgb = NAVY
            r2 = p.add_run()
            r2.text = rest
            r2.font.name = ZH_FONT
            r2.font.size = Pt(body_size)
            r2.font.color.rgb = SLATE
        else:
            r = p.add_run()
            r.text = line
            r.font.name = ZH_FONT
            r.font.size = Pt(body_size)
            r.font.color.rgb = SLATE


def add_kpi_pill(slide, x, y, w, h, val, label, bg=RGBColor(0x16, 0x32, 0x5C), val_color=GOLD):
    box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    box.fill.solid()
    box.fill.fore_color.rgb = bg
    box.line.color.rgb = CYAN
    box.line.width = Pt(1.2)
    box.adjustments[0] = 0.12

    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p1 = tf.paragraphs[0]
    p1.alignment = PP_ALIGN.CENTER
    r1 = p1.add_run()
    r1.text = val
    r1.font.name = ZH_FONT
    r1.font.size = Pt(19)
    r1.font.bold = True
    r1.font.color.rgb = val_color

    p2 = tf.add_paragraph()
    p2.alignment = PP_ALIGN.CENTER
    r2 = p2.add_run()
    r2.text = label
    r2.font.name = ZH_FONT
    r2.font.size = Pt(10.5)
    r2.font.color.rgb = WHITE


def add_table_styled(slide, x, y, w, h, rows, font_size=9.5, col_widths=None):
    tbl_shape = slide.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w), Inches(h))
    tbl = tbl_shape.table
    if col_widths:
        for i, cw in enumerate(col_widths):
            tbl.columns[i].width = Inches(cw)
    for r_i, r_vals in enumerate(rows):
        for c_i, val in enumerate(r_vals):
            cell = tbl.cell(r_i, c_i)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            if r_i == 0:
                cell.fill.fore_color.rgb = NAVY
            else:
                cell.fill.fore_color.rgb = WHITE if r_i % 2 == 1 else RGBColor(0xF1, 0xF5, 0xF9)
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER if (r_i == 0 or c_i > 0) else PP_ALIGN.LEFT
            r = p.add_run()
            r.text = str(val)
            r.font.name = ZH_FONT
            r.font.size = Pt(font_size)
            r.font.bold = (r_i == 0)
            r.font.color.rgb = WHITE if r_i == 0 else NAVY
    return tbl


def set_notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


def add_img_fit(slide, img_path: Path, x, y, max_w, max_h):
    from PIL import Image as PILImage
    with PILImage.open(img_path) as im:
        iw, ih = im.size
    ratio = iw / ih
    if max_w / max_h > ratio:
        h = max_h
        w = h * ratio
    else:
        w = max_w
        h = w / ratio
    cx = x + (max_w - w) / 2.0
    cy = y + (max_h - h) / 2.0
    slide.shapes.add_picture(str(img_path), Inches(cx), Inches(cy), width=Inches(w), height=Inches(h))


def main():
    root = Path.home() / "PX4_SITL_uav"
    res = root / "results"
    rfig = res / "report_figs"
    win_dir = Path("/mnt/c/aaa基于 PX4 SITL 的无人机视觉目标跟踪与自主降落仿真")
    out_pptx = win_dir / "答辩PPT-基于PX4_SITL的无人机视觉目标跟踪与自主降落仿真.pptx"

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]
    TOTAL = 13

    # =========================================================================
    # SLIDE 1: Cover
    # =========================================================================
    s1 = prs.slides.add_slide(blank_layout)
    set_bg(s1, NAVY)
    # Left cyan vertical bar
    strip = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.55), Inches(1.1), Inches(0.10), Inches(3.3))
    strip.fill.solid()
    strip.fill.fore_color.rgb = CYAN
    strip.line.fill.background()

    tb = s1.shapes.add_textbox(Inches(0.9), Inches(1.1), Inches(11.6), Inches(0.5))
    p = tb.text_frame.paragraphs[0]
    r = p.add_run()
    r.text = "湘潭大学人工智能与统计学院  ·  2023人工智能1班《人工智能应用实践》选题 14"
    r.font.name = ZH_FONT
    r.font.size = Pt(14.5)
    r.font.color.rgb = RGBColor(0x93, 0xC5, 0xFD)

    tb2 = s1.shapes.add_textbox(Inches(0.9), Inches(1.75), Inches(11.8), Inches(1.6))
    tf2 = tb2.text_frame
    tf2.word_wrap = True
    p2 = tf2.paragraphs[0]
    r2 = p2.add_run()
    r2.text = "基于 PX4 SITL 的无人机视觉目标跟踪\n与自主降落仿真"
    r2.font.name = ZH_FONT
    r2.font.size = Pt(36)
    r2.font.bold = True
    r2.font.color.rgb = WHITE

    tb3 = s1.shapes.add_textbox(Inches(0.9), Inches(3.55), Inches(11.4), Inches(0.9))
    tf3 = tb3.text_frame
    tf3.word_wrap = True
    p3 = tf3.paragraphs[0]
    r3 = p3.add_run()
    r3.text = "指导教师：张正鹏    |    汇报团队：成员A、成员B（2人组）    |    答辩日期：2027年1月"
    r3.font.name = ZH_FONT
    r3.font.size = Pt(15)
    r3.font.color.rgb = RGBColor(0xE2, 0xE8, 0xF0)

    # KPI pills at bottom
    kpis = [
        ("444 帧", "自建清洗数据集\n(mAP@0.5 = 1.000)"),
        ("27 架次", "全自动闭环对照\n& 鲁棒性实飞"),
        ("4.3 cm", "静态降落平均偏差\n(最佳单次 2.2 cm)"),
        ("10.4~17.6 cm", "移动圆周精准降落\n(R=2.2m, 0.5 m/s)"),
        ("100% SR", "抗 5.0 m/s 阵风\n与视觉/测高噪声"),
    ]
    for i, (v, l) in enumerate(kpis):
        add_kpi_pill(s1, 0.6 + i * 2.48, 5.15, 2.30, 1.45, v, l)

    set_notes(s1, "【第1页 30秒】各位老师好！我们是2023人工智能1班选题14小组，汇报题目是《基于PX4 SITL的无人机视觉目标跟踪与自主降落仿真》。我们在WSL2单台消费级笔记本上从零构建了完整仿真与视觉闭环系统，完成了27架次全自动对照实飞，静态落点达4.3cm，圆周移动平台达10.4~17.6cm，强风噪声下保持100%降落成功率。")

    # =========================================================================
    # SLIDE 2: Background & 5-Dimension Solution Selection
    # =========================================================================
    s2 = prs.slides.add_slide(blank_layout)
    add_header(s2, "一、课题背景与技术方案五维选型", "为什么选择 WSL2 + PX4 v1.15 + Gazebo Harmonic + ROS 2 Humble（方案 A）", 2, TOTAL)

    add_card(s2, 0.5, 1.15, 4.3, 5.75, "行业痛点与任务硬性目标", [
        ("1. GNSS 拒止瓶颈：", "低空城市峡谷/电磁干扰下，传统GPS/RTK难以满足移动平台末段分米级着陆需求，单目下视视觉成本低、自主性强。"),
        ("2. SITL 安全试错：", "实机调试易炸机损毁；PX4 SITL 复刻真实飞控动力学与传感器闭环，支持低成本可重复量化评估。"),
        ("3. 五大硬性指标：", "\n• 自主搭建下视机架 + 静/动靶标平台；\n• 自建清洗数据集训练双轻量化YOLO；\n• 实现 YOLO11n+BT vs YOLOv8n+KCF 双模对比；\n• 编写五态 Offboard 节点对比两组控制参数；\n• 实测 3/5 m/s 风扰、噪声边界与合规成本。"),
    ], title_bg=NAVY, body_size=11.2)

    add_table_styled(s2, 5.05, 1.15, 7.8, 4.05, [
        ["评估维度", "方案 A（最终采用）\nWSL2+PX4 1.15+Harmonic+ROS2", "方案 B（传统 ROS 1）\nVMware+Gazebo Classic", "方案 C（UE4 仿真）\nWindows AirSim"],
        ["经济性", "全开源；WSL2 直通 RTX 3050 Ti CUDA，零云算力开销", "VMware 无法直通 CUDA，静态占满大内存", "极吃高端显卡与 60GB+ 磁盘"],
        ["可靠性", "uXRCE-DDS 原生直连 uORB，低时延、官方主推", "ROS 1 Noetic 已停更，虚拟显卡易黑屏", "微软官方已归档停更，排错困难"],
        ["可维护性", "ROS 2 节点高度解耦，纯文本 SDF 场景易迭代", "老旧依赖繁杂，向现代实机迁移难", "修改靶标/小车需重编 UE4 C++"],
        ["环保/能耗", "避免实机炸机与电池损耗，动态内存回收低功耗", "虚拟机常驻高 CPU 负载", "UE4 满载 GPU 渲染功耗高"],
        ["工程认可度", "契合 px4_msgs 与产业界 ROS 2 主流技术栈", "社区逐步向 ROS 2 迁移", "仅适合高画质展示，研发占比低"],
    ], font_size=9.5, col_widths=[1.05, 2.45, 2.15, 2.15])

    add_card(s2, 5.05, 5.38, 7.8, 1.52, "硬件约束下的最终架构锁定", [
        ("宿主机环境：", "Windows 11 + i5-12500H + 16 GB DDR5 + RTX 3050 Ti (4 GB)  →  WSL2 分配 10核 / 8 GB RAM / 8 GB Swap。"),
        ("黄金版本栈：", "Ubuntu 22.04 + ROS 2 Humble + Gazebo Harmonic (8.16) + PX4 release/1.15 + Micro-XRCE-DDS v2.4.2 + PyTorch 2.5.1+cu121。"),
    ], title_bg=TEAL, body_bg=RGBColor(0xEC, 0xFD, 0xF5), body_size=10.8)

    set_notes(s2, "【第2页 45秒】先介绍选题背景与方案选型。结合16GB内存+4GB显存笔记本约束，我们从经济性、可靠性、可维护性、环保性与认可度五个维度对比了三种路线，最终锁定全栈现代化的方案A，既避免VMware不能直通CUDA和ROS 1停更的坑，又契合任务书px4_msgs原生接口要求。")

    # =========================================================================
    # SLIDE 3: System Architecture (Full Fig 1-1)
    # =========================================================================
    s3 = prs.slides.add_slide(blank_layout)
    add_header(s3, "二、系统总体架构与模块化闭环设计", "感知—测距—规划—控制—评测全链路自主编写、高度解耦（ROS 2 功能包 uav_visual_landing）", 3, TOTAL)
    add_img_fit(s3, rfig / "fig1_1_architecture.png", 0.35, 1.05, 12.63, 6.0)
    set_notes(s3, "【第3页 45秒】这是系统总体架构图，分为物理仿真层、跨进程桥接层、双模视觉感知节点与五态Offboard飞控评测节点。重点说明：在线控制全程严格盲态，仅用下视相机图像和机载PX4姿态高度，Gazebo真值/ugv/odometry仅用于事后误差评测，绝不作弊。")

    # =========================================================================
    # SLIDE 4: 7 Deep Engineering Hurdles Overcome (Systemic & Authentic!)
    # =========================================================================
    s4 = prs.slides.add_slide(blank_layout)
    add_header(s4, "三、从 WSL2 到全闭环联调：七大关键工程难题攻关", "直面跨系统开发真实痛点，形成系统化定位方法论并直接催生三项核心技术创新", 4, TOTAL)

    add_table_styled(s4, 0.45, 1.12, 12.43, 5.82, [
        ["#", "阶段", "遇到的真实故障现象", "底层根因定位", "采取的工程解决方案", "实测改善成效"],
        ["1", "WSL2 DDS", "ROS 2 talker/listener 零报错但互收不到消息", "镜像模式下 TUN 代理吞掉组播，127.0.0.1 走 loopback0 失效且 lo 无组播", "lo 开 MULTICAST 自启；Fast-DDS 绑定纯内核回环 10.255.255.254", "43 个 /fmu/* 话题 100% 稳定连通"],
        ["2", "跨平台编译", "PX4 报 protoc 冲突；Agent 拉 Fast-DDS 2.12.x 失败", "WSL 透传 Windows Anaconda PATH；上游删除 2.12.x 分支", "过滤 /mnt/c/* + CMAKE_IGNORE_PREFIX_PATH；锁标签 v2.12.2；colcon -j2", "PX4(1029/1029) 与 213 消息零 OOM 编译"],
        ["3", "依赖与双卡", "ultralytics 覆盖 KCF 且升 NumPy 2.x；Gazebo 强切独显黑屏", "普通 opencv 覆盖 contrib；双卡 WSLg 强切 NVIDIA 触发 D3D12 崩溃", "锁 numpy==1.26.4 + opencv-contrib；Intel D3D12 跑 Gazebo + 3050Ti 跑 CUDA", "cv_bridge/KCF 共存，零黑屏崩溃"],
        ["4", "物理与进程", "UGV 速度远低于设定；重复实验测距误差飙至 1.41 m", "底盘高摩擦抵消速度控制；后台残留僵尸 perception_node 多发布者污染", "UGV 双层摩擦底盘 (mu=0/1.5) + 稳径圆周；cleanup_sim.sh 完整路径清零", "UGV 速度精度 99%，0 僵尸残留"],
        ["5", "视野与裁剪", "4.5m 看不见 R=3.0m 圆；低空 <1.5m 落点偏至 0.32m", "60° 视野在 4.5m 仅覆半边 1.85m；1.0m 外框贴边裁剪致中心偏置", "升级 H=5.0m / R=2.2m；低空 <1.8m 粗-精双尺度红心定位 (+fine)", "0.05s 瞬时锁，移动落点压至 0.10~0.17m"],
        ["6", "平滑与 RTF", "初捕获 19° 大倾角甩丢目标；GUI 30% RTF 悬停死锁", "阶跃速度甩偏视野；物理墙钟微分致低 RTF 前馈欠估 3.5 倍卡死硬漏斗", "水平加速度斜率限幅 + 渐变安全漏斗 + 全量仿真时钟微分", "峰值倾角压至 ~11°，彻底消除死锁"],
        ["7", "时钟跳变", "目标有效率 99.8% 却突报失锁 17.8s 触发 2 次假复飞", "低 RTF 下 PX4 timesync 周期重同步导致 uORB 时间戳瞬间前跳", "切用 Gazebo ODE 单调时钟 (/uav/odometry) + 丢帧≥12且失锁>1.8s 双条件", "假复飞 2次→0次，28.6s 一次命中(0.104m)"],
    ], font_size=8.6, col_widths=[0.40, 1.05, 2.50, 2.75, 3.23, 2.50])

    set_notes(s4, "【第4页 60秒】这一页是我们团队最有含金量的工程积累：从WSL2基础环境到最终实飞，我们没有绕开任何坑，而是逐一查到底层根因——包括10.255.255.254内核回环、过滤Windows Anaconda PATH、双卡分工避开D3D12崩溃、双层摩擦UGV、+fine红心精定位以及用Gazebo原生单调时钟彻底解决PX4 timesync假复飞。每一项改进都有量化前后对比。")

    # =========================================================================
    # SLIDE 5: Automated Dataset Collection & 4-Stage Cleaning
    # =========================================================================
    s5 = prs.slides.add_slide(blank_layout)
    add_header(s5, "四、自主场景建模与多高度/多光照数据自动采集清洗", "基于离线三维针孔投影真值生成亚像素标注 + 四重自动化清洗（630 → 444 帧）", 5, TOTAL)

    add_card(s5, 0.45, 1.15, 5.15, 2.85, "自定义仿真资产与多工况采图", [
        ("自主下视机型：", "x500_mono_cam_down（640×480@20Hz, HFOV=60°），避开机腹与起落架遮挡。"),
        ("高对比度靶标：", "1.0m×1.0m 黄边红心 H 靶标 + 60m 户外混凝土草坪场地 + 外围黄板/红蓝箱/橙锥难负样本。"),
        ("多维度采样：", "低空(0.85-2.3m)/中空(2.3-5.8m)/高空(5.8-10.5m) + ±14° 倾角 + 4 种光照（晴天/过曝/阴天/斜阳）。"),
    ], title_bg=BLUE, body_size=10.8)

    add_card(s5, 0.45, 4.18, 5.15, 2.78, "四重自动化清洗管线（剔除率 29.5%）", [
        ("① 截断可见率过滤：", "剔除可见面积 < 55% 样本 171 帧"),
        ("② 极端尺度过滤：", "剔除 <16 px 或 >95% 画面 15 帧"),
        ("③ 帧同步与异常校验：", "像素差>0.6 & std≥3.0（错位 0 帧）"),
        ("④ 难负样本零残留：", "90 帧干扰物背景 0 误含靶标"),
        ("最终划分 (7:2:1)：", "444 帧有效数据（354 正 + 90 难负）→ Train 310 / Val 88 / Test 46。"),
    ], title_bg=TEAL, body_size=10.6)

    add_img_fit(s5, root / "dataset" / "helipad_v1" / "label_check_grid.png", 5.82, 1.15, 7.05, 5.80)

    set_notes(s5, "【第5页 45秒】为了杜绝照搬开源权重，我们编写了基于仿真几何真值的自动采图清洗管线，覆盖0.85到10.5米高度、4种光照及90张难负样本，经四重自动清洗把630张原始图精炼为444张高质量样本。右侧4x4抽检拼图可以看到，不论强光过曝、阴天暗光还是边缘裁剪与干扰物同框，绿框均严丝合缝。")

    # =========================================================================
    # SLIDE 6: YOLO11n vs YOLOv8n Training & Held-Out Benchmark
    # =========================================================================
    s6 = prs.slides.add_slide(blank_layout)
    add_header(s6, "五、轻量化检测器自主训练与独立测试集对比", "RTX 3050 Ti (4 GB) 安全训练：batch=12, imgsz=640, epochs=45, AMP=True，峰值显存仅 1.84 GB", 6, TOTAL)

    add_img_fit(s6, res / "fig_yolo_training_comparison.png", 0.40, 1.08, 12.53, 3.85)

    add_table_styled(s6, 0.45, 5.05, 12.43, 1.88, [
        ["模型", "参数量", "权重体积", "Precision", "Recall", "mAP@0.5", "mAP@0.5:0.95", "纯推理均值 / P95", "RTX 3050 Ti FPS"],
        ["YOLO11n（方案一主选）", "2.61 M (-17%)", "5.24 MB", "0.9979", "1.0000", "1.0000", "0.7372", "17.66 / 27.10 ms", "56.6 FPS"],
        ["YOLOv8n（方案二对比）", "3.14 M", "6.19 MB", "0.9985", "1.0000", "1.0000", "0.8784", "14.83 / 23.11 ms", "67.4 FPS"],
    ], font_size=10.5, col_widths=[2.25, 1.35, 1.05, 1.05, 0.95, 1.05, 1.30, 1.88, 1.55])

    set_notes(s6, "【第6页 40秒】在RTX 3050 Ti 4GB显存下开启AMP训练45轮，峰值显存仅1.84GB。两模型在含90张难负样本的独立测试集上均实现mAP@0.5=1.000、Recall=1.000零漏检。YOLO11n参数少17%、权重仅5.24MB，YOLOv8n高IoU回归和纯推理略快。")

    # =========================================================================
    # SLIDE 7: Core Innovation 1 - Dual-Mode Perception + Coarse-to-Fine (+fine)
    # =========================================================================
    s7 = prs.slides.add_slide(blank_layout)
    add_header(s7, "六、核心算法创新（一）：双模跟踪与低空粗-精双尺度靶心定位", "攻克近地（h < 1.8 m）外框边缘裁剪失真难题，移动平台落点精度提升 70%+", 7, TOTAL)

    add_img_fit(s7, rfig / "fig3_1_perception_pipeline.png", 0.35, 1.05, 7.65, 3.65)
    add_img_fit(s7, rfig / "fig2_1_geometry.png", 0.35, 4.78, 7.65, 2.30)

    add_card(s7, 8.18, 1.12, 4.70, 5.82, "三大视觉感知核心创新点", [
        ("1. 双模异构检测+跟踪架构：", "\n• 方案一（YOLO11n+ByteTrack）：逐帧检测 + 高低分两阶段关联，抗遮挡强；\n• 方案二（YOLOv8n+KCF）：每 8 帧重检 + 中间帧 KCF 频域相关滤波，视觉平均耗时直降 56%。"),
        ("2. 低空粗-精双尺度定位 (+fine)：", "\n• 痛点：h < 1.8 m 时 1.0m 方形外框触边裁剪，YOLO 外框中心向光心偏置导致落偏 0.32 m；\n• 创新：在 YOLO ROI 内 HSV 分割旋转不变的 0.60m 红色靶心最大连通域质心，精准锁定 H 中心至 h = 0.35 m。"),
        ("3. 四元数全姿态倾角补偿测距：", "\n• 订阅 PX4 四元数构造 R_nb 将相机视线转至世界 NED 系与靶面求交，实测三维测距 RMSE 仅 0.22~0.24 m。"),
    ], title_bg=AMBER, body_size=10.6)

    set_notes(s7, "【第7页 50秒】视觉感知层面有两个核心亮点：一是同一套节点架构支持一键切换YOLO11n+ByteTrack和YOLOv8n+KCF双模对比；二是针对实飞中发现的近地外框触边裁剪问题，设计了低空粗-精双尺度定位+fine模块，在YOLO框内提取旋转不变的0.60米红心质心，配合四元数姿态倾角补偿，把移动降落偏差压缩了70%以上。")

    # =========================================================================
    # SLIDE 8: Core Innovation 2 - 5-State FSM + Monotonic Gazebo Clock
    # =========================================================================
    s8 = prs.slides.add_slide(blank_layout)
    add_header(s8, "七、核心算法创新（二）：五态自主降落状态机与抗时钟跳变控制", "渐变安全漏斗 + 末端恒加速度弯道前馈 + Gazebo ODE 原生单调仿真时钟", 8, TOTAL)

    add_img_fit(s8, rfig / "fig3_2_fsm_diagram.png", 0.35, 1.05, 12.63, 4.35)

    add_card(s8, 0.45, 5.50, 3.95, 1.50, "渐变安全漏斗 + 斜率限幅", [
        ("漏斗方程：", "r(h) = max(0.20, 0.14·h)"),
        ("防死锁机制：", "1.0×~1.6× 区间 40% 缓降；加速度限幅压低峰值倾角 19° → 11°。"),
    ], title_bg=BLUE, body_size=10.2)

    add_card(s8, 4.68, 5.50, 3.95, 1.50, "末端恒加速度弯道前馈", [
        ("纯机载估速：", "由视觉+里程计仿真时钟微分估测目标速度与圆周向心加速度。"),
        ("贴地防漂移：", "h ≤ 0.46m 结合 +fine 残差纠偏，触地即刻强制加锁。"),
    ], title_bg=TEAL, body_size=10.2)

    add_card(s8, 8.92, 5.50, 3.95, 1.50, "Gazebo 单调时钟 + 双条件复飞", [
        ("免疫 timesync：", "舍弃跳变的 uORB 时间戳，改用 /uav/odometry 物理单调时钟。"),
        ("防误复飞：", "须同时满足“连续丢帧≥12 且 仿真失锁>1.8s”，假复飞归零。"),
    ], title_bg=CRIMSON, body_size=10.2)

    set_notes(s8, "【第8页 45秒】控制层设计了五态有限状态机：起飞悬停、搜索捕获、定高动态跟踪、渐变安全漏斗下降和末端触地加锁。特别解决了三个实战难题：用渐变漏斗和斜率限幅消除大倾角甩丢和半空死锁；用末端恒加速度前馈跟紧弯道小车；用Gazebo原生单调时钟和双条件判据彻底消除PX4 timesync引发的假复飞。")

    # =========================================================================
    # SLIDE 9: Live Flight Performance & 3D Trajectory
    # =========================================================================
    s9 = prs.slides.add_slide(blank_layout)
    add_header(s9, "八、全闭环实飞效果与五态时空轨迹验证", "方案 A（H=5.0m, Circle R=2.2m, 0.5 m/s）GUI 实飞 0.05 s 锁定、28.6 s 一次命中（0.104 m）", 9, TOTAL)

    add_img_fit(s9, rfig / "fig3_4_live_sim_composite.png", 0.35, 1.08, 6.20, 3.10)
    add_img_fit(s9, rfig / "fig4_1_3d_trajectory.png", 6.65, 1.08, 6.35, 3.10)
    add_img_fit(s9, rfig / "fig4_2_fsm_timeseries.png", 0.35, 4.28, 12.63, 2.78)

    set_notes(s9, "【第9页 45秒】左上图展示了Gazebo三维场地与实时+fine红心锁定HUD，即使靶标被边缘裁剪，黄色准星依然死死咬住H红心；右上图是五态分色三维轨迹与倾角补偿测距对比，视觉测距与真值曲线紧密重合；下方三联时序图清晰展示了水平误差迅速收敛至0.45米安全线内、平滑下降并在约30秒稳稳触地的全过程。")

    # =========================================================================
    # SLIDE 10: Comparative Exp 1 - Vision Schemes
    # =========================================================================
    s10 = prs.slides.add_slide(blank_layout)
    add_header(s10, "九、对照实验（一）：双视觉感知方案定量对比", "固定优选参数组 2，在静态与圆周 0.5 m/s 移动平台共 12 架次独立闭环实测", 10, TOTAL)

    add_img_fit(s10, res / "fig2_vision_scheme_comparison.png", 0.35, 1.05, 12.63, 3.65)

    add_table_styled(s10, 0.45, 4.78, 7.65, 2.15, [
        ["感知方案与工况", "SR", "跟踪RMSE", "落点偏差", "视觉/控制时延", "峰值倾角"],
        ["Static: YOLO11n+BT", "100%", "0.434 m", "0.043 m", "45.0 / 96.9 ms", "11.65°"],
        ["Static: YOLOv8n+KCF", "100%", "0.593 m", "0.096 m", "17.9 / 89.2 ms", "12.22°"],
        ["Circle 0.5: YOLO11n+BT", "100%", "0.830 m", "0.176 m", "49.3 / 96.4 ms", "10.91°"],
        ["Circle 0.5: YOLOv8n+KCF", "100%", "0.636 m", "0.116 m", "21.5 / 87.6 ms", "11.12°"],
    ], font_size=9.8, col_widths=[2.15, 0.72, 1.05, 1.05, 1.68, 1.00])

    add_card(s10, 8.28, 4.78, 4.60, 2.15, "深度权衡结论（实测洞察）", [
        ("静态精度之王：", "YOLO11n+BT 静态落点 4.3 cm（领先 55%），无 KCF 漂移且参数少 17%。"),
        ("动态时延反超：", "YOLOv8n+KCF 视觉耗时直降 56.3%，减小弯道相位滞后，移动落点达 11.6 cm。"),
        ("实机优化启示：", "将 YOLO11n 转 TensorRT FP16 (<6 ms) 即可兼得高精度与低滞后。"),
    ], title_bg=BLUE, body_size=10.2)

    set_notes(s10, "【第10页 50秒】第一组对照实验对比两种视觉方案，两套方案降落成功率均为100%。非常有趣且真实的发现是：静态场景下YOLO11n+ByteTrack精度碾压，落点仅4.3cm；但在圆周动态场景下，YOLOv8n+KCF凭借帧间KCF把推理耗时压低了56.3%，相位滞后更小，反而拿到0.116m的更低移动落点。这也精准指出了实机部署采用YOLO11n TensorRT FP16量化的价值。")

    # =========================================================================
    # SLIDE 11: Comparative Exp 2 - Control Parameter Groups
    # =========================================================================
    s11 = prs.slides.add_slide(blank_layout)
    add_header(s11, "十、对照实验（二）：双控制参数组动态响应对比", "固定主选 YOLO11n+ByteTrack，在 0.5 m/s 与 0.8 m/s 圆周平台共 10 架次对照验证", 11, TOTAL)

    add_img_fit(s11, res / "fig3_control_param_comparison.png", 0.35, 1.05, 12.63, 3.65)

    add_table_styled(s11, 0.45, 4.78, 7.65, 2.15, [
        ["控制参数组与圆周速度", "SR", "跟踪RMSE", "落点偏差", "峰值倾角/超调", "仿真耗时"],
        ["0.5 m/s: 组1 (保守无前馈)", "0.0%", "1.031 m", "1.013 m (未落)", "5.14° / 0.0%", "65.0 s (超时)"],
        ["0.5 m/s: 组2 (优选速度前馈)", "100%", "0.830 m", "0.176 m", "10.91° / 9.1%", "31.4 s"],
        ["0.8 m/s: 组1 (保守无前馈)", "0.0%", "1.585 m", "1.577 m (未落)", "7.84° / 0.0%", "65.0 s (超时)"],
        ["0.8 m/s: 组2 (优选速度前馈)", "100%", "0.732 m", "0.304 m", "13.71° / 37.1%", "37.2 s"],
    ], font_size=9.6, col_widths=[2.25, 0.72, 1.00, 1.25, 1.38, 1.05])

    add_card(s11, 8.28, 4.78, 4.60, 2.15, "控制理论与仿真完美互证", [
        ("无前馈必然滞后：", "理论稳态尾随误差 e_ss ≈ v/K_p = 1.11m / 1.78m，与实测 1.03m / 1.59m 高度吻合，永远无法进入安全漏斗（SR=0%）。"),
        ("速度前馈质变：", "组2仅以可控倾角（10.9°~13.7°）换取动平台 SR 从 0% 跃升至 100%。"),
    ], title_bg=CRIMSON, body_size=10.3)

    set_notes(s11, "【第11页 45秒】第二组对照实验极具说服力。左图红线可以看到，关闭速度前馈的保守PID追踪0.5m/s小车时误差死死卡在1.03m，完美符合一阶系统理论滞后v/Kp=1.11m，进不去漏斗导致成功率为0%。引入机载视觉估计的速度前馈与末端恒加速度预测后，0.5和0.8m/s成功率均跃升至100%，且倾角保持在11至14度安全区内。")

    # =========================================================================
    # SLIDE 12: Robustness Boundaries, Safety Compliance & Edge Cost
    # =========================================================================
    s12 = prs.slides.add_slide(blank_layout)
    add_header(s12, "十一、风扰/噪声退化边界、国标安全合规与算力部署分析", "支撑报告第 4–5 章工程落地决策（3/5 m/s 风扰、传感噪声、GB 42590—2023、边缘成本）", 12, TOTAL)

    add_img_fit(s12, res / "fig4_robustness_degradation.png", 0.35, 1.10, 7.35, 3.65)

    add_table_styled(s12, 0.45, 4.88, 7.15, 2.05, [
        ["边界测试工况 (圆周 0.5 m/s)", "SR", "落点偏差", "测距RMSE", "推理耗时", "峰值倾角"],
        ["标称无风无噪声基准", "100%", "0.176 m", "0.243 m", "49.3 ms", "10.91°"],
        ["恒定侧风 3.0 m/s / 阵风 5.0 m/s", "100%", "0.166 / 0.147 m", "0.223 / 0.246 m", "52.7 / 56.2 ms", "11.66° / 11.88°"],
        ["视觉高斯噪声 σ=25", "100%", "0.126 m", "0.845 m (3.5×)", "69.9 ms (+42%)", "12.54°"],
        ["测高传感器噪声 σ=0.35 m", "100%", "0.193 m", "0.251 m", "58.1 ms", "12.62°"],
    ], font_size=9.2, col_widths=[2.15, 0.65, 1.15, 1.15, 1.10, 0.95])

    add_card(s12, 7.90, 1.12, 4.98, 1.80, "1. 性能退化边界洞察", [
        ("姿态应力阶梯爬升：", "10.91° → 11.66° → 11.88° → 12.54° → 12.62°；"),
        ("传感耦合定位：", "强图像噪声致高空测距退化 3.5×（靠 +fine 拉回落点）；测高噪声直接放大触地偏差与倾角，实机建议配激光 ToF。"),
    ], title_bg=AMBER, body_size=10.1)

    add_card(s12, 7.90, 3.08, 4.98, 1.80, "2. 国标 GB 42590—2023 安全与伦理", [
        ("空域与容错合规：", "严格遵循 120m 真高适飞空域，内置 Offboard 心跳失联接管、双条件失锁复飞与触地强制加锁；"),
        ("隐私最小化：", "全部视觉推理机载本地闭环，不向云端上传地面影像。"),
    ], title_bg=TEAL, body_size=10.1)

    add_card(s12, 7.90, 5.04, 4.98, 1.88, "3. 边缘算力部署与成本决策", [
        ("推荐方案（机载边缘端）：", "Jetson Orin Nano Super 8GB (¥1,900, 67 TOPS) + TF-Luna 激光定高，整机约 ¥9,800，零图传延迟与断链风险，全生命周期成本显著优于地面站方案。"),
    ], title_bg=NAVY, body_size=10.1)

    set_notes(s12, "【第12页 50秒】最后汇报鲁棒性边界与工程落地分析。在3m/s侧风、5m/s阵风、sigma=25视觉噪声和0.35m测高噪声下，系统均保持100%降落成功与0复飞，但内部指标清晰揭示了倾角单调上升、强视觉噪声导致测距退化3.5倍及测高噪声耦合误差。据此我们结合GB 42590-2023国标安全要求，给出Jetson Orin Nano边缘本地推理加装TF-Luna激光定高的实机落地路线。")

    # =========================================================================
    # SLIDE 13: Summary, Live Demo & Thank You
    # =========================================================================
    s13 = prs.slides.add_slide(blank_layout)
    set_bg(s13, NAVY)

    tb = s13.shapes.add_textbox(Inches(0.7), Inches(0.85), Inches(11.9), Inches(0.75))
    p = tb.text_frame.paragraphs[0]
    r = p.add_run()
    r.text = "十二、总结展望与现场实飞演示"
    r.font.name = ZH_FONT
    r.font.size = Pt(30)
    r.font.bold = True
    r.font.color.rgb = WHITE

    add_card(s13, 0.7, 1.80, 5.8, 3.25, "核心成果总结", [
        ("✓ 全栈自主研发：", "零照搬源码，完成下视模型、双层摩擦UGV、自动采图清洗、双模视觉+fine与五态Offboard飞控全链路。"),
        ("✓ 量化成果扎实：", "27架次实飞：静态 4.3 cm、移动圆周 10.4~17.6 cm、前馈使SR从 0%→100%、抗5 m/s阵风与强噪声全成功。"),
        ("✓ 下一步实机迁移：", "YOLO11n TensorRT FP16 量化 (<6 ms) + 增配 TF-Luna 激光定高 + Pixhawk 6C 真机外场试飞。"),
    ], title_bg=CYAN, body_bg=WHITE, body_size=11.0)

    add_card(s13, 6.8, 1.80, 5.8, 3.25, "现场 GUI 实时闭环演示说明", [
        ("演示工况：", "H = 5.0 m 起飞 → 瞬时锁定 R = 2.2 m 圆周移动靶标车（0.5 m/s）→ 定高跟踪 → 漏斗下降 → +fine 精准命中红心加锁。"),
        ("一键演示命令：", "\nbash ~/PX4_SITL_uav/scripts/run_landing_mission.sh \\\n  --exp defense_live --tracker yolo11_bytetrack \\\n  --param-group 2 --ugv-mode circle --ugv-speed 0.5 \\\n  --ugv-radius 2.2 --gui 1"),
        ("同步展示：", "Gazebo 3D 跟随视角 + 960×720 视觉检测测距 HUD。"),
    ], title_bg=TEAL, body_bg=RGBColor(0xF0, 0xFD, 0xF4), body_size=10.5)

    thanks = s13.shapes.add_textbox(Inches(0.7), Inches(5.55), Inches(11.9), Inches(1.2))
    ttf = thanks.text_frame
    tp1 = ttf.paragraphs[0]
    tp1.alignment = PP_ALIGN.CENTER
    tr1 = tp1.add_run()
    tr1.text = "感谢各位老师聆听！请批评指正，现在进入现场演示与答辩提问环节"
    tr1.font.name = ZH_FONT
    tr1.font.size = Pt(22)
    tr1.font.bold = True
    tr1.font.color.rgb = GOLD

    tp2 = ttf.add_paragraph()
    tp2.alignment = PP_ALIGN.CENTER
    tr2 = tp2.add_run()
    tr2.text = "湘潭大学人工智能与统计学院 · 2023人工智能1班 · 选题 14"
    tr2.font.name = ZH_FONT
    tr2.font.size = Pt(12.5)
    tr2.font.color.rgb = RGBColor(0x93, 0xC5, 0xFD)

    set_notes(s13, "【第13页 30秒+演示】以上就是我们的全部汇报内容。接下来如果老师允许，我们可以现场一键运行这套WSL2仿真演示脚本，实时展示无人机从圆心起飞、瞬时锁定并追踪移动圆周靶标车、最终切换+fine红心精准降落加锁的完整过程。欢迎各位老师提问指正！")

    prs.save(str(out_pptx))
    print(f"[OK] Saved defense presentation: {out_pptx} ({out_pptx.stat().st_size / 1024:.1f} KB, {len(prs.slides)} slides)")


if __name__ == "__main__":
    main()
