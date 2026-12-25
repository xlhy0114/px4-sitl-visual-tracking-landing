#!/usr/bin/env python3
"""
Dual-mode Visual Perception & 3D Relative Ranging Node for PX4 SITL UAV.
Supports:
  - Mode 1 (primary):   yolo11_bytetrack  (Trained YOLO11n + ByteTrack)
  - Mode 2 (baseline):  yolov8_kcf        (Trained YOLOv8n periodic re-detection + OpenCV KCF)

Computes target pixel center (u, v) and attitude-tilt-compensated 3D relative position (dN, dE, dD)
in PX4 NED frame via camera intrinsics back-projection.
"""
import json
import math
import time
from pathlib import Path

import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy, HistoryPolicy
from sensor_msgs.msg import Image, CameraInfo
from std_msgs.msg import String
from px4_msgs.msg import VehicleOdometry, VehicleLocalPosition
from cv_bridge import CvBridge
from ultralytics import YOLO


def quat_wxyz_to_rotmat(q) -> np.ndarray:
    """Convert PX4 quaternion [w, x, y, z] to 3x3 rotation matrix R_nb (Body FRD -> World NED)."""
    w, x, y, z = float(q[0]), float(q[1]), float(q[2]), float(q[3])
    n = math.sqrt(w * w + x * x + y * y + z * z)
    if n < 1e-9:
        return np.eye(3, dtype=np.float64)
    w, x, y, z = w / n, x / n, y / n, z / n
    return np.array([
        [1.0 - 2.0 * (y * y + z * z), 2.0 * (x * y - w * z),       2.0 * (x * z + w * y)],
        [2.0 * (x * y + w * z),       1.0 - 2.0 * (x * x + z * z), 2.0 * (y * z - w * x)],
        [2.0 * (x * z - w * y),       2.0 * (y * z + w * x),       1.0 - 2.0 * (x * x + y * y)],
    ], dtype=np.float64)


def create_kcf_tracker():
    if hasattr(cv2, "legacy") and hasattr(cv2.legacy, "TrackerKCF_create"):
        return cv2.legacy.TrackerKCF_create()
    return cv2.TrackerKCF_create()


