#!/usr/bin/env bash
set -euo pipefail

echo "============================================================"
echo "  Step 3C: 安装 PyTorch CUDA + Ultralytics + OpenCV Contrib"
echo "============================================================"

CONSTRAINT_FILE="$HOME/PX4_SITL_uav/config/pip_constraints.txt"
export PIP_INDEX_URL="https://pypi.tuna.tsinghua.edu.cn/simple"
export PIP_CONSTRAINT="$CONSTRAINT_FILE"

# 1. 安装 PyTorch 2.5.1 + CUDA 12.1（严禁安装 Linux NVIDIA 驱动，直接复用 WSL CUDA 直通）
echo "[1/4] 安装 PyTorch 2.5.1+cu121 与 torchvision 0.20.1+cu121（优先阿里云加速源）..."
if ! python3 -m pip install --user \
    torch==2.5.1+cu121 torchvision==0.20.1+cu121 \
    -f https://mirrors.aliyun.com/pytorch-wheels/cu121/; then
  echo "[WARN] 阿里云源安装未命中，自动切换 PyTorch 官方 cu121 源重试..."
  python3 -m pip install --user \
    torch==2.5.1+cu121 torchvision==0.20.1+cu121 \
    --index-url https://download.pytorch.org/whl/cu121
fi

# 2. 安装 Ultralytics (YOLO11n/YOLOv8n + ByteTrack) 及科研绘图/统计依赖
echo "[2/4] 安装 ultralytics、lapx、scipy、matplotlib、pandas、seaborn..."
python3 -m pip install --user \
  ultralytics \
  lapx \
  scipy \
  matplotlib \
  pandas \
  seaborn \
  pyyaml

# 3. 强制清理普通 opencv-python 避免覆盖 contrib，并安装 opencv-contrib-python + 锁死 numpy<2.0
echo "[3/4] 替换 opencv-python 为 opencv-contrib-python（支持 KCF）并锁死 numpy<2.0..."
python3 -m pip uninstall -y opencv-python opencv-python-headless 2>/dev/null || true
python3 -m pip install --user --force-reinstall "numpy==1.26.4" "opencv-contrib-python<4.11"

# 4. 联合验收检查（在同一 Python 3.10 + ROS 2 环境下全部实测）
echo "[4/4] 执行 Step 3C 联合验收检查..."
set +u
source /opt/ros/humble/setup.bash
if [ -f "$HOME/ws_uav/install/setup.bash" ]; then
  source "$HOME/ws_uav/install/setup.bash"
fi
set -u

python3 - <<'PYEOF'
import sys
import numpy as np
import cv2
import torch
import ultralytics
from cv_bridge import CvBridge

print("==================== Step 3C 验收检查 ====================")
print("Python       :", sys.version.split()[0])
print("NumPy        :", np.__version__, "->", np.__file__)
assert int(np.__version__.split(".")[0]) < 2, "NumPy must be < 2.0!"

print("PyTorch      :", torch.__version__)
print("CUDA 可用    :", torch.cuda.is_available())
assert torch.cuda.is_available(), "CUDA is NOT available!"
print("GPU 型号     :", torch.cuda.get_device_name(0))
x = torch.randn((256, 256), device="cuda")
y = (x @ x).mean().item()
print("GPU 张量实测 :", f"OK (mean={y:.4f})")

print("OpenCV       :", cv2.__version__, "->", cv2.__file__)
kcf = cv2.legacy.TrackerKCF_create() if hasattr(cv2, "legacy") and hasattr(cv2.legacy, "TrackerKCF_create") else cv2.TrackerKCF_create()
print("KCF 跟踪器   :", type(kcf).__name__, "OK")

bridge = CvBridge()
dummy = np.zeros((64, 64, 3), dtype=np.uint8)
msg = bridge.cv2_to_imgmsg(dummy, encoding="bgr8")
back = bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
assert back.shape == (64, 64, 3)
print("ROS cv_bridge:", "cv2 <-> Image 往返测试 OK")

print("Ultralytics  :", ultralytics.__version__)
print("==========================================================")
print("[OK] Step 3C 全部验收通过！可以进入 Step 4 首次点火联调！")
PYEOF
