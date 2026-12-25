#!/usr/bin/env python3
"""
Build the Final Course Report (.docx) from the official Xiangtan University draft template,
replacing all 9 placeholder boxes with publication-grade figures, populating all tables with
100% verified 27-flight experimental data, integrating the full WSL2-to-flight engineering
troubleshooting & innovation showcase, and preserving the official cover, equations,
references, and untouched final grading rubric page.
"""
from copy import deepcopy
from pathlib import Path
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


def set_run_font(run, size_pt=12.0, bold=False, zh_font="宋体", en_font="Times New Roman", color=None):
    run.bold = bold
    run.font.size = Pt(size_pt)
    run.font.name = en_font
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), en_font)
    rFonts.set(qn("w:hAnsi"), en_font)
    rFonts.set(qn("w:eastAsia"), zh_font)
    if color is not None:
        run.font.color.rgb = color


def set_para_content(para, segments, align=WD_ALIGN_PARAGRAPH.JUSTIFY, indent_emu=304800,
                     size_pt=12.0, zh_font="宋体", space_before=0, space_after=0, line_spacing=1.25):
    """Replace paragraph runs cleanly. segments: str or list of (text, bold)."""
    para.text = ""
    para.alignment = align
    para.paragraph_format.first_line_indent = indent_emu
    para.paragraph_format.space_before = Pt(space_before)
    para.paragraph_format.space_after = Pt(space_after)
    para.paragraph_format.line_spacing = line_spacing
    if isinstance(segments, str):
        segments = [(segments, False)]
    for txt, is_bold in segments:
        r = para.add_run(txt)
        set_run_font(r, size_pt=size_pt, bold=is_bold, zh_font=zh_font)


def insert_para_before(elem, doc, segments, align=WD_ALIGN_PARAGRAPH.JUSTIFY, indent_emu=304800,
                       size_pt=12.0, zh_font="宋体", space_before=0, space_after=0, line_spacing=1.25):
    p_el = OxmlElement("w:p")
    elem.addprevious(p_el)
    from docx.text.paragraph import Paragraph
    p = Paragraph(p_el, doc)
    set_para_content(p, segments, align=align, indent_emu=indent_emu, size_pt=size_pt,
                     zh_font=zh_font, space_before=space_before, space_after=space_after,
                     line_spacing=line_spacing)
    return p


def insert_image_before(elem, doc, img_path: Path, width_in=5.85):
    p_el = OxmlElement("w:p")
    elem.addprevious(p_el)
    from docx.text.paragraph import Paragraph
    p = Paragraph(p_el, doc)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = 0
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run()
    run.add_picture(str(img_path), width=Inches(width_in))
    return p


def replace_placeholder_table_with_image(doc, tbl, img_path: Path, width_in=5.85):
    insert_image_before(tbl._tbl, doc, img_path, width_in=width_in)
    tbl._tbl.getparent().remove(tbl._tbl)


def set_cell_border(cell, **kwargs):
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = tcPr.find(qn("w:tcBorders"))
    if tcBorders is None:
        tcBorders = OxmlElement("w:tcBorders")
        tcPr.append(tcBorders)
    for edge in ("top", "bottom", "left", "right"):
        if edge in kwargs:
            edge_data = kwargs[edge]
            el = tcBorders.find(qn(f"w:{edge}"))
            if el is None:
                el = OxmlElement(f"w:{edge}")
                tcBorders.append(el)
            for k, v in edge_data.items():
                el.set(qn(f"w:{k}"), str(v))


def set_cell_shading(cell, fill_hex):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = tcPr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tcPr.append(shd)
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)


def style_three_line_table(doc, tbl, data_rows, font_pt=9.5, col_widths_in=None, left_align_cols=None):
    """Resize/rebuild table rows and style as crisp Chinese academic three-line table (三线表)."""
    left_align_cols = set(left_align_cols or [])
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

    # Adjust row count cleanly
    n_target_rows = len(data_rows)
    n_target_cols = len(data_rows[0])

    # Remove extra rows or add missing rows
    while len(tbl.rows) > n_target_rows:
        tbl._tbl.remove(tbl.rows[-1]._tr)
    while len(tbl.rows) < n_target_rows:
        tbl.add_row()

    # Ensure column count matches (rebuild if mismatch)
    if len(tbl.columns) != n_target_cols:
        parent = tbl._tbl.getparent()
        idx = list(parent).index(tbl._tbl)
        new_tbl = doc.add_table(rows=n_target_rows, cols=n_target_cols)
        parent.remove(tbl._tbl)
        parent.insert(idx, new_tbl._tbl)
        tbl = new_tbl
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

    # Clear table-level borders so cell borders control the exact three-line style
    tblPr = tbl._tbl.tblPr
    old_b = tblPr.find(qn("w:tblBorders"))
    if old_b is not None:
        tblPr.remove(old_b)
    tb = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "none")
        tb.append(el)
    tblPr.append(tb)

    for r_idx, row_vals in enumerate(data_rows):
        row = tbl.rows[r_idx]
        is_header = (r_idx == 0)
        is_last = (r_idx == n_target_rows - 1)
        trPr = row._tr.get_or_add_trPr()
        if trPr.find(qn("w:cantSplit")) is None:
            trPr.append(OxmlElement("w:cantSplit"))
        if is_header and trPr.find(qn("w:tblHeader")) is None:
            trPr.append(OxmlElement("w:tblHeader"))
        for c_idx, val in enumerate(row_vals):
            cell = row.cells[c_idx]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            if col_widths_in and c_idx < len(col_widths_in):
                cell.width = Inches(col_widths_in[c_idx])
            p = cell.paragraphs[0]
            p.text = ""
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if (c_idx in left_align_cols and not is_header) else WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.first_line_indent = 0
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.15
            run = p.add_run(str(val))
            set_run_font(run, size_pt=font_pt, bold=is_header, zh_font="宋体")

            # Three-line borders
            borders = {
                "left": {"val": "none"},
                "right": {"val": "none"},
                "top": {"val": "single", "sz": "12", "color": "000000"} if is_header else {"val": "none"},
                "bottom": (
                    {"val": "single", "sz": "6", "color": "000000"} if is_header
                    else ({"val": "single", "sz": "12", "color": "000000"} if is_last else {"val": "none"})
                ),
            }
            set_cell_border(cell, **borders)
            set_cell_shading(cell, "EEF3F8" if is_header else "FFFFFF")
    return tbl


def insert_three_line_table_before(elem, doc, data_rows, font_pt=9.0, col_widths_in=None, left_align_cols=None):
    tbl = doc.add_table(rows=len(data_rows), cols=len(data_rows[0]))
    elem.addprevious(tbl._tbl)
    return style_three_line_table(doc, tbl, data_rows, font_pt=font_pt, col_widths_in=col_widths_in, left_align_cols=left_align_cols)


