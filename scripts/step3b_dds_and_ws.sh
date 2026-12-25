#!/usr/bin/env bash
set -euo pipefail

echo "============================================================"
echo "  Step 3B: 编译 Micro-XRCE-DDS-Agent (v2.4.2) + ws_uav"
echo "============================================================"

AGENT_DIR="$HOME/Micro-XRCE-DDS-Agent"
WS_DIR="$HOME/ws_uav"

# 关键防坑：清除 PATH 中的 /mnt/c/*（防止 CMake 误抓 Windows Anaconda/MinGW 头文件或库）
export PATH="$(echo "$PATH" | tr ':' '\n' | grep -v '^/mnt/' | paste -sd ':' -)"
export CMAKE_IGNORE_PREFIX_PATH="/mnt/c"

# 1. 拉取并编译安装 Micro-XRCE-DDS-Agent v2.4.2
echo "[1/4] 拉取并编译 Micro-XRCE-DDS-Agent (v2.4.2)..."
if [ ! -d "$AGENT_DIR/.git" ]; then
  git clone --branch v2.4.2 --depth 1 \
    https://github.com/eProsima/Micro-XRCE-DDS-Agent.git "$AGENT_DIR"
else
  echo "检测到已有 $AGENT_DIR，跳过 clone..."
fi

# 修复上游 eProsima/Fast-DDS 删除 2.12.x 分支导致的 checkout 失败，改为固定发布标签 v2.12.2
sed -i 's/set(_fastdds_tag 2\.12\.x)/set(_fastdds_tag v2.12.2)/g' "$AGENT_DIR/CMakeLists.txt"

mkdir -p "$AGENT_DIR/build"
cd "$AGENT_DIR/build"
cmake ..
make -j4
sudo make install
sudo ldconfig /usr/local/lib/

# 2. 创建 ROS 2 工作空间 ~/ws_uav 并拉取 px4_msgs & px4_ros_com (均锁定 release/1.15)
echo "[2/4] 拉取 px4_msgs (release/1.15) 与 px4_ros_com (release/1.15) 到 $WS_DIR/src ..."
mkdir -p "$WS_DIR/src"
cd "$WS_DIR/src"

if [ ! -d "$WS_DIR/src/px4_msgs/.git" ]; then
  git clone --branch release/1.15 --single-branch \
    https://github.com/PX4/px4_msgs.git
else
  git -C "$WS_DIR/src/px4_msgs" checkout release/1.15
fi

if [ ! -d "$WS_DIR/src/px4_ros_com/.git" ]; then
  git clone --branch release/1.15 --single-branch \
    https://github.com/PX4/px4_ros_com.git
else
  git -C "$WS_DIR/src/px4_ros_com" checkout release/1.15
fi

# 3. 严格限核编译 ws_uav（防止 px4_msgs 编译在 8GB 内存下 OOM）
echo "[3/4] 限核编译 ~/ws_uav (--parallel-workers 2, MAKEFLAGS=-j2)..."
set +u
source /opt/ros/humble/setup.bash
set -u

cd "$WS_DIR"
MAKEFLAGS="-j2" CMAKE_BUILD_PARALLEL_LEVEL=2 colcon build --parallel-workers 2

# 4. 自动写入 ~/.bashrc 并验收
echo "[4/4] 配置 ~/.bashrc 自动加载 ~/ws_uav/install/setup.bash 并验收..."
if ! grep -Fq "source ~/ws_uav/install/setup.bash" ~/.bashrc && ! grep -Fq "source $WS_DIR/install/setup.bash" ~/.bashrc; then
  {
    echo ""
    echo "# PX4 ROS 2 workspace (px4_msgs & px4_ros_com)"
    echo "source $WS_DIR/install/setup.bash"
  } >> ~/.bashrc
fi

set +u
source "$WS_DIR/install/setup.bash"
set -u

echo ""
echo "==================== Step 3B 验收检查 ===================="
echo "MicroXRCEAgent 路径: $(which MicroXRCEAgent)"
echo "已编译工作空间包:"
ros2 pkg list | grep -E "^px4_" || true
echo "px4_msgs 接口总数: $(ros2 interface list | grep -c 'px4_msgs/msg/')"
echo "关键 Offboard 消息抽查:"
ros2 interface list | grep -E "px4_msgs/msg/(OffboardControlMode|TrajectorySetpoint|VehicleCommand|VehicleLocalPosition|VehicleOdometry|VehicleStatus)$" || true
echo "=========================================================="
echo "[OK] Step 3B 完成！请把验收输出发给助手，准备进入 Step 3C。"
