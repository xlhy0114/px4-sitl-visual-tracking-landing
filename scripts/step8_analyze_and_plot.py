#!/usr/bin/env python3
"""
Step 8 Analysis, Publication-Ready Figure Generator & Windows Report Exporter
(Synced with Plan A: H=5.0m, Circle R=2.2m moving UGV, coarse-to-fine bullseye landing).

Reads ~/PX4_SITL_uav/results/experiment_all_runs.csv and individual 20Hz run CSVs,
computes grouped statistics (mean +/- std, Landing Success Rate SR%), exports
Chapter 4 summary CSV & Markdown tables, generates 5 high-DPI (240 DPI) report figures
(including polished YOLO comparison chart), and copies all deliverables to the
Windows report directory.
"""
import csv
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["font.size"] = 10


def agg_group(df: pd.DataFrame, cfg_ids, labels_map):
    rows = []
    for cid in cfg_ids:
        sub = df[df["config_id"] == cid]
        if sub.empty:
            continue
        sr = 100.0 * sub["success"].astype(float).mean()
        rows.append({
            "config_id": cid,
            "scenario": labels_map.get(cid, cid),
            "trials": len(sub),
            "SR_pct": round(sr, 1),
            "track_rmse_m": round(sub["track_rmse_xy_m"].astype(float).mean(), 4),
            "track_rmse_std": round(sub["track_rmse_xy_m"].astype(float).std(ddof=0), 4),
            "track_mae_m": round(sub["track_mae_xy_m"].astype(float).mean(), 4),
            "touchdown_err_m": round(sub["touchdown_err_xy_m"].astype(float).mean(), 4),
            "ranging_rmse_m": round(sub["ranging_rmse_xy_m"].astype(float).mean(), 4),
            "infer_ms": round(sub["mean_infer_ms"].astype(float).mean(), 2),
            "ctrl_latency_ms": round(sub["mean_ctrl_latency_ms"].astype(float).mean(), 2),
            "p95_latency_ms": round(sub["p95_ctrl_latency_ms"].astype(float).mean(), 2),
            "max_tilt_deg": round(sub["max_tilt_deg"].astype(float).mean(), 2),
            "att_overshoot_pct": round(sub["attitude_overshoot_pct"].astype(float).mean(), 1),
            "valid_ratio_pct": round(100.0 * sub["target_valid_ratio"].astype(float).mean(), 2),
            "go_arounds": int(sub["go_around_count"].astype(int).sum()),
            "avg_sim_time_s": round(sub["total_time_s"].astype(float).mean(), 2),
        })
    return pd.DataFrame(rows)


def pick_best_run_csv(df_all: pd.DataFrame, runs_dir: Path, cfg_id: str):
    sub = df_all[df_all["config_id"] == cfg_id].copy()
    if not sub.empty:
        succ = sub[sub["success"].astype(bool)]
        pool = succ if not succ.empty else sub
        best_row = pool.sort_values("touchdown_err_xy_m").iloc[0]
        p = runs_dir / f"{best_row['exp_name']}.csv"
        if p.exists():
            return p, best_row
    cands = sorted(runs_dir.glob(f"{cfg_id}_r*.csv"))
    return (cands[0], None) if cands else (None, None)


