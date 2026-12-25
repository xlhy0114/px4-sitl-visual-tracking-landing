# PX4 SITL UAV Visual Target Tracking & Autonomous Landing

<p align="center">
  <strong>基于 PX4 SITL 的无人机视觉目标跟踪与自主降落仿真系统</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/ROS%202-Humble-22314E?logo=ros&logoColor=white" alt="ROS 2 Humble"/>
  <img src="https://img.shields.io/badge/Gazebo-Harmonic%208.16-F58113?logo=gazebo&logoColor=white" alt="Gazebo Harmonic"/>
  <img src="https://img.shields.io/badge/PX4-Autopilot%20v1.15-00A8E8" alt="PX4 v1.15"/>
  <img src="https://img.shields.io/badge/Vision-YOLO11n%20%2F%20YOLOv8n-00C853" alt="YOLO11n & YOLOv8n"/>
  <img src="https://img.shields.io/badge/Platform-Ubuntu%2022.04%20%2F%20WSL2-E95420?logo=ubuntu&logoColor=white" alt="Ubuntu 22.04 / WSL2"/>
  <img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="MIT License"/>
</p>

一个面向 **PX4 SITL + Gazebo Harmonic + ROS 2 Humble** 的全自主四旋翼视觉目标跟踪与动/静平台精准降落仿真框架，支持双模视觉感知对比（`YOLO11n + ByteTrack` vs. `YOLOv8n + KCF`）、姿态倾角补偿三维测距、低空粗-精双尺度靶心精定位、五态有限状态机（FSM）与弯道恒加速度前馈控制，以及侧风/阵风/传感器噪声鲁棒性自动化批量评测。

> **完整深度技术文档（含 WSL2 硬核排坑、核心算法公式、全部实验复盘与跨项目复用指南）**：  
> 👉 [基于 PX4 SITL 的无人机视觉目标跟踪与自主降落仿真（全流程总结）.md](docs/%E5%9F%BA%E4%BA%8E%20PX4%20SITL%20%E7%9A%84%E6%97%A0%E4%BA%BA%E6%9C%BA%E8%A7%86%E8%A7%89%E7%9B%AE%E6%A0%87%E8%B7%9F%E8%B8%AA%E4%B8%8E%E8%87%AA%E4%B8%BB%E9%99%8D%E8%90%BD%E4%BB%BF%E7%9C%9F%EF%BC%88%E5%85%A8%E6%B5%81%E7%A8%8B%E6%80%BB%E7%BB%93%EF%BC%89.md)

---

## 核心亮点与实飞预览

- **开箱即用**：仓库已包含自训最优权重（`YOLO11n 5.24 MB` & `YOLOv8n 6.19 MB`）、零侵入自定义 Gazebo 模型/世界与一键仿真启动脚本；
- **高精度动/静降落**：静态靶标平均落点精度 **`4.3 cm`**（`SR = 100%`）；`R = 2.2 m` 圆周移动无人车（`0.5 m/s` / `0.8 m/s`）均实现 **`100%` 降落成功率**（落点 `11.6–17.6 cm` / `30.4 cm`）；
- **强抗扰边界**：在 `3.0 m/s` 恒定侧风、`5.0 m/s` 周期阵风、强视觉高斯噪声（`σ=25`）与测高噪声（`σ=0.35 m`）下全部保持 **`100%` 降落成功率与 `0` 次误复飞**；
- **6 大核心工程设计**：
  1. 双模检测-跟踪切换架构（`YOLO11n+ByteTrack` vs. `YOLOv8n+KCF`）
  2. 针孔内参反投影 + PX4 四元数旋转矩阵姿态倾角补偿三维测距
  3. 低空粗-精双尺度靶心精定位（`< 1.8 m` 时提取 `0.60 m` 红心质心 `+fine`，克服近地外框截断漂移）
  4. 五态有限状态机（`TAKEOFF_HOVER → SEARCH_ACQUIRE → TRACK_ALTITUDE → FUNNEL_DESCEND → TOUCHDOWN_DISARM`）+ 渐变锥形安全漏斗 + 失锁双条件复飞保护
  5. 纯机载视觉目标速度与向心加速度估计 + 末端恒加速度圆周弯道前馈预测
  6. Gazebo ODE 原生单调仿真时钟（彻底免疫低 RTF 与 PX4 `timesync` 跳变）

### 实时仿真画面与系统架构

| 实时 Gazebo 3D 跟踪降落与下视视觉 HUD | 系统全链路闭环架构 |
| :---: | :---: |
| <img src="results/report_figs/fig3_4_live_sim_composite.png" width="100%" alt="Live Sim Composite"/> | <img src="results/report_figs/fig1_1_architecture.png" width="100%" alt="System Architecture"/> |