class VisualPerceptionNode(Node):
    def __init__(self):
        super().__init__("visual_perception_node")

        default_root = Path.home() / "PX4_SITL_uav" / "runs" / "detect"
        self.declare_parameter("tracker_mode", "yolo11_bytetrack")  # yolo11_bytetrack | yolov8_kcf
        self.declare_parameter("yolo11_weights", str(default_root / "yolo11n_helipad" / "weights" / "best.pt"))
        self.declare_parameter("yolov8_weights", str(default_root / "yolov8n_helipad" / "weights" / "best.pt"))
        self.declare_parameter("conf_threshold", 0.35)
        self.declare_parameter("kcf_reinit_interval", 8)
        self.declare_parameter("pad_height_m", 0.24)
        self.declare_parameter("cam_below_base_m", 0.10)
        self.declare_parameter("img_noise_std", 0.0)   # Gaussian image noise sigma (0..40) for robustness tests
        self.declare_parameter("alt_noise_std", 0.0)   # Gaussian altimeter noise sigma (m) for robustness tests
        self.declare_parameter("publish_debug_image", True)

        self.mode = self.get_parameter("tracker_mode").get_parameter_value().string_value
        self.conf_th = self.get_parameter("conf_threshold").get_parameter_value().double_value
        self.kcf_interval = self.get_parameter("kcf_reinit_interval").get_parameter_value().integer_value
        self.pad_h = self.get_parameter("pad_height_m").get_parameter_value().double_value
        self.cam_below = self.get_parameter("cam_below_base_m").get_parameter_value().double_value
        self.img_noise_std = self.get_parameter("img_noise_std").get_parameter_value().double_value
        self.alt_noise_std = self.get_parameter("alt_noise_std").get_parameter_value().double_value
        self.pub_debug_enabled = self.get_parameter("publish_debug_image").get_parameter_value().bool_value

        weights_path = (
            self.get_parameter("yolo11_weights").get_parameter_value().string_value
            if self.mode == "yolo11_bytetrack"
            else self.get_parameter("yolov8_weights").get_parameter_value().string_value
        )
        self.get_logger().info(f"Loading model for mode={self.mode}: {weights_path}")
        self.model = YOLO(weights_path)
        # Warmup CUDA engine once to avoid first-frame spike during flight
        dummy = np.zeros((480, 640, 3), dtype=np.uint8)
        self.model.predict(dummy, imgsz=640, device=0, verbose=False)
        self.get_logger().info("CUDA YOLO engine warmed up and ready.")

        self.bridge = CvBridge()
        self.rng = np.random.default_rng(14)

        # Camera intrinsics (updated from /camera_info)
        self.fx = 554.256
        self.fy = 554.256
        self.cx = 320.0
        self.cy = 240.0

        # PX4 attitude & altitude state
        self.R_nb = np.eye(3, dtype=np.float64)
        self.z_ground_ref = None
        self.alt_agl = 0.0

        # KCF state for mode 2 (yolov8_kcf)
        self.kcf_tracker = None
        self.kcf_active = False
        self.kcf_frames_since_det = 0
        self.last_conf = 0.0
        self.frame_count = 0

        px4_qos = QoSProfile(
            reliability=ReliabilityPolicy.BEST_EFFORT,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
            history=HistoryPolicy.KEEP_LAST,
            depth=1,
        )

        self.create_subscription(CameraInfo, "/camera_info", self._cb_info, 10)
        self.create_subscription(VehicleOdometry, "/fmu/out/vehicle_odometry", self._cb_odom, px4_qos)
        self.create_subscription(VehicleLocalPosition, "/fmu/out/vehicle_local_position", self._cb_lpos, px4_qos)
        self.create_subscription(Image, "/camera", self._cb_image, 5)

        self.pub_est = self.create_publisher(String, "/vision/target_estimate", 10)
        self.pub_dbg = self.create_publisher(Image, "/vision/debug_image", 5)

    def _cb_info(self, msg: CameraInfo):
        if msg.k[0] > 1.0:
            self.fx = float(msg.k[0])
            self.fy = float(msg.k[4])
            self.cx = float(msg.k[2])
            self.cy = float(msg.k[5])

    def _cb_odom(self, msg: VehicleOdometry):
        self.R_nb = quat_wxyz_to_rotmat(msg.q)

    def _cb_lpos(self, msg: VehicleLocalPosition):
        if not msg.z_valid:
            return
        if self.z_ground_ref is None:
            self.z_ground_ref = float(msg.z)
        self.alt_agl = max(0.0, -(float(msg.z) - self.z_ground_ref))

    def _detect_and_track(self, frame: np.ndarray):
        """Returns (valid, x1, y1, x2, y2, conf, track_id, source_tag)."""
        h, w = frame.shape[:2]

        if self.mode == "yolo11_bytetrack":
            results = self.model.track(
                frame,
                imgsz=640,
                conf=self.conf_th,
                device=0,
                persist=True,
                tracker="bytetrack.yaml",
                verbose=False,
            )
            if results and len(results[0].boxes) > 0:
                boxes = results[0].boxes
                confs = boxes.conf.detach().cpu().numpy()
                best_i = int(np.argmax(confs))
                xyxy = boxes.xyxy[best_i].detach().cpu().numpy()
                tid = int(boxes.id[best_i].item()) if boxes.id is not None else 1
                return True, float(xyxy[0]), float(xyxy[1]), float(xyxy[2]), float(xyxy[3]), float(confs[best_i]), tid, "yolo11+bt"
            return False, 0.0, 0.0, 0.0, 0.0, 0.0, -1, "yolo11+bt"

        # Mode 2: YOLOv8n periodic re-detection + OpenCV KCF inter-frame tracking
        need_yolo = (not self.kcf_active) or (self.kcf_frames_since_det >= self.kcf_interval)

        if not need_yolo and self.kcf_tracker is not None:
            ok, bbox = self.kcf_tracker.update(frame)
            if ok:
                bx, by, bw, bh = bbox
                if bw >= 12 and bh >= 12 and bx + bw > 0 and by + bh > 0 and bx < w and by < h:
                    self.kcf_frames_since_det += 1
                    return True, float(bx), float(by), float(bx + bw), float(by + bh), self.last_conf, 1, "kcf"
            # KCF lost -> immediately fall back to YOLOv8n re-detection
            self.kcf_active = False

        results = self.model.predict(
            frame,
            imgsz=640,
            conf=self.conf_th,
            device=0,
            verbose=False,
        )
        if results and len(results[0].boxes) > 0:
            boxes = results[0].boxes
            confs = boxes.conf.detach().cpu().numpy()
            best_i = int(np.argmax(confs))
            x1, y1, x2, y2 = boxes.xyxy[best_i].detach().cpu().numpy().tolist()
            conf = float(confs[best_i])
            # Clamp ROI inside image for KCF initialization
            ix1 = max(0, min(w - 2, int(round(x1))))
            iy1 = max(0, min(h - 2, int(round(y1))))
            iw = max(8, min(w - ix1, int(round(x2 - x1))))
            ih = max(8, min(h - iy1, int(round(y2 - y1))))
            try:
                tracker = create_kcf_tracker()
                tracker.init(frame, (ix1, iy1, iw, ih))
                self.kcf_tracker = tracker
                self.kcf_active = True
                self.kcf_frames_since_det = 0
                self.last_conf = conf
            except Exception:
                self.kcf_active = False
            return True, float(x1), float(y1), float(x2), float(y2), conf, 1, "yolov8_reinit"

        self.kcf_active = False
        return False, 0.0, 0.0, 0.0, 0.0, 0.0, -1, "yolov8_miss"

    def _project_to_ned(self, u: float, v: float):
        """Back-project pixel (u, v) to 3D relative vector (dN, dE, dD) in NED with attitude tilt compensation."""
        # Camera ray in Body FRD: image top (v < cy) = +X_b (forward), image right (u > cx) = +Y_b (right), down = +Z_b
        ray_frd = np.array([
            -(v - self.cy) / self.fy,
            +(u - self.cx) / self.fx,
            1.0,
        ], dtype=np.float64)

        ray_ned = self.R_nb @ ray_frd
        rz = max(float(ray_ned[2]), 0.25)

        # Camera vertical height above helipad deck (base_link starts at 0.24m, camera at 0.14m, pad deck at 0.24m)
        alt_meas = self.alt_agl
        if self.alt_noise_std > 0.0:
            alt_meas = max(0.05, alt_meas + float(self.rng.normal(0.0, self.alt_noise_std)))
        h_cam_to_pad = max(0.12, alt_meas + 0.14 - self.pad_h)

        lam = h_cam_to_pad / rz
        dn = float(lam * ray_ned[0])
        de = float(lam * ray_ned[1])
        dd = float(lam * ray_ned[2])
        return dn, de, dd

    def _refine_bullseye_center(self, frame: np.ndarray, x1: float, y1: float, x2: float, y2: float):
        """
        Coarse-to-fine near-deck refinement: when the 1.0m outer pad approaches/clips the 640x480
        image border (h < 1.8m), the outer YOLO bbox center becomes biased toward (cx, cy).
        Segment the rotation-invariant inner crimson-red bullseye (0.60m disc around 'H') inside
        the YOLO ROI to recover the true sub-centimeter center of 'H' down to h ~ 0.35m.
        """
        h_img, w_img = frame.shape[:2]
        near_border = (x1 <= 18.0) or (y1 <= 18.0) or (x2 >= w_img - 18.0) or (y2 >= h_img - 18.0)
        large_box = ((x2 - x1) >= 250.0) or ((y2 - y1) >= 250.0)
        if not (near_border or large_box):
            return 0.5 * (x1 + x2), 0.5 * (y1 + y2), False

        ix1 = max(0, int(round(x1)))
        iy1 = max(0, int(round(y1)))
        ix2 = min(w_img, int(round(x2)))
        iy2 = min(h_img, int(round(y2)))
        if (ix2 - ix1) < 20 or (iy2 - iy1) < 20:
            return 0.5 * (x1 + x2), 0.5 * (y1 + y2), False

        roi = frame[iy1:iy2, ix1:ix2]
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        # Crimson-red bullseye mask (handles both low and high H wraparound in OpenCV HSV)
        m1 = cv2.inRange(hsv, np.array([0, 95, 70]), np.array([12, 255, 255]))
        m2 = cv2.inRange(hsv, np.array([165, 95, 70]), np.array([180, 255, 255]))
        mask = cv2.bitwise_or(m1, m2)

        # Keep largest connected component (the central red bullseye disc, ignoring the 4 tiny corner squares)
        num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
        if num_labels <= 1:
            return 0.5 * (x1 + x2), 0.5 * (y1 + y2), False
        areas = stats[1:, cv2.CC_STAT_AREA]
        best_idx = 1 + int(np.argmax(areas))
        if int(stats[best_idx, cv2.CC_STAT_AREA]) < 200:
            return 0.5 * (x1 + x2), 0.5 * (y1 + y2), False

        cx_roi, cy_roi = centroids[best_idx]
        return float(ix1 + cx_roi), float(iy1 + cy_roi), True

    def _cb_image(self, msg: Image):
        t0 = time.perf_counter()
        self.frame_count += 1
        frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")

        if self.img_noise_std > 0.0:
            noise = self.rng.normal(0.0, self.img_noise_std, frame.shape).astype(np.float32)
            frame = np.clip(frame.astype(np.float32) + noise, 0, 255).astype(np.uint8)

        valid, x1, y1, x2, y2, conf, tid, src = self._detect_and_track(frame)
        refined = False
        if valid:
            u, v, refined = self._refine_bullseye_center(frame, x1, y1, x2, y2)
            bw = x2 - x1
            bh = y2 - y1
            if refined:
                src = f"{src}+fine"
        else:
            u, v, bw, bh = 0.0, 0.0, 0.0, 0.0

        infer_ms = (time.perf_counter() - t0) * 1000.0

        if valid:
            dn, de, dd = self._project_to_ned(u, v)
        else:
            dn, de, dd = 0.0, 0.0, 0.0

        payload = {
            "stamp_ns": self.get_clock().now().nanoseconds,
            "frame": self.frame_count,
            "mode": self.mode,
            "src": src,
            "valid": valid,
            "track_id": tid,
            "conf": round(conf, 4),
            "u": round(u, 2),
            "v": round(v, 2),
            "bw": round(bw, 2),
            "bh": round(bh, 2),
            "dn": round(dn, 4),
            "de": round(de, 4),
            "dd": round(dd, 4),
            "infer_ms": round(infer_ms, 2),
            "alt_agl": round(self.alt_agl, 3),
        }
        out_msg = String()
        out_msg.data = json.dumps(payload)
        self.pub_est.publish(out_msg)

        if self.pub_debug_enabled:
            vis = frame.copy()
            cx_i, cy_i = int(self.cx), int(self.cy)
            cv2.drawMarker(vis, (cx_i, cy_i), (255, 255, 0), cv2.MARKER_CROSS, 18, 1)
            if valid:
                color = (0, 255, 0) if src != "kcf" else (0, 200, 255)
                cv2.rectangle(vis, (int(x1), int(y1)), (int(x2), int(y2)), color, 2)
                cv2.circle(vis, (int(u), int(v)), 4, (0, 0, 255), -1)
                cv2.line(vis, (cx_i, cy_i), (int(u), int(v)), (255, 0, 255), 1)
                txt1 = f"{src} ID:{tid} conf:{conf:.2f} {infer_ms:.1f}ms"
                txt2 = f"NED rel: dN={dn:+.2f}m dE={de:+.2f}m dD={dd:.2f}m"
                cv2.putText(vis, txt1, (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.62, color, 2)
                cv2.putText(vis, txt2, (10, 52), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (0, 255, 255), 2)
            else:
                cv2.putText(vis, f"{self.mode} | NO TARGET ({infer_ms:.1f}ms)", (10, 26),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 255), 2)
            dbg_msg = self.bridge.cv2_to_imgmsg(vis, encoding="bgr8")
            dbg_msg.header = msg.header
            self.pub_dbg.publish(dbg_msg)


def main(args=None):
    rclpy.init(args=args)
    node = VisualPerceptionNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
