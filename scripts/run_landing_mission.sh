#!/usr/bin/env bash
set -euo pipefail

# Unified mission runner for both interactive GUI demos and automated headless experiments.
# Usage:
#   bash ~/PX4_SITL_uav/scripts/run_landing_mission.sh \
#     --exp demo_yolo11_static \
#     --tracker yolo11_bytetrack \
#     --param-group 2 \
#     --ugv-mode static --ugv-speed 0.0 \
#     --wind none --img-noise 0.0 --alt-noise 0.0 \
#     --gui 1

EXP_NAME="exp_test"
TRACKER="yolo11_bytetrack"
PARAM_GROUP="2"
UGV_MODE="circle"
UGV_SPEED="0.5"
UGV_RADIUS="2.2"
WIND_MODE="none"
IMG_NOISE="0.0"
ALT_NOISE="0.0"
TRACK_DUR="10.0"
MAX_SEC="90.0"
USE_GUI="0"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --exp) EXP_NAME="$2"; shift 2 ;;
    --tracker) TRACKER="$2"; shift 2 ;;
    --param-group) PARAM_GROUP="$2"; shift 2 ;;
    --ugv-mode) UGV_MODE="$2"; shift 2 ;;
    --ugv-speed) UGV_SPEED="$2"; shift 2 ;;
    --ugv-radius) UGV_RADIUS="$2"; shift 2 ;;
    --wind) WIND_MODE="$2"; shift 2 ;;
    --img-noise) IMG_NOISE="$2"; shift 2 ;;
    --alt-noise) ALT_NOISE="$2"; shift 2 ;;
    --track-dur) TRACK_DUR="$2"; shift 2 ;;
    --max-sec) MAX_SEC="$2"; shift 2 ;;
    --gui) USE_GUI="$2"; shift 2 ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

export PATH="$HOME/.local/bin:$(echo "$PATH" | tr ":" "\n" | grep -v "^/mnt/" | paste -sd ":" -)"
# 让 Gazebo GUI 走稳定的默认 Intel D3D12，把 RTX 3050 Ti 独显 100% 留给 PyTorch CUDA 推理，避免 WSLg "D3D12: Removing Device." 黑屏崩溃
unset MESA_D3D12_DEFAULT_ADAPTER_NAME
export GZ_SIM_RESOURCE_PATH="$HOME/PX4_SITL_uav/models:$HOME/PX4_SITL_uav/worlds:$HOME/PX4-Autopilot/Tools/simulation/gz/models:$HOME/PX4-Autopilot/Tools/simulation/gz/worlds"
export FASTRTPS_DEFAULT_PROFILES_FILE="$HOME/PX4_SITL_uav/config/fastdds_localhost.xml"

set +u
source /opt/ros/humble/setup.bash
source "$HOME/ws_uav/install/setup.bash"
set -u

kill_all_sim_procs() {
  kill ${VIEW_PID:-} ${CTRL_PID:-} ${PERC_PID:-} ${WIND_PID:-} ${UGV_PID:-} ${BRIDGE_PID:-} ${PX4_PID:-} ${GZ_PID:-} ${AGENT_PID:-} 2>/dev/null || true
  pkill -9 -x px4 2>/dev/null || true
  pkill -9 -x MicroXRCEAgent 2>/dev/null || true
  pkill -9 -x ruby 2>/dev/null || true
  pkill -9 -f "[r]os_gz_bridge/parameter_bridge" 2>/dev/null || true
  pkill -9 -f "[l]ib/uav_visual_landing/perception_node" 2>/dev/null || true
  pkill -9 -f "[l]ib/uav_visual_landing/offboard_landing_node" 2>/dev/null || true
  pkill -9 -f "[u]gv_motion_controller.py" 2>/dev/null || true
  pkill -9 -f "[v]ision_hud_viewer.py" 2>/dev/null || true
  pkill -9 -f "[w]ind_injector.py" 2>/dev/null || true
  pkill -9 -f "[r]qt_image_view" 2>/dev/null || true
}

cleanup() {
  kill_all_sim_procs
}
trap cleanup EXIT INT TERM

kill_all_sim_procs
sleep 0.6

echo "============================================================"
echo "  Mission: $EXP_NAME | Tracker: $TRACKER | ParamGroup: $PARAM_GROUP"
echo "  UGV: $UGV_MODE ($UGV_SPEED m/s) | Wind: $WIND_MODE | Noise(img=$IMG_NOISE, alt=$ALT_NOISE) | GUI=$USE_GUI"
echo "============================================================"

