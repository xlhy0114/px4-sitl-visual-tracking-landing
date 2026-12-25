#!/usr/bin/env python3
"""
5-State Finite State Machine PX4 Offboard Tracking & Autonomous Landing Controller
with Lost-Target Go-Around Safety Protection and Quantitative CSV/JSON Experiment Logger.

States:
  1. TAKEOFF_HOVER    : Arm + Offboard climb to search altitude
  2. SEARCH_ACQUIRE   : Search pattern until N consecutive target detections lock
  3. TRACK_ALTITUDE   : Constant-altitude dynamic tracking (PID + optional target velocity feedforward)
  4. FUNNEL_DESCEND   : Cone safety-funnel constrained alignment & descent (with go-around on target loss)
  5. TOUCHDOWN_DISARM : Final soft touchdown & disarm on landing deck + export metrics

Control Parameter Groups:
  - param_group=1 : Conservative smooth PID without velocity feedforward
  - param_group=2 : Tuned PID with low-pass-filtered target velocity feedforward
"""
import csv
import json
import math
import os
import time
from enum import Enum
from pathlib import Path

import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy, HistoryPolicy
from std_msgs.msg import String
from nav_msgs.msg import Odometry
from px4_msgs.msg import (
    OffboardControlMode,
    TrajectorySetpoint,
    VehicleCommand,
    VehicleLocalPosition,
    VehicleOdometry,
    VehicleStatus,
)


class FlightState(Enum):
    TAKEOFF_HOVER = "TAKEOFF_HOVER"
    SEARCH_ACQUIRE = "SEARCH_ACQUIRE"
    TRACK_ALTITUDE = "TRACK_ALTITUDE"
    FUNNEL_DESCEND = "FUNNEL_DESCEND"
    TOUCHDOWN_DISARM = "TOUCHDOWN_DISARM"
    DONE = "DONE"


def quat_wxyz_to_euler_deg(q):
    """Return (roll_deg, pitch_deg, yaw_deg) from PX4 [w, x, y, z]."""
    w, x, y, z = float(q[0]), float(q[1]), float(q[2]), float(q[3])
    sinr = 2.0 * (w * x + y * z)
    cosr = 1.0 - 2.0 * (x * x + y * y)
    roll = math.atan2(sinr, cosr)

    sinp = max(-1.0, min(1.0, 2.0 * (w * y - z * x)))
    pitch = math.asin(sinp)

    siny = 2.0 * (w * z + x * y)
    cosy = 1.0 - 2.0 * (y * y + z * z)
    yaw = math.atan2(siny, cosy)
    return math.degrees(roll), math.degrees(pitch), math.degrees(yaw)


def clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