def main():
    win_dir = Path("/mnt/c/aaa基于 PX4 SITL 的无人机视觉目标跟踪与自主降落仿真")
    draft_path = win_dir / "人工智能应用实践报告-基于PX4_SITL的无人机视觉目标跟踪与自主降落仿真（基础初版）.docx"
    final_path = win_dir / "人工智能应用实践报告-基于PX4_SITL的无人机视觉目标跟踪与自主降落仿真（最终版）.docx"

    root = Path.home() / "PX4_SITL_uav"
    res_dir = root / "results"
    rfig_dir = res_dir / "report_figs"

    doc = Document(str(draft_path))

    # Capture references to paragraphs and tables BEFORE modifying XML order
    P = list(doc.paragraphs)
    T = list(doc.tables)

    # =========================================================================
    # 0. Update TOC entries cleanly (preserving exact dotted tab-stop pPr!)
    # =========================================================================
    toc_updates = {
        11: "一、引言\t1",
        12: "1.1 选题的背景与意义\t1",
        13: "1.2 国内外已有方案调研\t1",
        14: "1.3 本研究的基本方案与贡献\t4",
        15: "二、数据处理\t6",
        16: "2.1 研究对象的物理特性\t6",
        17: "2.2 影响深度学习结果的数据属性\t8",
        18: "2.3 仿真环境搭建与数据集自动采集清洗\t9",
        19: "三、深度学习模型设计与训练\t14",
        20: "3.1 深度学习模型选型\t14",
        21: "3.2 深度学习模型的设计\t15",
        22: "3.3 深度学习模型的训练\t18",
        23: "四、模型的测试与对比分析\t20",
        24: "4.1 性能评价的指标体系\t20",
        25: "4.2 所提出的模型的性能测试\t21",
        26: "4.3 所提出的模型与现有方法的对比测试与分析\t23",
        27: "五、结论\t29",
        28: "参考文献\t31",
    }
    for idx, txt in toc_updates.items():
        p_toc = P[idx]
        # Preserve original pPr (dotted tab leaders & indentation) and replace only runs
        for r_el in list(p_toc._p.findall(qn("w:r"))):
            p_toc._p.remove(r_el)
        r = p_toc.add_run(txt)
        set_run_font(r, size_pt=12.0, bold=False, zh_font="宋体")

    # Insert TOC entry for 2.4 by cloning P[18] so dotted tab leader & indent match 100%
    p24_el = deepcopy(P[18]._p)
    for r_el in list(p24_el.findall(qn("w:r"))):
        p24_el.remove(r_el)
    P[19]._p.addprevious(p24_el)
    from docx.text.paragraph import Paragraph
    p24 = Paragraph(p24_el, doc)
    r24 = p24.add_run("2.4 WSL2 环境搭建与全流程关键工程问题攻关\t12")
    set_run_font(r24, size_pt=12.0, bold=False, zh_font="宋体")

    # =========================================================================
    # 1. Chapter 1.3: Replace Fig 1-1 placeholder & upgrade contributions (P046, T01, P048)
    # =========================================================================
    set_para_content(P[46], [
        ("综合表1-1的五维评价与实际硬件约束（宿主机16 GB DDR5内存、NVIDIA GeForce RTX 3050 Ti 4 GB独显），本研究最终确定采用", False),
        ("方案A", True),
        ("，在WSL2 Ubuntu 22.04.5 LTS原生Linux环境下构建“", False),
        ("PX4-Autopilot (release/1.15) + Gazebo Harmonic (8.16.0) + ROS 2 Humble + Micro-XRCE-DDS (v2.4.2) + PyTorch 2.5.1 CUDA", True),
        ("”一体化软件在环仿真平台，并采用“Intel D3D12稳跑Gazebo渲染 + RTX 3050 Ti独占YOLO CUDA推理”的双卡分工策略，系统总体架构如图1-1所示。", False),
    ])
    replace_placeholder_table_with_image(doc, T[1], rfig_dir / "fig1_1_architecture.png", width_in=6.0)

    set_para_content(P[48], [
        ("相较于常规单模型静态降落原型，本研究方案的系统性特色与工程创新贡献体现在以下四个方面：", False),
        ("第一，构建了高稳定、可复现的WSL2-CUDA双卡分工与Fast-DDS内核回环隔离环境", True),
        ("，攻克了镜像网络TUN代理截留组播、Windows Anaconda路径污染Protobuf、WSLg独显D3D12黑屏及ROS 2僵尸子进程等多项跨系统瓶颈；", False),
        ("第二，设计了基于离线几何真值的多高度/多光照自动采图清洗管线与线上双模视觉感知+低空粗-精双尺度靶心精定位（+fine）方法", True),
        ("，高空由自训YOLO11n+ByteTrack或YOLOv8n+KCF实现全局捕获，低空（h < 1.8 m）自动切换ROI内0.60 m红色靶心质心定位以消除方形外框边缘裁剪失真，将移动降落落点误差压缩70%以上；", False),
        ("第三，构建了基于Gazebo ODE原生单调仿真时钟的五态自主降落有限状态机与末端恒加速度弯道前馈控制律", True),
        ("，结合渐变安全漏斗与“连续丢帧≥12且仿真失锁>1.8 s”双条件防误复飞机制，彻底免疫低实时率（RTF）下PX4 timesync时钟跳变与半空死锁；", False),
        ("第四，完成了11类工况共27架次全自动闭环对照与风扰/噪声边界定量实测", True),
        ("，从视觉算法、控制参数、强风/传感噪声退化边界、国标GB 42590—2023安全合规及Jetson Orin Nano边缘算力成本五个维度形成了完整工程闭环。", False),
    ])

    # =========================================================================
    # 2. Chapter 2: Fix pad size, replace Fig 2-1, update Table 2-2, replace
    #    outdated hypothetical dataset text with REAL 630->444 pipeline + Fig 2-2,
    #    and insert NEW Section 2.4 (WSL2-to-flight 7-item engineering troubleshooting)
    # =========================================================================
    set_para_content(P[66], [
        ("此外，本仿真构建的高对比度合作着陆靶标板具有精确已知的物理边长 W_real = 1.00 m（顶面离地高度 h_pad = 0.24 m，内部旋转不变红色靶心圆盘直径 0.60 m，中心印制高对比度“H”标识与四角定位块）。在高空阶段可依据检测框像素宽度 w_px 与机体当前倾角构造基于表观尺度的冗余深度校验值 Z_scale：", False),
    ])
    replace_placeholder_table_with_image(doc, T[3], rfig_dir / "fig2_1_geometry.png", width_in=6.0)

    # Update 2.3 heading & 2.3.1 text & Table 2-2 (T05)
    set_para_content(P[75], [("2.3 仿真环境搭建与数据集自动采集清洗", True)],
                     align=WD_ALIGN_PARAGRAPH.LEFT, indent_emu=0, size_pt=14.0)
    set_para_content(P[77], [
        ("本课题在WSL2（Ubuntu 22.04.5 LTS，物理内存上限8 GB + Swap 8 GB，CPU 10核，直通RTX 3050 Ti 4 GB显存）原生Linux目录中搭建了PX4-Autopilot（release/1.15）+ Gazebo Harmonic（8.16.0）+ ROS 2 Humble仿真平台。鉴于PX4 1.15内置的x500_mono_cam为前视相机，本研究在独立工程目录~/PX4_SITL_uav/models下自主构建了机腹下视机型", False),
        ("x500_mono_cam_down", True),
        ("（相机安装于机腹中心下方0.10 m、俯仰+90°垂直向下，经几何验算彻底避开机身与起落架视野遮挡）、60 m×60 m户外混凝土/草坪纹理场地", False),
        ("arena_ground", True),
        ("以及双层摩擦稳径移动靶标车", False),
        ("ugv_landing_platform", True),
        ("，核心配置如表2-2所示。", False),
    ])

    style_three_line_table(doc, T[5], [
        ["系统模块", "关键配置参数项", "实际工程设定值（已实测验收）"],
        ["宿主机与 WSL2", "算力与内存资源分配", "Win11 + i5-12500H (WSL 10核) + 8 GB RAM/8 GB Swap + RTX 3050 Ti (4 GB)"],
        ["四旋翼机架模型", "自主下视机型与真值", "x500_mono_cam_down（质量 2.0 kg，开启 enable_wind，50 Hz /uav/odometry）"],
        ["下视单目相机", "分辨率、内参与帧率", "640×480 @ 20 Hz，HFOV = 60°（fx = fy = 554.26 px，cx = 320，cy = 240）"],
        ["双卡渲染分工", "图形与深度学习加速", "Gazebo 走 Intel D3D12（关阴影/视锥线）；PyTorch 2.5.1+cu121 独占 RTX 3050 Ti"],
        ["通信中间件层", "DDS 隔离与桥接协议", "MicroXRCEAgent v2.4.2 (UDP 8888) + px4_msgs (v1.15, 213接口) + Fast-DDS 10.255.255.254"],
        ["移动靶标平台", "几何尺寸、摩擦与运动", "1.00 m×1.00 m H靶标（顶高 0.24 m，红心直径 0.60 m）；双层摩擦(mu=0/1.5)；静置/圆周 R=2.2 m"],
        ["风场与噪声注入", "鲁棒性边界测试插件", "WindEffects（无风 / 3.0 m/s 恒定侧风 / 5.0 m/s 周期阵风）+ 视觉噪声 σ=25 + 测高噪声 σ=0.35 m"],
    ], font_pt=9.2, col_widths_in=[1.25, 1.45, 3.3], left_align_cols=[2])

    # Replace P080..P087 (old hypothetical SSIM/2600 frames) with REAL 630->444 geometric collection & cleaning pipeline
    set_para_content(P[80], [
        ("针对仿真场景下人工拉框标注成本高、易引入主观定位偏差的问题，团队严格遵循自主训练原则，构建了与正式飞行环境完全同源的离线采图世界（dataset_collect_world.sdf）与自动化采图清洗脚本（step6a_collect_and_clean_dataset.py）。通过程序化控制无重力采样相机在", False),
        ("低空（0.85–2.3 m）、中空（2.3–5.8 m）、高空（5.8–10.5 m）", True),
        ("三个高度层、±14°随机滚转/俯仰倾角、0–360°全向偏航角以及", False),
        ("正常晴天、强光过曝、阴天暗光、暖色斜阳4种光照工况", True),
        ("下共规划采样630帧原始图像（含540帧靶标候选样本与90帧专门对准黄板、红蓝箱体、橙色锥桶与草坪边缘的难负样本），并结合相机精确外参和针孔内参自动将1.00 m×1.00 m靶面顶点投影至像平面生成亚像素级YOLO标注框。", False),
    ])

    set_para_content(P[81], [("2.3.2 基于几何可见率、尺度边界与帧同步的四重自动数据清洗", True)],
                     align=WD_ALIGN_PARAGRAPH.LEFT, indent_emu=304800, size_pt=12.0)
    set_para_content(P[82], [
        ("原始多视角随机采集中不可避免地包含靶标大部分移出视场、极远距离像素过小或渲染异步错位等低质样本。若直接送入神经网络训练，将导致边界框中心回归出现系统性偏移。为此，本项目实现了四重自动化数据清洗流水线：", False),
    ])
    set_para_content(P[83], [
        ("第一重：视场截断可见率过滤。", True),
        (" 计算3D靶面投影框裁剪前后的有效可见面积比，自动剔除可见面积占比低于55%的重度截断边界样本共171帧，防止截断畸变污染回归目标；", False),
    ])
    set_para_content(P[84], [
        ("第二重：极端像素尺度过滤。", True),
        (" 剔除投影宽高小于16 px（高空极端微小目标）或超出画面95%（超近距完全贴边溢出）的极端样本共15帧；", False),
    ])
    set_para_content(P[85], [
        ("第三重与第四重：帧间像素差同步校验与难负样本零残留校验。", True),
        (" 每次瞬移相机位姿后等待至少2帧并校验当前帧与上一帧平均像素差 > 0.6 且图像标准差 ≥ 3.0，彻底消除Gazebo渲染异步导致的“旧图新标”错位（实测异常帧0张）；同时对90帧难负样本逐一投影校验，确保靶标可见占比 < 2%（误含靶标剔除0张）。", False),
    ])

    set_para_content(P[86], [("2.3.3 数据集清洗统计、规范化与划分", True)],
                     align=WD_ALIGN_PARAGRAPH.LEFT, indent_emu=304800, size_pt=12.0)
    set_para_content(P[87], [
        ("经上述四重自动清洗后，630帧原始采样最终剔除186帧低质截断与极端尺度样本（总清洗剔除率29.5%），保留", False),
        ("444帧高质量有效数据集（正样本354帧 + 难负样本90帧）", True),
        ("，其中高度分布为低空57帧、中空161帧、高空136帧、难负样本90帧，光照分布为正常晴天111帧、强光过曝115帧、阴天暗光109帧、暖色斜阳109帧，高度与光照覆盖高度均衡。固定随机种子（seed=2026）按70% / 20% / 10%划分为", False),
        ("训练集310帧、验证集88帧与独立测试集46帧", True),
        ("，并通过4×4标注核验拼图（如图2-2所示）人工抽检确认全部绿框与H靶标严丝合缝且零误标。需要强调的是，仿真几何真值仅用于离线替代人工拉框及在线实验事后误差评估，在线视觉跟踪与飞控闭环全程严格盲态。输入网络前所有像素按式（2-6）归一化至[0, 1]：", False),
    ])

    # Insert Fig 2-2 (label_check_grid.png) + NEW Section 2.4 right before P090 (三、深度学习模型设计与训练)
    insert_image_before(P[90]._p, doc, root / "dataset" / "helipad_v1" / "label_check_grid.png", width_in=5.85)
    insert_para_before(P[90]._p, doc, "图2-2  自建多高度/多光照仿真靶标数据集与四重自动清洗标注核验拼图（4×4 抽检）",
                       align=WD_ALIGN_PARAGRAPH.CENTER, indent_emu=0, size_pt=10.5, space_after=6)

    # NEW Section 2.4: Engineering Problem-Solving & System Debugging Showcase (from user's notes!)
    insert_para_before(P[90]._p, doc, [("2.4 WSL2 环境搭建与全流程关键工程问题攻关", True)],
                       align=WD_ALIGN_PARAGRAPH.LEFT, indent_emu=0, size_pt=14.0, space_before=6, space_after=4)
    insert_para_before(P[90]._p, doc, [
        ("从零在WSL2 Windows/Linux混合架构上打通“PX4 SITL + Gazebo Harmonic + ROS 2 Humble + CUDA深度学习”全链路并非简单安装软件包即可完成。研发过程中，团队系统定位并彻底根治了跨网络通信、跨平台编译、双卡图形渲染、物理建模与仿真时钟同步等七类典型深层工程问题（汇总如表2-3所示），这些工程攻关既保障了本课题27架次批量实验100%稳定复现，也直接催生了粗-精双尺度靶心定位、双层摩擦底盘与Gazebo单调仿真时钟三项核心创新设计。", False),
    ])
    insert_para_before(P[90]._p, doc, "表2-3  从 WSL2 搭建到全闭环降落联调七类关键工程问题与解决措施汇总表",
                       align=WD_ALIGN_PARAGRAPH.CENTER, indent_emu=0, size_pt=10.5, space_before=4, space_after=2)

    insert_three_line_table_before(P[90]._p, doc, [
        ["序号", "研发阶段", "典型工程问题现象", "根因定位", "工程解决措施", "实测改善成效"],
        ["1", "WSL2 DDS通信", "ROS 2 talker/listener无报错但互相收不到话题", "WSL2镜像模式下Windows TUN代理(198.18.0.1)吞掉组播，127.0.0.1走loopback0失效且lo无MULTICAST", "开启lo组播并配systemd自启；fastdds_localhost.xml将ROS 2与MicroXRCEAgent统一绑定纯内核回环10.255.255.254", "跨节点与43个/fmu/*话题100%稳定连通，免疫校园网与代理干扰"],
        ["2", "跨平台编译", "PX4 gz_bridge报protoc冲突；Micro-XRCE-DDS拉取Fast-DDS 2.12.x失败", "WSL透传Windows PATH致CMake误抓Anaconda高版本Protobuf；上游删除2.12.x分支", "过滤PATH中/mnt/c/*并设CMAKE_IGNORE_PREFIX_PATH=/mnt/c；锁定标签v2.12.2；colcon限核--parallel-workers 2", "PX4(1029/1029)与213个px4_msgs零报错编译，8 GB内存零OOM"],
        ["3", "依赖与双卡渲染", "ultralytics依赖opencv-python缺KCF且易升NumPy 2.x炸cv_bridge；Gazebo强切独显黑屏", "普通版覆盖contrib库；双显卡WSLg下强制NVIDIA D3D12触发Removing Device崩溃", "全局pip_constraints锁死numpy==1.26.4并替换为opencv-contrib-python；双卡分工：Intel D3D12跑Gazebo，RTX 3050 Ti独占CUDA", "cv_bridge与KCF零冲突；Gazebo零黑屏崩溃，推理稳定20~49 ms"],
        ["4", "物理建模与进程", "UGV实测位移远低于设定速度；重复实验时测距误差突增至1.41 m、推理飙至66 ms", "底盘高摩擦抵消VelocityControl；ros2 run后台僵尸perception_node/parameter_bridge未清零形成多发布者冲突", "设计UGV双层摩擦底盘(底面mu=0匀速/顶面mu=1.5防滑)与闭环稳径圆周控制；cleanup_sim.sh按完整命令行清零进程", "UGV速度精度达99%且零径向漂移；彻底杜绝僵尸进程与多源污染"],
        ["5", "视野几何与裁剪", "4.5 m高度看不见R=3.0 m轨道；近地<1.5 m外框触边裁剪致落点偏至0.32 m", "60°×47.6°视场在4.5 m仅覆盖半边1.85 m；1.0 m外框贴边时YOLO中心向心偏置", "优化几何构型为H=5.0 m / R=2.2 m；设计低空<1.8 m粗-精双尺度红心定位(+fine)与末端恒加速度弯道前馈", "起飞0.05 s瞬时锁定；移动圆周落点偏差降至0.104~0.176 m(降幅70%+)"],
        ["6", "控制平滑与RTF", "初捕获急加速致19°大倾角甩丢目标；GUI低RTF(~30%)下悬停死锁在2.02 m", "阶跃速度引发视野大偏转；物理墙钟微分致低RTF下前馈速度欠估3.5倍、超出硬漏斗边界", "加入水平加速度斜率限幅(max_accel_xy)与渐变安全漏斗(1.0×~1.6×区间40%缓降)；全量切换仿真时钟微分", "峰值倾角压至10.9°~13.7°，彻底消除低RTF前馈欠估与半空死锁"],
        ["7", "时钟跳变保护", "GUI低RTF下目标有效率99.8%却突报失锁17.8 s并触发2次假复飞", "低RTF下PX4 uxrce_dds_client周期重同步timesync导致uORB时间戳瞬间前跳数十秒", "改用Gazebo ODE原生单调仿真时钟(/uav/odometry header.stamp)，叠加>1.0 s跳变过滤与“连续丢帧≥12且仿真失锁>1.8 s”双条件", "假复飞由2次降至0次，GUI实飞28.62 s一次落地成功(偏差0.1038 m)"],
    ], font_pt=8.0, col_widths_in=[0.38, 0.78, 1.15, 1.25, 1.44, 1.0], left_align_cols=[2, 3, 4, 5])

    # =========================================================================
    # 3. Chapter 3: Sync KCF interval=8, +fine coarse-to-fine, monotonic clock,
    #    real PID Table 3-1, real training metrics, replace Fig 3-1/3-2/3-3/3-4
    # =========================================================================
    if "N_re = 10" in P[93].text:
        set_para_content(P[93], P[93].text.replace("N_re = 10", "N_re = 8"))
    if "30 Hz" in P[94].text:
        set_para_content(P[94], P[94].text.replace("30 Hz", "20 Hz"))
    set_para_content(P[102], [
        ("在对比方案YOLOv8n + KCF模块中，自定义协同调度机制如下：初始化阶段由YOLOv8n（置信度阈值0.35）锁定靶标并初始化OpenCV Contrib的TrackerKCF相关滤波器；随后连续中间帧仅调用KCF更新像素边界框以大幅降低GPU计算开销；当累计跟踪帧数达到重检周期 N_re = 8 帧或KCF返回跟踪失败/边界框异常时，立刻重新触发YOLOv8n进行检测校正并重置KCF模板。", False),
        ("此外，针对无人机下降至 h < 1.8 m 近地阶段时1.00 m方形外框易触碰640×480图像边界导致YOLO中心产生向心偏置的难题，本研究在两套视觉分支汇合后创新设计了低空粗-精双尺度靶心精定位模块（+fine）", True),
        ("：当检测到边界框贴近图像边缘（≤18 px）或宽高≥250 px时，自动在YOLO预测ROI内部转换至HSV空间分割旋转不变的0.60 m深红色靶心圆盘，提取最大连通域质心替代外框几何中心输出精确像素坐标(u, v)，再经四元数姿态矩阵R_nb反投影输出高精度三维相对位移(ΔN, ΔE, ΔD)，完整感知流程如图3-1所示。", False),
    ])
    replace_placeholder_table_with_image(doc, T[6], rfig_dir / "fig3_1_perception_pipeline.png", width_in=6.0)

    set_para_content(P[105], [
        ("为确保无人机在静/动平台跟踪与自主降落全过程中逻辑严密、安全可控，本研究在ROS 2节点offboard_landing_node中基于px4_msgs自主设计了如图3-2所示的五态有限状态机（FSM）：（1）S0（TAKEOFF_HOVER起飞悬停）：以20 Hz持续发布OffboardControlMode与TrajectorySetpoint心跳预热，解锁切入Offboard模式并垂直爬升至起飞/跟踪高度H = 5.0 m稳定悬停0.8 s；（2）S1（SEARCH_ACQUIRE搜索捕获）：结合圆心全视野几何构型（H=5.0 m、R=2.2 m），通常起飞后0.05 s内即可捕获靶标，若未捕获则沿半径2.2 m圆周航点巡搜，连续≥3帧稳定锁定即转入跟踪态；（3）S2（TRACK_ALTITUDE定高动态跟踪）：维持5.0 m定高执行水平闭环追击并持续至少10.0 s以充分评估稳态跟踪精度，待水平误差<0.75 m后平滑切入下降态；（4）S3（FUNNEL_DESCEND渐变安全漏斗下降）：定义随高度线性收窄的漏斗半径 r_funnel(h) = max(0.20, 0.14·h)，误差处于漏斗内时分级下降（高空0.65 m/s → 中空0.42 m/s → 低空0.42 m/s），误差处于1.0×~1.6×漏斗边界过渡带时按40%缓降防半空死锁，超出1.6×边界则暂停下降优先居中；若发生“连续丢帧≥12且Gazebo仿真失锁>1.8 s”，立即触发安全复飞拉升至3.2 m并返回S1重搜；（5）S4（TOUCHDOWN_DISARM末端触地加锁）：当h_pad ≤ 0.46 m且对准误差≤0.18 m时冻结当前目标速度与弯道向心加速度估计，融合恒加速度弯道前馈与+fine红心残差纠偏快速贴地，触地后立即发送强制加锁指令（force=21196）防止移动平台拖拽侧翻，并自动保存20 Hz CSV日志与JSON指标汇总。", False),
    ])
    replace_placeholder_table_with_image(doc, T[7], rfig_dir / "fig3_2_fsm_diagram.png", width_in=6.0)

    set_para_content(P[111], [
        ("针对移动靶标圆周运动（存在持续旋转的向心加速度）及低RTF环境下的控制稳定性，本节点将全部状态机计时与目标速度/加速度微分严格绑定至Gazebo ODE原生单调仿真时钟（/uav/odometry的header.stamp，并过滤单步>1.0 s异常跳变），同时在水平速度输出端加入加速度斜率限幅（max_accel_xy）以抑制初捕获大倾角甩偏视野。为对比验证速度前馈与控制带宽对移动降落品质的决定性影响，设计如表3-1所示的两组对照控制参数。", False),
    ])

    style_three_line_table(doc, T[8], [
        ["控制参数组别", "比例增益 K_p", "积分 K_i", "微分 K_d", "前馈 K_ff", "限速 / 斜率限幅", "设计定位与预期特性"],
        ["参数组 1\n（保守平滑无前馈）", "0.45", "0.00", "0.04", "0.00", "1.15 m/s\n1.4 m/s²", "低增益、关闭速度前馈；飞行姿态极柔和、无姿态超调，但追踪移动平台存在理论稳态滞后 v/K_p"],
        ["参数组 2\n（优选速度前馈）", "1.05", "0.05", "0.18", "0.92", "2.20 m/s\n3.0 m/s²", "高带宽PID叠加仿真时钟速度前馈与末端恒加速度弯道预测，兼顾动平台高速精确跟进与安全倾角裕度"],
    ], font_pt=9.2, col_widths_in=[1.2, 0.65, 0.55, 0.55, 0.6, 0.95, 1.5], left_align_cols=[6])

    # Section 3.3 Training details & Fig 3-3, Fig 3-4
    set_para_content(P[115], [
        ("深度学习视觉检测模型的自主训练在WSL2原生PyTorch 2.5.1+cu121环境下完成，调用直通的NVIDIA GeForce RTX 3050 Ti Laptop GPU（4 GB显存）。针对4 GB显存物理约束，YOLO11n与YOLOv8n均采用统一且可复现的训练超参数：输入分辨率640×640，批大小batch=12，训练轮数epochs=45，开启自动混合精度（AMP=True），初始学习率0.01，数据增强配置随机旋转±15°、尺度缩放0.35、亮度扰动0.35及Mosaic（0.8，最后10轮关闭），随机种子seed=42。实测训练阶段显存峰值仅占用", False),
        ("1.84 GB", True),
        ("（远低于4 GB红线），单模型完整训练仅耗时约2.4分钟。两模型训练损失、验证mAP曲线及独立测试集（46帧）性能对比如图3-3所示。", False),
    ])
    replace_placeholder_table_with_image(doc, T[9], res_dir / "fig_yolo_training_comparison.png", width_in=6.0)

    # Insert concise convergence analysis right after Fig 3-3 caption (P116 -> insert before P117)
    insert_para_before(P[117]._p, doc, [
        ("由图3-3可知，YOLO11n与YOLOv8n的边界框回归损失均在前15轮快速下降、约第35轮（关闭Mosaic增强后）进一步收敛平稳，且未出现明显过拟合。在包含黄板、红蓝箱体与橙色锥桶难负样本的独立测试集（46帧）上，", False),
        ("两模型均达到 Recall = 1.000 与 mAP@0.5 = 1.000", True),
        ("（零漏检，Precision分别为0.9979与0.9985）；其中YOLO11n更为轻量化（参数量2.61 M、权重5.24 MB，较YOLOv8n的3.14 M / 6.19 MB减少17%，单帧纯GPU推理17.66 ms / 56.6 FPS），而YOLOv8n在高IoU框回归与纯推理速度上略占优（mAP@0.5:0.95 = 0.8784 vs. 0.7372，单帧14.83 ms / 67.4 FPS），为第4章闭环飞行中的双方案深度对比奠定了可靠模型基础。", False),
    ])

    set_para_content(P[117], [
        ("完成模型训练并验证精度达标后，将自训权重best.pt部署至ROS 2工作空间~/ws_uav/src/uav_visual_landing中，通过统一任务调度脚本run_landing_mission.sh一键完成全链路联动：首先执行cleanup_sim.sh清零潜在残留进程，随后依次拉起MicroXRCEAgent（UDP 8888）、Gazebo Harmonic自定义测试场地uav_landing_world.sdf、PX4 SITL四旋翼模型x500_mono_cam_down、ros_gz_bridge全话题桥接、ugv_motion_controller.py闭环圆周控制节点、perception_node视觉测距节点及offboard_landing_node自主降落节点，GUI演示模式下同步弹出960×720实时检测跟踪与相对测距HUD窗口。系统联调实景与实时检测跟踪界面如图3-4所示。", False),
    ])
    replace_placeholder_table_with_image(doc, T[10], rfig_dir / "fig3_4_live_sim_composite.png", width_in=6.0)

    # =========================================================================
    # 4. Chapter 4: 100% REAL 27-FLIGHT DATA TABLES, CHARTS & ANALYSIS
    # =========================================================================
    set_para_content(P[127], [
        ("（3）降落成功率（SR）与最终落点精度。", True),
        (" 在全套11类实验工况下共执行27架次独立完整“起飞—搜索—定高跟踪—安全漏斗下降—触地加锁”闭环仿真试验（每类核心基准工况重复3次，高速与风扰/噪声边界工况重复2次）。判定单次降落成功的严格标准为：无人机在65.0 s仿真时限内平稳触地并完成加锁、无倾覆侧翻，且最终质心距1.00 m×1.00 m靶标板中心的水平真值偏差 ≤ 0.45 m（保证四旋翼起落架完全落于甲板安全区内）。降落成功率SR定义为：", False),
    ])
    set_para_content(P[132], [
        ("（5）姿态超调量（σ_Θ）与最大倾角峰值。", True),
        (" 依据PX4飞控/fmu/out/vehicle_odometry记录的滚转角φ与俯仰角θ时间序列，统计跟踪与下降全过程的合倾角峰值 Θ_max = max(√(φ² + θ²))，并以四旋翼小角度线性化标称倾角边界 Θ_nom = 10° 为基准定义姿态超调百分比 σ_Θ = max(0, (Θ_max − 10°) / 10°) × 100%，如式（4-5）所示，用以同时衡量机动剧烈程度与机载相机视野甩偏风险：", False),
    ])

    # Section 4.2: Primary scheme performance across 6 progressive conditions (Table 4-1, Fig 4-1, Fig 4-2)
    set_para_content(P[135], [
        ("针对本研究提出的主选综合方案（", False),
        ("YOLO11n + ByteTrack + 低空+fine靶心定位 + 参数组2优选速度前馈PID + 五态自主降落状态机", True),
        ("），在Gazebo Harmonic户外纹理测试场地（H = 5.0 m，圆形移动平台半径 R = 2.2 m）下设计了由易到难的6类梯度测试工况：静止标识板、圆周移动0.5 m/s、高速圆周移动0.8 m/s、圆周0.5 m/s叠加3.0 m/s恒定侧风、叠加5.0 m/s周期阵风，以及叠加视觉/测高传感器噪声，全部自动化闭环实测结果汇总如表4-1所示。", False),
    ])
    set_para_content(P[136], "表4-1  主选方案（YOLO11n + ByteTrack + 参数组 2）在六类梯度工况下的闭环性能实测结果",
                     align=WD_ALIGN_PARAGRAPH.CENTER, indent_emu=0, size_pt=10.5)

    style_three_line_table(doc, T[11], [
        ["测试工况描述（H=5.0m, R=2.2m）", "重复\n次数", "跟踪 RMSE\n/ MAE (m)", "最终落点\n偏差 (m)", "测距 RMSE\n(m)", "降落成功\n率 SR (%)", "端到端时延\n(ms)", "最大倾角\n峰值 (°)"],
        ["工况1：静止靶标（无风基准）", "3", "0.434 / 0.338", "0.043", "0.246", "100.0%", "96.9", "11.65"],
        ["工况2：圆周移动 0.5 m/s（无风）", "3", "0.830 / 0.688", "0.176", "0.243", "100.0%", "96.4", "10.91"],
        ["工况3：高速圆周 0.8 m/s（无风）", "2", "0.732 / 0.654", "0.304", "0.244", "100.0%", "95.6", "13.71"],
        ["工况4：圆周 0.5 m/s + 3.0 m/s 侧风", "2", "0.533 / 0.471", "0.166", "0.223", "100.0%", "90.1", "11.66"],
        ["工况5：圆周 0.5 m/s + 5.0 m/s 阵风", "2", "0.586 / 0.509", "0.147", "0.246", "100.0%", "96.4", "11.88"],
        ["工况6：圆周 0.5 m/s + 测高噪声 0.35 m", "2", "0.555 / 0.482", "0.193", "0.251", "100.0%", "94.2", "12.62"],
    ], font_pt=8.8, col_widths_in=[1.85, 0.42, 0.85, 0.65, 0.62, 0.62, 0.62, 0.58], left_align_cols=[0])

    set_para_content(P[138], [
        ("表4-1的实测数据与图4-1、图4-2的轨迹及五态时序曲线充分验证了主选系统的全流程有效性：（1）", False),
        ("极高的静态与动态着陆精度与任务可靠性", True),
        ("：主选方案在上述全部14架次梯度工况中实现", False),
        ("100.0% 降落成功率与 0 次误复飞", True),
        ("；静态靶标3次独立试验平均落点偏差仅", False),
        ("0.043 m（4.3 cm，最佳单次 2.2 cm）", True),
        ("；面对持续转向的0.5 m/s圆周移动平台，结合+fine红心定位与末端恒加速度弯道前馈，平均落点偏差稳定控制在0.176 m（GUI实飞最优达0.1038 m），即使提速至0.8 m/s高速圆周，仍保持0.304 m精准触地；（2）", False),
        ("姿态倾角补偿与粗-精测距协同显著抑制测量失真", True),
        ("：图4-1(b)显示视觉估计的相对位移(ΔE_vis, ΔN_vis)与Gazebo真值曲线高度贴合，各无噪声工况下三维相对测距RMSE稳定在0.223–0.246 m；（3）", False),
        ("五态平滑衔接与可控姿态裕度", True),
        ("：图4-2表明无人机在约11 s完成5.0 m起飞并瞬时锁定靶标，10 s定高跟踪内水平误差迅速收敛至0.45 m以内，进入安全漏斗后沿平滑斜率下降并在约31 s平稳触地加锁，全程滚转/俯仰合倾角峰值仅10.91°–13.71°，保留了充裕的姿态安全裕度。", False),
    ])
    replace_placeholder_table_with_image(doc, T[12], rfig_dir / "fig4_1_3d_trajectory.png", width_in=6.0)
    set_para_content(P[139], "图4-1  主选方案动态跟踪圆周移动平台（R=2.2 m, 0.5 m/s）五态三维轨迹与倾角补偿测距对比图",
                     align=WD_ALIGN_PARAGRAPH.CENTER, indent_emu=0, size_pt=10.5)
    replace_placeholder_table_with_image(doc, T[13], rfig_dir / "fig4_2_fsm_timeseries.png", width_in=5.9)
    set_para_content(P[140], "图4-2  典型圆周动态降落任务中水平跟踪误差、飞行高度与滚转/俯仰姿态角五态时序响应曲线",
                     align=WD_ALIGN_PARAGRAPH.CENTER, indent_emu=0, size_pt=10.5)

    # Section 4.3.1: Vision Scheme Comparison (Table 4-2 + Fig 4-3)
    set_para_content(P[143], [
        ("为严格遵循控制变量法，在统一采用控制参数组2（优选前馈组）及相同仿真环境（H = 5.0 m，静态靶标与R = 2.2 m、0.5 m/s圆周移动平台，每工况各重复3次共12架次）的条件下，对比主选方案一（", False),
        ("YOLO11n + ByteTrack", True),
        ("）与轻量对比方案二（", False),
        ("YOLOv8n每8帧重检 + KCF相关滤波", True),
        ("）的闭环综合表现，统计结果如表4-2与图4-3所示。", False),
    ])

    style_three_line_table(doc, T[14], [
        ["视觉感知方案与平台工况", "测试集\nmAP@0.5", "视觉推理 /\n控制时延(ms)", "目标有效\n率 (%)", "跟踪 RMSE\n/ MAE (m)", "最终落点\n偏差 (m)", "峰值倾角\n(°)", "降落成功\n率 SR (%)"],
        ["方案一：YOLO11n+BT（静态）", "100.0%", "45.0 / 96.9", "97.30%", "0.434 / 0.338", "0.043", "11.65", "100.0%"],
        ["方案二：YOLOv8n+KCF（静态）", "100.0%", "17.9 / 89.2", "98.52%", "0.593 / 0.521", "0.096", "12.22", "100.0%"],
        ["方案一：YOLO11n+BT（圆周 0.5 m/s）", "100.0%", "49.3 / 96.4", "95.83%", "0.830 / 0.688", "0.176", "10.91", "100.0%"],
        ["方案二：YOLOv8n+KCF（圆周 0.5 m/s）", "100.0%", "21.5 / 87.6", "98.08%", "0.636 / 0.547", "0.116", "11.12", "100.0%"],
    ], font_pt=8.5, col_widths_in=[1.85, 0.55, 0.85, 0.58, 0.82, 0.56, 0.52, 0.55], left_align_cols=[0])

    # Insert Fig 4-3 (fig2_vision_scheme_comparison.png) right before P146
    insert_image_before(P[146]._p, doc, res_dir / "fig2_vision_scheme_comparison.png", width_in=6.0)
    insert_para_before(P[146]._p, doc, "图4-3  两种视觉目标检测跟踪方案（YOLO11n+ByteTrack vs. YOLOv8n+KCF）精度、时延与成功率对比图",
                       align=WD_ALIGN_PARAGRAPH.CENTER, indent_emu=0, size_pt=10.5, space_after=4)

    set_para_content(P[146], [
        ("表4-2与图4-3揭示了极具工程参考价值的“算法机理—计算时延—动态相位滞后”权衡规律：（1）", False),
        ("两套方案在静/动场景下均实现100.0%降落成功率与0次复飞", True),
        ("，验证了底层+fine红心定位与安全漏斗架构对上游检测跟踪器的良好通用性；（2）", False),
        ("静态精确定位场景下，方案一（YOLO11n + ByteTrack）全面占优", True),
        ("：跟踪RMSE低26.8%（0.434 m vs. 0.593 m），落点偏差达4.3 cm（较方案二的9.6 cm精度提升55%），且模型参数量更少（2.61 M / 5.24 MB），不存在KCF帧间模板漂移；（3）", False),
        ("圆周动态跟踪场景下，方案二（YOLOv8n + KCF）凭借低时延显现反超优势", True),
        ("：由于中间7帧仅运行微秒级频域KCF相关滤波，视觉平均处理耗时较逐帧深度推理直降56.3%（21.5 ms vs. 49.3 ms），端到端控制时延降低8.8 ms，在连续转向的圆周轨道上显著减小了视觉反馈相位滞后，使得跟踪RMSE（0.636 m）与落点偏差（0.116 m）优于未量化的FP32逐帧YOLO11n（0.830 m / 0.176 m）。这一实测发现直接指明了实机部署优化路径：将更轻量的YOLO11n导出为TensorRT FP16引擎（推理可压缩至<6 ms），即可同时兼得逐帧深度学习的强抗遮挡鲁棒性与KCF级别的低相位滞后。", False),
    ])

    # Section 4.3.2: Control Parameter Comparison (Table 4-3 + Fig 4-4)
    set_para_content(P[148], [
        ("固定采用主选视觉感知方案一（YOLO11n + ByteTrack），在R = 2.2 m圆周移动平台（分别设置0.5 m/s中速与0.8 m/s高速两组难度梯度，共10架次试验）下对比表3-1设定的参数组1（保守无前馈PID）与参数组2（优选速度前馈PID）的闭环动态品质，实测统计如表4-3所示，跟踪误差时序与对比柱状图如图4-4所示。", False),
    ])

    style_three_line_table(doc, T[15], [
        ["控制参数组别与目标速度", "重复\n次数", "跟踪 RMSE\n/ MAE (m)", "最终落点\n偏差 (m)", "峰值倾角\n(°)", "姿态超调\nσ_Θ (%)", "平均耗时\n(s)", "降落成功\n率 SR (%)"],
        ["0.5 m/s：参数组1（保守无前馈）", "3", "1.031 / 1.031", "1.013 (未落)", "5.14", "0.0%", "65.0 (超时)", "0.0%"],
        ["0.5 m/s：参数组2（优选前馈）", "3", "0.830 / 0.688", "0.176", "10.91", "9.1%", "31.4", "100.0%"],
        ["0.8 m/s：参数组1（保守无前馈）", "2", "1.585 / 1.585", "1.577 (未落)", "7.84", "0.0%", "65.0 (超时)", "0.0%"],
        ["0.8 m/s：参数组2（优选前馈）", "2", "0.732 / 0.654", "0.304", "13.71", "37.1%", "37.2", "100.0%"],
    ], font_pt=8.6, col_widths_in=[1.8, 0.42, 0.85, 0.82, 0.56, 0.6, 0.68, 0.55], left_align_cols=[0])

    replace_placeholder_table_with_image(doc, T[16], res_dir / "fig3_control_param_comparison.png", width_in=6.0)
    set_para_content(P[151], "图4-4  两组 Offboard 控制参数在 0.5 m/s 与 0.8 m/s 圆周移动平台下的跟踪误差、落点与倾角对比图",
                     align=WD_ALIGN_PARAGRAPH.CENTER, indent_emu=0, size_pt=10.5)

    set_para_content(P[152], [
        ("表4-3与图4-4呈现了教科书级别的经典控制理论与仿真实验高度吻合的对照现象：", False),
        ("参数组1（保守平滑无前馈PID，K_p=0.45, K_ff=0）在0.5 m/s与0.8 m/s移动圆周工况下的降落成功率均为0.0%", True),
        ("——根据一阶伺服跟踪理论，无速度前馈的纯比例控制器追踪速度为v的动目标必然存在稳态尾随滞后 e_ss ≈ v / K_p，理论值分别为 0.5/0.45 = 1.11 m 与 0.8/0.45 = 1.78 m，与仿真稳态实测均值 1.031 m 与 1.585 m 高度吻合（图4-4左图红线始终锁死在1.0 m附近）；由于始终无法收敛进入安全漏斗边界，无人机全程停留在高空追逐直至触发65 s时限，尽管其峰值姿态倾角极平稳（5.14°/7.84°，超调0%）。反观", False),
        ("参数组2（优选速度前馈+末端恒加速度预测PID，K_p=1.05, K_ff=0.92）", True),
        ("，图4-4左图蓝线在锁定后迅速将水平误差压入0.45 m红线以内，在0.5 m/s与0.8 m/s圆周工况下均实现", False),
        ("100.0% 降落成功", True),
        ("（落点偏差0.176 m / 0.304 m，耗时31.4 s / 37.2 s），仅以温和且完全可控的峰值倾角增长（10.91° / 13.71°，仍远低于25°安全限幅）换取了动平台降落能力从0%到100%的质变。", False),
    ])

    # Section 4.3.3: Insert REAL Robustness Table 4-4 + Fig 4-5 + data-backed analysis!
    set_para_content(P[155], [
        ("（1）风扰与视觉/测高噪声退化边界实测及抑制策略。", True),
        (" 为定量刻画系统在非理想室外环境中的性能退化边界，在圆周0.5 m/s移动平台与主选方案（YOLO11n+BT + 参数组2）下分别施加3.0 m/s恒定侧风、5.0 m/s周期阵风、σ=25强视觉高斯图像噪声及σ=0.35 m测高噪声开展鲁棒性测试（各2次重复），实测边界数据如表4-4与图4-5所示。结果表明，系统在全部四类恶劣工况下均保持100.0%降落成功率与0次复飞，落点偏差稳控于0.126–0.193 m，但内部隐性退化趋势十分清晰：① 峰值姿态倾角随扰动增强呈单调爬升（无干扰10.91° → 3.0 m/s侧风11.66° → 5.0 m/s阵风11.88° → 视觉噪声12.54° → 测高噪声12.62°，超调率由9.1%升至26.2%）；② σ=25强图像噪声使视觉推理耗时上升42%（49.3 → 69.9 ms）并导致高空视觉测距RMSE恶化3.5倍（0.243 → 0.845 m），但依靠低空+fine红色靶心质心平滑与安全漏斗仍将最终落点误差收敛至0.126 m；③ σ=0.35 m测高噪声直接耦合进式（2-4）反投影尺度系数λ，引发最高落点偏差（0.193 m）与最大姿态应力（12.62°），为实机部署增配低噪声激光ToF定高模块（如TF-Luna）提供了直接的定量依据。", False),
    ])

    insert_para_before(P[156]._p, doc, "表4-4  风场扰动与视觉/测高传感器噪声下的系统鲁棒性退化边界实测表（圆周 0.5 m/s）",
                       align=WD_ALIGN_PARAGRAPH.CENTER, indent_emu=0, size_pt=10.5, space_before=4, space_after=2)
    insert_three_line_table_before(P[156]._p, doc, [
        ["鲁棒性测试工况", "重复\n次数", "跟踪 RMSE\n(m)", "最终落点\n偏差 (m)", "测距 RMSE\n(m)", "视觉推理\n(ms)", "峰值倾角 /\n超调 (%)", "降落成功\n率 SR (%)"],
        ["标称无风无噪声基准", "3", "0.830", "0.176", "0.243", "49.3", "10.91° / 9.1%", "100.0%"],
        ["恒定侧风 3.0 m/s", "2", "0.533", "0.166", "0.223", "52.7", "11.66° / 16.6%", "100.0%"],
        ["周期阵风 5.0 m/s", "2", "0.586", "0.147", "0.246", "56.2", "11.88° / 18.8%", "100.0%"],
        ["视觉高斯噪声 σ=25", "2", "0.778", "0.126", "0.845", "69.9", "12.54° / 25.4%", "100.0%"],
        ["测高传感器噪声 σ=0.35 m", "2", "0.555", "0.193", "0.251", "58.1", "12.62° / 26.2%", "100.0%"],
    ], font_pt=8.6, col_widths_in=[1.6, 0.42, 0.65, 0.65, 0.65, 0.58, 1.0, 0.6], left_align_cols=[0])

    insert_image_before(P[156]._p, doc, res_dir / "fig4_robustness_degradation.png", width_in=5.95)
    insert_para_before(P[156]._p, doc, "图4-5  恒定侧风、周期阵风及视觉/测高噪声工况下的位置误差、姿态应力与成功率退化边界图",
                       align=WD_ALIGN_PARAGRAPH.CENTER, indent_emu=0, size_pt=10.5, space_after=6)

    # Renumber Table 4-4 (Cost table, P159 / P160 / P162) -> Table 4-5 cleanly!
    if "表4-4" in P[159].text:
        set_para_content(P[159], P[159].text.replace("表4-4", "表4-5"))
    set_para_content(P[160], "表4-5  机载边缘端部署与地面站算力部署方案综合技术经济与全生命周期成本对比表",
                     align=WD_ALIGN_PARAGRAPH.CENTER, indent_emu=0, size_pt=10.5)
    if "表4-4" in P[162].text:
        set_para_content(P[162], P[162].text.replace("表4-4", "表4-5"))

    # =========================================================================
    # 5. Chapter 5: Replace all placeholders with REAL verified conclusions
    # =========================================================================
    set_para_content(P[165], [
        ("本实践聚焦“基于PX4 SITL的无人机视觉目标跟踪与自主降落仿真”课题，完成了从WSL2环境搭建与跨系统排错、方案五维论证、仿真场景与双层摩擦移动平台建模、离线自动采图清洗、双轻量化YOLO检测器自主训练、低空粗-精双尺度靶心测距到五态Offboard闭环自主降落与27架次批量定量评测的完整工程研发，形成以下四项核心结论：", False),
        ("（1）全栈仿真环境高可靠打通：", True),
        ("在WSL2 Ubuntu 22.04上攻克了Fast-DDS组播隔离、Protobuf路径污染、双卡D3D12黑屏、僵尸子进程及PX4 timesync跳变等七类深层工程问题，构建了支持静态与R=2.2 m可调速圆周移动平台的高复现仿真验证平台；", False),
        ("（2）自建多高度/多光照数据集与双检测器性能优异：", True),
        ("经四重自动清洗构建了444帧（354正样本+90难负样本）高质量仿真数据集，自主训练的YOLO11n（2.61 M，5.24 MB）与YOLOv8n（3.14 M，6.19 MB）在独立测试集上均实现mAP@0.5 = 1.000与Recall = 1.000；", False),
        ("（3）双维对照实验量化验证了核心算法价值：", True),
        ("在27架次真实闭环试验中，主选方案静态平均落点偏差达4.3 cm、圆周0.5 m/s达17.6 cm、0.8 m/s高速圆周达30.4 cm（SR均为100%）；双视觉对比揭示了YOLO11n+ByteTrack静态高精度（4.3 cm）与YOLOv8n+KCF低推理时延（耗时降56.3%，动态落点11.6 cm）的清晰权衡；双控制参数对比证实速度前馈将移动圆周降落成功率由无前馈组的0.0%（稳态滞后1.03–1.59 m）跃升至100.0%；", False),
        ("（4）强扰动鲁棒性与实机部署可行性明确：", True),
        ("在3.0 m/s恒定侧风、5.0 m/s阵风、σ=25视觉噪声与σ=0.35 m测高噪声下系统仍维持100%降落成功率与0次复飞，同时定量暴露了视觉噪声3.5倍测距退化与测高噪声耦合倾角抬升边界，为实机端采用Jetson Orin Nano（TensorRT FP16）+ 激光ToF定高模块并符合GB 42590—2023国家安全标准提供了充分实测支撑。", False),
    ])

    set_para_content(P[167], [
        ("本方案的核心优势在于全栈开源、模块化与强工程落地性：从自动采图清洗、双模视觉切换、低空+fine红心精定位到Gazebo原生单调时钟驱动的五态安全状态机均完全自主编写，27架次全自动批测框架可直接复用于后续算法迭代。现存不足与后续改进方向包括：其一，当前下视单目相机与机身刚性固联且在PyTorch FP32下逐帧推理耗时约45–49 ms，后续面向实机部署应将YOLO11n导出为TensorRT FP16/INT8引擎（压缩时延至<8 ms）或增配轻量化两轴增稳云台以消除大风姿态甩偏；其二，强视觉噪声（σ=25）与测高噪声（σ=0.35 m）的实测退化表明，单一RGB+气压定高在极端低光/雨雾场景仍有局限，后续可融合激光ToF定高与轻量化卡尔曼/UKF多传感器状态估计，并在7–10 m/s强阵风与部分遮挡工况下进一步拓展失效临界测试；其三，可将仿真中验证通过的ROS 2功能包uav_visual_landing无缝迁移至搭载Pixhawk 6C与Jetson Orin Nano的实体四旋翼平台开展真机外场闭环试验。", False),
    ])

    set_para_content(P[169], [
        ("通过本次《人工智能应用实践》全流程仿真研发与团队协作，我们在具身智能系统思维、硬核底层工程排错能力及工程伦理安全意识三个层面收获巨大：首先，深刻体会到具身智能无人机与静态离线图像识别任务的本质差异——离线mAP@0.5高达1.000的模型，一旦进入物理动力学闭环，仍会因4.5 m视野几何不足、近地外框边缘裁剪偏置、低RTF下的墙钟微分欠估或49 ms推理相位滞后而导致降落偏离甚至悬停死锁，唯有打通“几何建模—视觉感知—动力学控制—仿真时钟”全链路协同设计，才能真正实现厘米级精准降落；其次，在亲手攻克WSL2镜像网络Fast-DDS组播隔离、Windows Anaconda路径污染Protobuf、双卡D3D12崩溃、ROS 2僵尸发布者污染以及PX4 timesync时间跳变等真实工程故障的过程中，我们掌握了系统化的Linux/ROS 2底层诊断方法论；最后，将GB 42590—2023民用无人机国家安全强制标准、数据本地隐私保护与全生命周期成本核算融入方案评估，使我们建立起了从算法原型走向工程产品的全局视野。", False),
    ])

    doc.save(str(final_path))
    print(f"[OK] Saved final course report: {final_path} ({final_path.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
