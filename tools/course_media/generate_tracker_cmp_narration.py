#!/usr/bin/env python3
"""
Generate concise, focused Chinese Neural TTS narration (edge-tts zh-CN-YunxiNeural)
for the Tracking Algorithm Comparison Video (YOLO11n+ByteTrack vs YOLOv8n+KCF).
Focuses strictly on side-by-side comparison & why the two algorithms perform differently.
"""
import asyncio
import json
import re
import subprocess
from pathlib import Path

import edge_tts
import imageio_ffmpeg

VOICE = "zh-CN-YunxiNeural"
RATE = "+15%"
OUT_DIR = Path.home() / "PX4_SITL_uav" / "video_work" / "tracker_cmp" / "audio"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# (id, chapter, speak_text, subtitle_text)
SEGMENTS = [
    # Chapter 1: Opening (~7s)
    ("S01", "ch1",
     "本视频在相同控制参数下，同步对比 YOLO11n 加 ByteTrack 与 YOLOv8n 加 KCF 两种视觉跟踪算法在静止和移动平台下的实飞效果，并解析两者性能差异的根本原因。",
     "相同控制参数下同步对比 YOLO11n+ByteTrack 与 YOLOv8n+KCF 的静止/移动追踪效果与差异机理"),

    # Chapter 2: Static Platform Side-by-Side (~29s)
    ("S02", "ch2",
     "首先看静止平台同步对比。左侧是逐帧深度检测的 YOLO11n 加 ByteTrack，右侧是每八帧重检、帧间相关滤波的 YOLOv8n 加 KCF。",
     "静止平台同步对比：左 YOLO11n+ByteTrack（逐帧检测） vs 右 YOLOv8n+KCF（每8帧重检）"),
    ("S03", "ch2",
     "无人机垂直下降时，画面中的靶标持续放大。右侧 KCF 采用固定尺寸模板窗口，在重检间隔内会出现尺度漂移，每到第八帧重新检测时又产生轻微位置跳变。",
     "差异原因：下降时靶标放大，KCF 固定窗口易尺度漂移，第 8 帧重检刷新会引入位置跳变"),
    ("S04", "ch2",
     "相比之下，左侧 YOLO11n 逐帧全尺度回归靶标位置，叠加 ByteTrack 卡尔曼滤波平滑，跟踪曲线更稳；静止多航次实测落点仅四点三厘米，显著优于右侧的九点六厘米。",
     "YOLO11n 逐帧全尺度回归 + ByteTrack 卡尔曼平滑，静态均值落点 4.3 cm 完胜 KCF 的 9.6 cm"),

    # Chapter 3: Moving Platform (Circle 0.5 m/s) Side-by-Side (~36s)
    ("S05", "ch3",
     "接下来切换至零点五米每秒圆周移动平台，两种算法的表现出现了明显反转。",
     "圆周移动平台（0.5 m/s，R=2.2 m）同步对比：两种算法优势出现反转"),
    ("S06", "ch3",
     "左侧 YOLO11n 在未量化环境下逐帧推理耗时近五十毫秒，紧贴二十赫兹相机帧周期上限，追击持续转弯的靶车时产生了相位滞后，导致跟踪误差和落点偏差相对偏大。",
     "差异原因：FP32 下 YOLO11n 耗时 49.3 ms 逼近 50 ms 帧周期，动态追靶产生轻微相位滞后"),
    ("S07", "ch3",
     "右侧 YOLOv8n 加 KCF 帧间走频域快速相关滤波，平均耗时骤降百分之五十六，仅二十一点五毫秒；更低延迟带来更快追靶响应，加上低空红心精定位兜底末端漂移，移动落点反而缩小至十一点六厘米。",
     "KCF 频域 FFT 耗时低 56%（21.5 ms）响应更快 + 低空红心定位兜底，移动落点 11.6 cm 反超"),
    ("S08", "ch3",
     "从底部实时误差与耗时曲线可以直观看到，右侧延迟更低、动态收敛更紧贴靶车，最终两种方案均以百分之百成功率平稳触地加锁。",
     "同步曲线直观印证：KCF 低时延动态收敛更紧，双方案均实现 100% 稳定触地加锁"),

    # Chapter 4: Summary & Engineering Takeaway (~20s)
    ("S09", "ch4",
     "汇总十二航次定量结果，两类算法呈现清晰的静准与动快权衡：静止降落拼全尺度回归精度，YOLO11n 完胜；动态追靶拼闭环低时延，未量化下 KCF 凭借低耗时反超。",
     "12 航次定量汇总（静准 vs 动快）：静态拼尺度精度 YOLO11n 胜 · 动态拼低时延 KCF 反超"),
    ("S10", "ch4",
     "但真实室外存在遮挡与光照突变，KCF 容易锁死背景且无身份保持；因此实机主选仍推荐更轻量的 YOLO11n 加 ByteTrack，经 TensorRT 半精度加速后即可兼得高精度与低时延。",
     "实机选型结论：首选 5.24 MB YOLO11n+ByteTrack + TensorRT FP16 加速，兼顾抗遮挡与低时延"),
]


def get_audio_duration(mp3_path: Path) -> float:
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    proc = subprocess.run(
        [ffmpeg, "-i", str(mp3_path)],
        stderr=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", proc.stderr)
    if not m:
        raise RuntimeError(f"Could not parse duration for {mp3_path}")
    return int(m.group(1)) * 3600.0 + int(m.group(2)) * 60.0 + float(m.group(3))


async def synth_all():
    meta = []
    for seg_id, ch, text, sub in SEGMENTS:
        out_mp3 = OUT_DIR / f"{seg_id}.mp3"
        comm = edge_tts.Communicate(text, voice=VOICE, rate=RATE)
        await comm.save(str(out_mp3))
        dur = get_audio_duration(out_mp3)
        meta.append({
            "id": seg_id,
            "chapter": ch,
            "text": text,
            "subtitle": sub,
            "mp3": str(out_mp3),
            "duration": round(dur, 3),
        })
        print(f"  {seg_id} [{ch}] {dur:5.2f}s | {text}")
    (OUT_DIR / "narration_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[OK] Total pure speech = {sum(x['duration'] for x in meta):.2f}s")
    for ch in ("ch1", "ch2", "ch3", "ch4"):
        print(f"  {ch}: {sum(x['duration'] for x in meta if x['chapter'] == ch):.2f}s")


if __name__ == "__main__":
    asyncio.run(synth_all())
