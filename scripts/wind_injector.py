#!/usr/bin/env python3
"""
Gazebo Harmonic Wind Field Injector for Robustness Boundary Testing (Requirement 5).
Supports:
  - none      : 0 m/s
  - steady3   : Constant 3.0 m/s crosswind (+Y / North-South lateral to Eastward UGV track)
  - gust5     : Periodic 5.0 m/s crosswind gusts (2.0 m/s base + 3.0 m/s sinusoidal/square bursts -> peak 5.0 m/s)
Publishes directly to Gazebo /world/uav_landing_world/wind (gz.msgs.Wind).
"""
import argparse
import math
import subprocess
import time


def set_gz_wind(vx: float, vy: float, vz: float = 0.0):
    payload = f"linear_velocity: {{x: {vx:.3f}, y: {vy:.3f}, z: {vz:.3f}}}"
    subprocess.run(
        ["gz", "topic", "-t", "/world/uav_landing_world/wind", "-m", "gz.msgs.Wind", "-p", payload],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def main():
    parser = argparse.ArgumentParser(description="Inject constant crosswind (3.0 m/s) or gusts (5.0 m/s) in Gazebo.")
    parser.add_argument("--mode", choices=["none", "steady3", "gust5"], default="none")
    args = parser.parse_args()

    print(f"[WindInjector] Active mode = {args.mode}", flush=True)
    t0 = time.monotonic()
    try:
        while True:
            t = time.monotonic() - t0
            if args.mode == "none":
                set_gz_wind(0.0, 0.0, 0.0)
                time.sleep(2.0)
            elif args.mode == "steady3":
                # 3.0 m/s steady lateral crosswind along Y
                set_gz_wind(0.0, 3.0, 0.0)
                time.sleep(1.0)
            elif args.mode == "gust5":
                # 5.0 m/s periodic lateral gusts (cycle 6s: 3s gust at 5.0 m/s, 3s lull at 1.5 m/s)
                phase = t % 6.0
                vy = 5.0 if phase < 3.0 else 1.5
                vx = 1.2 * math.sin(0.8 * t)
                set_gz_wind(vx, vy, 0.0)
                time.sleep(0.5)
    except KeyboardInterrupt:
        set_gz_wind(0.0, 0.0, 0.0)


if __name__ == "__main__":
    main()
