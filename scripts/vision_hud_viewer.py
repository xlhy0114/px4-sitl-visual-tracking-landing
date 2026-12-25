#!/usr/bin/env python3
"""Large, clean, resizable live camera HUD viewer for /vision/debug_image (default 960x720)."""
import argparse
import os
import sys

# Force X11 (XWayland via WSLg DISPLAY=:0) for stable OpenCV Qt5 rendering
os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge


class VisionHUDViewer(Node):
    def __init__(self, topic: str, width: int, height: int):
        super().__init__("vision_hud_viewer")
        self.bridge = CvBridge()
        self.width = width
        self.height = height
        self.win_name = f"UAV Downward Vision HUD ({topic})"
        self.latest_frame = None

        self.create_subscription(Image, topic, self._cb_img, 5)
        cv2.namedWindow(self.win_name, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(self.win_name, self.width, self.height)

        # Show waiting splash screen immediately so user sees the big window right away
        splash = np.zeros((self.height, self.width, 3), dtype=np.uint8)
        cv2.putText(
            splash,
            f"Waiting for {topic} ...",
            (int(self.width * 0.18), self.height // 2),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (0, 220, 255),
            2,
            cv2.LINE_AA,
        )
        cv2.imshow(self.win_name, splash)
        cv2.waitKey(1)

    def _cb_img(self, msg: Image):
        try:
            self.latest_frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
        except Exception:
            pass

    def step_ui(self) -> bool:
        if self.latest_frame is not None:
            disp = cv2.resize(self.latest_frame, (self.width, self.height), interpolation=cv2.INTER_LINEAR)
            cv2.imshow(self.win_name, disp)
        key = cv2.waitKey(15) & 0xFF
        if key == ord("q") or key == 27:
            return False
        try:
            if cv2.getWindowProperty(self.win_name, cv2.WND_PROP_VISIBLE) < 1:
                return False
        except Exception:
            return False
        return True


def main():
    parser = argparse.ArgumentParser(description="Large resizable ROS 2 image HUD viewer.")
    parser.add_argument("--topic", default="/vision/debug_image")
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--height", type=int, default=720)
    args = parser.parse_args()

    rclpy.init()
    node = VisionHUDViewer(args.topic, args.width, args.height)
    try:
        while rclpy.ok():
            rclpy.spin_once(node, timeout_sec=0.02)
            if not node.step_ui():
                break
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        cv2.destroyAllWindows()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    sys.exit(main())
