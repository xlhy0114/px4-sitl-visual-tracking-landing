#!/usr/bin/env bash
set -euo pipefail

echo "============================================================"
echo "  Step 4: PX4 SITL (x500_mono_cam_down) + DDS + 相机首次点火"
echo "============================================================"

export PATH="$HOME/.local/bin:$(echo "$PATH" | tr ":" "\n" | grep -v "^/mnt/" | paste -sd ":" -)"
export GZ_SIM_RESOURCE_PATH="$HOME/PX4_SITL_uav/models:$HOME/PX4_SITL_uav/worlds${GZ_SIM_RESOURCE_PATH:+:$GZ_SIM_RESOURCE_PATH}"
export FASTRTPS_DEFAULT_PROFILES_FILE="$HOME/PX4_SITL_uav/config/fastdds_localhost.xml"

set +u
source /opt/ros/humble/setup.bash
source "$HOME/ws_uav/install/setup.bash"
set -u

cleanup() {
  echo ""
  echo "[INFO] 正在清理所有仿真子进程..."
  kill ${VIEWER_PID:-} ${BRIDGE_PID:-} ${PX4_PID:-} ${AGENT_PID:-} 2>/dev/null || true
  pkill -9 -f "[g]z sim" 2>/dev/null || true
  pkill -9 -x px4 2>/dev/null || true
  pkill -9 -x MicroXRCEAgent 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# 先清理可能残留的旧进程
pkill -9 -f "[g]z sim" 2>/dev/null || true
pkill -9 -x px4 2>/dev/null || true
pkill -9 -x MicroXRCEAgent 2>/dev/null || true
sleep 0.5

echo "[1/4] 启动 MicroXRCEAgent (UDP 8888)..."
MicroXRCEAgent udp4 -p 8888 > /tmp/uav_agent.log 2>&1 &
AGENT_PID=$!
sleep 1

echo "[2/4] 启动 PX4 SITL + Gazebo Harmonic GUI (x500_mono_cam_down)..."
cd "$HOME/PX4-Autopilot/build/px4_sitl_default/rootfs"
PX4_SYS_AUTOSTART=4001 PX4_SIM_MODEL=gz_x500_mono_cam_down PX4_GZ_WORLD=default \
  "$HOME/PX4-Autopilot/build/px4_sitl_default/bin/px4" -d > /tmp/uav_px4.log 2>&1 &
PX4_PID=$!

echo "      等待 Gazebo /camera 与 PX4 /fmu/out/vehicle_status 上线..."
for i in $(seq 1 30); do
  if gz topic -l 2>/dev/null | grep -q "^/camera$" && ros2 topic list 2>/dev/null | grep -q "/fmu/out/vehicle_status"; then
    echo "      [OK] 第 ${i} 秒上线成功！"
    break
  fi
  sleep 1
done

echo "[3/4] 启动 ros_gz_bridge (/camera & /camera_info -> ROS 2)..."
ros2 run ros_gz_bridge parameter_bridge \
  /camera@sensor_msgs/msg/Image[gz.msgs.Image \
  /camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo \
  > /tmp/uav_bridge.log 2>&1 &
BRIDGE_PID=$!
sleep 2

echo "[4/4] 执行快速遥测与相机验收 + 打开实时下视画面预览..."
python3 "$HOME/PX4_SITL_uav/scripts/step4_verify_headless.py" || true

echo ""
echo "[提示] 即将打开 rqt_image_view 实时下视相机窗口（同时 Gazebo 3D 窗口已弹出）。"
echo "       验收完毕后关闭窗口或在此终端按 Ctrl+C 即可一键退出全部进程。"
ros2 run rqt_image_view rqt_image_view /camera &
VIEWER_PID=$!
wait $VIEWER_PID
