#!/usr/bin/env python3
"""Programmable UGV landing platform velocity controller (static / linear / circle / figure8).
In 'circle' mode, uses closed-loop radial stabilization via /ugv/odometry so the UGV orbits
strictly around the UAV takeoff origin (0, 0) at exact radius R with zero drift.
"""
import argparse
import math
import time
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry


def wrap_angle(a: float) -> float:
    return (a + math.pi) % (2.0 * math.pi) - math.pi


def quat_xyzw_to_yaw(q) -> float:
    siny = 2.0 * (q.w * q.z + q.x * q.y)
    cosy = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
    return math.atan2(siny, cosy)


class UGVMotionController(Node):
    def __init__(self, mode: str, speed: float, radius: float, rate_hz: float = 20.0):
        super().__init__("ugv_motion_controller")
        self.mode = mode
        self.speed = speed
        self.radius = max(radius, 0.8)
        self.pub = self.create_publisher(Twist, "/ugv/cmd_vel", 10)
        self.create_subscription(Odometry, "/ugv/odometry", self._cb_odom, 10)

        self.odom_pose = None  # (x, y, yaw) in Gazebo ENU
        self.t0 = time.monotonic()
        self.timer = self.create_timer(1.0 / rate_hz, self._on_timer)
        self.get_logger().info(
            f"UGV Motion Controller started: mode={mode}, speed={speed:.2f} m/s, radius={self.radius:.2f} m"
        )

    def _cb_odom(self, msg: Odometry):
        p = msg.pose.pose.position
        yaw = quat_xyzw_to_yaw(msg.pose.pose.orientation)
        self.odom_pose = (float(p.x), float(p.y), yaw)

    def _on_timer(self):
        t = time.monotonic() - self.t0
        msg = Twist()
        if self.mode == "static":
            pass
        elif self.mode == "linear":
            # 往返直线匀速巡航（避免跑出 60m 场地），每 16 秒反向一次
            period = 32.0
            phase = t % period
            direction = 1.0 if phase < (period / 2.0) else -1.0
            msg.linear.x = direction * self.speed
        elif self.mode == "circle":
            # 以原点 (0, 0) 为圆心、半径 self.radius 的闭环稳径逆时针圆周运动
            omega_ff = self.speed / self.radius
            msg.linear.x = self.speed
            if self.odom_pose is not None:
                x, y, yaw = self.odom_pose
                r = math.hypot(x, y)
                phi = math.atan2(y, x)
                # 径向误差 e_r = R - r：偏内则略向外切，偏外则略向内切
                e_r = self.radius - r
                psi_des = wrap_angle(phi + math.pi / 2.0 - math.atan(0.85 * e_r))
                e_psi = wrap_angle(psi_des - yaw)
                msg.angular.z = max(-1.5, min(1.5, omega_ff + 1.6 * e_psi))
            else:
                msg.angular.z = omega_ff
        elif self.mode == "figure8":
            omega = self.speed / max(self.radius, 1.0)
            msg.linear.x = self.speed
            msg.angular.z = 0.8 * omega * math.sin(0.5 * omega * t)
        self.pub.publish(msg)

    def stop(self):
        if rclpy.ok():
            try:
                self.pub.publish(Twist())
            except Exception:
                pass


def main():
    parser = argparse.ArgumentParser(description="Control UGV landing platform motion via /ugv/cmd_vel.")
    parser.add_argument("--mode", choices=["static", "linear", "circle", "figure8"], default="circle")
    parser.add_argument("--speed", type=float, default=0.5, help="Linear speed in m/s (e.g., 0.3, 0.5, 0.8)")
    parser.add_argument("--radius", type=float, default=2.2, help="Orbit radius in meters around origin (0,0)")
    args = parser.parse_args()

    rclpy.init()
    node = UGVMotionController(args.mode, args.speed, args.radius)
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        node.stop()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
