# 第 4 章 仿真定量对照与鲁棒性实验汇总表

> 实验工况基准：起飞/跟踪高度 5.0 m，圆形移动平台半径 R = 2.2 m（静态工况 v = 0.0 m/s），低空粗-精双尺度靶心定位 + Gazebo 单调仿真时钟 + 末端恒加速度前馈。

## 表 4-1 双视觉感知方案对比（YOLO11n+ByteTrack vs. YOLOv8n+KCF，参数组 2）

| config_id | scenario | trials | SR_pct | track_rmse_m | track_rmse_std | track_mae_m | touchdown_err_m | ranging_rmse_m | infer_ms | ctrl_latency_ms | p95_latency_ms | max_tilt_deg | att_overshoot_pct | valid_ratio_pct | go_arounds | avg_sim_time_s |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| A1_static_yolo11_p2 | Static: YOLO11n+BT | 3 | 100.0 | 0.4339 | 0.0564 | 0.3384 | 0.0434 | 0.2459 | 44.98 | 96.91 | 189.42 | 11.65 | 16.5 | 97.3 | 0 | 30.59 |
| A2_static_yolov8_p2 | Static: YOLOv8n+KCF | 3 | 100.0 | 0.5932 | 0.0887 | 0.5205 | 0.096 | 0.2309 | 17.88 | 89.19 | 184.31 | 12.22 | 22.2 | 98.52 | 0 | 30.09 |
| A3_mov05_yolo11_p2 | Circle 0.5: YOLO11n+BT | 3 | 100.0 | 0.8295 | 0.1811 | 0.6884 | 0.1763 | 0.243 | 49.33 | 96.36 | 185.88 | 10.91 | 9.1 | 95.83 | 0 | 31.39 |
| A4_mov05_yolov8_p2 | Circle 0.5: YOLOv8n+KCF | 3 | 100.0 | 0.6361 | 0.1272 | 0.5472 | 0.1163 | 0.2401 | 21.54 | 87.64 | 171.67 | 11.12 | 11.2 | 98.08 | 0 | 31.41 |

## 表 4-2 双控制参数组对比（参数组 1 保守无前馈 PID vs. 参数组 2 优选速度前馈 PID）

| config_id | scenario | trials | SR_pct | track_rmse_m | track_rmse_std | track_mae_m | touchdown_err_m | ranging_rmse_m | infer_ms | ctrl_latency_ms | p95_latency_ms | max_tilt_deg | att_overshoot_pct | valid_ratio_pct | go_arounds | avg_sim_time_s |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| B1_mov05_yolo11_p1 | Circle 0.5: Group1 (No-FF) | 3 | 0.0 | 1.0309 | 0.0163 | 1.0307 | 1.0131 | 0.066 | 56.53 | 98.25 | 186.59 | 5.14 | 0.0 | 99.52 | 0 | 64.99 |
| A3_mov05_yolo11_p2 | Circle 0.5: Group2 (Vel-FF) | 3 | 100.0 | 0.8295 | 0.1811 | 0.6884 | 0.1763 | 0.243 | 49.33 | 96.36 | 185.88 | 10.91 | 9.1 | 95.83 | 0 | 31.39 |
| B2_mov08_yolo11_p1 | Circle 0.8: Group1 (No-FF) | 2 | 0.0 | 1.5854 | 0.0204 | 1.5853 | 1.5772 | 0.085 | 56.27 | 98.46 | 187.87 | 7.84 | 0.0 | 99.86 | 0 | 64.98 |
| B3_mov08_yolo11_p2 | Circle 0.8: Group2 (Vel-FF) | 2 | 100.0 | 0.7318 | 0.0797 | 0.6536 | 0.3044 | 0.2435 | 57.06 | 95.62 | 182.18 | 13.71 | 37.1 | 98.78 | 0 | 37.23 |

## 表 4-3 风扰与视觉/测高噪声鲁棒性退化边界（Circle R=2.2m, 0.5 m/s）

| config_id | scenario | trials | SR_pct | track_rmse_m | track_rmse_std | track_mae_m | touchdown_err_m | ranging_rmse_m | infer_ms | ctrl_latency_ms | p95_latency_ms | max_tilt_deg | att_overshoot_pct | valid_ratio_pct | go_arounds | avg_sim_time_s |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| A3_mov05_yolo11_p2 | Nominal (No Wind/Noise) | 3 | 100.0 | 0.8295 | 0.1811 | 0.6884 | 0.1763 | 0.243 | 49.33 | 96.36 | 185.88 | 10.91 | 9.1 | 95.83 | 0 | 31.39 |
| C1_wind_steady3 | Crosswind 3.0 m/s | 2 | 100.0 | 0.5334 | 0.0071 | 0.4706 | 0.1662 | 0.2233 | 52.67 | 90.11 | 173.34 | 11.66 | 16.6 | 97.79 | 0 | 31.03 |
| C2_wind_gust5 | Gust Wind 5.0 m/s | 2 | 100.0 | 0.5863 | 0.0308 | 0.5088 | 0.1472 | 0.2464 | 56.21 | 96.44 | 184.52 | 11.88 | 18.8 | 97.18 | 0 | 32.65 |
| C3_visual_noise25 | Visual Noise (s=25) | 2 | 100.0 | 0.7777 | 0.0924 | 0.6058 | 0.1261 | 0.8452 | 69.89 | 98.76 | 187.33 | 12.54 | 25.4 | 100.0 | 0 | 30.42 |
| C4_alt_noise035 | Alt Noise (s=0.35m) | 2 | 100.0 | 0.5547 | 0.0945 | 0.4815 | 0.1926 | 0.2506 | 58.06 | 94.19 | 181.38 | 12.62 | 26.2 | 97.32 | 0 | 31.97 |
