# 基于 PX4 SITL 的无人机视觉目标跟踪与自主降落仿真（全流程总结）

> **项目定位**：面向无人机视觉伺服、移动平台自主降落与 PX4-ROS 2-Gazebo Harmonic 软硬件在环仿真的完整开源级工程模板（湘潭大学人工智能与统计学院 2023 人工智能 1 班《人工智能应用实践》选题 14 全自主研发成果）。  
> **核心指标**：静态靶标平均落点精度 **4.3 cm**（`SR = 100%`）；圆周移动平台（`R = 2.2 m, v = 0.5 / 0.8 m/s`）自主降落成功率 **100%**（落点精度 `11.6–17.6 cm` / `30.4 cm`）；`3.0 m/s` 恒定侧风、`5.0 m/s` 周期阵风、强视觉噪声（`σ=25`）与测高噪声（`σ=0.35 m`）下均保持 **100% 降落成功率与 0 次误复飞**。

---

## 一、工程组成与开源工作空间架构设计

### 1.1 系统边界划分（外部依赖 vs. 自主核心）

为了保证 Git 仓库轻量、可复现且不污染上游代码，整个系统严格划分为两层：

| 层级 | 本地路径 | 体积 | 是否入 Git | 说明 |
| :--- | :--- | :---: | :---: | :--- |
| **上游基础依赖** | `~/PX4-Autopilot`（`release/1.15`） | ~2.9 GB | 否 | 零侵入使用，未修改任何上游 PX4 源码，由 `step3a_px4_sitl.sh` 拉取编译 |
| **上游桥接依赖** | `~/Micro-XRCE-DDS-Agent`（`v2.4.2`） | ~431 MB | 否 | 已安装至 `/usr/local/bin/MicroXRCEAgent`，由 `step3b_dds_and_ws.sh` 编译 |
| **ROS 2 编译工作空间** | `~/ws_uav`（含 `px4_msgs`、`px4_ros_com`、`build/install/log`） | ~216 MB | 否 | 仅将 `src/uav_visual_landing` 软链指向本仓库 `ros2_pkg/uav_visual_landing` |
| **自主核心仓库** | **`~/PX4_SITL_uav`** | **入库仅 ~30.4 MB** | **是** | 统一 Git 根目录，囊括 ROS 2 节点源码、仿真模型/世界、权重、脚本、实验结果与文档 |

### 1.2 优化后的仓库目录结构（方案 1：零路径破坏 + 统一开源根目录）