### 三维圆周跟踪降落轨迹与五态 FSM 收敛曲线

<p align="center">
  <img src="results/fig1_3d_trajectory_and_fsm.png" width="96%" alt="3D Trajectory and 5-State FSM"/>
</p>

---

## 定量对照与鲁棒性实验结果（共 11 组工况 · 27 次闭环实飞）

> 基准工况：起飞/跟踪高度 `H = 5.0 m`，移动平台采用闭环稳径圆周轨道（`R = 2.2 m`），所有指标由 `/uav/odometry` 与 `/ugv/odometry` 真值在 20 Hz 下自动统计导出。

### 1. 双视觉感知方案对比（参数组 2 优选速度前馈 PID）

| 实验工况 | 次数 | 降落成功率 SR | 稳态跟踪 RMSE / MAE | 最终落点偏差 | 测距 RMSE | 视觉推理 / 控制时延 | 峰值倾角 / 超调 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Static: `YOLO11n+ByteTrack`** | 3 | **100.0%** | **0.434** / 0.338 m | **0.043 m** | 0.246 m | 45.0 / 96.9 ms | **11.65°** / 16.5% |
| **Static: `YOLOv8n+KCF`** | 3 | **100.0%** | 0.593 / 0.521 m | 0.096 m | 0.231 m | **17.9 / 89.2 ms** | 12.22° / 22.2% |
| **Circle 0.5 m/s: `YOLO11n+ByteTrack`** | 3 | **100.0%** | 0.830 / 0.688 m | 0.176 m | 0.243 m | 49.3 / 96.4 ms | **10.91°** / **9.1%** |
| **Circle 0.5 m/s: `YOLOv8n+KCF`** | 3 | **100.0%** | **0.636** / 0.547 m | **0.116 m** | 0.240 m | **21.5 / 87.6 ms** | 11.12° / 11.2% |

<p align="center">
  <img src="results/fig2_vision_scheme_comparison.png" width="96%" alt="Vision Scheme Comparison"/>
</p>

### 2. 双控制参数组对比（`YOLO11n+ByteTrack`，圆周 `R = 2.2 m`）

| 实验工况 | 次数 | 降落成功率 SR | 稳态跟踪 RMSE / MAE | 最终落点偏差 | 峰值倾角 / 超调 | 平均仿真耗时 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **0.5 m/s: 参数组 1（保守无前馈 PID）** | 3 | **0.0%** | 1.031 / 1.031 m | 1.013 m（超时未落） | **5.14°** / 0.0% | 65.0 s |
| **0.5 m/s: 参数组 2（优选速度前馈 PID）** | 3 | **100.0%** | **0.830** / 0.688 m | **0.176 m** | 10.91° / 9.1% | **31.4 s** |
| **0.8 m/s: 参数组 1（保守无前馈 PID）** | 2 | **0.0%** | 1.585 / 1.585 m | 1.577 m（超时未落） | **7.84°** / 0.0% | 65.0 s |
| **0.8 m/s: 参数组 2（优选速度前馈 PID）** | 2 | **100.0%** | **0.732** / 0.654 m | **0.304 m** | 13.71° / 37.1% | **37.2 s** |

<p align="center">
  <img src="results/fig3_control_param_comparison.png" width="96%" alt="Control Parameter Comparison"/>
</p>

### 3. 风扰与视觉 / 测高噪声鲁棒性边界（`YOLO11n+BT`，参数组 2，圆周 `0.5 m/s`）

| 干扰工况 | 次数 | 降落成功率 SR | 稳态跟踪 RMSE | 最终落点偏差 | 测距 RMSE | 视觉推理耗时 | 峰值倾角 / 超调 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **标称无干扰（Nominal）** | 3 | **100.0%** | 0.830 m | 0.176 m | 0.243 m | 49.3 ms | 10.91° / 9.1% |
| **恒定侧风 `3.0 m/s`** | 2 | **100.0%** | 0.533 m | 0.166 m | 0.223 m | 52.7 ms | 11.66° / 16.6% |
| **周期阵风 `5.0 m/s`** | 2 | **100.0%** | 0.586 m | 0.147 m | 0.246 m | 56.2 ms | 11.88° / 18.8% |
| **视觉高斯噪声 `σ=25`** | 2 | **100.0%** | 0.778 m | 0.126 m | **0.845 m** | **69.9 ms** | 12.54° / 25.4% |
| **测高传感器噪声 `σ=0.35 m`** | 2 | **100.0%** | 0.555 m | **0.193 m** | 0.251 m | 58.1 ms | **12.62°** / **26.2%** |