def polish_yolo_figure(root: Path, out_path: Path):
    """Regenerate fig_yolo_training_comparison.png with clean non-overlapping legend."""
    csv_path = root / "results" / "yolo_model_comparison.csv"
    runs_dir = root / "runs" / "detect"
    if not csv_path.exists():
        return
    with open(csv_path, encoding="utf-8") as f:
        summary_rows = list(csv.DictReader(f))

    history_dfs = {}
    for label, run_name in [("YOLO11n", "yolo11n_helipad"), ("YOLOv8n", "yolov8n_helipad")]:
        p = runs_dir / run_name / "results.csv"
        if p.exists():
            d = pd.read_csv(p)
            d.columns = [c.strip() for c in d.columns]
            history_dfs[label] = d

    fig, axes = plt.subplots(1, 3, figsize=(15, 4.7), dpi=240)
    colors = {"YOLO11n": "#1f77b4", "YOLOv8n": "#ff7f0e"}

    for label, d in history_dfs.items():
        ep = d["epoch"].to_numpy()
        axes[0].plot(ep, d["train/box_loss"].to_numpy(), label=f"{label} Train Box", color=colors[label], linewidth=2)
        axes[0].plot(ep, d["val/box_loss"].to_numpy(), label=f"{label} Val Box", color=colors[label], linestyle="--", alpha=0.85)
        axes[1].plot(ep, d["metrics/mAP50(B)"].to_numpy(), label=f"{label} mAP@0.5", color=colors[label], linewidth=2)
        axes[1].plot(ep, d["metrics/mAP50-95(B)"].to_numpy(), label=f"{label} mAP@0.5:0.95", color=colors[label], linestyle="--", alpha=0.85)

    axes[0].set_title("Box Regression Loss")
    axes[0].set_xlabel("Epoch")
    axes[0].set_ylabel("Loss")
    axes[0].grid(True, alpha=0.3)
    axes[0].legend(fontsize=8)

    axes[1].set_title("Validation mAP Curves")
    axes[1].set_xlabel("Epoch")
    axes[1].set_ylabel("mAP")
    axes[1].set_ylim(0.0, 1.06)
    axes[1].grid(True, alpha=0.3)
    axes[1].legend(fontsize=8, loc="lower right")

    metric_names = ["mAP@0.5", "mAP@0.5:0.95", "Precision", "Recall"]
    x = np.arange(len(metric_names))
    w = 0.34
    for idx, r in enumerate(summary_rows):
        vals = [float(r["mAP50"]), float(r["mAP50_95"]), float(r["precision"]), float(r["recall"])]
        bars = axes[2].bar(
            x + (idx - 0.5) * w, vals, w,
            label=f"{r['model']} ({float(r['infer_mean_ms']):.1f} ms, {float(r['size_MB']):.1f} MB)",
            color=colors[r["model"]],
        )
        for b in bars:
            h = b.get_height()
            axes[2].text(b.get_x() + b.get_width() / 2, h + 0.015, f"{h:.3f}", ha="center", va="bottom", fontsize=8)
    axes[2].set_title("Held-Out Test Set Metrics (RTX 3050 Ti)")
    axes[2].set_xticks(x)
    axes[2].set_xticklabels(metric_names, fontsize=9)
    axes[2].set_ylim(0.0, 1.24)
    axes[2].grid(True, axis="y", alpha=0.3)
    axes[2].legend(fontsize=8, loc="upper right")

    plt.tight_layout()
    plt.savefig(out_path)
    plt.close(fig)


