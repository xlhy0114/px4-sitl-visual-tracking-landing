#!/usr/bin/env python3
"""
Step 6A: Automated Multi-Altitude / Multi-Lighting Gazebo Dataset Collection & Cleaning Pipeline.
Collects real Gazebo Harmonic downward camera images across altitudes (0.75m - 10.5m),
attitudes (roll/pitch +/-14 deg, yaw 0-360 deg), 4 lighting presets, plus hard negatives,
computes exact 3D-to-2D pinhole projected YOLO labels, applies data cleaning filters,
and exports train/val/test splits + cleaning report + visual label-check montage.
"""
import json
import math
import os
import random
import shutil
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge


IMG_W, IMG_H = 640, 480
HFOV = 1.04719755  # 60 deg
FX = IMG_W / (2.0 * math.tan(HFOV / 2.0))
FY = FX
CX = IMG_W / 2.0
CY = IMG_H / 2.0

# 1.0m x 1.0m helipad top deck at z = 0.24m centered at (0, 0)
PAD_HALF = 0.50
PAD_Z = 0.24
PAD_CORNERS_WORLD = np.array([
    [-PAD_HALF, -PAD_HALF, PAD_Z],
    [+PAD_HALF, -PAD_HALF, PAD_Z],
    [+PAD_HALF, +PAD_HALF, PAD_Z],
    [-PAD_HALF, +PAD_HALF, PAD_Z],
    [0.0, -PAD_HALF, PAD_Z],
    [0.0, +PAD_HALF, PAD_Z],
    [-PAD_HALF, 0.0, PAD_Z],
    [+PAD_HALF, 0.0, PAD_Z],
], dtype=np.float64)


def euler_to_quat(roll: float, pitch: float, yaw: float):
    cr, sr = math.cos(roll * 0.5), math.sin(roll * 0.5)
    cp, sp = math.cos(pitch * 0.5), math.sin(pitch * 0.5)
    cy, sy = math.cos(yaw * 0.5), math.sin(yaw * 0.5)
    w = cr * cp * cy + sr * sp * sy
    x = sr * cp * cy - cr * sp * sy
    y = cr * sp * cy + sr * cp * sy
    z = cr * cp * sy - sr * sp * cy
    return x, y, z, w


def euler_to_rotmat(roll: float, pitch: float, yaw: float) -> np.ndarray:
    cr, sr = math.cos(roll), math.sin(roll)
    cp, sp = math.cos(pitch), math.sin(pitch)
    cy, sy = math.cos(yaw), math.sin(yaw)
    Rx = np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
    Ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
    Rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


def project_helipad_bbox(cam_pos, cam_rpy):
    """Project 3D helipad deck into 2D camera image; returns (x1, y1, x2, y2, visible_ratio) or None."""
    t_c = np.array(cam_pos, dtype=np.float64)
    R_wc = euler_to_rotmat(*cam_rpy)
    pts_cam = (R_wc.T @ (PAD_CORNERS_WORLD - t_c).T).T  # (N, 3) in camera link frame (+X optical, +Y left, +Z up)

    if np.any(pts_cam[:, 0] <= 0.12):
        return None

    z_opt = pts_cam[:, 0]
    x_opt = -pts_cam[:, 1]
    y_opt = -pts_cam[:, 2]

    us = CX + FX * (x_opt / z_opt)
    vs = CY + FY * (y_opt / z_opt)

    raw_x1, raw_x2 = float(np.min(us)), float(np.max(us))
    raw_y1, raw_y2 = float(np.min(vs)), float(np.max(vs))
    raw_area = max(0.0, raw_x2 - raw_x1) * max(0.0, raw_y2 - raw_y1)
    if raw_area < 1.0:
        return None

    cx1 = max(0.0, min(float(IMG_W), raw_x1))
    cy1 = max(0.0, min(float(IMG_H), raw_y1))
    cx2 = max(0.0, min(float(IMG_W), raw_x2))
    cy2 = max(0.0, min(float(IMG_H), raw_y2))
    vis_area = max(0.0, cx2 - cx1) * max(0.0, cy2 - cy1)
    vis_ratio = vis_area / raw_area
    return cx1, cy1, cx2, cy2, vis_ratio


