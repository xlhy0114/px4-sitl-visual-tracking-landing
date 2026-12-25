#!/usr/bin/env bash
set -euo pipefail

echo "============================================================"
echo "  Step 3A: 拉取并编译 PX4-Autopilot (release/1.15)"
echo "============================================================"

PX4_DIR="$HOME/PX4-Autopilot"
CONSTRAINT_FILE="$HOME/PX4_SITL_uav/config/pip_constraints.txt"

# 1. 全局配置 pip 清华源 + NumPy<2.0 约束（防止 ubuntu.sh 把 numpy 升到 2.x）
echo "[1/5] 配置 pip 清华镜像源与 numpy<2.0 保护约束..."
pip3 config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple
export PIP_INDEX_URL="https://pypi.tuna.tsinghua.edu.cn/simple"
export PIP_CONSTRAINT="$CONSTRAINT_FILE"

# 2. 拉取 PX4-Autopilot release/1.15 及子模块（支持断点续拉）
echo "[2/5] 拉取 PX4-Autopilot (release/1.15) 及子模块到 $PX4_DIR ..."
if [ ! -d "$PX4_DIR/.git" ]; then
  git clone --branch release/1.15 --single-branch --recursive \
    https://github.com/PX4/PX4-Autopilot.git "$PX4_DIR"
else
  echo "检测到已有 $PX4_DIR，检查分支并补全子模块..."
  cd "$PX4_DIR"
  git checkout release/1.15
  git submodule update --init --recursive
fi

# 3. 安装 PX4 依赖（严格跳过 sim-tools 防止破坏 Gazebo Harmonic，跳过 nuttx 省空间）
echo "[3/5] 运行 PX4 ubuntu.sh (--no-sim-tools --no-nuttx) 并补齐 SITL 所需非 Gazebo 库..."
bash "$PX4_DIR/Tools/setup/ubuntu.sh" --no-sim-tools --no-nuttx

# 补齐被 --no-sim-tools 跳过、但 PX4 SITL + Gazebo Harmonic 桥接仍需要的通用库
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  gstreamer1.0-plugins-bad \
  gstreamer1.0-plugins-base \
  gstreamer1.0-plugins-good \
  gstreamer1.0-plugins-ugly \
  gstreamer1.0-libav \
  libeigen3-dev \
  libgstreamer-plugins-base1.0-dev \
  libimage-exiftool-perl \
  libopencv-dev \
  libxml2-utils \
  pkg-config \
  protobuf-compiler \
  ccache

# 4. 限核编译 PX4 SITL 固件与 Gazebo Harmonic 桥接模块（不启动仿真，防止 8GB 内存 OOM）
# 关键防坑：清除 PATH 中的 /mnt/c/*（如 Windows Anaconda3），防止 CMake 误抓 Windows Protobuf 头文件
echo "[4/5] 预编译 PX4 SITL (px4_sitl_default，纯净 Linux PATH + 限制并行核数 -j4 防 OOM)..."
cd "$PX4_DIR"
export PATH="$(echo "$PATH" | tr ':' '\n' | grep -v '^/mnt/' | paste -sd ':' -)"
export CMAKE_IGNORE_PREFIX_PATH="/mnt/c"
export CMAKE_BUILD_PARALLEL_LEVEL=4
export NINJA_ARGS="-j4"
DONT_RUN=1 make px4_sitl_default

# 5. Step 3A 验收检查
echo "[5/5] 执行 Step 3A 验收检查..."
echo ""
echo "==================== Step 3A 验收检查 ===================="
echo "PX4 分支与提交: $(git -C "$PX4_DIR" rev-parse --abbrev-ref HEAD) @ $(git -C "$PX4_DIR" rev-parse --short HEAD)"
echo "PX4 SITL 二进制:"
ls -lh "$PX4_DIR/build/px4_sitl_default/bin/px4"
echo "gz_bridge 链接的 Gazebo 库:"
ldd "$PX4_DIR/build/px4_sitl_default/bin/px4" 2>/dev/null | grep -i gz | head -n 5 || true
echo "可用的 x500 相机机架:"
ls "$PX4_DIR/ROMFS/px4fmu_common/init.d-posix/airframes/" | grep -i "x500" || true
echo "NumPy 版本保护检查:"
python3 -c "import numpy; print('numpy =', numpy.__version__); assert int(numpy.__version__.split('.')[0]) < 2"
echo "Gazebo Harmonic 完整性检查:"
gz sim --version | head -n 1
echo "=========================================================="
echo "[OK] Step 3A 完成！请把验收输出发给助手，准备进入 Step 3B。"
