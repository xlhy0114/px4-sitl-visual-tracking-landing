#!/usr/bin/env bash
set -euo pipefail

# Parameterized multi-view closed-loop flight recorder for tracking algorithm comparison video.
# Usage: bash run_tracker_cmp_capture.sh <exp_name> <tracker_mode> <ugv_mode> <ugv_speed>

EXP_NAME="${1:?Missing exp_name}"
TRACKER_MODE="${2:?Missing tracker_mode (yolo11_bytetrack|yolov8_kcf)}"
UGV_MODE="${3:?Missing ugv_mode (static|circle)}"
UGV_SPEED="${4:-0.0}"

OUT_DIR="$HOME/PX4_SITL_uav/video_work/tracker_cmp/${EXP_NAME}"
rm -rf "$OUT_DIR"
mkdir -p "$OUT_DIR"

export PATH="$HOME/.local/bin:$(echo "$PATH" | tr ":" "\n" | grep -v "^/mnt/" | paste -sd ":" -)"
unset MESA_D3D12_DEFAULT_ADAPTER_NAME
export GZ_SIM_RESOURCE_PATH="$HOME/PX4_SITL_uav/models:$HOME/PX4_SITL_uav/worlds:$HOME/PX4-Autopilot/Tools/simulation/gz/models:$HOME/PX4-Autopilot/Tools/simulation/gz/worlds"
export FASTRTPS_DEFAULT_PROFILES_FILE="$HOME/PX4_SITL_uav/config/fastdds_localhost.xml"

set +u
source /opt/ros/humble/setup.bash
source "$HOME/ws_uav/install/setup.bash"
set -u

kill_all_sim_procs() {
  if [ -n "${REC_PID:-}" ]; then
    kill -INT "$REC_PID" 2>/dev/null || true
    sleep 0.6
  fi
  kill ${REC_PID:-} ${CTRL_PID:-} ${PERC_PID:-} ${UGV_PID:-} ${BRIDGE_PID:-} ${PX4_PID:-} ${GZ_PID:-} ${AGENT_PID:-} 2>/dev/null || true
  pkill -9 -x px4 2>/dev/null || true
  pkill -9 -x MicroXRCEAgent 2>/dev/null || true
  pkill -9 -x ruby 2>/dev/null || true
  pkill -9 -f "[r]os_gz_bridge/parameter_bridge" 2>/dev/null || true
  pkill -9 -f "[l]ib/uav_visual_landing/perception_node" 2>/dev/null || true
  pkill -9 -f "[l]ib/uav_visual_landing/offboard_landing_node" 2>/dev/null || true
  pkill -9 -f "[u]gv_motion_controller.py" 2>/dev/null || true
  pkill -9 -f "[r]ecord_demo_flight.py" 2>/dev/null || true
}
trap kill_all_sim_procs EXIT INT TERM

kill_all_sim_procs
sleep 0.6

echo "============================================================"
echo "  Capturing: $EXP_NAME | tracker=$TRACKER_MODE | ugv=$UGV_MODE ($UGV_SPEED m/s)"
echo "============================================================"

MicroXRCEAgent udp4 -p 8888 > "/tmp/${EXP_NAME}_agent.log" 2>&1 &
AGENT_PID=$!
sleep 0.5

gz sim -r -s "$HOME/PX4_SITL_uav/worlds/uav_landing_world_demo.sdf" > "/tmp/${EXP_NAME}_gz.log" 2>&1 &
GZ_PID=$!

GZ_READY=0
for i in $(seq 1 30); do
  if gz topic -l 2>/dev/null | grep -q "^/world/uav_landing_world/clock$"; then
    GZ_READY=1
    break
  fi
  sleep 0.5
done
if [ "$GZ_READY" != "1" ]; then
  echo "[ERROR] Gazebo failed to start:"
  tail -n 20 "/tmp/${EXP_NAME}_gz.log" || true
  exit 1
fi

cd "$HOME/PX4-Autopilot/build/px4_sitl_default/rootfs"
HEADLESS=1 PX4_SYS_AUTOSTART=4001 PX4_SIM_MODEL=gz_x500_mono_cam_down PX4_GZ_WORLD=uav_landing_world \
  "$HOME/PX4-Autopilot/build/px4_sitl_default/bin/px4" -d > "/tmp/${EXP_NAME}_px4.log" 2>&1 &
PX4_PID=$!

for i in $(seq 1 30); do
  if gz topic -l 2>/dev/null | grep -q "^/camera$" && gz topic -l 2>/dev/null | grep -q "^/demo_cam/image$" && ros2 topic list 2>/dev/null | grep -q "/fmu/out/vehicle_local_position"; then
    echo "[OK] PX4 + Gazebo + /camera + /demo_cam/image online (${i}s)"
    break
  fi
  sleep 1
done

ros2 run ros_gz_bridge parameter_bridge \
  /camera@sensor_msgs/msg/Image[gz.msgs.Image \
  /camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo \
  /demo_cam/image@sensor_msgs/msg/Image[gz.msgs.Image \
  /ugv/cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist \
  /ugv/odometry@nav_msgs/msg/Odometry[gz.msgs.Odometry \
  /uav/odometry@nav_msgs/msg/Odometry[gz.msgs.Odometry \
  > "/tmp/${EXP_NAME}_bridge.log" 2>&1 &
BRIDGE_PID=$!
sleep 1.5

python3 "$HOME/PX4_SITL_uav/scripts/ugv_motion_controller.py" --mode "$UGV_MODE" --speed "$UGV_SPEED" --radius 2.2 > "/tmp/${EXP_NAME}_ugv.log" 2>&1 &
UGV_PID=$!

ros2 run uav_visual_landing perception_node --ros-args \
  -p tracker_mode:="$TRACKER_MODE" \
  -p img_noise_std:=0.0 \
  -p alt_noise_std:=0.0 \
  -p publish_debug_image:=true \
  > "/tmp/${EXP_NAME}_perc.log" 2>&1 &
PERC_PID=$!
sleep 3.0

python3 "$HOME/PX4_SITL_uav/scripts/record_demo_flight.py" --out-dir "$OUT_DIR" > "/tmp/${EXP_NAME}_rec.log" 2>&1 &
REC_PID=$!
sleep 1.0

ros2 run uav_visual_landing offboard_landing_node --ros-args \
  -p exp_name:="$EXP_NAME" \
  -p tracker_mode:="$TRACKER_MODE" \
  -p param_group:=2 \
  -p track_duration_sec:=9.0 \
  -p max_mission_sec:=85.0 \
  -p ugv_speed_label:="$UGV_SPEED" \
  -p wind_label:="none"

sleep 2.0
echo "=== Capture Complete: $EXP_NAME ==="
cat "$HOME/PX4_SITL_uav/results/runs/${EXP_NAME}_summary.json" || true
echo ""
wc -l "$OUT_DIR/cam3d_index.jsonl" "$OUT_DIR/hud_index.jsonl" || true
