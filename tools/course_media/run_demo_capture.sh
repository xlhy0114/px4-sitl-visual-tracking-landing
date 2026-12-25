#!/usr/bin/env bash
set -euo pipefail

# Captures a real closed-loop autonomous moving-target landing flight with:
#   - 1280x720 3D Gazebo overview camera (/demo_cam/image)
#   - 640x480 downward YOLO11n+ByteTrack + <1.8m bullseye (+fine) HUD (/vision/debug_image)
#   - Full 20 Hz ground-truth & control CSV log (demo_video_flight.csv)

EXP_NAME="demo_video_flight"
OUT_DIR="$HOME/PX4_SITL_uav/video_work/capture_flight"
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
  # Gracefully flush recorder first if running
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

echo "=== [1/6] Starting MicroXRCEAgent ==="
MicroXRCEAgent udp4 -p 8888 > /tmp/demo_agent.log 2>&1 &
AGENT_PID=$!
sleep 0.5

echo "=== [2/6] Starting Gazebo Harmonic headless with 3D overview camera ==="
gz sim -r -s "$HOME/PX4_SITL_uav/worlds/uav_landing_world_demo.sdf" > /tmp/demo_gz.log 2>&1 &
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
  tail -n 20 /tmp/demo_gz.log || true
  exit 1
fi

echo "=== [3/6] Starting PX4 SITL (x500_mono_cam_down) ==="
cd "$HOME/PX4-Autopilot/build/px4_sitl_default/rootfs"
HEADLESS=1 PX4_SYS_AUTOSTART=4001 PX4_SIM_MODEL=gz_x500_mono_cam_down PX4_GZ_WORLD=uav_landing_world \
  "$HOME/PX4-Autopilot/build/px4_sitl_default/bin/px4" -d > /tmp/demo_px4.log 2>&1 &
PX4_PID=$!

for i in $(seq 1 30); do
  if gz topic -l 2>/dev/null | grep -q "^/camera$" && gz topic -l 2>/dev/null | grep -q "^/demo_cam/image$" && ros2 topic list 2>/dev/null | grep -q "/fmu/out/vehicle_local_position"; then
    echo "[OK] PX4 + Gazebo + /camera + /demo_cam/image online (${i}s)"
    break
  fi
  sleep 1
done

echo "=== [4/6] Starting ros_gz_bridge (incl. /demo_cam/image) ==="
ros2 run ros_gz_bridge parameter_bridge \
  /camera@sensor_msgs/msg/Image[gz.msgs.Image \
  /camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo \
  /demo_cam/image@sensor_msgs/msg/Image[gz.msgs.Image \
  /ugv/cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist \
  /ugv/odometry@nav_msgs/msg/Odometry[gz.msgs.Odometry \
  /uav/odometry@nav_msgs/msg/Odometry[gz.msgs.Odometry \
  > /tmp/demo_bridge.log 2>&1 &
BRIDGE_PID=$!
sleep 1.5

echo "=== [5/6] Starting UGV circular motion (R=2.2m, 0.5 m/s) + Perception (publish_debug_image=true) + MultiView Recorder ==="
python3 "$HOME/PX4_SITL_uav/scripts/ugv_motion_controller.py" --mode circle --speed 0.5 --radius 2.2 > /tmp/demo_ugv.log 2>&1 &
UGV_PID=$!

ros2 run uav_visual_landing perception_node --ros-args \
  -p tracker_mode:="yolo11_bytetrack" \
  -p img_noise_std:=0.0 \
  -p alt_noise_std:=0.0 \
  -p publish_debug_image:=true \
  > /tmp/demo_perc.log 2>&1 &
PERC_PID=$!
sleep 3.0

python3 "$HOME/PX4_SITL_uav/scripts/record_demo_flight.py" --out-dir "$OUT_DIR" > /tmp/demo_rec.log 2>&1 &
REC_PID=$!
sleep 1.0

echo "=== [6/6] Running 5-State Offboard Landing Mission (ParamGroup 2) ==="
ros2 run uav_visual_landing offboard_landing_node --ros-args \
  -p exp_name:="$EXP_NAME" \
  -p tracker_mode:="yolo11_bytetrack" \
  -p param_group:=2 \
  -p track_duration_sec:=9.0 \
  -p max_mission_sec:=85.0 \
  -p ugv_speed_label:="0.5" \
  -p wind_label:="none"

# Keep recording 1.5s wall-clock extra after touchdown disarm to show resting on pad!
sleep 2.0
echo "=== Mission & Multi-View Capture Complete! ==="
cat "$HOME/PX4_SITL_uav/results/runs/${EXP_NAME}_summary.json" || true
echo ""
wc -l "$OUT_DIR/cam3d_index.jsonl" "$OUT_DIR/hud_index.jsonl" || true
