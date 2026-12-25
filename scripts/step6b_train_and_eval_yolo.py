#!/usr/bin/env python3
"""
Step 6B: Autonomous Training & Quantitative Benchmark of YOLO11n vs. YOLOv8n
on the cleaned Gazebo multi-altitude/multi-lighting helipad dataset (RTX 3050 Ti 4GB).
Exports trained weights, CSV comparison table, and publication-ready comparison figure.
"""
import csv
import json
import os
import time
from pathlib import Path

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from ultralytics import YOLO


def benchmark_latency(model: YOLO, test_img_dir: Path, n_warmup: int = 20, n_runs: int = 100):
    imgs = sorted(list(test_img_dir.glob("*.jpg")))
    if not imgs:
        return 0.0, 0.0, 0.0
    sample = cv2.imread(str(imgs[0]))
    for _ in range(n_warmup):
        model.predict(sample, imgsz=640, device=0, verbose=False)
    torch.cuda.synchronize()
    times_ms = []
    for i in range(n_runs):
        im = cv2.imread(str(imgs[i % len(imgs)]))
        torch.cuda.synchronize()
        t0 = time.perf_counter()
        model.predict(im, imgsz=640, device=0, verbose=False)
        torch.cuda.synchronize()
        times_ms.append((time.perf_counter() - t0) * 1000.0)
    mean_ms = float(np.mean(times_ms))
    p95_ms = float(np.percentile(times_ms, 95))
    fps = 1000.0 / mean_ms if mean_ms > 0 else 0.0
    return mean_ms, p95_ms, fps


def main():
    root = Path.home() / "PX4_SITL_uav"
    data_yaml = root / "dataset" / "helipad_v1" / "data.yaml"
    test_img_dir = root / "dataset" / "helipad_v1" / "images" / "test"
    runs_dir = root / "runs" / "detect"
    results_dir = root / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    models_spec = [
        ("YOLO11n", "yolo11n.pt", "yolo11n_helipad"),
        ("YOLOv8n", "yolov8n.pt", "yolov8n_helipad"),
    ]

    summary_rows = []
    history_dfs = {}

    for label, weights_init, run_name in models_spec:
        print(f"\n==================== Training {label} ({weights_init}) ====================")
        torch.cuda.empty_cache()
        model = YOLO(weights_init)
        model.train(
            data=str(data_yaml),
            epochs=45,
            imgsz=640,
            batch=12,          # 4GB VRAM safe
            workers=4,
            device=0,
            amp=True,
            patience=15,
            seed=42,
            project=str(runs_dir),
            name=run_name,
            exist_ok=True,
            degrees=15.0,
            scale=0.35,
            hsv_v=0.35,
            mosaic=0.8,
            verbose=True,
        )

        best_pt = runs_dir / run_name / "weights" / "best.pt"
        best_model = YOLO(str(best_pt))

        print(f"\n--- Evaluating {label} on held-out TEST set ---")
        metrics = best_model.val(
            data=str(data_yaml),
            split="test",
            imgsz=640,
            batch=12,
            device=0,
            verbose=False,
        )

        mean_ms, p95_ms, fps = benchmark_latency(best_model, test_img_dir)
        size_mb = best_pt.stat().st_size / (1024.0 * 1024.0)
        n_params_m = sum(p.numel() for p in best_model.model.parameters()) / 1e6

        row = {
            "model": label,
            "weights_path": str(best_pt),
            "params_M": round(n_params_m, 3),
            "size_MB": round(size_mb, 2),
            "precision": round(float(metrics.box.mp), 4),
            "recall": round(float(metrics.box.mr), 4),
            "mAP50": round(float(metrics.box.map50), 4),
            "mAP50_95": round(float(metrics.box.map), 4),
            "infer_mean_ms": round(mean_ms, 2),
            "infer_p95_ms": round(p95_ms, 2),
            "fps": round(fps, 1),
        }
        summary_rows.append(row)

        res_csv = runs_dir / run_name / "results.csv"
        if res_csv.exists():
            df = pd.read_csv(res_csv)
            df.columns = [c.strip() for c in df.columns]
            history_dfs[label] = df

    # Save CSV summary
    csv_path = results_dir / "yolo_model_comparison.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        writer.writeheader()
        writer.writerows(summary_rows)

    # Generate comparison figure
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5), dpi=160)
    colors = {"YOLO11n": "#1f77b4", "YOLOv8n": "#ff7f0e"}

    for label, df in history_dfs.items():
        ep = df["epoch"].to_numpy()
        axes[0].plot(ep, df["train/box_loss"].to_numpy(), label=f"{label} Train Box", color=colors[label], linewidth=2)
        axes[0].plot(ep, df["val/box_loss"].to_numpy(), label=f"{label} Val Box", color=colors[label], linestyle="--", alpha=0.8)
        axes[1].plot(ep, df["metrics/mAP50(B)"].to_numpy(), label=f"{label} mAP@0.5", color=colors[label], linewidth=2)
        axes[1].plot(ep, df["metrics/mAP50-95(B)"].to_numpy(), label=f"{label} mAP@0.5:0.95", color=colors[label], linestyle="--", alpha=0.85)

    axes[0].set_title("Box Regression Loss")
    axes[0].set_xlabel("Epoch")
    axes[0].set_ylabel("Loss")
    axes[0].grid(True, alpha=0.3)
    axes[0].legend(fontsize=8)

    axes[1].set_title("Validation mAP Curves")
    axes[1].set_xlabel("Epoch")
    axes[1].set_ylabel("mAP")
    axes[1].set_ylim(0.0, 1.05)
    axes[1].grid(True, alpha=0.3)
    axes[1].legend(fontsize=8)

    # Bar comparison on test set
    metric_names = ["mAP@0.5", "mAP@0.5:0.95", "Precision", "Recall"]
    x = np.arange(len(metric_names))
    w = 0.34
    for idx, row in enumerate(summary_rows):
        vals = [row["mAP50"], row["mAP50_95"], row["precision"], row["recall"]]
        bars = axes[2].bar(x + (idx - 0.5) * w, vals, w, label=f"{row['model']} ({row['infer_mean_ms']:.1f} ms)", color=colors[row["model"]])
        for b in bars:
            h = b.get_height()
            axes[2].text(b.get_x() + b.get_width() / 2, h + 0.012, f"{h:.3f}", ha="center", va="bottom", fontsize=7.5)
    axes[2].set_title("Held-Out Test Set Metrics (RTX 3050 Ti)")
    axes[2].set_xticks(x)
    axes[2].set_xticklabels(metric_names, fontsize=9)
    axes[2].set_ylim(0.0, 1.12)
    axes[2].grid(True, axis="y", alpha=0.3)
    axes[2].legend(fontsize=8)

    plt.tight_layout()
    fig_path = results_dir / "fig_yolo_training_comparison.png"
    plt.savefig(fig_path)
    plt.close(fig)

    print("\n==================== Step 6B YOLO 训练与测试集对比验收 ====================")
    for r in summary_rows:
        print(
            f"{r['model']:8s} | Params={r['params_M']:.2f}M | Size={r['size_MB']:.2f}MB | "
            f"P={r['precision']:.4f} R={r['recall']:.4f} mAP50={r['mAP50']:.4f} mAP50-95={r['mAP50_95']:.4f} | "
            f"Infer={r['infer_mean_ms']:.2f}ms (p95={r['infer_p95_ms']:.2f}ms, {r['fps']:.1f} FPS)"
        )
    print(f"CSV 表格保存至 : {csv_path}")
    print(f"对比曲线图保存至: {fig_path}")
    print("===========================================================================")


if __name__ == "__main__":
    main()
