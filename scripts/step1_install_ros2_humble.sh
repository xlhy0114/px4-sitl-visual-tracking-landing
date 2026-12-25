#!/usr/bin/env bash
set -euo pipefail

echo "============================================================"
echo "  Step 1: Ubuntu 22.04 换清华源 + 安装 ROS 2 Humble Desktop"
echo "============================================================"

# 1. 备份并切换 Ubuntu 22.04 (jammy) 清华 TUNA 镜像源
if [ ! -f /etc/apt/sources.list.bak.orig ]; then
  echo "[1/5] 备份原始 /etc/apt/sources.list -> /etc/apt/sources.list.bak.orig"
  sudo cp /etc/apt/sources.list /etc/apt/sources.list.bak.orig
else
  echo "[1/5] 已存在原始备份 /etc/apt/sources.list.bak.orig，跳过备份"
fi

echo "[2/5] 写入清华大学 Ubuntu 22.04 (jammy) 镜像源..."
sudo tee /etc/apt/sources.list > /dev/null <<'EOF'
# 清华大学 TUNA Ubuntu 22.04 (jammy) 镜像源
deb https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ jammy main restricted universe multiverse
deb https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ jammy-updates main restricted universe multiverse
deb https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ jammy-backports main restricted universe multiverse
deb https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ jammy-security main restricted universe multiverse
EOF

sudo apt-get update
sudo apt-get install -y curl gnupg lsb-release ca-certificates software-properties-common

# 2. 配置 ROS 2 Humble 清华镜像源与 GPG 密钥
echo "[3/5] 配置 ROS 2 Humble GPG 密钥与软件源（清华镜像）..."
sudo curl -sSL https://mirrors.tuna.tsinghua.edu.cn/rosdistro/ros.key \
  -o /usr/share/keyrings/ros-archive-keyring.gpg

echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/ros-archive-keyring.gpg] https://mirrors.tuna.tsinghua.edu.cn/ros2/ubuntu $(. /etc/os-release && echo "$UBUNTU_CODENAME") main" \
  | sudo tee /etc/apt/sources.list.d/ros2.list > /dev/null

# 3. 安装 ROS 2 Humble Desktop 与开发工具
echo "[4/5] 安装 ros-humble-desktop、ros-dev-tools 与 python3-pip（约 1~2 GB，请稍候）..."
sudo apt-get update
sudo apt-get upgrade -y
sudo apt-get install -y ros-humble-desktop ros-dev-tools python3-pip

# 4. 写入 ~/.bashrc 自动加载 ROS 2 环境（幂等）
echo "[5/5] 配置 ~/.bashrc 自动加载 /opt/ros/humble/setup.bash ..."
if ! grep -Fq "source /opt/ros/humble/setup.bash" ~/.bashrc; then
  {
    echo ""
    echo "# ROS 2 Humble environment"
    echo "source /opt/ros/humble/setup.bash"
  } >> ~/.bashrc
fi

echo ""
echo "==================== Step 1 验收检查 ===================="
# setup.bash 中部分变量可能未预设，临时关闭 nounset
set +u
source /opt/ros/humble/setup.bash
set -u

echo "ROS_DISTRO = ${ROS_DISTRO:-未设置}"
echo "ROS 2 已安装包数量 = $(ros2 pkg list | wc -l)"
echo "colcon 路径 = $(which colcon)"
echo "ros2 命令帮助预览:"
ros2 --help | head -n 5
echo "========================================================="
echo "[OK] Step 1 完成！请告知助手继续验收或直接运行 Step 2。"
