#!/usr/bin/env bash
set -euo pipefail

echo "============================================================"
echo "  Step 2: 修复 WSL2 DDS 通信 + 安装 Gazebo Harmonic 与 ROS 桥接"
echo "============================================================"

if [ ! -f /opt/ros/humble/setup.bash ]; then
  echo "[ERROR] 未检测到 /opt/ros/humble/setup.bash，请先完成 Step 1！"
  exit 1
fi

# 1. 修复 WSL2 镜像网络 + TUN 代理下 Fast-DDS 组播被吞的问题
echo "[1/4] 开启 lo 网卡 MULTICAST 并配置开机自启（systemd）..."
sudo ip link set lo multicast on

sudo tee /etc/systemd/system/wsl-lo-multicast.service > /dev/null <<'EOF'
[Unit]
Description=Enable multicast on loopback interface for ROS 2 Fast-DDS in WSL2
After=network.target

[Service]
Type=oneshot
ExecStart=/sbin/ip link set lo multicast on
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now wsl-lo-multicast.service

# 写入 ~/.bashrc 让 ROS 2 与 Micro-XRCE-DDS-Agent 共用 127.0.0.1 配置
FASTDDS_XML="$HOME/PX4_SITL_uav/config/fastdds_localhost.xml"
if ! grep -Fq "FASTRTPS_DEFAULT_PROFILES_FILE" ~/.bashrc; then
  {
    echo ""
    echo "# WSL2 Fast-DDS localhost profile (works for both ROS 2 and MicroXRCEAgent)"
    echo "export FASTRTPS_DEFAULT_PROFILES_FILE=$FASTDDS_XML"
  } >> ~/.bashrc
fi

# 立即验收 ROS 2 talker/listener 通信
echo "[1/4] 验收 ROS 2 本地 DDS 发布/订阅通信..."
set +u
source /opt/ros/humble/setup.bash
export FASTRTPS_DEFAULT_PROFILES_FILE="$FASTDDS_XML"
set -u

timeout 4 stdbuf -oL ros2 run demo_nodes_cpp talker > /tmp/ros2_t_check.log 2>&1 &
sleep 1
timeout 3 stdbuf -oL ros2 run demo_nodes_cpp listener > /tmp/ros2_l_check.log 2>&1 &
wait 2>/dev/null || true

if grep -q "I heard:" /tmp/ros2_l_check.log; then
  echo "[OK] ROS 2 通信验收通过："
  grep "I heard:" /tmp/ros2_l_check.log | head -n 2
else
  echo "[WARN] listener 暂未收到消息，详细日志："
  cat /tmp/ros2_l_check.log
fi
rm -f /tmp/ros2_t_check.log /tmp/ros2_l_check.log

# 2. 添加 OSRF Gazebo Harmonic GPG 密钥与官方源
# 注：gz-harmonic 与 ros-humble-ros-gzharmonic 均由 OSRF 官方源提供
echo ""
echo "[2/4] 配置 OSRF Gazebo Harmonic 密钥与软件源..."
sudo curl -sSL https://packages.osrfoundation.org/gazebo.gpg \
  -o /usr/share/keyrings/pkgs-osrf-archive-keyring.gpg

echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/pkgs-osrf-archive-keyring.gpg] https://packages.osrfoundation.org/gazebo/ubuntu-stable $(lsb_release -cs) main" \
  | sudo tee /etc/apt/sources.list.d/gazebo-stable.list > /dev/null

# 3. 安装 gz-harmonic、ros-humble-ros-gzharmonic 及 OpenGL 诊断工具 mesa-utils
echo "[3/4] 安装 gz-harmonic、ros-humble-ros-gzharmonic 与 mesa-utils..."
sudo apt-get update
sudo apt-get install -y gz-harmonic ros-humble-ros-gzharmonic mesa-utils

# 4. 验收检查
echo "[4/4] 执行 Step 2 验收检查..."
echo ""
echo "==================== Step 2 验收检查 ===================="
echo "lo 网卡标志:"
ip link show lo | head -n 1
echo ""
echo "Gazebo 版本:"
gz sim --version
echo ""
echo "已安装的 ros_gzharmonic 功能包:"
ros2 pkg list | grep ros_gz || true
echo ""
echo "OpenGL 渲染器检测 (glxinfo):"
glxinfo -B 2>/dev/null | grep -E "OpenGL vendor|OpenGL renderer|OpenGL version|direct rendering" || true
echo "========================================================="
echo ""
echo "[下一步 3D 弹窗测试] 请先刷新环境并测试 Gazebo Harmonic 弹窗："
echo "  source ~/.bashrc"
echo "  1) 默认渲染（推荐先测）: gz sim shapes.sdf"
echo "  2) 若出现黑屏/闪退兜底: gz sim --render-engine ogre shapes.sdf"
echo "  3) 极端兜底（纯软件渲染）: LIBGL_ALWAYS_SOFTWARE=1 gz sim --render-engine ogre shapes.sdf"
echo "看到 3D 几何体场景正常显示后关闭窗口即可，然后回复我进入 Step 3！"
