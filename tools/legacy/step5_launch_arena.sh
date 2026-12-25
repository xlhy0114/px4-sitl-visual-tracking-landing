#!/usr/bin/env bash
set -euo pipefail

echo "============================================================"
echo "  Step 5: 启动自定义仿真场地 (uav_landing_world + UGV靶标车)"
echo "============================================================"

export PATH="$HOME/.local/bin:$(echo "$PATH" | tr ":" "\n" | grep -v "^/mnt/" | paste -sd ":" -)"
unset MESA_D3D12_DEFAULT_ADAPTER_NAME
export GZ_SIM_RESOURCE_PATH="$HOME/PX4_SITL_uav/models:$HOME/PX4_SITL_uav/worlds:$HOME/PX4-Autopilot/Tools/simulation/gz/models:$HOME/PX4-Autopilot/Tools/simulation/gz/worlds${GZ_SIM_RESOURCE_PATH:+:$GZ_SIM_RESOURCE_PATH}"
export FASTRTPS_DEFAULT_PROFILES_FILE="$HOME/PX4_SITL_uav/config/fastdds_localhost.xml"

set +u
source /opt/ros/humble/setup.bash
source "$HOME/ws_uav/install/setup.bash"
set -u

UGV_MODE="${1:-static}"
UGV_SPEED="${2:-0.5}"

cleanup() {
  echo ""
  echo "[INFO] 正在清理仿真进程..."
  kill ${UGV_PID:-} ${BRIDGE_PID:-} ${PX4_PID:-} ${GZ_PID:-} ${AGENT_PID:-} 2>/dev/null || true
  pkill -9 -x ruby 2>/dev/null || true
  pkill -9 -x px4 2>/dev/null || true
  pkill -9 -x MicroXRCEAgent 2>/dev/null || true
}
trap cleanup EXIT INT TERM

pkill -9 -x ruby 2>/dev/null || true
pkill -9 -x px4 2>/dev/null || true
pkill -9 -x MicroXRCEAgent 2>/dev/null || true
sleep 0.5

echo "[1/5] 启动 MicroXRCEAgent (UDP 8888)..."
MicroXRCEAgent udp4 -p 8888 > /tmp/arena_agent.log 2>&1 &
AGENT_PID=$!
sleep 1

echo "[2/5] 启动自定义 Gazebo Harmonic 仿真世界 (uav_landing_world.sdf)..."
gz sim -r "$HOME/PX4_SITL_uav/worlds/uav_landing_world.sdf" > /tmp/arena_gz.log 2>&1 &
GZ_PID=$!

for i in $(seq 1 25); do
  if gz topic -l 2>/dev/null | grep -q "^/world/uav_landing_world/clock$"; then
    echo "      [OK] 第 ${i} 秒：uav_landing_world 已启动！"
    break
  fi
  sleep 1
done

echo "[3/5] 启动 PX4 SITL 并挂载 x500_mono_cam_down 到 uav_landing_world..."
cd "$HOME/PX4-Autopilot/build/px4_sitl_default/rootfs"
PX4_SYS_AUTOSTART=4001 PX4_SIM_MODEL=gz_x500_mono_cam_down PX4_GZ_WORLD=uav_landing_world \
  "$HOME/PX4-Autopilot/build/px4_sitl_default/bin/px4" -d > /tmp/arena_px4.log 2>&1 &
PX4_PID=$!

for i in $(seq 1 25); do
  if gz topic -l 2>/dev/null | grep -q "^/camera$" && ros2 topic list 2>/dev/null | grep -q "/fmu/out/vehicle_status"; then
    echo "      [OK] 第 ${i} 秒：PX4 无人机与下视相机全部上线！"
    break
  fi
  sleep 1
done

echo "[4/5] 启动全套 ros_gz_bridge（相机 + UGV速度控制 + UAV/UGV 真值里程计 + 仿真时钟）..."
ros2 run ros_gz_bridge parameter_bridge \
  /camera@sensor_msgs/msg/Image[gz.msgs.Image \
  /camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo \
  /ugv/cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist \
  /ugv/odometry@nav_msgs/msg/Odometry[gz.msgs.Odometry \
  /uav/odometry@nav_msgs/msg/Odometry[gz.msgs.Odometry \
  /world/uav_landing_world/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock \
  > /tmp/arena_bridge.log 2>&1 &
BRIDGE_PID=$!
sleep 2

echo "[5/5] 启动 UGV 靶标车控制器（当前模式: ${UGV_MODE}, 速度: ${UGV_SPEED} m/s）..."
if [ "$UGV_MODE" != "static" ]; then
  python3 "$HOME/PX4_SITL_uav/scripts/ugv_motion_controller.py" --mode "$UGV_MODE" --speed "$UGV_SPEED" &
  UGV_PID=$!
fi

echo ""
echo "============================================================"
echo "  仿真场地已全面就绪！可按 Ctrl+C 一键关闭全部进程。"
echo "  提示：切换移动模式示例："
echo "    bash ~/PX4_SITL_uav/scripts/step5_launch_arena.sh linear 0.5"
echo "    bash ~/PX4_SITL_uav/scripts/step5_launch_arena.sh circle 0.6"
echo "============================================================"
wait $GZ_PID
