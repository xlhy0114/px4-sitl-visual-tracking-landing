#!/usr/bin/env python3
"""Generate high-resolution procedural textures for the UAV landing target and outdoor test arena."""
import os
import math
import numpy as np
import cv2


def generate_helipad_texture(out_path: str, size: int = 1024) -> None:
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    img = np.full((size, size, 3), (44, 48, 54), dtype=np.uint8)  # dark slate deck (BGR)

    # Subtle metallic anti-slip diamond-plate texture
    rng = np.random.default_rng(42)
    noise = rng.integers(-6, 7, size=(size, size, 1), dtype=np.int16)
    img = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)

    # Safety yellow/amber outer perimeter border with black hazard stripes at corners
    border = int(size * 0.055)
    cv2.rectangle(img, (0, 0), (size - 1, size - 1), (0, 195, 255), thickness=border * 2)
    cv2.rectangle(img, (border, border), (size - 1 - border, size - 1 - border), (28, 30, 34), thickness=8)

    # Corner dark-yellow fiducial squares for clear multi-scale visual features
    c_off = int(size * 0.13)
    c_sz = int(size * 0.075)
    for cx, cy in [
        (c_off, c_off),
        (size - c_off, c_off),
        (c_off, size - c_off),
        (size - c_off, size - c_off),
    ]:
        cv2.rectangle(img, (cx - c_sz // 2, cy - c_sz // 2), (cx + c_sz // 2, cy + c_sz // 2), (245, 245, 245), -1)
        inner = int(c_sz * 0.30)
        cv2.rectangle(img, (cx - inner, cy - inner), (cx + inner, cy + inner), (30, 35, 210), -1)

    center = (size // 2, size // 2)

    # Outer bold white ring
    r_outer = int(size * 0.38)
    cv2.circle(img, center, r_outer, (245, 245, 245), thickness=int(size * 0.038), lineType=cv2.LINE_AA)

    # Inner high-contrast crimson-red bullseye disc
    r_red = int(size * 0.30)
    cv2.circle(img, center, r_red, (36, 42, 218), thickness=-1, lineType=cv2.LINE_AA)

    # Secondary white thin ring inside red disc
    r_mid = int(size * 0.24)
    cv2.circle(img, center, r_mid, (245, 245, 245), thickness=int(size * 0.014), lineType=cv2.LINE_AA)

    # Crisp bold 'H' in the center
    h_w = int(size * 0.19)
    h_h = int(size * 0.25)
    bar_w = int(size * 0.048)
    cx, cy = center
    # Left vertical pillar
    cv2.rectangle(img, (cx - h_w // 2, cy - h_h // 2), (cx - h_w // 2 + bar_w, cy + h_h // 2), (250, 250, 250), -1)
    # Right vertical pillar
    cv2.rectangle(img, (cx + h_w // 2 - bar_w, cy - h_h // 2), (cx + h_w // 2, cy + h_h // 2), (250, 250, 250), -1)
    # Horizontal crossbar
    cv2.rectangle(img, (cx - h_w // 2, cy - bar_w // 2), (cx + h_w // 2, cy + bar_w // 2), (250, 250, 250), -1)

    # Center precision dot (cyan/yellow pinpoint for sub-pixel visual check)
    cv2.circle(img, center, int(size * 0.014), (0, 220, 255), -1, lineType=cv2.LINE_AA)

    # Forward (+X / top) directional orange triangle chevron outside the white ring
    tri = np.array([
        [cx, int(size * 0.085)],
        [cx - int(size * 0.045), int(size * 0.145)],
        [cx + int(size * 0.045), int(size * 0.145)],
    ], dtype=np.int32)
    cv2.fillPoly(img, [tri], (0, 165, 255), lineType=cv2.LINE_AA)

    cv2.imwrite(out_path, img)
    print(f"[OK] Generated helipad target texture: {out_path} ({size}x{size})")


def generate_ground_texture(out_path: str, size: int = 2048) -> None:
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    # Natural outdoor light-gray concrete tarmac with grass perimeter
    img = np.full((size, size, 3), (156, 160, 162), dtype=np.uint8)

    rng = np.random.default_rng(14)
    # Coarse + fine concrete grain
    coarse = rng.normal(0, 8.0, (size // 8, size // 8, 1)).astype(np.float32)
    coarse = cv2.resize(coarse, (size, size), interpolation=cv2.INTER_CUBIC)[:, :, None]
    fine = rng.normal(0, 5.0, (size, size, 1)).astype(np.float32)
    img = np.clip(img.astype(np.float32) + coarse + fine, 0, 255).astype(np.uint8)

    # Subtle outer grass border (outer 18% of 60m x 60m field)
    grass_margin = int(size * 0.18)
    grass_mask = np.zeros((size, size), dtype=bool)
    grass_mask[:grass_margin, :] = True
    grass_mask[-grass_margin:, :] = True
    grass_mask[:, :grass_margin] = True
    grass_mask[:, -grass_margin:] = True

    grass = np.zeros((size, size, 3), dtype=np.float32)
    grass[:, :, 0] = 68 + rng.normal(0, 7, (size, size))   # B
    grass[:, :, 1] = 118 + rng.normal(0, 10, (size, size)) # G
    grass[:, :, 2] = 74 + rng.normal(0, 7, (size, size))   # R
    grass = np.clip(grass, 0, 255).astype(np.uint8)
    img[grass_mask] = grass[grass_mask]

    # Concrete expansion joint grid inside tarmac (every 2.5m -> ~16 tiles across 40m inner apron)
    step = (size - 2 * grass_margin) // 16
    for i in range(17):
        pos = grass_margin + i * step
        cv2.line(img, (grass_margin, pos), (size - grass_margin, pos), (128, 132, 135), 2)
        cv2.line(img, (pos, grass_margin), (pos, size - grass_margin), (128, 132, 135), 2)

    # Painted white tarmac perimeter line & dashed center axis (subtle, won't confuse detector)
    cv2.rectangle(img, (grass_margin + 12, grass_margin + 12),
                  (size - grass_margin - 12, size - grass_margin - 12), (225, 225, 225), 5)

    # Subtle takeoff home crosshair at center (0, 0) in muted light-blue/white
    cx, cy = size // 2, size // 2
    cv2.circle(img, (cx, cy), 22, (215, 215, 215), 3, lineType=cv2.LINE_AA)
    cv2.line(img, (cx - 32, cy), (cx + 32, cy), (215, 215, 215), 2)
    cv2.line(img, (cx, cy - 32), (cx, cy + 32), (215, 215, 215), 2)

    cv2.imwrite(out_path, img)
    print(f"[OK] Generated outdoor arena ground texture: {out_path} ({size}x{size})")


if __name__ == "__main__":
    base = os.path.expanduser("~/PX4_SITL_uav/models")
    generate_helipad_texture(f"{base}/ugv_landing_platform/materials/textures/helipad_target.png", 1024)
    generate_ground_texture(f"{base}/arena_ground/materials/textures/arena_ground.png", 2048)