```text
PX4_SITL_uav/                                 # Git 仓库根目录（94 个核心文件，~30.4 MB）
├── .gitignore                                # 忽略原始 20Hz CSV、数据集图片、视频缓存、调试归档与 __pycache__
├── docs/
│   └── 基于 PX4 SITL 的无人机视觉目标跟踪与自主降落仿真（全流程总结）.md
├── ros2_pkg/
│   └── uav_visual_landing/                   # 核心 ROS 2 功能包（软链至 ~/ws_uav/src/uav_visual_landing）
│       ├── package.xml / setup.py / setup.cfg
│       └── uav_visual_landing/
│           ├── perception_node.py            # 双模视觉检测跟踪 + 倾角补偿测距 + 低空粗-精靶心精定位
│           └── offboard_landing_node.py      # 五态 FSM + 弯道前馈 + 单调仿真时钟 + 自动记数
├── config/
│   ├── fastdds_localhost.xml                 # WSL2 镜像网络 + TUN 代理专用 Fast-DDS 回环配置 (10.255.255.254)
│   └── pip_constraints.txt                   # 强制锁定 numpy<2.0 保护 ROS 2 cv_bridge ABI
├── models/                                   # 自定义 Gazebo Harmonic SDF 模型（经 GZ_SIM_RESOURCE_PATH 加载）
│   ├── mono_cam_down/                        # 640×480、20Hz、HFOV=60° 下视单目针孔相机
│   ├── x500_mono_cam_down/                   # 机腹下视相机 x500（开启 enable_wind + 50Hz /uav/odometry 真值）
│   ├── ugv_landing_platform/                 # 1.0m×1.0m H靶标无人车（双层摩擦设计 + VelocityControl + 50Hz 真值）
│   └── arena_ground/                         # 60m×60m 混凝土与草坪户外纹理测试场地
├── worlds/
│   ├── uav_landing_world.sdf                 # 主仿真世界（含 WindEffects 风场、UGV 初始位姿与难负样本干扰物）
│   └── dataset_collect_world.sdf             # 无重力采样相机专用采图世界（与主世界同材质、同内参）
├── runs/detect/
│   ├── yolo11n_helipad/weights/best.pt       # 自训 YOLO11n 最优权重 (5.24 MB) + results.csv + args.yaml
│   └── yolov8n_helipad/weights/best.pt       # 自训 YOLOv8n 最优权重 (6.19 MB) + results.csv + args.yaml
├── dataset/helipad_v1/                       # Git 仅追踪元信息与核验图，images/labels 由 step6a 一键再生
│   ├── data.yaml
│   ├── cleaning_report.json                  # 630→444 清洗日志
│   └── label_check_grid.png                  # 4×4 标注质检拼图
├── scripts/                                  # 全流程自动化核心脚本
│   ├── step1_install_ros2_humble.sh          # Ubuntu 换清华源 + ROS 2 Humble Desktop
│   ├── step2_install_gazebo_harmonic.sh      # lo 组播自启 + Gazebo Harmonic + ros-humble-ros-gzharmonic
│   ├── step3a_px4_sitl.sh                    # PX4 release/1.15 拉取与限核编译
│   ├── step3b_dds_and_ws.sh                  # Micro-XRCE-DDS-Agent v2.4.2 + ws_uav 编译
│   ├── step3c_python_vision.sh               # PyTorch CUDA + Ultralytics + OpenCV Contrib + NumPy<2 联合验收
│   ├── generate_arena_textures.py            # 程序化生成 H 靶标与户外场地纹理
│   ├── step6a_collect_and_clean_dataset.py   # 多高度/多光照自动采图、三维投影标注与清洗
│   ├── step6b_train_and_eval_yolo.py         # YOLO11n vs YOLOv8n 自主训练与测试集基准对比
│   ├── run_landing_mission.sh                # 统一任务启动器（支持 GUI 演示与无头自动化实验）
│   ├── ugv_motion_controller.py              # UGV 运动控制器（static / linear / circle 闭环稳径 / figure8）
│   ├── wind_injector.py                      # 恒定侧风 (3.0 m/s) 与周期阵风 (5.0 m/s) 注入器
│   ├── vision_hud_viewer.py                  # 960×720 可缩放实时视觉 HUD 监控窗
│   ├── cleanup_sim.sh                        # 完整路径进程清理器（杜绝僵尸桥接与残留节点）
│   ├── step8_run_experiments.py              # 11 组工况 / 27 次闭环仿真批量调度器（断点续跑）
│   └── step8_analyze_and_plot.py             # 汇总统计、论文级制图与 Windows 自动同步导出
├── results/                                  # 开源精简实验成果（原始 20Hz CSV 已由 .gitignore 忽略）
│   ├── chapter4_tables.md                    # 第 4 章可直接引用的 Markdown 三大对比表
│   ├── yolo_model_comparison.csv             # YOLO11n vs YOLOv8n 离线检测基准
│   ├── experiment_all_runs.csv               # 27 次实飞完整指标总表
│   ├── table1_vision_comparison.csv          # 双视觉感知方案汇总
│   ├── table2_control_comparison.csv         # 双控制参数组汇总
│   ├── table3_robustness_boundaries.csv      # 风扰与噪声鲁棒性边界汇总
│   ├── fig_*.png & report_figs/              # 240 DPI 高清对比图与系统架构图
├── tools/                                    # 归档辅助工具（不影响主流程）
│   ├── course_media/                         # 报告/PPT/演示视频合成脚本与录屏世界
│   └── legacy/                               # 早期 Step 4/5 单步调试脚本
└── archive/                                  # [已被 .gitignore 忽略] 本地调试期历史试飞日志
```

---

## 二、黄金版本栈与 WSL2 工程排坑实录

### 2.1 锁定版本矩阵（实测 100% 兼容）

| 组件 | 锁定版本 / 源 | 备注 |
| :--- | :--- | :--- |
| 宿主机 & WSL2 | Windows 11 + WSL2 Ubuntu 22.04.5 LTS（8 GB RAM + 8 GB Swap） | GPU：RTX 3050 Ti Laptop 4 GB（宿主机驱动直通，**严禁在 WSL 内装 Linux NVIDIA 驱动**） |
| ROS 2 | ROS 2 Humble Desktop（清华 TUNA 源） | 系统 Python 3.10.12 |
| Gazebo & 桥接 | Gazebo Harmonic `8.16.0` + `ros-humble-ros-gzharmonic`（OSRF 官方源） | 注意清华 ROS 2 源仅有 Fortress 版 `ros-gz`，Harmonic 桥接必须走 OSRF 源 |
| PX4 & 消息接口 | `PX4-Autopilot` / `px4_msgs` / `px4_ros_com` **三者统一锁定 `release/1.15`** | 保证 uORB 消息定义完全一致，零字段错位 |
| DDS 桥接代理 | `Micro-XRCE-DDS-Agent v2.4.2`（内嵌 Fast-DDS 锁定 tag `v2.12.2`） | 修复上游删除 `2.12.x` 分支导致的构建失败 |
| 视觉与深度学习 | `PyTorch 2.5.1+cu121` + `Ultralytics 8.4` + `opencv-contrib-python 4.10.0` + `numpy==1.26.4` + `lap 0.5.14` | 与 ROS 2 `rclpy` / `cv_bridge` 共享同一套 Python 3.10 运行时 |