def plot_fig1_trajectory_and_fsm(df_all: pd.DataFrame, runs_dir: Path, out_path: Path):
    csv_path, best_row = pick_best_run_csv(df_all, runs_dir, "A3_mov05_yolo11_p2")
    if csv_path is None:
        return
    df = pd.read_csv(csv_path)
    td_err = float(df["true_err_xy"].iloc[-1])

    fig = plt.figure(figsize=(15.5, 4.9), dpi=240)

    # Subplot 1: 3D Trajectory (UAV vs Circular R=2.2m Moving UGV)
    ax1 = fig.add_subplot(1, 3, 1, projection="3d")
    ax1.plot(df["uav_gt_e"].to_numpy(), df["uav_gt_n"].to_numpy(), df["uav_gt_alt"].to_numpy(),
             color="#1f77b4", linewidth=2.1, label="UAV 3D Path")
    ax1.plot(df["ugv_gt_e"].to_numpy(), df["ugv_gt_n"].to_numpy(), np.full(len(df), 0.24),
             color="#d62728", linestyle="--", linewidth=2.0, label="UGV Circle (R=2.2m, 0.5m/s)")
    ax1.scatter([df["uav_gt_e"].iloc[0]], [df["uav_gt_n"].iloc[0]], [df["uav_gt_alt"].iloc[0]],
                c="green", s=45, label="Takeoff (0,0)")
    ax1.scatter([df["uav_gt_e"].iloc[-1]], [df["uav_gt_n"].iloc[-1]], [df["uav_gt_alt"].iloc[-1]],
                c="black", marker="*", s=100, label=f"Touchdown (err={td_err:.2f}m)")
    ax1.set_title("3D Tracking & Autonomous Landing (H=5.0m)")
    ax1.set_xlabel("East (m)")
    ax1.set_ylabel("North (m)")
    ax1.set_zlabel("Altitude (m)")
    ax1.legend(fontsize=7.5, loc="upper left")

    # Subplot 2: Altitude & Horizontal Error over Gazebo Sim Time with FSM shading
    ax2 = fig.add_subplot(1, 3, 2)
    t = df["time_s"].to_numpy()
    alt = df["uav_gt_alt"].to_numpy()
    err = df["true_err_xy"].to_numpy()

    state_colors = {
        "TAKEOFF_HOVER": "#e8f4f8",
        "SEARCH_ACQUIRE": "#fff3cd",
        "TRACK_ALTITUDE": "#d4edda",
        "FUNNEL_DESCEND": "#d1ecf1",
        "TOUCHDOWN_DISARM": "#f8d7da",
    }
    states = df["state"].tolist()
    seg_start = 0
    for i in range(1, len(states) + 1):
        if i == len(states) or states[i] != states[seg_start]:
            st = states[seg_start]
            ax2.axvspan(t[seg_start], t[i - 1], color=state_colors.get(st, "#eeeeee"), alpha=0.55)
            seg_start = i

    ax2.plot(t, alt, color="#1f77b4", linewidth=2.0, label="UAV Altitude (m)")
    ax2.plot(t, err, color="#d62728", linewidth=1.9, label="Horizontal Error XY (m)")
    ax2.axhline(0.45, color="gray", linestyle=":", linewidth=1.2, label="Success Radius (0.45 m)")
    ax2.set_title("5-State FSM: Altitude & Tracking Error")
    ax2.set_xlabel("Simulation Time (s)")
    ax2.set_ylabel("Meters (m)")
    ax2.grid(True, alpha=0.3)
    ax2.legend(fontsize=8, loc="upper right")

    # Subplot 3: Visual 3D Ranging vs Ground Truth (both dN & dE)
    ax3 = fig.add_subplot(1, 3, 3)
    vis_mask = df["vis_valid"] == 1
    ax3.plot(t, df["true_de"].to_numpy(), color="#2ca02c", linewidth=2.0, label="GT dE (m)")
    ax3.plot(t[vis_mask], df.loc[vis_mask, "vis_de"].to_numpy(), color="#ff7f0e",
             linestyle="--", linewidth=1.6, label="Vision Est. dE (m)")
    ax3.plot(t, df["true_dn"].to_numpy(), color="#1f77b4", linewidth=1.6, alpha=0.75, label="GT dN (m)")
    ax3.plot(t[vis_mask], df.loc[vis_mask, "vis_dn"].to_numpy(), color="#9467bd",
             linestyle=":", linewidth=1.6, label="Vision Est. dN (m)")
    ax3.set_title("Tilt-Compensated Coarse-to-Fine Ranging")
    ax3.set_xlabel("Simulation Time (s)")
    ax3.set_ylabel("Relative Position (m)")
    ax3.grid(True, alpha=0.3)
    ax3.legend(fontsize=7.5, loc="upper right")

    plt.tight_layout()
    plt.savefig(out_path)
    plt.close(fig)