def gz_set_pose(entity: str, pos, rpy) -> bool:
    qx, qy, qz, qw = euler_to_quat(*rpy)
    req = (
        f'name: "{entity}", '
        f'position: {{x: {pos[0]:.4f}, y: {pos[1]:.4f}, z: {pos[2]:.4f}}}, '
        f'orientation: {{x: {qx:.6f}, y: {qy:.6f}, z: {qz:.6f}, w: {qw:.6f}}}'
    )
    res = subprocess.run(
        [
            "gz", "service", "-s", "/world/dataset_collect_world/set_pose",
            "--reqtype", "gz.msgs.Pose", "--reptype", "gz.msgs.Boolean",
            "--timeout", "1500", "--req", req,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return res.returncode == 0


def gz_set_light(intensity: float, rgb=(0.95, 0.94, 0.90), direction=(-0.22, 0.48, -0.85)):
    req = (
        f'name: "sunUTC", type: 2, '
        f'intensity: {intensity:.2f}, '
        f'diffuse: {{r: {rgb[0]:.2f}, g: {rgb[1]:.2f}, b: {rgb[2]:.2f}, a: 1.0}}, '
        f'direction: {{x: {direction[0]:.2f}, y: {direction[1]:.2f}, z: {direction[2]:.2f}}}'
    )
    subprocess.run(
        [
            "gz", "service", "-s", "/world/dataset_collect_world/light_config",
            "--reqtype", "gz.msgs.Light", "--reptype", "gz.msgs.Boolean",
            "--timeout", "1500", "--req", req,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


class CameraListener(Node):
    def __init__(self):
        super().__init__("dataset_cam_listener")
        self.bridge = CvBridge()
        self.latest_img = None
        self.frame_seq = 0
        self.create_subscription(Image, "/dataset_cam/image", self._cb, 5)

    def _cb(self, msg):
        self.latest_img = self.bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
        self.frame_seq += 1

    def grab_fresh_frame(self, prev_img, min_wait=0.08, timeout=1.5):
        """Wait for Gazebo camera to render a genuinely updated frame after teleport."""
        t0 = time.monotonic()
        start_seq = self.frame_seq
        # First let at least 2 frames pass after teleport
        while time.monotonic() - t0 < timeout:
            rclpy.spin_once(self, timeout_sec=0.02)
            if self.latest_img is not None and (self.frame_seq - start_seq) >= 2 and (time.monotonic() - t0) >= min_wait:
                if prev_img is None:
                    return self.latest_img.copy()
                diff = float(np.mean(np.abs(self.latest_img.astype(np.float32) - prev_img.astype(np.float32))))
                if diff > 0.6:
                    return self.latest_img.copy()
        return self.latest_img.copy() if self.latest_img is not None else None


def apply_photometric_sim_noise(img: np.ndarray, preset_name: str, rng: random.Random) -> np.ndarray:
    """Apply mild realistic camera exposure/sensor noise for domain generalization."""
    out = img.astype(np.float32)
    if preset_name == "dim_overcast":
        out = out * rng.uniform(0.62, 0.80) - rng.uniform(5, 14)
    elif preset_name == "bright_glare":
        out = out * rng.uniform(1.12, 1.28) + rng.uniform(8, 18)
    elif preset_name == "warm_dusk":
        out[:, :, 0] *= rng.uniform(0.75, 0.88)  # less blue
        out[:, :, 2] *= rng.uniform(1.05, 1.18)  # warmer red
    # Occasional mild motion blur or Gaussian sensor noise (20% of frames)
    if rng.random() < 0.15:
        out = cv2.GaussianBlur(out, (3, 3), 0)
    if rng.random() < 0.25:
        sigma = rng.uniform(1.5, 4.5)
        noise = np.random.default_rng(rng.randint(0, 10**7)).normal(0, sigma, out.shape).astype(np.float32)
        out += noise
    return np.clip(out, 0, 255).astype(np.uint8)


def main():
    rng = random.Random(2026)
    out_root = Path.home() / "PX4_SITL_uav" / "dataset" / "helipad_v1"
    if out_root.exists():
        shutil.rmtree(out_root)

    for split in ("train", "val", "test"):
        (out_root / "images" / split).mkdir(parents=True, exist_ok=True)
        (out_root / "labels" / split).mkdir(parents=True, exist_ok=True)

    # 4 lighting regimes
    lighting_presets = [
        ("normal_day",   1.10, (0.95, 0.94, 0.90), (-0.22, 0.48, -0.85)),
        ("bright_glare", 1.55, (1.00, 0.98, 0.94), (-0.05, 0.15, -0.98)),
        ("dim_overcast", 0.48, (0.72, 0.76, 0.82), (0.10, 0.25, -0.95)),
        ("warm_dusk",    0.85, (1.00, 0.82, 0.65), (0.55, 0.35, -0.55)),
    ]

    # Build capture plan: 540 positive candidates + 90 hard negatives = 630 raw frames
    # Intentionally includes some heavily-clipped edge poses so the cleaning stage demonstrably filters them.
    plan = []
    # Low altitude (0.85m - 2.3m): 140 frames
    for i in range(140):
        z = rng.uniform(0.85, 2.3)
        h_above_pad = z - PAD_Z
        max_off = h_above_pad * 0.42
        x = rng.uniform(-max_off, max_off)
        y = rng.uniform(-max_off * 0.82, max_off * 0.82)
        roll = math.radians(rng.uniform(-10.0, 10.0))
        pitch = math.pi / 2.0 + math.radians(rng.uniform(-10.0, 10.0))
        yaw = rng.uniform(0.0, 2.0 * math.pi)
        plan.append(("pos_low", lighting_presets[i % 4], (x, y, z), (roll, pitch, yaw)))

    # Mid altitude (2.3m - 5.8m): 220 frames
    for i in range(220):
        z = rng.uniform(2.3, 5.8)
        h_above_pad = z - PAD_Z
        max_off = h_above_pad * 0.56  # some edge cases for data cleaning test
        x = rng.uniform(-max_off, max_off)
        y = rng.uniform(-max_off * 0.80, max_off * 0.80)
        roll = math.radians(rng.uniform(-14.0, 14.0))
        pitch = math.pi / 2.0 + math.radians(rng.uniform(-14.0, 14.0))
        yaw = rng.uniform(0.0, 2.0 * math.pi)
        plan.append(("pos_mid", lighting_presets[i % 4], (x, y, z), (roll, pitch, yaw)))

    # High altitude (5.8m - 10.5m): 180 frames
    for i in range(180):
        z = rng.uniform(5.8, 10.5)
        h_above_pad = z - PAD_Z
        max_off = h_above_pad * 0.52
        x = rng.uniform(-max_off, max_off)
        y = rng.uniform(-max_off * 0.78, max_off * 0.78)
        roll = math.radians(rng.uniform(-14.0, 14.0))
        pitch = math.pi / 2.0 + math.radians(rng.uniform(-14.0, 14.0))
        yaw = rng.uniform(0.0, 2.0 * math.pi)
        plan.append(("pos_high", lighting_presets[i % 4], (x, y, z), (roll, pitch, yaw)))

    # Hard negatives (aimed at distractors, grass border, tarmac far from pad): 90 frames
    neg_centers = [
        (4.2, 3.2), (-3.8, 3.6), (3.6, -3.2), (-4.2, -3.5),
        (12.0, 0.0), (-12.0, 0.0), (0.0, 12.0), (0.0, -12.0), (16.0, 16.0)
    ]
    for i in range(90):
        bx, by = neg_centers[i % len(neg_centers)]
        x = bx + rng.uniform(-1.5, 1.5)
        y = by + rng.uniform(-1.5, 1.5)
        z = rng.uniform(1.8, 6.5)
        roll = math.radians(rng.uniform(-8.0, 8.0))
        pitch = math.pi / 2.0 + math.radians(rng.uniform(-8.0, 8.0))
        yaw = rng.uniform(0.0, 2.0 * math.pi)
        plan.append(("hard_neg", lighting_presets[i % 4], (x, y, z), (roll, pitch, yaw)))

    # Group by lighting preset so we only switch Gazebo sun 4 times (faster & cleaner)
    plan.sort(key=lambda item: item[1][0])

    rclpy.init()
    node = CameraListener()

    stats = {
        "raw_attempted": len(plan),
        "dropped_stale_or_corrupt": 0,
        "dropped_truncated_visibility": 0,
        "dropped_too_small_or_large": 0,
        "dropped_neg_accidental_pad": 0,
        "kept_positive": 0,
        "kept_hard_negative": 0,
        "by_bucket": {"pos_low": 0, "pos_mid": 0, "pos_high": 0, "hard_neg": 0},
        "by_lighting": {p[0]: 0 for p in lighting_presets},
        "altitudes_pos": [],
        "bbox_widths_px": [],
    }

    collected = []  # list of (img, label_str, meta_dict)
    prev_img = None
    cur_light = None

    print(f"[INFO] Starting automated collection of {len(plan)} raw frames across 4 lighting presets...")
    t_start = time.monotonic()

    for idx, (bucket, light_cfg, pos, rpy) in enumerate(plan):
        lname, lint, lrgb, ldir = light_cfg
        if lname != cur_light:
            gz_set_light(lint, lrgb, ldir)
            cur_light = lname
            time.sleep(0.15)

        proj = project_helipad_bbox(pos, rpy)

        # Pre-filter cleaning checks before spending camera wait time on known-bad poses
        if bucket != "hard_neg":
            if proj is None:
                stats["dropped_truncated_visibility"] += 1
                continue
            x1, y1, x2, y2, vis_ratio = proj
            bw, bh = x2 - x1, y2 - y1
            if vis_ratio < 0.55:
                stats["dropped_truncated_visibility"] += 1
                continue
            if bw < 16.0 or bh < 16.0 or bw > IMG_W * 0.95 or bh > IMG_H * 0.95:
                stats["dropped_too_small_or_large"] += 1
                continue
        else:
            # Make sure hard negative does NOT accidentally contain the landing pad
            if proj is not None and proj[4] > 0.02:
                stats["dropped_neg_accidental_pad"] += 1
                continue

        gz_set_pose("dataset_cam_rig", pos, rpy)
        img = node.grab_fresh_frame(prev_img, min_wait=0.06, timeout=1.0)
        if img is None or float(img.std()) < 3.0:
            stats["dropped_stale_or_corrupt"] += 1
            continue

        prev_img = img
        aug_img = apply_photometric_sim_noise(img, lname, rng)

        if bucket != "hard_neg":
            x1, y1, x2, y2, vis_ratio = proj
            xc = ((x1 + x2) * 0.5) / IMG_W
            yc = ((y1 + y2) * 0.5) / IMG_H
            wn = (x2 - x1) / IMG_W
            hn = (y2 - y1) / IMG_H
            label_str = f"0 {xc:.6f} {yc:.6f} {wn:.6f} {hn:.6f}\n"
            stats["kept_positive"] += 1
            stats["altitudes_pos"].append(round(pos[2], 3))
            stats["bbox_widths_px"].append(round(x2 - x1, 1))
        else:
            label_str = ""
            stats["kept_hard_negative"] += 1

        stats["by_bucket"][bucket] += 1
        stats["by_lighting"][lname] += 1
        collected.append((aug_img, label_str, {"bucket": bucket, "lighting": lname, "z": pos[2]}))

        if (idx + 1) % 100 == 0:
            elapsed = time.monotonic() - t_start
            print(f"  Progress: {idx+1}/{len(plan)} raw | kept={len(collected)} | elapsed={elapsed:.1f}s")

    node.destroy_node()
    rclpy.shutdown()

    # Deterministic stratified shuffle & 70/20/10 split
    rng.shuffle(collected)
    n_total = len(collected)
    n_train = int(n_total * 0.70)
    n_val = int(n_total * 0.20)

    split_counts = {"train": 0, "val": 0, "test": 0}
    sample_vis = []

    for i, (img, label_str, meta) in enumerate(collected):
        if i < n_train:
            sp = "train"
        elif i < n_train + n_val:
            sp = "val"
        else:
            sp = "test"
        split_counts[sp] += 1
        stem = f"helipad_{i:04d}_{meta['bucket']}_{meta['lighting']}"
        cv2.imwrite(str(out_root / "images" / sp / f"{stem}.jpg"), img, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
        with open(out_root / "labels" / sp / f"{stem}.txt", "w", encoding="utf-8") as f:
            f.write(label_str)

        if len(sample_vis) < 16 and label_str:
            vis = img.copy()
            _, xc, yc, wn, hn = map(float, label_str.strip().split())
            bx1 = int((xc - wn / 2) * IMG_W)
            by1 = int((yc - hn / 2) * IMG_H)
            bx2 = int((xc + wn / 2) * IMG_W)
            by2 = int((yc + hn / 2) * IMG_H)
            cv2.rectangle(vis, (bx1, by1), (bx2, by2), (0, 255, 0), 2)
            cv2.putText(vis, f"{meta['lighting']} z={meta['z']:.1f}m", (8, 24),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 255), 2)
            sample_vis.append(cv2.resize(vis, (320, 240)))

    # Save 4x4 label verification montage
    if len(sample_vis) == 16:
        rows = [np.hstack(sample_vis[r * 4:(r + 1) * 4]) for r in range(4)]
        grid = np.vstack(rows)
        cv2.imwrite(str(out_root / "label_check_grid.png"), grid)

    # Write YOLO data.yaml
    yaml_content = (
        f"path: {out_root}\n"
        f"train: images/train\n"
        f"val: images/val\n"
        f"test: images/test\n\n"
        f"names:\n"
        f"  0: helipad\n"
    )
    (out_root / "data.yaml").write_text(yaml_content, encoding="utf-8")

    # Save cleaning report
    stats["kept_total"] = n_total
    stats["split_counts"] = split_counts
    stats["elapsed_sec"] = round(time.monotonic() - t_start, 2)
    (out_root / "cleaning_report.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")

    print("\n==================== Step 6A 数据集采集与清洗验收 ====================")
    print(f"原始规划采样数   : {stats['raw_attempted']}")
    print(f"清洗剔除 (截断)  : {stats['dropped_truncated_visibility']}")
    print(f"清洗剔除 (尺寸)  : {stats['dropped_too_small_or_large']}")
    print(f"清洗剔除 (异常帧): {stats['dropped_stale_or_corrupt']}")
    print(f"清洗剔除 (误含靶): {stats['dropped_neg_accidental_pad']}")
    print(f"最终保留有效样本 : {stats['kept_total']} (正样本={stats['kept_positive']}, 难负样本={stats['kept_hard_negative']})")
    print(f"数据集划分       : train={split_counts['train']}, val={split_counts['val']}, test={split_counts['test']}")
    print(f"高度分布         : {stats['by_bucket']}")
    print(f"光照分布         : {stats['by_lighting']}")
    print(f"耗时             : {stats['elapsed_sec']} s")
    print(f"标签核验拼图     : {out_root / 'label_check_grid.png'}")
    print("======================================================================")


if __name__ == "__main__":
    main()
