#!/usr/bin/env python3
"""Step 4 automated telemetry & downward camera stream verifier."""
import sys
import time
import cv2
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy, HistoryPolicy
from sensor_msgs.msg import Image, CameraInfo
from px4_msgs.msg import VehicleStatus, VehicleLocalPosition
from cv_bridge import CvBridge


def main() -> int:
    rclpy.init()
    node = Node("step4_verifier")
    bridge = CvBridge()
    state = {"img": None, "info": None, "status": None, "lpos": None}

    px4_qos = QoSProfile(
        reliability=ReliabilityPolicy.BEST_EFFORT,
        durability=DurabilityPolicy.TRANSIENT_LOCAL,
        history=HistoryPolicy.KEEP_LAST,
        depth=1,
    )

    def cb_img(msg):
        if state["img"] is None:
            state["img"] = bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")

    def cb_info(msg):
        if state["info"] is None:
            state["info"] = msg

    def cb_status(msg):
        if state["status"] is None:
            state["status"] = msg

    def cb_lpos(msg):
        if state["lpos"] is None:
            state["lpos"] = msg

    node.create_subscription(Image, "/camera", cb_img, 10)
    node.create_subscription(CameraInfo, "/camera_info", cb_info, 10)
    node.create_subscription(VehicleStatus, "/fmu/out/vehicle_status", cb_status, px4_qos)
    node.create_subscription(VehicleLocalPosition, "/fmu/out/vehicle_local_position", cb_lpos, px4_qos)

    t0 = time.time()
    while time.time() - t0 < 12.0:
        rclpy.spin_once(node, timeout_sec=0.1)
        if all(v is not None for v in state.values()):
            break

    print("==================== Step 4 联调验收 ====================")
    ok = True
    st = state["status"]
    if st is not None:
        print(f"PX4 VehicleStatus : OK (arming_state={st.arming_state}, nav_state={st.nav_state})")
    else:
        print("PX4 VehicleStatus : MISSING")
        ok = False

    lp = state["lpos"]
    if lp is not None:
        print(f"PX4 LocalPosition : OK (x={lp.x:.3f}, y={lp.y:.3f}, z={lp.z:.3f}, xy_valid={lp.xy_valid}, z_valid={lp.z_valid})")
    else:
        print("PX4 LocalPosition : MISSING")
        ok = False

    info = state["info"]
    if info is not None:
        K = info.k
        print(f"CameraInfo        : OK ({info.width}x{info.height}, fx={K[0]:.2f}, fy={K[4]:.2f}, cx={K[2]:.2f}, cy={K[5]:.2f})")
    else:
        print("CameraInfo        : MISSING")
        ok = False

    img = state["img"]
    if img is not None:
        out_path = "/home/xlhy_uav/PX4_SITL_uav/step4_down_cam_sample.png"
        cv2.imwrite(out_path, img)
        mean_bgr = img.mean(axis=(0, 1)).round(1).tolist()
        print(f"Camera Image      : OK (shape={img.shape}, mean_bgr={mean_bgr}, std={img.std():.2f})")
        print(f"Sample Frame Saved: {out_path}")
    else:
        print("Camera Image      : MISSING")
        ok = False

    print("=========================================================")
    node.destroy_node()
    rclpy.shutdown()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