def plot_fig2_vision_comparison(df_vis: pd.DataFrame, out_path: Path):
    if df_vis.empty:
        return
    fig, axes = plt.subplots(1, 3, figsize=(15.0, 4.6), dpi=240)
    labels = df_vis["scenario"].tolist()
    x = np.arange(len(labels))
    colors = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728"]

    w = 0.35
    b1 = axes[0].bar(x - w / 2, df_vis["track_rmse_m"].to_numpy(), w, label="Tracking RMSE (m)", color="#1f77b4")
    b2 = axes[0].bar(x + w / 2, df_vis["touchdown_err_m"].to_numpy(), w, label="Touchdown Error (m)", color="#ff7f0e")
    ymax0 = max(0.6, float(max(df_vis["track_rmse_m"].max(), df_vis["touchdown_err_m"].max())) * 1.25)
    axes[0].set_ylim(0, ymax0)
    for b in list(b1) + list(b2):
        h = b.get_height()
        axes[0].text(b.get_x() + b.get_width() / 2, h + ymax0 * 0.02, f"{h:.2f}", ha="center", va="bottom", fontsize=7.5)
    axes[0].set_title("Tracking RMSE & Touchdown Accuracy")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(labels, rotation=15, ha="right", fontsize=8)
    axes[0].set_ylabel("Error (m)")
    axes[0].grid(True, axis="y", alpha=0.3)
    axes[0].legend(fontsize=8)

    b3 = axes[1].bar(x - w / 2, df_vis["infer_ms"].to_numpy(), w, label="Vision Infer (ms)", color="#2ca02c")
    b4 = axes[1].bar(x + w / 2, df_vis["ctrl_latency_ms"].to_numpy(), w, label="E2E Ctrl Latency (ms)", color="#9467bd")
    ymax1 = max(50.0, float(max(df_vis["infer_ms"].max(), df_vis["ctrl_latency_ms"].max())) * 1.25)
    axes[1].set_ylim(0, ymax1)
    for b in list(b3) + list(b4):
        h = b.get_height()
        axes[1].text(b.get_x() + b.get_width() / 2, h + ymax1 * 0.02, f"{h:.1f}", ha="center", va="bottom", fontsize=7.5)
    axes[1].set_title("Vision & End-to-End Control Latency")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(labels, rotation=15, ha="right", fontsize=8)
    axes[1].set_ylabel("Latency (ms)")
    axes[1].grid(True, axis="y", alpha=0.3)
    axes[1].legend(fontsize=8)

    bars = axes[2].bar(x, df_vis["SR_pct"].to_numpy(), width=0.5, color=colors[:len(x)])
    for b, tilt in zip(bars, df_vis["max_tilt_deg"].to_numpy()):
        h = b.get_height()
        axes[2].text(b.get_x() + b.get_width() / 2, h + 2.5, f"{h:.0f}%\n({tilt:.1f} deg)", ha="center", va="bottom", fontsize=8)
    axes[2].set_title("Landing Success Rate (%) & Peak Tilt")
    axes[2].set_xticks(x)
    axes[2].set_xticklabels(labels, rotation=15, ha="right", fontsize=8)
    axes[2].set_ylabel("Success Rate (%)")
    axes[2].set_ylim(0, 126)
    axes[2].grid(True, axis="y", alpha=0.3)

    plt.tight_layout()
    plt.savefig(out_path)
    plt.close(fig)