class OffboardLandingNode(Node):
    def __init__(self):
        super().__init__("offboard_landing_node")

        self.declare_parameter("exp_name", "exp_default")
        self.declare_parameter("tracker_mode", "yolo11_bytetrack")
        self.declare_parameter("param_group", 2)             # 1: conservative no-FF | 2: tuned velocity-FF
        self.declare_parameter("takeoff_alt", 5.0)
        self.declare_parameter("track_duration_sec", 12.0)   # steady-state tracking evaluation phase
        self.declare_parameter("pad_height_m", 0.24)
        self.declare_parameter("lost_timeout_sec", 1.8)
        self.declare_parameter("max_mission_sec", 95.0)
        self.declare_parameter("ugv_speed_label", 0.0)
        self.declare_parameter("wind_label", "none")
        self.declare_parameter("results_dir", str(Path.home() / "PX4_SITL_uav" / "results" / "runs"))

        self.exp_name = self.get_parameter("exp_name").get_parameter_value().string_value
        self.tracker_mode = self.get_parameter("tracker_mode").get_parameter_value().string_value
        self.param_group = self.get_parameter("param_group").get_parameter_value().integer_value
        self.takeoff_alt = self.get_parameter("takeoff_alt").get_parameter_value().double_value
        self.track_duration = self.get_parameter("track_duration_sec").get_parameter_value().double_value
        self.pad_h = self.get_parameter("pad_height_m").get_parameter_value().double_value
        self.lost_timeout = self.get_parameter("lost_timeout_sec").get_parameter_value().double_value
        self.max_mission_sec = self.get_parameter("max_mission_sec").get_parameter_value().double_value
        self.ugv_speed_label = self.get_parameter("ugv_speed_label").get_parameter_value().double_value
        self.wind_label = self.get_parameter("wind_label").get_parameter_value().string_value
        self.results_dir = Path(self.get_parameter("results_dir").get_parameter_value().string_value)
        self.results_dir.mkdir(parents=True, exist_ok=True)

        # Configure the 2 control parameter groups
        if self.param_group == 1:
            # Parameter Group 1: Conservative smooth PID, NO target velocity feedforward
            self.kp_xy = 0.45
            self.ki_xy = 0.00
            self.kd_xy = 0.04
            self.k_ff = 0.00
            self.v_xy_max = 1.15
            self.max_accel_xy = 1.4
            self.kp_z = 0.85
            self.descend_fast = 0.42
            self.descend_mid = 0.30
            self.descend_slow = 0.22
        else:
            # Parameter Group 2: Optimized PID + responsive filtered target velocity feedforward (tuned for circular orbit)
            self.kp_xy = 1.05
            self.ki_xy = 0.05
            self.kd_xy = 0.18
            self.k_ff = 0.92
            self.v_xy_max = 2.20
            self.max_accel_xy = 3.0
            self.kp_z = 1.20
            self.descend_fast = 0.65
            self.descend_mid = 0.42
            self.descend_slow = 0.26

        self.get_logger().info(
            f"OffboardLandingNode init | exp={self.exp_name} | tracker={self.tracker_mode} | "
            f"param_group={self.param_group} (Kp={self.kp_xy}, Ki={self.ki_xy}, Kd={self.kd_xy}, Kff={self.k_ff})"
        )

        px4_qos = QoSProfile(
            reliability=ReliabilityPolicy.BEST_EFFORT,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
            history=HistoryPolicy.KEEP_LAST,
            depth=1,
        )

        # Publishers to PX4 uORB via Micro-XRCE-DDS
        self.pub_offboard = self.create_publisher(OffboardControlMode, "/fmu/in/offboard_control_mode", px4_qos)
        self.pub_sp = self.create_publisher(TrajectorySetpoint, "/fmu/in/trajectory_setpoint", px4_qos)
        self.pub_cmd = self.create_publisher(VehicleCommand, "/fmu/in/vehicle_command", px4_qos)

        # Subscribers
        self.create_subscription(VehicleStatus, "/fmu/out/vehicle_status", self._cb_status, px4_qos)
        self.create_subscription(VehicleLocalPosition, "/fmu/out/vehicle_local_position", self._cb_lpos, px4_qos)
        self.create_subscription(VehicleOdometry, "/fmu/out/vehicle_odometry", self._cb_odom, px4_qos)
        self.create_subscription(String, "/vision/target_estimate", self._cb_vision, 10)
        # Ground truth from Gazebo (strictly for quantitative evaluation logging, NEVER used in control!)
        self.create_subscription(Odometry, "/uav/odometry", self._cb_uav_gt, 10)
        self.create_subscription(Odometry, "/ugv/odometry", self._cb_ugv_gt, 10)

        # PX4 internal state
        self.nav_state = 0
        self.arming_state = 0
        self.lpos_valid = False
        self.sim_time_s = 0.0
        self.sim_t0_s = None
        self.uav_n = 0.0
        self.uav_e = 0.0
        self.uav_z = 0.0
        self.uav_vz = 0.0
        self.z_ground_ref = None
        self.alt_agl = 0.0
        self.takeoff_yaw = math.pi / 2.0  # East (Gazebo +X)
        self.yaw_captured = False
        self.roll_deg = 0.0
        self.pitch_deg = 0.0
        self.yaw_deg = 90.0

        # Ground truth in NED (ENU -> NED: N=y, E=x, D=-z)
        self.uav_gt_ned = None
        self.ugv_gt_ned = None

        # Vision target state
        self.vis_valid = False
        self.vis_stamp_ns = 0
        self.vis_last_valid_t = None
        self.vis_dn = 0.0
        self.vis_de = 0.0
        self.vis_dd = 0.0
        self.vis_u = 0.0
        self.vis_v = 0.0
        self.vis_bw = 0.0
        self.vis_bh = 0.0
        self.vis_conf = 0.0
        self.vis_infer_ms = 0.0
        self.vis_src = ""
        self.consec_valid_frames = 0
        self.consec_lost_frames = 0

        # PID + target velocity feedforward estimator state
        self.int_n = 0.0
        self.int_e = 0.0
        self.prev_dn = 0.0
        self.prev_de = 0.0
        self.prev_err_t = None
        self.prev_tgt_world = None
        self.prev_tgt_t = None
        self.est_tgt_vn = 0.0
        self.est_tgt_ve = 0.0
        self.est_tgt_an = 0.0
        self.est_tgt_ae = 0.0
        self.prev_vel_est_t = None
        self.prev_est_vn = 0.0
        self.prev_est_ve = 0.0
        self.frozen_tgt_vn = 0.0
        self.frozen_tgt_ve = 0.0
        self.frozen_tgt_an = 0.0
        self.frozen_tgt_ae = 0.0
        self.last_cmd_vn = 0.0
        self.last_cmd_ve = 0.0

        # FSM state (all timers use Gazebo's strictly monotonic ODE sim clock from /uav/odometry)
        self.state = FlightState.TAKEOFF_HOVER
        self.t_start = time.monotonic()
        self.state_enter_t = 0.0
        self.hover_stable_t = None
        self.touchdown_enter_t = None
        self.setpoint_ticks = 0
        self.last_arm_cmd_t = -10.0
        self.go_around_count = 0
        self.go_around_climbing = False

        # Search waypoints in NED covering R=2.2m circle around origin (0,0)
        self.search_wps = [
            (1.55, 1.55),
            (2.2, 0.0),
            (1.55, -1.55),
            (0.0, -2.2),
            (-1.55, -1.55),
            (-2.2, 0.0),
            (-1.55, 1.55),
            (0.0, 2.2),
        ]
        self.search_wp_idx = 0

        # CSV logging buffer
        self.log_rows = []
        self.finished = False
        self.mission_outcome = "running"

        self.dt = 0.05  # 20 Hz control loop
        self.timer = self.create_timer(self.dt, self._control_loop)

    def _now_us(self) -> int:
        return int(self.get_clock().now().nanoseconds // 1000)

    def _cb_status(self, msg: VehicleStatus):
        self.nav_state = int(msg.nav_state)
        self.arming_state = int(msg.arming_state)

    def _sim_now(self) -> float:
        """Return strictly monotonic Gazebo simulation time in seconds (immune to RTF slowdowns and PX4 timesync jumps)."""
        if self.sim_t0_s is not None:
            return max(0.0, self.sim_time_s - self.sim_t0_s)
        return 0.0

    def _cb_lpos(self, msg: VehicleLocalPosition):
        if msg.xy_valid and msg.z_valid:
            self.lpos_valid = True
            self.uav_n = float(msg.x)
            self.uav_e = float(msg.y)
            self.uav_z = float(msg.z)
            self.uav_vz = float(msg.vz)
            if self.z_ground_ref is None:
                self.z_ground_ref = float(msg.z)
            self.alt_agl = max(0.0, -(self.uav_z - self.z_ground_ref))
            if not self.yaw_captured:
                self.takeoff_yaw = float(msg.heading)
                self.yaw_captured = True

    def _cb_odom(self, msg: VehicleOdometry):
        self.roll_deg, self.pitch_deg, self.yaw_deg = quat_wxyz_to_euler_deg(msg.q)

    def _cb_uav_gt(self, msg: Odometry):
        # Strictly monotonic Gazebo ODE physics clock with single-step jump protection
        t_gz = float(msg.header.stamp.sec) + float(msg.header.stamp.nanosec) * 1e-9
        if t_gz > 0.0:
            if self.sim_t0_s is None:
                self.sim_t0_s = t_gz
                self.sim_time_s = t_gz
                self.last_arm_cmd_t = -10.0
                self.state_enter_t = 0.0
            else:
                dt_gz = t_gz - self.sim_time_s
                if 0.0 <= dt_gz <= 1.0:
                    self.sim_time_s = t_gz
        p = msg.pose.pose.position
        self.uav_gt_ned = (float(p.y), float(p.x), -float(p.z))

    def _cb_ugv_gt(self, msg: Odometry):
        p = msg.pose.pose.position
        self.ugv_gt_ned = (float(p.y), float(p.x), -float(p.z))

    def _cb_vision(self, msg: String):
        try:
            d = json.loads(msg.data)
        except Exception:
            return
        now = self._sim_now()
        self.vis_stamp_ns = int(d.get("stamp_ns", 0))
        self.vis_infer_ms = float(d.get("infer_ms", 0.0))
        self.vis_src = str(d.get("src", ""))

        if d.get("valid", False):
            self.vis_valid = True
            self.vis_last_valid_t = now
            self.vis_dn = float(d["dn"])
            self.vis_de = float(d["de"])
            self.vis_dd = float(d["dd"])
            self.vis_u = float(d["u"])
            self.vis_v = float(d["v"])
            self.vis_bw = float(d.get("bw", 0.0))
            self.vis_bh = float(d.get("bh", 0.0))
            self.vis_conf = float(d["conf"])
            self.consec_valid_frames += 1
            self.consec_lost_frames = 0

            # Estimate target horizontal velocity & centripetal acceleration using PX4 SIM TIME (RTF-invariant!)
            # With coarse-to-fine bullseye refinement (+fine), visual center remains accurate down to h_pad ~ 0.45m!
            fine_active = self.vis_src.endswith("+fine")
            bbox_clipped = (not fine_active) and ((self.vis_bw > 500.0) or (self.vis_bh > 375.0))
            if self.lpos_valid and (not bbox_clipped) and (self.alt_agl - self.pad_h > 0.48):
                tgt_n = self.uav_n + self.vis_dn
                tgt_e = self.uav_e + self.vis_de
                if self.prev_tgt_world is not None and self.prev_tgt_t is not None:
                    dt_v = now - self.prev_tgt_t
                    if 0.02 <= dt_v <= 0.60:
                        raw_vn = clamp((tgt_n - self.prev_tgt_world[0]) / dt_v, -1.5, 1.5)
                        raw_ve = clamp((tgt_e - self.prev_tgt_world[1]) / dt_v, -1.5, 1.5)
                        alpha = 0.35
                        new_vn = (1.0 - alpha) * self.est_tgt_vn + alpha * raw_vn
                        new_ve = (1.0 - alpha) * self.est_tgt_ve + alpha * raw_ve
                        if self.prev_vel_est_t is not None:
                            dt_a = now - self.prev_vel_est_t
                            if 0.04 <= dt_a <= 0.80:
                                raw_an = clamp((new_vn - self.prev_est_vn) / dt_a, -0.6, 0.6)
                                raw_ae = clamp((new_ve - self.prev_est_ve) / dt_a, -0.6, 0.6)
                                beta = 0.18
                                self.est_tgt_an = (1.0 - beta) * self.est_tgt_an + beta * raw_an
                                self.est_tgt_ae = (1.0 - beta) * self.est_tgt_ae + beta * raw_ae
                        self.prev_est_vn = new_vn
                        self.prev_est_ve = new_ve
                        self.prev_vel_est_t = now
                        self.est_tgt_vn = new_vn
                        self.est_tgt_ve = new_ve
                self.prev_tgt_world = (tgt_n, tgt_e)
                self.prev_tgt_t = now
        else:
            self.vis_valid = False
            self.consec_valid_frames = 0
            self.consec_lost_frames += 1

    def _send_vehicle_cmd(self, command: int, param1: float = 0.0, param2: float = 0.0):
        msg = VehicleCommand()
        msg.timestamp = self._now_us()
        msg.param1 = float(param1)
        msg.param2 = float(param2)
        msg.command = int(command)
        msg.target_system = 1
        msg.target_component = 1
        msg.source_system = 1
        msg.source_component = 1
        msg.from_external = True
        self.pub_cmd.publish(msg)

    def _publish_offboard_velocity(self, vn: float, ve: float, vd: float):
        ocm = OffboardControlMode()
        ocm.timestamp = self._now_us()
        ocm.position = False
        ocm.velocity = True
        ocm.acceleration = False
        ocm.attitude = False
        ocm.body_rate = False
        self.pub_offboard.publish(ocm)

        sp = TrajectorySetpoint()
        sp.timestamp = self._now_us()
        sp.position = [float("nan"), float("nan"), float("nan")]
        sp.velocity = [float(vn), float(ve), float(vd)]
        sp.acceleration = [float("nan"), float("nan"), float("nan")]
        sp.yaw = float(self.takeoff_yaw)
        sp.yawspeed = 0.0
        self.pub_sp.publish(sp)

    def _compute_xy_pid_ff(self, now: float):
        """Compute horizontal velocity (vn, ve) from visual relative error (dn, de) + velocity feedforward."""
        dn, de = self.vis_dn, self.vis_de
        if self.prev_err_t is not None:
            dt_e = max(0.02, min(0.25, now - self.prev_err_t))
            ddn = clamp((dn - self.prev_dn) / dt_e, -3.0, 3.0)
            dde = clamp((de - self.prev_de) / dt_e, -3.0, 3.0)
            self.int_n = clamp(self.int_n + dn * dt_e, -1.5, 1.5)
            self.int_e = clamp(self.int_e + de * dt_e, -1.5, 1.5)
        else:
            ddn, dde = 0.0, 0.0

        self.prev_dn, self.prev_de = dn, de
        self.prev_err_t = now

        vn = self.kp_xy * dn + self.ki_xy * self.int_n + self.kd_xy * ddn + self.k_ff * self.est_tgt_vn
        ve = self.kp_xy * de + self.ki_xy * self.int_e + self.kd_xy * dde + self.k_ff * self.est_tgt_ve

        speed = math.hypot(vn, ve)
        if speed > self.v_xy_max:
            scale = self.v_xy_max / speed
            vn *= scale
            ve *= scale

        # Smooth acceleration slew-rate limiter (prevents sudden pitch jerk pushing target out of 60 deg FOV)
        dv_max = self.max_accel_xy * self.dt
        dvn = vn - self.last_cmd_vn
        dve = ve - self.last_cmd_ve
        dv = math.hypot(dvn, dve)
        if dv > dv_max and dv > 1e-6:
            vn = self.last_cmd_vn + dvn * (dv_max / dv)
            ve = self.last_cmd_ve + dve * (dv_max / dv)
        return vn, ve

    def _transition(self, new_state: FlightState, now: float, reason: str = ""):
        if new_state != self.state:
            self.get_logger().info(f"[FSM] {self.state.value} -> {new_state.value} ({reason})")
            self.state = new_state
            self.state_enter_t = now
            self.int_n = 0.0
            self.int_e = 0.0
            self.prev_err_t = None

    def _control_loop(self):
        if self.finished:
            return

        now = self._sim_now()
        elapsed = now
        if elapsed > self.max_mission_sec:
            self.get_logger().warn(f"Mission timeout ({self.max_mission_sec}s sim-time), landing/finishing.")
            self.mission_outcome = "timeout"
            self._finish_and_export()
            return

        vn, ve, vd = 0.0, 0.0, 0.0
        if self.vis_last_valid_t is not None:
            lost_dur = max(0.0, now - self.vis_last_valid_t)
        else:
            lost_dur = 999.0
        target_fresh = self.vis_valid and (lost_dur < 0.80)
        # Dual-condition lost-target check: require BOTH consecutive missed frames AND sim-time timeout (or hard 4s blackout)
        lost_confirmed = (self.consec_lost_frames >= 12 and lost_dur > self.lost_timeout) or (lost_dur > 4.0)
        h_pad = max(0.0, self.alt_agl - self.pad_h)
        vis_err_xy = math.hypot(self.vis_dn, self.vis_de) if target_fresh else float("nan")

        # 1. TAKEOFF_HOVER
        if self.state == FlightState.TAKEOFF_HOVER:
            self.setpoint_ticks += 1
            if self.setpoint_ticks >= 15 and (now - self.last_arm_cmd_t) > 1.0:
                if self.nav_state != 14:  # NAVIGATION_STATE_OFFBOARD = 14
                    self._send_vehicle_cmd(VehicleCommand.VEHICLE_CMD_DO_SET_MODE, 1.0, 6.0)
                if self.arming_state != 2:  # ARMING_STATE_ARMED = 2
                    self._send_vehicle_cmd(VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM, 1.0, 0.0)
                self.last_arm_cmd_t = now

            if self.lpos_valid:
                err_z = self.takeoff_alt - self.alt_agl
                vd = clamp(-self.kp_z * err_z, -1.6, 0.8)
                # Hold near spawn horizontally
                vn = clamp(-0.5 * self.uav_n, -0.6, 0.6)
                ve = clamp(-0.5 * self.uav_e, -0.6, 0.6)
                if abs(err_z) < 0.25 and self.arming_state == 2:
                    if self.hover_stable_t is None:
                        self.hover_stable_t = now
                    elif (now - self.hover_stable_t) >= 0.8:
                        self._transition(FlightState.SEARCH_ACQUIRE, now, f"alt={self.alt_agl:.2f}m stable")
                else:
                    self.hover_stable_t = None

        # 2. SEARCH_ACQUIRE
        elif self.state == FlightState.SEARCH_ACQUIRE:
            err_z = self.takeoff_alt - self.alt_agl
            vd = clamp(-self.kp_z * err_z, -1.2, 0.8)

            if self.go_around_climbing and self.alt_agl < 3.2:
                # Climb straight up to safe altitude first during go-around
                vn, ve = 0.0, 0.0
            else:
                self.go_around_climbing = False
                if self.consec_valid_frames >= 3 and target_fresh:
                    self._transition(FlightState.TRACK_ALTITUDE, now, f"locked conf={self.vis_conf:.2f}")
                else:
                    wp_n, wp_e = self.search_wps[self.search_wp_idx]
                    dn_wp = wp_n - self.uav_n
                    de_wp = wp_e - self.uav_e
                    dist_wp = math.hypot(dn_wp, de_wp)
                    if dist_wp < 0.45:
                        self.search_wp_idx = (self.search_wp_idx + 1) % len(self.search_wps)
                    else:
                        spd = min(1.3, 0.7 * dist_wp)
                        vn = spd * dn_wp / dist_wp
                        ve = spd * de_wp / dist_wp

        # 3. TRACK_ALTITUDE
        elif self.state == FlightState.TRACK_ALTITUDE:
            err_z = self.takeoff_alt - self.alt_agl
            vd = clamp(-self.kp_z * err_z, -1.0, 0.8)
            in_track_t = now - self.state_enter_t

            if target_fresh:
                vn, ve = self._compute_xy_pid_ff(now)
                if in_track_t >= self.track_duration and (vis_err_xy < 0.75 or in_track_t >= self.track_duration + 6.0):
                    self._transition(FlightState.FUNNEL_DESCEND, now, f"tracked {in_track_t:.1f}s, err={vis_err_xy:.2f}m")
            else:
                # Hold velocity feedforward briefly, else go back to search
                vn = 0.5 * self.k_ff * self.est_tgt_vn
                ve = 0.5 * self.k_ff * self.est_tgt_ve
                if lost_confirmed:
                    self.go_around_count += 1
                    self._transition(FlightState.SEARCH_ACQUIRE, now, f"lost target ({self.consec_lost_frames}f, {lost_dur:.1f}s)")

        # 4. FUNNEL_DESCEND
        elif self.state == FlightState.FUNNEL_DESCEND:
            r_funnel = max(0.20, 0.14 * h_pad)

            if target_fresh:
                vn, ve = self._compute_xy_pid_ff(now)
                if h_pad > 2.0:
                    vd_nom = self.descend_fast
                elif h_pad > 0.9:
                    vd_nom = self.descend_mid
                else:
                    vd_nom = 0.42

                if vis_err_xy <= r_funnel:
                    vd = vd_nom
                elif vis_err_xy <= 1.6 * r_funnel:
                    # Smooth tapered descent near funnel boundary to prevent mid-air deadlock
                    vd = 0.40 * vd_nom
                else:
                    # Far outside safety funnel: pause descent and re-center first
                    vd = 0.0

                if h_pad <= 0.46 and vis_err_xy <= 0.18:
                    self.touchdown_enter_t = now
                    self.frozen_tgt_vn = self.est_tgt_vn
                    self.frozen_tgt_ve = self.est_tgt_ve
                    self.frozen_tgt_an = self.est_tgt_an
                    self.frozen_tgt_ae = self.est_tgt_ae
                    self._transition(FlightState.TOUCHDOWN_DISARM, now, f"bullseye commit h_pad={h_pad:.2f}m err={vis_err_xy:.2f}m")
            else:
                # Near-deck commit if already aligned right above pad
                if h_pad <= 0.55 and math.hypot(self.prev_dn, self.prev_de) <= 0.22:
                    self.touchdown_enter_t = now
                    self.frozen_tgt_vn = self.est_tgt_vn
                    self.frozen_tgt_ve = self.est_tgt_ve
                    self.frozen_tgt_an = self.est_tgt_an
                    self.frozen_tgt_ae = self.est_tgt_ae
                    self._transition(FlightState.TOUCHDOWN_DISARM, now, f"near-deck commit h_pad={h_pad:.2f}m")
                elif lost_confirmed:
                    # Lost-target go-around safety protection
                    self.go_around_count += 1
                    self.go_around_climbing = True
                    self._transition(FlightState.SEARCH_ACQUIRE, now, f"GO-AROUND lost ({self.consec_lost_frames}f, {lost_dur:.1f}s) at h={h_pad:.2f}m")
                else:
                    # Briefly hold altitude & drift with last target velocity estimate
                    vn = 0.6 * self.k_ff * self.est_tgt_vn
                    ve = 0.6 * self.k_ff * self.est_tgt_ve
                    vd = 0.0

        # 5. TOUCHDOWN_DISARM
        elif self.state == FlightState.TOUCHDOWN_DISARM:
            # Constant-acceleration terminal prediction + fine bullseye residual correction all the way down!
            td_elapsed = now - (self.touchdown_enter_t or now)
            pred_vn = clamp(self.frozen_tgt_vn + self.frozen_tgt_an * td_elapsed, -1.6, 1.6)
            pred_ve = clamp(self.frozen_tgt_ve + self.frozen_tgt_ae * td_elapsed, -1.6, 1.6)
            if target_fresh and self.vis_src.endswith("+fine"):
                vn = clamp(pred_vn + 1.2 * self.vis_dn, -1.8, 1.8)
                ve = clamp(pred_ve + 1.2 * self.vis_de, -1.8, 1.8)
            else:
                vn = pred_vn
                ve = pred_ve
            vd = 0.75
            if (h_pad <= 0.14 and td_elapsed >= 0.25) or td_elapsed >= 1.2:
                # Force disarm immediately on deck so moving UGV does not tip drone
                self._send_vehicle_cmd(VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM, 0.0, 21196.0)
                self.mission_outcome = "landed"
                self._transition(FlightState.DONE, now, f"touchdown h_pad={h_pad:.2f}m")
                self._finish_and_export()
                return

        self.last_cmd_vn = vn
        self.last_cmd_ve = ve
        self._publish_offboard_velocity(vn, ve, vd)

        # Control end-to-end latency from vision message timestamp to control command publish
        ctrl_latency_ms = 0.0
        if self.vis_stamp_ns > 0:
            ctrl_latency_ms = (self.get_clock().now().nanoseconds - self.vis_stamp_ns) / 1e6
            if ctrl_latency_ms > 500.0 or ctrl_latency_ms < 0.0:
                ctrl_latency_ms = self.vis_infer_ms

        # Log full telemetry row
        uav_n_gt, uav_e_gt, uav_d_gt = self.uav_gt_ned if self.uav_gt_ned else (self.uav_n, self.uav_e, -self.alt_agl)
        ugv_n_gt, ugv_e_gt, ugv_d_gt = self.ugv_gt_ned if self.ugv_gt_ned else (0.0, 3.0, 0.0)
        true_dn = ugv_n_gt - uav_n_gt
        true_de = ugv_e_gt - uav_e_gt
        true_err_xy = math.hypot(true_dn, true_de)
        ranging_err_xy = math.hypot(self.vis_dn - true_dn, self.vis_de - true_de) if target_fresh else float("nan")
        tilt_deg = math.hypot(self.roll_deg, self.pitch_deg)

        self.log_rows.append({
            "time_s": round(elapsed, 3),
            "state": self.state.value,
            "uav_gt_n": round(uav_n_gt, 4),
            "uav_gt_e": round(uav_e_gt, 4),
            "uav_gt_alt": round(-uav_d_gt, 4),
            "ugv_gt_n": round(ugv_n_gt, 4),
            "ugv_gt_e": round(ugv_e_gt, 4),
            "true_dn": round(true_dn, 4),
            "true_de": round(true_de, 4),
            "true_err_xy": round(true_err_xy, 4),
            "vis_valid": int(target_fresh),
            "vis_src": self.vis_src,
            "vis_u": round(self.vis_u, 2),
            "vis_v": round(self.vis_v, 2),
            "vis_dn": round(self.vis_dn, 4),
            "vis_de": round(self.vis_de, 4),
            "vis_dd": round(self.vis_dd, 4),
            "ranging_err_xy": "" if math.isnan(ranging_err_xy) else round(ranging_err_xy, 4),
            "cmd_vn": round(vn, 3),
            "cmd_ve": round(ve, 3),
            "cmd_vd": round(vd, 3),
            "roll_deg": round(self.roll_deg, 2),
            "pitch_deg": round(self.pitch_deg, 2),
            "tilt_deg": round(tilt_deg, 2),
            "infer_ms": round(self.vis_infer_ms, 2),
            "ctrl_latency_ms": round(ctrl_latency_ms, 2),
        })

    def _finish_and_export(self):
        self.finished = True
        csv_path = self.results_dir / f"{self.exp_name}.csv"
        if self.log_rows:
            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=list(self.log_rows[0].keys()))
                writer.writeheader()
                writer.writerows(self.log_rows)

        # Compute quantitative metrics
        track_rows = [r for r in self.log_rows if r["state"] == "TRACK_ALTITUDE"]
        desc_rows = [r for r in self.log_rows if r["state"] in ("TRACK_ALTITUDE", "FUNNEL_DESCEND")]
        # Steady-state tracking window: last 7.5s of TRACK_ALTITUDE (after initial lock convergence)
        if track_rows:
            t_end_tr = track_rows[-1]["time_s"]
            steady_rows = [r for r in track_rows if r["time_s"] >= t_end_tr - 7.5]
        else:
            steady_rows = []

        def calc_rmse_mae(rows):
            if not rows:
                return float("nan"), float("nan"), float("nan")
            errs = np.array([r["true_err_xy"] for r in rows], dtype=np.float64)
            return float(np.sqrt(np.mean(errs ** 2))), float(np.mean(np.abs(errs))), float(np.max(errs))

        tr_rmse, tr_mae, tr_max = calc_rmse_mae(steady_rows)
        all_rmse, all_mae, _ = calc_rmse_mae(desc_rows)

        rng_errs = [float(r["ranging_err_xy"]) for r in desc_rows if r["ranging_err_xy"] != ""]
        rng_rmse = float(np.sqrt(np.mean(np.square(rng_errs)))) if rng_errs else float("nan")

        infer_list = [r["infer_ms"] for r in desc_rows if r["infer_ms"] > 0]
        lat_list = [r["ctrl_latency_ms"] for r in desc_rows if r["ctrl_latency_ms"] > 0]
        tilts = [r["tilt_deg"] for r in desc_rows] if desc_rows else [0.0]

        touchdown_err = self.log_rows[-1]["true_err_xy"] if self.log_rows else float("nan")
        # Landing success: landed outcome AND touchdown within 0.45m of pad center (1.0m x 1.0m deck)
        success = bool(self.mission_outcome == "landed" and touchdown_err <= 0.45)

        valid_ratio = (
            sum(r["vis_valid"] for r in desc_rows) / len(desc_rows)
            if desc_rows else 0.0
        )

        # Attitude & tracking overshoot metrics:
        #   - max_tilt_deg: peak roll/pitch combined tilt angle (deg)
        #   - attitude_overshoot_pct: peak exceedance relative to 10 deg nominal linear-attitude design bound (%)
        max_tilt = float(np.max(tilts))
        mean_tilt = float(np.mean(tilts))
        overshoot_pct = max(0.0, (max_tilt - 10.0) / 10.0 * 100.0)

        summary = {
            "exp_name": self.exp_name,
            "tracker_mode": self.tracker_mode,
            "param_group": self.param_group,
            "ugv_speed_mps": self.ugv_speed_label,
            "wind": self.wind_label,
            "outcome": self.mission_outcome,
            "success": success,
            "touchdown_err_xy_m": round(touchdown_err, 4),
            "track_rmse_xy_m": round(tr_rmse, 4) if not math.isnan(tr_rmse) else None,
            "track_mae_xy_m": round(tr_mae, 4) if not math.isnan(tr_mae) else None,
            "track_max_err_m": round(tr_max, 4) if not math.isnan(tr_max) else None,
            "overall_rmse_xy_m": round(all_rmse, 4) if not math.isnan(all_rmse) else None,
            "ranging_rmse_xy_m": round(rng_rmse, 4) if not math.isnan(rng_rmse) else None,
            "mean_infer_ms": round(float(np.mean(infer_list)), 2) if infer_list else None,
            "mean_ctrl_latency_ms": round(float(np.mean(lat_list)), 2) if lat_list else None,
            "p95_ctrl_latency_ms": round(float(np.percentile(lat_list, 95)), 2) if lat_list else None,
            "max_tilt_deg": round(max_tilt, 2),
            "mean_tilt_deg": round(mean_tilt, 2),
            "attitude_overshoot_pct": round(overshoot_pct, 1),
            "target_valid_ratio": round(valid_ratio, 4),
            "go_around_count": self.go_around_count,
            "total_time_s": round(self.log_rows[-1]["time_s"], 2) if self.log_rows else 0.0,
            "csv_path": str(csv_path),
        }

        json_path = self.results_dir / f"{self.exp_name}_summary.json"
        json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

        self.get_logger().info(
            "\n==================== 实验运行汇总 ====================\n"
            + json.dumps(summary, indent=2, ensure_ascii=False)
            + "\n======================================================"
        )
        # Immediate clean process exit so automated runner scripts finish cleanly
        os._exit(0)


def main(args=None):
    rclpy.init(args=args)
    node = OffboardLandingNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        if not node.finished:
            node.mission_outcome = "interrupted"
            node._finish_and_export()
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