### 2.2 实测踩坑与根治方案（极具跨项目复用价值）

1. **WSL2 镜像网络 + Windows TUN 代理导致 ROS 2 Fast-DDS 静默失联**：
   - **现象**：`talker` 正常发、`listener` 永远收不到，即使设 `ROS_LOCALHOST_ONLY=1` 仍不通。
   - **根因**：Windows TUN 虚拟网卡（`198.18.0.1/30`）抢占最高优先级默认路由吞掉组播包；同时 WSL2 mirrored 模式下 `127.0.0.1` 经内核 `table 127` 重定向至 `loopback0`，且 `lo` 默认未开启 `MULTICAST`。
   - **根治**：通过 `systemd` 开机服务 `wsl-lo-multicast.service` 永久开启 `ip link set lo multicast on`，并在 [fastdds_localhost.xml](file:///home/xlhy_uav/PX4_SITL_uav/config/fastdds_localhost.xml) 中将 `UDPv4` 白名单绑定到 WSL2 固有纯内核回环地址 **`10.255.255.254`**。该配置同时对 ROS 2 节点、`ros_gz_bridge` 与独立 C++ 进程 `MicroXRCEAgent` 生效，免疫代理开关、Wi-Fi 切换与校园局域网节点串扰。
2. **WSL2 透传 Windows `PATH` 导致 PX4 编译 Protobuf 冲突**：
   - **现象**：编译 `gz_bridge` 报错 `This file was generated by an older version of protoc`，CMake 误引入 `-isystem /mnt/c/ProgramData/anaconda3/Library/include`。
   - **根治**：在 `~/.bashrc` 与全部构建脚本中过滤 `/mnt/*` 下的 Windows 开发工具链路径并设置 `CMAKE_IGNORE_PREFIX_PATH="/mnt/c"`。
3. **PX4 `ubuntu.sh` 破坏 Gazebo Harmonic 与 `numpy<2.0`**：
   - **根治**：执行 `Tools/setup/ubuntu.sh --no-sim-tools --no-nuttx`，单独补装非 Gazebo 的 SITL 依赖库，并全局设置 `PIP_CONSTRAINT=config/pip_constraints.txt` 锁死 `numpy<2.0`。
4. **`opencv-python` 覆盖 `opencv-contrib-python` 导致 KCF 不可用**：
   - **根治**：装完 `ultralytics` 后主动卸载 `opencv-python` / `opencv-python-headless`，再重装 `opencv-contrib-python<4.11`（实测 `cv2.legacy.TrackerKCF_create()` 与 `cv_bridge` 均正常，pip 的包名提醒属良性提示）。
5. **WSLg D3D12 显卡争抢导致 Gazebo 黑屏崩溃（`D3D12: Removing Device.`）**：
   - **根治**：移除 `MESA_D3D12_DEFAULT_ADAPTER_NAME=NVIDIA`，形成**异构双卡分工**：Intel Iris Xe D3D12 专注渲染 Gazebo 场景，NVIDIA RTX 3050 Ti（4 GB）100% 独占 PyTorch CUDA YOLO 推理，彻底稳定零黑屏。
6. **多进程仿真残留僵尸节点导致二次启动话题错乱**：
   - **根治**：编写 [cleanup_sim.sh](file:///home/xlhy_uav/PX4_SITL_uav/scripts/cleanup_sim.sh) 与 `run_landing_mission.sh` 内置 `trap` 钩子，按完整路径精确清理 `px4`、`MicroXRCEAgent`、`ruby(gz)`、`parameter_bridge`、`perception_node`、`offboard_landing_node`、`ugv_motion_controller`、`wind_injector`、`vision_hud_viewer`，杜绝僵尸进程干扰。

---

## 三、零侵入仿真场景与动力学建模

所有仿真资产独立存放于 `models/` 与 `worlds/`，通过 `GZ_SIM_RESOURCE_PATH` 优先级前置注入，**完全不修改 `~/PX4-Autopilot` 上游文件**：

1. **下视单目无人机模型（`x500_mono_cam_down` + `mono_cam_down`）**：
   - 继承标准四旋翼 `x500`，机腹下方 `z = 0.14 m`（`base_link` 下方 `0.10 m`）固连俯仰 $+90^\circ$ 的垂直下视相机；
   - 分辨率 `640×480`、`20 Hz`、`HFOV = 60°`（针孔内参 $f_x = f_y = 554.26\text{ px},\ c_x = 320,\ c_y = 240$），经几何验算起落架完全处于视锥之外（零遮挡）；
   - 开启 `<enable_wind>true</enable_wind>` 接收真实物理风载，并挂载 50 Hz `OdometryPublisher` 发布真值 `/uav/odometry`（仅用于实验评估与单调仿真时钟读取，严禁控制回路作弊读取目标真值）。
2. **双层摩擦移动靶标平台（`ugv_landing_platform`）**：
   - `1.0 m × 1.0 m × 0.24 m`（质量 `80 kg`，稳态大惯量防触地倾覆），顶面铺设程序化生成的高对比度黄边红心 **`H`** 降落板（含 4 角标识块、0.60 m 红色圆盘与前向橙色三角）；
   - **双层摩擦解耦设计**：底盘接触地面碰撞体设零滑动摩擦（`mu = mu2 = 0.0`），确保 `VelocityControl` 插件严格按指令速度（`0.5 / 0.8 m/s`）零漂移运动；顶层 `1 cm` 降落甲板设高摩擦（`mu = mu2 = 1.5`），防止无人机触地后在移动车顶打滑。
3. **闭环稳径圆周运动控制（[ugv_motion_controller.py](file:///home/xlhy_uav/PX4_SITL_uav/scripts/ugv_motion_controller.py)）**：
   - 小车初始置于 `(2.2, 0.0, 0.0, yaw=+90°)`，无人机于圆心 `(0, 0)` 起飞至 `5.0 m`（起飞到位后小车即落在下视视野内，实现 `~0.05 s` 瞬时捕获）；
   - 圆周模式采用基于 `/ugv/odometry` 的径向闭环修正律：
     $$\psi_{\text{des}} = \phi + \frac{\pi}{2} - \arctan\!\bigl(0.85(R - r)\bigr), \quad \omega = \frac{v}{R} + 1.6 \cdot \text{wrap}(\psi_{\text{des}} - \psi)$$
     保证小车绕原点严格维持半径 $R = 2.2\text{ m}$ 匀速运转，消除直线折返的瞬时速度阶跃突变。
4. **户外纹理场地与可编程风场（[uav_landing_world.sdf](file:///home/xlhy_uav/PX4_SITL_uav/worlds/uav_landing_world.sdf) + [wind_injector.py](file:///home/xlhy_uav/PX4_SITL_uav/scripts/wind_injector.py)）**：
   - `60 m × 60 m` 混凝土+草坪纹理地面，安全走廊外围布置黄板、蓝/红箱体与橙色锥桶作为难负样本干扰物；
   - 内置 `gz-sim-wind-effects-system`（`force_approximation_scaling_factor = 0.18`），通过 `/world/uav_landing_world/wind` 动态注入 `3.0 m/s` 恒定侧风或 `5.0 m/s` 周期阵风。

---

## 四、仿真数据工程与轻量化检测器训练

### 4.1 自动化多高度/多光照采集与清洗（[step6a_collect_and_clean_dataset.py](file:///home/xlhy_uav/PX4_SITL_uav/scripts/step6a_collect_and_clean_dataset.py)）

- **三维到二维精确自动标注**：在独立采图世界 `dataset_collect_world.sdf` 中瞬移采样相机，利用已知相机位姿 $T_{wc}$ 与靶标 8 个边界三维点，通过精确针孔投影生成亚像素级 YOLO 标注，彻底避免人工标注误差；
- **全工况覆盖与数据清洗**：
  - 原始规划 `630` 帧：覆盖低空（`0.85–2.3 m`）、中空（`2.3–5.8 m`）、高空（`5.8–10.5 m`）、`±14°` 姿态倾角、`0–360°` 偏航角、4 种光照（晴天 / 强光过曝 / 阴天暗光 / 暖色斜阳）及 `90` 张难负样本；
  - 自动清洗过滤掉过度边缘截断（可见面积 `< 55%`）`171` 帧、极端尺寸 `15` 帧，最终保留 **`444` 帧**（正样本 `354` + 难负样本 `90`），按 `70% / 20% / 10%` 划分为 `train=310 / val=88 / test=46`，并输出 4×4 视觉核验图 `label_check_grid.png`。

### 4.2 双模型离线测试集对比（RTX 3050 Ti 4 GB，`batch=12, epochs=45, imgsz=640, AMP`）

| 模型 | 参数量 | 权重体积 | Precision | Recall | mAP@0.5 | mAP@0.5:0.95 | 单帧耗时（均值 / P95） | FPS |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **YOLO11n**（主选） | **2.61 M** | **5.24 MB** | 0.9979 | **1.0000** | **1.0000** | 0.7372 | 17.66 / 27.10 ms | 56.6 |
| **YOLOv8n**（对比） | 3.14 M | 6.19 MB | **0.9985** | **1.0000** | **1.0000** | **0.8784** | **14.83 / 23.11 ms** | **67.4** |

---

## 五、核心算法架构与 6 大工程创新点

### 5.1 系统闭环数据流架构

```mermaid
flowchart LR
    GZ["Gazebo Harmonic\nuav_landing_world\n(x500 + UGV + Wind)"]
    PX4["PX4 SITL v1.15\nEKF2 + MC Controller"]
    BR["ros_gz_bridge\n& MicroXRCEAgent"]
    PERC["perception_node.py\n双模检测跟踪 + 倾角补偿\n+ 低空粗-精靶心定位"]
    CTRL["offboard_landing_node.py\n五态 FSM + 速度/弯道前馈\n+ 安全漏斗 + 单调仿真时钟"]
    LOG["自动实验日志\n20Hz CSV + JSON 汇总"]

    GZ <-->|"gz_bridge (lockstep)"| PX4
    GZ -->|"/camera, /camera_info\n/uav/odometry (时钟&真值)"| BR
    PX4 <-->|"uORB <-> DDS\n/fmu/out/* & /fmu/in/*"| BR
    BR --> PERC
    PERC -->|"/vision/target_estimate\n(u,v, dN,dE,dD, infer_ms)"| CTRL
    CTRL -->|"/fmu/in/offboard_control_mode\n/fmu/in/trajectory_setpoint\n/fmu/in/vehicle_command"| BR
    CTRL --> LOG
```

### 5.2 六大核心算法设计与创新点

1. **双模视觉感知与跟踪解耦架构（[perception_node.py](file:///home/xlhy_uav/PX4_SITL_uav/ros2_pkg/uav_visual_landing/uav_visual_landing/perception_node.py)）**：
   - **方案一（`yolo11_bytetrack`）**：逐帧运行自训 `YOLO11n` + `ByteTrack` 卡尔曼关联，保持稳定 Track ID 与高检出鲁棒性；
   - **方案二（`yolov8_kcf`）**：每 `8` 帧（或 KCF 丢失瞬间）用自训 `YOLOv8n` 检测重初始化，帧间由轻量化 CPU `TrackerKCF` 高速跟踪，实测平均视觉耗时降低 **56%–60%**。
2. **姿态倾角补偿的单目针孔三维相对测距**：
   - 将像素中心 $(u, v)$ 构造为机体 FRD 系下的射线 $\mathbf{r}_b = [-(v-c_y)/f_y,\ +(u-c_x)/f_x,\ 1]^T$，左乘 PX4 四元数旋转矩阵 $R_{nb}$（Body FRD $\to$ World NED）彻底消除加减速与抗风倾角引起的投影畸变：
     $$\mathbf{r}_{\text{NED}} = R_{nb}\mathbf{r}_b, \qquad \lambda = \frac{\max(h_{\text{agl}} + 0.14 - h_{\text{pad}},\, 0.12)}{\max(r_{\text{NED},z},\, 0.25)}, \qquad [\Delta N, \Delta E, \Delta D]^T = \lambda \mathbf{r}_{\text{NED}}$$
   - 启动时自动采样地面气压基准 `z_ground_ref` 进行相对高度归零，消除 PX4 气压计初始零偏。
3. **低空粗-精双尺度靶心精定位（`+fine` 创新机制）**：
   - **解决痛点**：当高度降至 `< 1.8 m` 时，`1.0 m` 靶标外框逼近或裁出 `640×480` 画面边缘，导致 YOLO 外接框中心向光心偏移而无法继续对准；
   - **创新实现**：当检测框尺寸 `≥ 250 px` 或距边缘 `≤ 18 px` 时，自动在 YOLO ROI 内提取旋转不变的 `0.60 m` 内部深红圆盘（HSV 双区间掩膜 + 最大连通域过滤 4 角小块），以红心质心替代外框中心（标记为 `+fine`），将有效视觉引导下探至距甲板 **`0.35 m`**，使静态与移动落点精度提升至 **4–17 cm**。
4. **五态有限状态机（FSM）与渐变安全漏斗（[offboard_landing_node.py](file:///home/xlhy_uav/PX4_SITL_uav/ros2_pkg/uav_visual_landing/uav_visual_landing/offboard_landing_node.py)）**：

```mermaid
stateDiagram-v2
    [*] --> TAKEOFF_HOVER: Offboard 心跳预热 + 解锁爬升至 5.0m
    TAKEOFF_HOVER --> SEARCH_ACQUIRE: 高度稳定 ≥ 0.8s
    SEARCH_ACQUIRE --> TRACK_ALTITUDE: 连续 ≥ 3 帧锁定目标
    TRACK_ALTITUDE --> FUNNEL_DESCEND: 定高跟踪 ≥ 10s 且误差收敛
    TRACK_ALTITUDE --> SEARCH_ACQUIRE: 失锁双条件触发
    FUNNEL_DESCEND --> TOUCHDOWN_DISARM: h_pad ≤ 0.46m 且 err ≤ 0.18m (或近地提交)
    FUNNEL_DESCEND --> SEARCH_ACQUIRE: 失锁复飞保护 (拉升至安全高度重搜)
    TOUCHDOWN_DISARM --> DONE: h_pad ≤ 0.14m 立即强制加锁 + 导出 CSV/JSON
```

   - **渐变锥形安全漏斗**：允许水平半径 $r_{\text{funnel}}(h) = \max(0.20,\ 0.14\,h_{\text{pad}})$ 随高度收窄；误差 $\le r_{\text{funnel}}$ 全速分级下降，$(r_{\text{funnel}}, 1.6\,r_{\text{funnel}}]$ 内按 `40%` 渐变缓降防空中死锁，超出则暂停下降优先纠偏。
5. **纯机载视觉目标速度与向心加速度估计 + 末端弯道前馈**：
   - 完全不依赖外部真值，利用 $p_{\text{tgt}} = p_{\text{uav}} + [\Delta N, \Delta E]^T$ 结合仿真时钟差分并经指数低通滤波在线估计目标速度 $(\hat{v}_N, \hat{v}_E)$ 与圆周向心加速度 $(\hat{a}_N, \hat{a}_E)$；
   - 水平速度指令融入前馈与加速度斜率限幅（防急俯仰甩出 60° 视场）；进入末端 `TOUCHDOWN_DISARM` 后采用**恒加速度弯道外推** $\hat{\mathbf{v}}_{\text{pred}}(t) = \hat{\mathbf{v}}_0 + \hat{\mathbf{a}}_0 \Delta t$ 叠加 `+fine` 残差微调，实现圆周切线精准贴合触地并立即强行加锁防倾覆。
6. **Gazebo 原生单调仿真时钟 + 双条件失锁保护**：
   - 全部状态计时、差分求导与超时判定统一绑定至 `/uav/odometry` 的 `header.stamp`（ODE 物理引擎原生时钟），并滤除单步 `> 1.0 s` 异常跳变，彻底免疫 WSL2 低 RTF 与 PX4 `timesync` 跳变引起的虚假超时和微分尖峰；
   - 失锁判定要求同时满足 **`连续丢帧 ≥ 12` 且 `仿真失锁时长 > 1.8 s`**（或硬断流 `> 4.0 s`），避免单帧检测抖动误触发复飞。

---

## 六、27 组定量对照与鲁棒性边界实验复盘

全部 27 次真实闭环仿真结果已自动汇总于 [chapter4_tables.md](file:///home/xlhy_uav/PX4_SITL_uav/results/chapter4_tables.md) 及 `results/table1~3*.csv`：

### 6.1 表 1：双视觉感知方案对比（参数组 2 优选速度前馈 PID）

| 实验工况 | 次数 | 降落成功率 SR | 稳态跟踪 RMSE / MAE | 最终落点偏差 | 测距 RMSE | 视觉推理 / 控制时延 | 峰值倾角 / 超调 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Static: `YOLO11n+ByteTrack` | 3 | **100.0%** | **0.434** / 0.338 m | **0.043 m** | 0.246 m | 45.0 / 96.9 ms | **11.65°** / 16.5% |
| Static: `YOLOv8n+KCF` | 3 | **100.0%** | 0.593 / 0.521 m | 0.096 m | 0.231 m | **17.9 / 89.2 ms** | 12.22° / 22.2% |
| Circle 0.5 m/s: `YOLO11n+ByteTrack` | 3 | **100.0%** | 0.830 / 0.688 m | 0.176 m | 0.243 m | 49.3 / 96.4 ms | **10.91°** / **9.1%** |
| Circle 0.5 m/s: `YOLOv8n+KCF` | 3 | **100.0%** | **0.636** / 0.547 m | **0.116 m** | 0.240 m | **21.5 / 87.6 ms** | 11.12° / 11.2% |

### 6.2 表 2：双控制参数组对比（`YOLO11n+ByteTrack`，圆周 `R = 2.2 m`）

| 实验工况 | 次数 | 降落成功率 SR | 稳态跟踪 RMSE / MAE | 最终落点偏差 | 峰值倾角 / 超调 | 平均仿真耗时 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| 0.5 m/s: 参数组 1（保守无前馈 PID） | 3 | **0.0%** | 1.031 / 1.031 m | 1.013 m（超时） | **5.14°** / 0.0% | 65.0 s |
| 0.5 m/s: 参数组 2（优选速度前馈 PID） | 3 | **100.0%** | **0.830** / 0.688 m | **0.176 m** | 10.91° / 9.1% | **31.4 s** |
| 0.8 m/s: 参数组 1（保守无前馈 PID） | 2 | **0.0%** | 1.585 / 1.585 m | 1.577 m（超时） | **7.84°** / 0.0% | 65.0 s |
| 0.8 m/s: 参数组 2（优选速度前馈 PID） | 2 | **100.0%** | **0.732** / 0.654 m | **0.304 m** | 13.71° / 37.1% | **37.2 s** |

### 6.3 表 3：风扰与传感器噪声鲁棒性退化边界（`YOLO11n+BT`，参数组 2，圆周 `0.5 m/s`）

| 干扰工况 | 次数 | 降落成功率 SR | 稳态跟踪 RMSE | 最终落点偏差 | 测距 RMSE | 视觉推理耗时 | 峰值倾角 / 超调 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 标称无干扰（Nominal） | 3 | **100.0%** | 0.830 m | 0.176 m | 0.243 m | 49.3 ms | 10.91° / 9.1% |
| 恒定侧风 `3.0 m/s` | 2 | **100.0%** | 0.533 m | 0.166 m | 0.223 m | 52.7 ms | 11.66° / 16.6% |
| 周期阵风 `5.0 m/s` | 2 | **100.0%** | 0.586 m | 0.147 m | 0.246 m | 56.2 ms | 11.88° / 18.8% |
| 视觉高斯噪声 `σ=25` | 2 | **100.0%** | 0.778 m | 0.126 m | **0.845 m** | **69.9 ms** | 12.54° / 25.4% |
| 测高传感器噪声 `σ=0.35 m` | 2 | **100.0%** | 0.555 m | **0.193 m** | 0.251 m | 58.1 ms | **12.62°** / **26.2%** |

### 6.4 核心工程结论与实机迁移建议

- **前馈必要性**：无前馈比例控制追匀速移动目标存在固有稳态滞后 $e_{\text{ss}} \approx v / K_p$（`0.5 m/s` 理论 `1.11 m` / 实测 `1.03 m`，`0.8 m/s` 理论 `1.78 m` / 实测 `1.59 m`），无法突破安全漏斗；引入视觉估计速度与向心加速度前馈后，`0.5 / 0.8 m/s` 均实现 `100%` 精准着陆。
- **算力与时延权衡**：`YOLO11n+BT` 在静态场景精度最优（`4.3 cm`）且最轻量化（`5.24 MB`）；`YOLOv8n+KCF` 帧间推理加速 `56%`，显著降低了移动弯道相位滞后。实机边缘端（如 Jetson Orin Nano）建议对 `YOLO11n` 做 **TensorRT FP16 量化**（将推理压至 `< 5 ms`）以兼得高精度与低滞后。
- **传感器冗余与安全合规（GB 42590—2023）**：测高噪声直接耦合进反投影尺度因子，实机建议加装低成本激光 ToF 测距模块（如 TF-Luna）融合定高；状态机内置的失锁自动复飞、电子围栏高度约束与触地即锁机制可直接映射到真机安全策略。

---

## 七、一键复现、Git 开源发布与跨项目复用指南

### 7.1 新机器从零复现流程（Ubuntu 22.04 / WSL2）

```bash
# 1. 克隆本仓库到原生 Linux 主目录
git clone <your-repo-url> ~/PX4_SITL_uav

# 2. 按顺序一键安装环境（ROS 2 Humble -> Gazebo Harmonic -> PX4 1.15 -> DDS & ws_uav -> PyTorch CUDA）
bash ~/PX4_SITL_uav/scripts/step1_install_ros2_humble.sh
bash ~/PX4_SITL_uav/scripts/step2_install_gazebo_harmonic.sh
bash ~/PX4_SITL_uav/scripts/step3a_px4_sitl.sh
bash ~/PX4_SITL_uav/scripts/step3b_dds_and_ws.sh
bash ~/PX4_SITL_uav/scripts/step3c_python_vision.sh

# 3. 将本仓库内的核心 ROS 2 功能包软链进 ws_uav 并编译
ln -s ~/PX4_SITL_uav/ros2_pkg/uav_visual_landing ~/ws_uav/src/uav_visual_landing
cd ~/ws_uav && source /opt/ros/humble/setup.bash && colcon build --packages-select uav_visual_landing --symlink-install
source ~/.bashrc
```

### 7.2 常用运行命令（开箱即用，已自带最优权重）

```bash
# 1) 交互式 GUI 实飞演示（圆周 0.5 m/s 移动平台 + 960x720 实时视觉 HUD）
bash ~/PX4_SITL_uav/scripts/run_landing_mission.sh \
  --exp demo_gui --tracker yolo11_bytetrack --param-group 2 \
  --ugv-mode circle --ugv-speed 0.5 --ugv-radius 2.2 --gui 1

# 2) 切换方案二 (YOLOv8n + KCF) + 5.0 m/s 阵风测试
bash ~/PX4_SITL_uav/scripts/run_landing_mission.sh \
  --exp demo_kcf_gust --tracker yolov8_kcf --param-group 2 \
  --ugv-mode circle --ugv-speed 0.5 --ugv-radius 2.2 --wind gust5 --gui 1

# 3) （可选）从零重采 444 张仿真数据集并重新训练双模型
python3 ~/PX4_SITL_uav/scripts/step6a_collect_and_clean_dataset.py
python3 ~/PX4_SITL_uav/scripts/step6b_train_and_eval_yolo.py

# 4) 一键跑完 27 组对照与鲁棒性实验并生成全部汇总表与论文图表
python3 ~/PX4_SITL_uav/scripts/step8_run_experiments.py
python3 ~/PX4_SITL_uav/scripts/step8_analyze_and_plot.py

# 5) 异常中断后一键清理全部仿真残留进程
bash ~/PX4_SITL_uav/scripts/cleanup_sim.sh
```

### 7.3 将当前精简工程推送至 Git（GitHub / Gitee）

```bash
cd ~/PX4_SITL_uav
git init
git branch -M main
git status           # 确认仅追踪 ~95 个核心文件（约 30 MB），无大视频/原始 CSV/图片集
git add .
git commit -m "feat: PX4 SITL dual-mode visual tracking and autonomous landing framework"
git remote add origin <你的远程仓库地址>
git push -u origin main
```

### 7.4 模块化跨项目复用接口清单

| 欲复用的核心模块 | 源码位置 | 复用方式（迁移至其他无人机 / 机器人项目） |
| :--- | :--- | :--- |
| **WSL2 Fast-DDS 回环配置** | `config/fastdds_localhost.xml` | 任意 WSL2 + 代理环境下的 ROS 2 / PX4 项目直接 export `FASTRTPS_DEFAULT_PROFILES_FILE` 即可根治话题失联 |
| **双模检测跟踪与倾角补偿测距节点** | `ros2_pkg/uav_visual_landing/.../perception_node.py` | 替换权重文件 `yolo11_weights` 即可切换为车辆、行人、AprilTag 或任意自定义目标；通过 JSON 话题 `/vision/target_estimate` 与控制器完全解耦 |
| **五态 Offboard 速度前馈降落节点** | `ros2_pkg/uav_visual_landing/.../offboard_landing_node.py` | 仅订阅标准 `/vision/target_estimate` 与 `/fmu/out/*`，换用 ArUco/深度相机/红外信标只需保持相同 JSON 接口即可无缝接入 |
| **3D-to-2D 仿真自动采图标注管线** | `scripts/step6a_collect_and_clean_dataset.py` | 替换 `dataset_collect_world.sdf` 中的目标模型和 3D 顶点数组 `PAD_CORNERS_WORLD`，即可为任意新目标自动生成零人工标注成本的多视角/多光照 YOLO 数据集 |
| **自动化多工况对照评估与绘图框架** | `scripts/step8_run_experiments.py` & `step8_analyze_and_plot.py` | 修改 `EXPERIMENTS` 元组列表即可拓展新的算法对比、控制律消融或极端风扰/传感器失效边界批量实验 |