def plot_fig3_control_comparison(df_ctrl: pd.DataFrame, df_all: pd.DataFrame, runs_dir: Path, out_path: Path):
    if df_ctrl.empty:
        return
    fig, axes = plt.subplots(1, 3, figsize=(15.2, 4.6), dpi=240)

    # Panel 1: Time-series XY tracking error comparison (ParamGroup 1 vs ParamGroup 2 on Circle R=2.2m 0.5 m/s)
    p1_csv, _ = pick_best_run_csv(df_all, runs_dir, "B1_mov05_yolo11_p1")
    p2_csv, _ = pick_best_run_csv(df_all, runs_dir, "A3_mov05_yolo11_p2")
    if p1_csv is not None:
        d1 = pd.read_csv(p1_csv)
        tr1 = d1[d1["state"].isin(["TRACK_ALTITUDE", "FUNNEL_DESCEND", "TOUCHDOWN_DISARM"])]
        if not tr1.empty:
            t1 = tr1["time_s"].to_numpy() - tr1["time_s"].iloc[0]
            axes[0].plot(t1, tr1["true_err_xy"].to_numpy(), color="#d62728", linewidth=1.8, label="Group 1: No-FF PID")
    if p2_csv is not None:
        d2 = pd.read_csv(p2_csv)
        tr2 = d2[d2["state"].isin(["TRACK_ALTITUDE", "FUNNEL_DESCEND", "TOUCHDOWN_DISARM"])]
        if not tr2.empty:
            t2 = tr2["time_s"].to_numpy() - tr2["time_s"].iloc[0]
            axes[0].plot(t2, tr2["true_err_xy"].to_numpy(), color="#1f77b4", linewidth=2.0, label="Group 2: Vel-FF PID")
    axes[0].axhline(0.45, color="gray", linestyle=":", linewidth=1.1, label="Pad Radius (0.45 m)")
    axes[0].set_title("Dynamic Tracking Error (Circle R=2.2m, 0.5m/s)")
    axes[0].set_xlabel("Sim Time Since Lock (s)")
    axes[0].set_ylabel("Horizontal Error XY (m)")
    axes[0].grid(True, alpha=0.3)
    axes[0].legend(fontsize=8)

    labels = df_ctrl["scenario"].tolist()
    x = np.arange(len(labels))
    w = 0.35
    b1 = axes[1].bar(x - w / 2, df_ctrl["track_rmse_m"].to_numpy(), w, label="Tracking RMSE (m)", color="#1f77b4")
    b2 = axes[1].bar(x + w / 2, df_ctrl["touchdown_err_m"].to_numpy(), w, label="Touchdown Error (m)", color="#ff7f0e")
    ymax1 = max(0.8, float(max(df_ctrl["track_rmse_m"].max(), df_ctrl["touchdown_err_m"].max())) * 1.25)
    axes[1].set_ylim(0, ymax1)
    for b in list(b1) + list(b2):
        h = b.get_height()
        axes[1].text(b.get_x() + b.get_width() / 2, h + ymax1 * 0.02, f"{h:.2f}", ha="center", va="bottom", fontsize=7.5)
    axes[1].set_title("Control Param Groups: Tracking & Landing")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(labels, rotation=15, ha="right", fontsize=8)
    axes[1].set_ylabel("Error (m)")
    axes[1].grid(True, axis="y", alpha=0.3)
    axes[1].legend(fontsize=8)

    b3 = axes[2].bar(x, df_ctrl["max_tilt_deg"].to_numpy(), width=0.5,
                     color=["#e377c2", "#1f77b4", "#d62728", "#2ca02c"][:len(x)])
    ymax2 = max(22.0, float(df_ctrl["max_tilt_deg"].max()) * 1.32)
    axes[2].set_ylim(0, ymax2)
    for b, sr in zip(b3, df_ctrl["SR_pct"].to_numpy()):
        h = b.get_height()
        axes[2].text(b.get_x() + b.get_width() / 2, h + ymax2 * 0.025, f"{h:.1f} deg\nSR={sr:.0f}%",
                     ha="center", va="bottom", fontsize=8)
    axes[2].set_title("Peak Attitude Tilt & Landing SR")
    axes[2].set_xticks(x)
    axes[2].set_xticklabels(labels, rotation=15, ha="right", fontsize=8)
    axes[2].set_ylabel("Peak Tilt Angle (deg)")
    axes[2].grid(True, axis="y", alpha=0.3)

    plt.tight_layout()
    plt.savefig(out_path)
    plt.close(fig)