# 1. MicroXRCEAgent
MicroXRCEAgent udp4 -p 8888 > /tmp/run_agent.log 2>&1 &
AGENT_PID=$!
sleep 0.5

# 2. Gazebo Harmonic world
if [ "$USE_GUI" = "1" ]; then
  gz sim -r "$HOME/PX4_SITL_uav/worlds/uav_landing_world.sdf" > /tmp/run_gz.log 2>&1 &
else
  gz sim -r -s "$HOME/PX4_SITL_uav/worlds/uav_landing_world.sdf" > /tmp/run_gz.log 2>&1 &
fi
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
  echo "[ERROR] Gazebo 启动失败，请查看 /tmp/run_gz.log："
  tail -n 20 /tmp/run_gz.log 2>/dev/null || true
  exit 1
fi

# 3. PX4 SITL (x500_mono_cam_down)
cd "$HOME/PX4-Autopilot/build/px4_sitl_default/rootfs"
HEADLESS=1 PX4_SYS_AUTOSTART=4001 PX4_SIM_MODEL=gz_x500_mono_cam_down PX4_GZ_WORLD=uav_landing_world \
  "$HOME/PX4-Autopilot/build/px4_sitl_default/bin/px4" -d > /tmp/run_px4.log 2>&1 &
PX4_PID=$!

for i in $(seq 1 30); do
  if gz topic -l 2>/dev/null | grep -q "^/camera$" && ros2 topic list 2>/dev/null | grep -q "/fmu/out/vehicle_local_position"; then
    echo "[OK] PX4 + Gazebo 联调上线 (${i}s)"
    break
  fi
  sleep 1
done

# 4. ros_gz_bridge
ros2 run ros_gz_bridge parameter_bridge \
  /camera@sensor_msgs/msg/Image[gz.msgs.Image \
  /camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo \
  /ugv/cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist \
  /ugv/odometry@nav_msgs/msg/Odometry[gz.msgs.Odometry \
  /uav/odometry@nav_msgs/msg/Odometry[gz.msgs.Odometry \
  > /tmp/run_bridge.log 2>&1 &
BRIDGE_PID=$!
sleep 1.5

# 5. Optional Wind Injector
if [ "$WIND_MODE" != "none" ]; then
  python3 "$HOME/PX4_SITL_uav/scripts/wind_injector.py" --mode "$WIND_MODE" > /tmp/run_wind.log 2>&1 &
  WIND_PID=$!
fi

# 6. Optional UGV Motion Controller
if [ "$UGV_MODE" != "static" ]; then
  python3 "$HOME/PX4_SITL_uav/scripts/ugv_motion_controller.py" --mode "$UGV_MODE" --speed "$UGV_SPEED" --radius "$UGV_RADIUS" > /tmp/run_ugv.log 2>&1 &
  UGV_PID=$!
fi

# 7. Dual-mode Visual Perception Node
PUB_DBG="false"
if [ "$USE_GUI" = "1" ]; then PUB_DBG="true"; fi

ros2 run uav_visual_landing perception_node --ros-args \
  -p tracker_mode:="$TRACKER" \
  -p img_noise_std:="$IMG_NOISE" \
  -p alt_noise_std:="$ALT_NOISE" \
  -p publish_debug_image:="$PUB_DBG" \
  > /tmp/run_perception.log 2>&1 &
PERC_PID=$!
sleep 2.5

# Optional live vision HUD viewer in GUI mode (960x720 large resizable window)
if [ "$USE_GUI" = "1" ]; then
  python3 "$HOME/PX4_SITL_uav/scripts/vision_hud_viewer.py" --topic /vision/debug_image --width 960 --height 720 > /tmp/run_view.log 2>&1 &
  VIEW_PID=$!
fi

# 8. 5-State Offboard Landing Node (foreground; exits cleanly upon touchdown & CSV export)
ros2 run uav_visual_landing offboard_landing_node --ros-args \
  -p exp_name:="$EXP_NAME" \
  -p tracker_mode:="$TRACKER" \
  -p param_group:="$PARAM_GROUP" \
  -p track_duration_sec:="$TRACK_DUR" \
  -p max_mission_sec:="$MAX_SEC" \
  -p ugv_speed_label:="$UGV_SPEED" \
  -p wind_label:="$WIND_MODE"
