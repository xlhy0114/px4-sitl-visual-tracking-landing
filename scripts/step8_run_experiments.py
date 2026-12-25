#!/usr/bin/env python3
"""
Step 8: Automated Full Comparative & Robustness Experiment Matrix Runner for Topic 14
(Synced with Plan A Upgraded Architecture: 5.0m altitude, Circle R=2.2m UGV orbit,
coarse-to-fine bullseye refinement, monotonic Gazebo sim clock, full zombie cleanup).

Runs real closed-loop PX4 SITL + Gazebo Harmonic + ROS 2 flights across:
  - Group A: Vision Perception Comparison (YOLO11n+ByteTrack vs YOLOv8n+KCF on Static & 0.5 m/s Circle R=2.2m UGV)
  - Group B: Control Parameter Comparison (ParamGroup 1 Conservative No-FF vs ParamGroup 2 Tuned Vel-FF on 0.5 & 0.8 m/s Circle UGV)
  - Group C: Robustness Degradation Boundaries (3.0 m/s Steady Wind, 5.0 m/s Gust, Visual Noise sigma=25, Altimeter Noise sigma=0.35m)

Saves every run's 20Hz CSV log and summary JSON under ~/PX4_SITL_uav/results/runs/,
and incrementally updates ~/PX4_SITL_uav/results/experiment_all_runs.csv after every flight.
"""
import csv
import json
import subprocess
import time
from pathlib import Path


# Format: (cfg_id, tracker, param_group, ugv_mode, ugv_speed, ugv_radius, wind, img_noise, alt_noise, n_trials)
EXPERIMENTS = [
    # --- Group A: Vision Perception Comparison (ParamGroup 2) ---
    # Static platform (3 trials each)
    ("A1_static_yolo11_p2",  "yolo11_bytetrack", 2, "static", 0.0, 2.2, "none",    0.0,  0.0,  3),
    ("A2_static_yolov8_p2",  "yolov8_kcf",       2, "static", 0.0, 2.2, "none",    0.0,  0.0,  3),
    # Circular Moving UGV: R=2.2m, v=0.5 m/s (3 trials each)
    ("A3_mov05_yolo11_p2",   "yolo11_bytetrack", 2, "circle", 0.5, 2.2, "none",    0.0,  0.0,  3),
    ("A4_mov05_yolov8_p2",   "yolov8_kcf",       2, "circle", 0.5, 2.2, "none",    0.0,  0.0,  3),

    # --- Group B: Control Parameter Comparison (YOLO11n+ByteTrack, Circle R=2.2m) ---
    # Moving UGV 0.5 m/s with ParamGroup 1 (compared against A3 ParamGroup 2)
    ("B1_mov05_yolo11_p1",   "yolo11_bytetrack", 1, "circle", 0.5, 2.2, "none",    0.0,  0.0,  3),
    # Faster Moving UGV 0.8 m/s: ParamGroup 1 vs ParamGroup 2 (2 trials each)
    ("B2_mov08_yolo11_p1",   "yolo11_bytetrack", 1, "circle", 0.8, 2.2, "none",    0.0,  0.0,  2),
    ("B3_mov08_yolo11_p2",   "yolo11_bytetrack", 2, "circle", 0.8, 2.2, "none",    0.0,  0.0,  2),

    # --- Group C: Robustness Boundaries (YOLO11n+ByteTrack, ParamGroup 2, Circle R=2.2m @ 0.5 m/s) ---
    ("C1_wind_steady3",      "yolo11_bytetrack", 2, "circle", 0.5, 2.2, "steady3", 0.0,  0.0,  2),
    ("C2_wind_gust5",        "yolo11_bytetrack", 2, "circle", 0.5, 2.2, "gust5",   0.0,  0.0,  2),
    ("C3_visual_noise25",    "yolo11_bytetrack", 2, "circle", 0.5, 2.2, "none",    25.0, 0.0,  2),
    ("C4_alt_noise035",      "yolo11_bytetrack", 2, "circle", 0.5, 2.2, "none",    0.0,  0.35, 2),
]


def save_master_csv(all_summaries, master_csv: Path):
    if not all_summaries:
        return
    fieldnames = list(all_summaries[0].keys())
    with open(master_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_summaries)