def plot_fig4_robustness(df_rob: pd.DataFrame, out_path: Path):
    if df_rob.empty:
        return
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 4.7), dpi=240)
    labels = df_rob["scenario"].tolist()
    x = np.arange(len(labels))
    w = 0.35

    b1 = axes[0].bar(x - w / 2, df_rob["track_rmse_m"].to_numpy(), w, label="Tracking RMSE (m)", color="#1f77b4")
    b2 = axes[0].bar(x + w / 2, df_rob["touchdown_err_m"].to_numpy(), w, label="Touchdown Error (m)", color="#ff7f0e")
    ymax0 = max(0.8, float(max(df_rob["track_rmse_m"].max(), df_rob["touchdown_err_m"].max())) * 1.28)
    axes[0].set_ylim(0, ymax0)
    for b in list(b1) + list(b2):
        h = b.get_height()
        axes[0].text(b.get_x() + b.get_width() / 2, h + ymax0 * 0.02, f"{h:.2f}", ha="center", va="bottom", fontsize=7.5)
    axes[0].axhline(0.45, color="red", linestyle="--", linewidth=1.2, label="Success Limit (0.45 m)")
    axes[0].set_title("Wind & Sensor Noise Degradation (Circle 0.5 m/s)")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(labels, rotation=16, ha="right", fontsize=8.5)
    axes[0].set_ylabel("Error (m)")
    axes[0].grid(True, axis="y", alpha=0.3)
    axes[0].legend(fontsize=8)

    b3 = axes[1].bar(x - w / 2, df_rob["max_tilt_deg"].to_numpy(), w, label="Peak Tilt (deg)", color="#9467bd")
    ax1_r = axes[1].twinx()
    ax1_r.plot(x, df_rob["SR_pct"].to_numpy(), color="#2ca02c", marker="o", linewidth=2.2, markersize=7, label="Landing SR (%)")
    ax1_r.set_ylabel("Landing Success Rate (%)", color="#2ca02c")
    ax1_r.set_ylim(0, 122)
    ymax1 = max(25.0, float(df_rob["max_tilt_deg"].max()) * 1.30)
    axes[1].set_ylim(0, ymax1)
    for b in b3:
        h = b.get_height()
        axes[1].text(b.get_x() + b.get_width() / 2, h + ymax1 * 0.02, f"{h:.1f}", ha="center", va="bottom", fontsize=7.5)
    axes[1].set_title("Attitude Stress & Landing Success Rate Boundary")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(labels, rotation=16, ha="right", fontsize=8.5)
    axes[1].set_ylabel("Peak Tilt Angle (deg)")
    axes[1].grid(True, axis="y", alpha=0.3)

    lines1, labels1 = axes[1].get_legend_handles_labels()
    lines2, labels2 = ax1_r.get_legend_handles_labels()
    axes[1].legend(lines1 + lines2, labels1 + labels2, fontsize=8, loc="upper left")

    plt.tight_layout()
    plt.savefig(out_path)
    plt.close(fig)


def df_to_md(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = [
        "| " + " | ".join(cols) + " |",
        "| " + " | ".join([":---:" for _ in cols]) + " |",
    ]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(str(r[c]) for c in cols) + " |")
    return "\n".join(lines)


