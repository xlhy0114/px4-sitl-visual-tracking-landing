#!/usr/bin/env python3
"""
Synchronized multi-view ROS 2 recorder for demo video production.
Records:
  - /demo_cam/image     (1280x720 3D Gazebo overview camera)
  - /vision/debug_image (640x480 downward YOLO11n + ByteTrack + +fine bullseye HUD)
  - /uav/odometry & /ugv/odometry (exact Gazebo sim-time + 3D ENU positions)
"""
import argparse
import json
import signal
import sys
from pathlib import Path

import cv2
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from nav_msgs.msg import Odometry
from cv_bridge import CvBridge


class MultiViewRecorder(Node):
    def __init__(self, out_dir: Path):
        super().__init__("demo_multiview_recorder")
        self.out_dir = out_dir
        self.dir_3d = out_dir / "cam3d"
        self.dir_hud = out_dir / "hud"
        self.dir_3d.mkdir(parents=True, exist_ok=True)
        self.dir_hud.mkdir(parents=True, exist_ok=True)

        self.bridge = CvBridge()
        self.latest_sim_t = 0.0
        self.uav_xyz = [0.0, 0.0, 0.0]
        self.ugv_xyz = [2.2, 0.0, 0.0]
        self.count_3d = 0
        self.count_hud = 0

        self.idx_3d = open(out_dir / "cam3d_index.jsonl", "w", encoding="utf-8")
        self.idx_hud = open(out_dir / "hud_index.jsonl", "w", encoding="utf-8")

        self.create_subscription(Odometry, "/uav/odometry", self._cb_uav, 20)
        self.create_subscription(Odometry, "/ugv/odometry", self._cb_ugv, 20)
        self.create_subscription(Image, "/demo_cam/image", self._cb_3d, 10)
        self.create_subscription(Image, "/vision/debug_image", self._cb_hud, 10)
        self.get_logger().info(f"Recording /demo_cam/image & /vision/debug_image to {out_dir}")

    def _stamp_sec(self, msg) -> float:
        st = msg.header.stamp
        t = float(st.sec) + float(st.nanosec) * 1e-9
        return t if t > 0.0 else self.latest_sim_t

    def _cb_uav(self, msg: Odometry):
        st = msg.header.stamp
        t = float(st.sec) + float(st.nanosec) * 1e-9
        if t > 0.0:
            self.latest_sim_t = t
        p = msg.pose.pose.position
        self.uav_xyz = [round(float(p.x), 4), round(float(p.y), 4), round(float(p.z), 4)]

    def _cb_ugv(self, msg: Odometry):
        p = msg.pose.pose.position
        self.ugv_xyz = [round(float(p.x), 4), round(float(p.y), 4), round(float(p.z), 4)]

    def _cb_3d(self, msg: Image):
        try:
            frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
        except Exception:
            return
        self.count_3d += 1
        fname = f"f_{self.count_3d:05d}.jpg"
        cv2.imwrite(str(self.dir_3d / fname), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 93])
        t = self._stamp_sec(msg)
        self.idx_3d.write(json.dumps({
            "i": self.count_3d,
            "t": round(t, 4),
            "file": fname,
            "uav": self.uav_xyz,
            "ugv": self.ugv_xyz,
        }) + "\n")
        if self.count_3d % 40 == 0:
            self.idx_3d.flush()
            self.get_logger().info(f"Captured 3D={self.count_3d}, HUD={self.count_hud}, sim_t={t:.2f}s")

    def _cb_hud(self, msg: Image):
        try:
            frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
        except Exception:
            return
        self.count_hud += 1
        fname = f"h_{self.count_hud:05d}.jpg"
        cv2.imwrite(str(self.dir_hud / fname), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 93])
        t = self._stamp_sec(msg)
        self.idx_hud.write(json.dumps({
            "i": self.count_hud,
            "t": round(t, 4),
            "file": fname,
        }) + "\n")
        if self.count_hud % 40 == 0:
            self.idx_hud.flush()

    def close_files(self):
        for f in (self.idx_3d, self.idx_hud):
            try:
                f.flush()
                f.close()
            except Exception:
                pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()

    rclpy.init()
    node = MultiViewRecorder(Path(args.out_dir))

    def _sig_handler(signum, frame):
        raise KeyboardInterrupt()

    signal.signal(signal.SIGTERM, _sig_handler)
    signal.signal(signal.SIGINT, _sig_handler)

    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        node.close_files()
        node.get_logger().info(f"Recording finished: 3D={node.count_3d}, HUD={node.count_hud}")
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    sys.exit(main())