def main():
    root = Path.home() / "PX4_SITL_uav"
    runner = root / "scripts" / "run_landing_mission.sh"
    cleaner = root / "scripts" / "cleanup_sim.sh"
    runs_dir = root / "results" / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    master_csv = root / "results" / "experiment_all_runs.csv"

    total_trials = sum(x[-1] for x in EXPERIMENTS)
    done_trials = 0
    all_summaries = []
    t_all = time.monotonic()

    print("==================================================================")
    print(f"  Step 8 Automated Experiment Suite (Plan A Circle R=2.2m, H=5.0m)")
    print(f"  Configs: {len(EXPERIMENTS)} | Total real flights: {total_trials}")
    print("==================================================================", flush=True)

    for cfg_id, tracker, pgroup, ugv_mode, ugv_spd, ugv_rad, wind, img_n, alt_n, n_trials in EXPERIMENTS:
        for t_idx in range(1, n_trials + 1):
            done_trials += 1
            exp_name = f"{cfg_id}_r{t_idx}"
            summary_file = runs_dir / f"{exp_name}_summary.json"

            # Seamless resume if a trial already completed cleanly
            if summary_file.exists():
                print(f"[{done_trials:02d}/{total_trials}] Resume skip (already exists): {exp_name}", flush=True)
                data = json.loads(summary_file.read_text(encoding="utf-8"))
                data["config_id"] = cfg_id
                data["trial"] = t_idx
                data["ugv_mode"] = ugv_mode
                data["ugv_radius_m"] = ugv_rad
                data["img_noise_std"] = img_n
                data["alt_noise_std"] = alt_n
                all_summaries.append(data)
                save_master_csv(all_summaries, master_csv)
                continue

            print(
                f"\n[{done_trials:02d}/{total_trials}] Running {exp_name} "
                f"(tracker={tracker}, p={pgroup}, ugv={ugv_mode}@{ugv_spd}m/s R={ugv_rad}m, "
                f"wind={wind}, imgN={img_n}, altN={alt_n}) ...",
                flush=True,
            )
            cmd = [
                "bash", str(runner),
                "--exp", exp_name,
                "--tracker", tracker,
                "--param-group", str(pgroup),
                "--ugv-mode", ugv_mode,
                "--ugv-speed", str(ugv_spd),
                "--ugv-radius", str(ugv_rad),
                "--wind", wind,
                "--img-noise", str(img_n),
                "--alt-noise", str(alt_n),
                "--track-dur", "10.0",
                "--max-sec", "65.0",   # Gazebo sim-time limit (allows landing + go-around, avoids wall timeout)
                "--gui", "0",
            ]
            t0 = time.monotonic()
            try:
                # 360s wall-clock safety net accommodates Intel D3D12 ~0.25-0.35 RTF without premature kills
                subprocess.run(cmd, timeout=360, check=False)
            except subprocess.TimeoutExpired:
                print(f"[WARN] Subprocess wall timeout (360s) for {exp_name}, invoking full cleanup_sim.sh...", flush=True)
                subprocess.run(["bash", str(cleaner)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            # Ensure zero zombie processes between trials
            subprocess.run(["bash", str(cleaner)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            dt = time.monotonic() - t0
            if summary_file.exists():
                data = json.loads(summary_file.read_text(encoding="utf-8"))
                data["config_id"] = cfg_id
                data["trial"] = t_idx
                data["ugv_mode"] = ugv_mode
                data["ugv_radius_m"] = ugv_rad
                data["img_noise_std"] = img_n
                data["alt_noise_std"] = alt_n
                all_summaries.append(data)
                save_master_csv(all_summaries, master_csv)
                print(
                    f"  -> DONE in {dt:.1f}s wall (sim={data['total_time_s']}s) | "
                    f"outcome={data['outcome']} success={data['success']} | "
                    f"track_RMSE={data['track_rmse_xy_m']}m | td_err={data['touchdown_err_xy_m']}m | "
                    f"rng_RMSE={data['ranging_rmse_xy_m']}m | lat={data['mean_ctrl_latency_ms']}ms | "
                    f"tilt_max={data['max_tilt_deg']}deg | go_around={data['go_around_count']}",
                    flush=True,
                )
            else:
                print(f"  -> [WARN] No summary JSON generated for {exp_name} ({dt:.1f}s wall)", flush=True)

            time.sleep(1.5)

    save_master_csv(all_summaries, master_csv)
    print(
        f"\n[OK] Step 8 Batch Complete! Exported {master_csv} "
        f"({len(all_summaries)}/{total_trials} runs, total {(time.monotonic()-t_all)/60:.1f} min)",
        flush=True,
    )


if __name__ == "__main__":
    main()