def main():
    root = Path.home() / "PX4_SITL_uav"
    res_dir = root / "results"
    runs_dir = res_dir / "runs"
    master_csv = res_dir / "experiment_all_runs.csv"
    if not master_csv.exists():
        print(f"[ERROR] Missing {master_csv}")
        return

    df = pd.read_csv(master_csv)

    labels_map = {
        "A1_static_yolo11_p2": "Static: YOLO11n+BT",
        "A2_static_yolov8_p2": "Static: YOLOv8n+KCF",
        "A3_mov05_yolo11_p2":  "Circle 0.5: YOLO11n+BT",
        "A4_mov05_yolov8_p2":  "Circle 0.5: YOLOv8n+KCF",
        "B1_mov05_yolo11_p1":  "Circle 0.5: Group1 (No-FF)",
        "B2_mov08_yolo11_p1":  "Circle 0.8: Group1 (No-FF)",
        "B3_mov08_yolo11_p2":  "Circle 0.8: Group2 (Vel-FF)",
        "C1_wind_steady3":     "Crosswind 3.0 m/s",
        "C2_wind_gust5":       "Gust Wind 5.0 m/s",
        "C3_visual_noise25":   "Visual Noise (s=25)",
        "C4_alt_noise035":     "Alt Noise (s=0.35m)",
    }

    df_vis = agg_group(df, ["A1_static_yolo11_p2", "A2_static_yolov8_p2", "A3_mov05_yolo11_p2", "A4_mov05_yolov8_p2"], labels_map)

    ctrl_map = dict(labels_map)
    ctrl_map["A3_mov05_yolo11_p2"] = "Circle 0.5: Group2 (Vel-FF)"
    df_ctrl = agg_group(df, ["B1_mov05_yolo11_p1", "A3_mov05_yolo11_p2", "B2_mov08_yolo11_p1", "B3_mov08_yolo11_p2"], ctrl_map)

    rob_map = dict(labels_map)
    rob_map["A3_mov05_yolo11_p2"] = "Nominal (No Wind/Noise)"
    df_rob = agg_group(df, ["A3_mov05_yolo11_p2", "C1_wind_steady3", "C2_wind_gust5", "C3_visual_noise25", "C4_alt_noise035"], rob_map)

    df_vis.to_csv(res_dir / "table1_vision_comparison.csv", index=False)
    df_ctrl.to_csv(res_dir / "table2_control_comparison.csv", index=False)
    df_rob.to_csv(res_dir / "table3_robustness_boundaries.csv", index=False)

    # Polish YOLO benchmark figure + generate all 4 Step 8 figures
    polish_yolo_figure(root, res_dir / "fig_yolo_training_comparison.png")
    plot_fig1_trajectory_and_fsm(df, runs_dir, res_dir / "fig1_3d_trajectory_and_fsm.png")
    plot_fig2_vision_comparison(df_vis, res_dir / "fig2_vision_scheme_comparison.png")
    plot_fig3_control_comparison(df_ctrl, df, runs_dir, res_dir / "fig3_control_param_comparison.png")
    plot_fig4_robustness(df_rob, res_dir / "fig4_robustness_degradation.png")

    # Export ready-to-paste Markdown summary tables for Chapter 4
    md_text = (
        "# 第 4 章 仿真定量对照与鲁棒性实验汇总表\n\n"
        "> 实验工况基准：起飞/跟踪高度 5.0 m，圆形移动平台半径 R = 2.2 m（静态工况 v = 0.0 m/s），"
        "低空粗-精双尺度靶心定位 + Gazebo 单调仿真时钟 + 末端恒加速度前馈。\n\n"
        "## 表 4-1 双视觉感知方案对比（YOLO11n+ByteTrack vs. YOLOv8n+KCF，参数组 2）\n\n"
        + df_to_md(df_vis)
        + "\n\n## 表 4-2 双控制参数组对比（参数组 1 保守无前馈 PID vs. 参数组 2 优选速度前馈 PID）\n\n"
        + df_to_md(df_ctrl)
        + "\n\n## 表 4-3 风扰与视觉/测高噪声鲁棒性退化边界（Circle R=2.2m, 0.5 m/s）\n\n"
        + df_to_md(df_rob)
        + "\n"
    )
    (res_dir / "chapter4_tables.md").write_text(md_text, encoding="utf-8")

    # Export all tables & figures to Windows report directory
    win_base = Path("/mnt/c/aaa基于 PX4 SITL 的无人机视觉目标跟踪与自主降落仿真")
    if win_base.exists():
        win_out = win_base / "实验数据与图表"
        win_out.mkdir(parents=True, exist_ok=True)
        export_files = [
            res_dir / "yolo_model_comparison.csv",
            res_dir / "experiment_all_runs.csv",
            res_dir / "table1_vision_comparison.csv",
            res_dir / "table2_control_comparison.csv",
            res_dir / "table3_robustness_boundaries.csv",
            res_dir / "chapter4_tables.md",
            res_dir / "fig_yolo_training_comparison.png",
            res_dir / "fig1_3d_trajectory_and_fsm.png",
            res_dir / "fig2_vision_scheme_comparison.png",
            res_dir / "fig3_control_param_comparison.png",
            res_dir / "fig4_robustness_degradation.png",
            root / "dataset" / "helipad_v1" / "label_check_grid.png",
            root / "dataset" / "helipad_v1" / "cleaning_report.json",
        ]
        copied = 0
        for src in export_files:
            if src.exists():
                shutil.copy2(src, win_out / src.name)
                copied += 1
        print(f"[OK] Exported {copied} files to Windows report dir: {win_out}")

    print("\n=== Table 1: Vision Perception Schemes ===")
    print(df_vis.to_string(index=False))
    print("\n=== Table 2: Control Parameter Groups ===")
    print(df_ctrl.to_string(index=False))
    print("\n=== Table 3: Robustness Boundaries ===")
    print(df_rob.to_string(index=False))
    print(f"\n[OK] All CSV/MD tables and 5 report figures saved in {res_dir}")


if __name__ == "__main__":
    main()
