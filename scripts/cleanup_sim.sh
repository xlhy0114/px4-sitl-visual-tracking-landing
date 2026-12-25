#!/usr/bin/env bash
# 一键查看并彻底清理所有残留的 PX4 / Gazebo / ROS 2 仿真相关后台进程
set -euo pipefail

echo "=== 清理前检查残留进程 ==="
ps aux | grep -E "px4|MicroXRCEAgent|gz sim|parameter_bridge|perception_node|offboard_landing_node|ugv_motion_controller|vision_hud_viewer|wind_injector|rqt_image_view" | grep -v grep || echo "(当前无残留进程)"

echo ""
echo "=== 执行强制清理 ==="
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
sleep 0.4

echo "=== 清理后复查 ==="
ps aux | grep -E "px4|MicroXRCEAgent|gz sim|parameter_bridge|perception_node|offboard_landing_node|ugv_motion_controller|vision_hud_viewer|wind_injector|rqt_image_view" | grep -v grep || echo "[OK] 全部清理干净，0 个残留进程！"