<p align="center">
  <img src="results/fig4_robustness_degradation.png" width="90%" alt="Robustness Degradation Boundaries"/>
</p>

### 4. 自建仿真数据集清洗与轻量化模型离线对比

| 多高度/多光照自动标注质检（630 → 清洗保留 444 帧） | YOLO11n vs. YOLOv8n 训练与独立测试集基准（RTX 3050 Ti） |
| :---: | :---: |
| <img src="dataset/helipad_v1/label_check_grid.png" width="100%" alt="Dataset Label Check Grid"/> | <img src="results/fig_yolo_training_comparison.png" width="100%" alt="YOLO Model Comparison"/> |

---

## 仓库目录结构

```text
px4-sitl-visual-tracking-landing/
├── ros2_pkg/uav_visual_landing/      # 核心 ROS 2 功能包 (perception_node.py & offboard_landing_node.py)
├── models/                           # 自建下视相机、x500_mono_cam_down、双层摩擦 UGV 与户外纹理场地
├── worlds/                           # uav_landing_world.sdf (主世界) & dataset_collect_world.sdf (采图世界)
├── config/                           # fastdds_localhost.xml (WSL2 DDS 根治配置) & pip_constraints.txt
├── runs/detect/*/weights/best.pt     # 自训 YOLO11n (5.24 MB) & YOLOv8n (6.19 MB) 最优权重
├── scripts/                          # 环境安装 (step1~3)、数据训练 (step6)、任务启动与 27 组批量实验 (step8)
├── results/                          # 全部定量汇总表 (CSV/MD) 与高清论文图表
├── dataset/helipad_v1/               # 数据集配置、清洗统计报告与标注质检拼图
├── docs/                             # 全流程深度技术总结文档
└── tools/                            # 归档的演示与早期辅助脚本
```

---

## 快速上手（Ubuntu 22.04 / WSL2）

### 1. 一键环境安装（锁定黄金版本栈）

> 锁定版本：`Ubuntu 22.04` + `ROS 2 Humble` + `Gazebo Harmonic` + `ros-humble-ros-gzharmonic` + `PX4 v1.15` + `Micro-XRCE-DDS-Agent v2.4.2` + `PyTorch CUDA` + `opencv-contrib-python` + `numpy<2.0`

```bash
git clone https://github.com/xlhy0114/px4-sitl-visual-tracking-landing.git ~/PX4_SITL_uav

bash ~/PX4_SITL_uav/scripts/step1_install_ros2_humble.sh
bash ~/PX4_SITL_uav/scripts/step2_install_gazebo_harmonic.sh
bash ~/PX4_SITL_uav/scripts/step3a_px4_sitl.sh
bash ~/PX4_SITL_uav/scripts/step3b_dds_and_ws.sh
bash ~/PX4_SITL_uav/scripts/step3c_python_vision.sh

# 将核心 ROS 2 包软链入 ~/ws_uav 并编译
ln -s ~/PX4_SITL_uav/ros2_pkg/uav_visual_landing ~/ws_uav/src/uav_visual_landing
cd ~/ws_uav && source /opt/ros/humble/setup.bash
colcon build --packages-select uav_visual_landing --symlink-install
source ~/.bashrc
```

### 2. 运行交互式 GUI 自主跟踪与降落演示

```bash
# 方案一 (YOLO11n + ByteTrack) 跟踪 0.5 m/s 圆周移动平台并自主降落
bash ~/PX4_SITL_uav/scripts/run_landing_mission.sh \
  --exp demo_gui_yolo11 \
  --tracker yolo11_bytetrack \
  --param-group 2 \
  --ugv-mode circle --ugv-speed 0.5 --ugv-radius 2.2 \
  --gui 1
```

切换对比方案二（`YOLOv8n + KCF`）或叠加 `5.0 m/s` 周期阵风：

```bash
bash ~/PX4_SITL_uav/scripts/run_landing_mission.sh \
  --exp demo_gui_kcf_gust5 \
  --tracker yolov8_kcf \
  --param-group 2 \
  --ugv-mode circle --ugv-speed 0.5 --ugv-radius 2.2 \
  --wind gust5 \
  --gui 1
```

### 3. 复现全套 27 组对照与鲁棒性实验

```bash
python3 ~/PX4_SITL_uav/scripts/step8_run_experiments.py
python3 ~/PX4_SITL_uav/scripts/step8_analyze_and_plot.py
```

---

## License

本项目采用 [MIT License](LICENSE) 开源，欢迎学习、复现与二次开发。
