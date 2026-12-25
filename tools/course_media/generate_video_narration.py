#!/usr/bin/env python3
"""
Generate broadcast-paced Chinese Neural TTS voiceover segments (edge-tts zh-CN-YunxiNeural)
and measure exact audio durations for frame-accurate video + subtitle synchronization.
"""
import asyncio
import json
import re
import subprocess
from pathlib import Path

import edge_tts
import imageio_ffmpeg

VOICE = "zh-CN-YunxiNeural"
RATE = "+18%"
OUT_DIR = Path.home() / "PX4_SITL_uav" / "video_work" / "audio"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# (id, chapter, speak_text, subtitle_text)
SEGMENTS = [
    # Chapter 1: Title, Architecture & Dataset (~21s)
    ("S01", "ch1",
     "大家好！欢迎观看基于 PX4 SITL 的无人机视觉目标跟踪与自主降落仿真演示。",
     "基于 PX4 SITL 的无人机视觉目标跟踪与自主降落仿真演示"),
    ("S02", "ch1",
     "本工程在 WSL2 环境下自主搭建了 Gazebo Harmonic、PX4 与 ROS 2 全闭环仿真平台。",
     "WSL2 + Gazebo Harmonic + PX4 1.15 + ROS 2 Humble 全自主闭环平台"),
    ("S03", "ch1",
     "团队自建四百四十四帧多光照数据集并经四级清洗，自主训练了 YOLO11n 与 YOLOv8n 两套轻量模型。",
     "自建 444 帧多光照数据集与 4 级自动清洗，自主训练 YOLO11n / YOLOv8n"),

    # Chapter 2: Live Multi-View Closed-Loop Flight (~37s, synced to exact FSM timestamps!)
    ("S04", "ch2",
     "现在进入真实闭环实飞演示。无人机从圆心起飞至五米，靶标车沿二点二米圆周匀速运动。",
     "真实闭环实飞：x500 圆心起飞至 5.0 m，UGV 沿 R=2.2 m 圆周 0.5 m/s 运动"),
    ("S05", "ch2",
     "抵达定高后零点零五秒瞬时锁靶！右上角 YOLO11n 加 ByteTrack 稳定追踪，经内参反投影与倾角补偿解算三维位移。",
     "0.05 s 瞬时锁靶：YOLO11n+ByteTrack · 内参反投影 + 四元数倾角补偿测距"),
    ("S06", "ch2",
     "定高跟踪九秒后切入渐变安全漏斗下降，叠加纯机载速度前馈与弯道预测，牢牢咬合运动靶车。",
     "切入渐变安全漏斗下降：纯机载速度前馈 + 弯道加速度预测紧跟靶车"),
    ("S07", "ch2",
     "进入近地慢放特写：一点八米以下自动激活红心精定位，彻底消除近地外框裁剪误差。",
     "近地特写（<1.8 m）：自动激活 +fine 红色靶心精定位，克服外框裁剪失灵"),
    ("S08", "ch2",
     "精准触地并安全加锁！全程零复飞，有效跟踪率百分之九十八点五，移动落点偏差仅六点九厘米！",
     "精准触地加锁！0 次复飞 · 有效跟踪率 98.5% · 移动落点偏差仅 6.9 cm"),

    # Chapter 3: Control Ablation Real-Log Animation (~22s)
    ("S09", "ch3",
     "为什么移动降落必须引入速度前馈？下面用真实飞控日志同步对比两组控制参数。",
     "控制参数消融对比（真实飞控日志同步回放 · 移动靶车 0.5 m/s）"),
    ("S10", "ch3",
     "左侧无前馈保守 PID 受一型系统规律制约，始终滞后约一点零三米，无法进入漏斗，成功率为零。",
     "左：参数组 1（无前馈 PID）稳态滞后 1.03 m，无法进漏斗，成功率 0%"),
    ("S11", "ch3",
     "右侧叠加纯机载速度前馈后，稳态滞后迅速收敛至零点一七米并平稳触地，成功率跃升至百分之百！",
     "右：参数组 2（速度前馈 PID）快速消差精准着陆，成功率跃升至 100%"),

    # Chapter 4: Dual-Vision & Robustness Boundary Summary (~19s)
    ("S12", "ch4",
     "二十七航次对照表明：YOLO11n 静态落点低至四点三厘米，而 YOLOv8n 加 KCF 推理提速百分之五十六。",
     "双模视觉权衡：YOLO11n+BT 静态落点 4.3 cm · YOLOv8n+KCF 提速 56%"),
    ("S13", "ch4",
     "面对五米每秒阵风及视觉、测高强噪声扰动，系统均保持百分之百安全着陆，并验证了边缘端实时部署能力。",
     "5 m/s 阵风与强噪声下 100% 安全降落 · 验证 Jetson Orin Nano 边缘部署"),

    # Chapter 5: Closing (~6s)
    ("S14", "ch5",
     "全栈自研，数据闭环验证。感谢各位老师聆听，敬请批评指正！",
     "全栈自主研发 · 27 航次定量验证 — 感谢各位老师聆听，敬请批评指正！"),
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
    for ch in ("ch1", "ch2", "ch3", "ch4", "ch5"):
        print(f"  {ch}: {sum(x['duration'] for x in meta if x['chapter'] == ch):.2f}s")


if __name__ == "__main__":
    asyncio.run(synth_all())
