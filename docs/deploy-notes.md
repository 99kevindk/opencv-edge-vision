# 端侧部署实践（deploy-notes）

面向工控机 / 树莓派 / RISC-V 开发板的**无头 CPU 部署**手册：无头运行、FPS 调优、systemd 服务化、RTSP 推流。

> **桌面版适用场景**：需要可视化界面调试/演示时，用 **PySide6 桌面 GUI**（gui/pyside6/ 目录，`python app.py` 启动）——参数滑块实时生效、FPS 曲线、配置自动保存，适合开发期调参与本地演示；本手册面向**生产部署**（无头、常驻、服务化）。两者共用同一模型与检测算法，定位互补。

---

## 一、无头运行（headless）

项目默认即无头：**不依赖显示器 / X11 / Wayland**，SSH 登录即可运行。

```bash
# 无头：本地视频文件
./opencv_edge_vision -s ./clip.mp4 --max-frames 0

# 无头：RTSP 流（长时间运行）
./opencv_edge_vision -s rtsp://user:pass@192.168.1.64:554/stream1

# 无头：摄像头
./opencv_edge_vision -s 0
```

要点：

- `--headless` 为默认；`--gui` 需要 `-DOPENCV_EDGE_VISION_BUILD_GUI=ON` 且必须有图形会话。
- 无头模式输出为**控制台统计**（每帧检测数、边缘像素数、平均耗时），适合对接日志系统或后续 JSON 输出扩展。
- 结合 `nohup` / `systemd`（见下）可后台常驻。

---

## 二、FPS 调优

端侧 CPU 推理的吞吐瓶颈依次为：**分辨率 → 模型尺寸 → 线程/指令集**。按此顺序调优收益最大。

### 1. 分辨率（效果最显著）

输入分辨率直接影响所有环节（采集→检测→边缘）耗时，通常**平方级**影响：

| 输入分辨率 | 像素数 | 相对 640x480 |
|-----------|--------|-------------|
| 1280x720 | 921,600 | 3.0x |
| 640x480 | 307,200 | 1.0x |
| 320x240 | 76,800 | 0.25x |

做法：
- **摄像头**：若硬件支持，用分辨率参数/驱动配置降到 640x480 或 320x240。
- **RTSP/文件**：可用 ffmpeg 降采样后重新推流，或换用低分辨率源。
- **程序内降采样**：当前版本未内置 `--scale` 参数，可在接入 OpenCV 后于采集层加 `cv::resize`（见 roadmap 建议）。

### 2. 模型尺寸（检测环节）

- 内置 `dummy` 桩近乎零耗时，仅联调用。
- 接入 YOLO 后：**YOLOv8n（nano）比 v5s/v8s 快数倍**，端侧 CPU 优先选 nano 或更小模型；输入分辨率（letterbox 尺寸）从 640 降到 320 可大幅提速（`--input-size 320`，弱设备标配）。
- **OpenCV 5.x 提示**：5.0 重写 DNN 引擎（ONNX 算子覆盖约 80%），推理通常更快；4.x（≥4.9）降级兼容，行为一致。
- 置信度阈值适当调高（`detect.confidence` 0.5→0.6）可减少后处理目标数（影响小）。

### 3. 线程数 / 编译选项

- **OpenCV 线程**：OpenCV 4 默认多线程（TBB/pthreads）。树莓派/工控机可设环境变量控制：
  ```bash
  export OPENCV_FOR_THREADS_NUM=4      # 或 OMP_NUM_THREADS=4
  ```
- **编译期**：
  - `-DCMAKE_BUILD_TYPE=Release`（必须，Debug 慢 10x+）
  - `-DOPENCV_EDGE_VISION_ENABLE_LTO=ON`（小收益）
  - 交叉编译时按目标机指令集优化（`-march=native` 仅限板端原生编译；交叉编译用目标板对应 `-march`）。
- **系统级**：树莓派 4 可调 `/boot/firmware/config.txt` 提升 GPU/内存（对本工程影响小）；关掉桌面环境可释放 CPU。

### 4. 测量方法

```bash
# 程序自带平均耗时统计
./opencv_edge_vision -s ./clip.mp4 --max-frames 300
# [main] done: 300 frame(s) in 12345 ms (avg 41.2 ms/frame)  → 约 24 FPS

# 用 time 看整体
time ./opencv_edge_vision -s ./clip.mp4 --max-frames 100
```

### 5. FPS 目标参考（纯 CPU）

| 平台 | 配置 | 参考吞吐（Canny 640x480） |
|------|------|--------------------------|
| 工控机 i5/i7 | 4–8 核 | 数百 FPS（边缘） / 检测受模型影响 |
| 树莓派 4 | 4 核 Cortex-A72 | 边缘 100+ FPS，YOLOv8n 640 约 5–10 FPS |
| 树莓派 5 | 4 核 Cortex-A76 | 约 1.5–2x 树莓派 4 |
| RISC-V 板 | 视 RVV/核数 | 边缘可用；检测建议最小模型 |

> 数值为经验量级，实际以本机实测为准。

---

## 三、systemd 服务示例

将检测任务注册为开机自启、崩溃自动重启的系统服务。

### 服务单元

```bash
sudo tee /etc/systemd/system/opencv-edge-vision.service > /dev/null <<'EOF'
[Unit]
Description=opencv_edge_vision real-time detection service
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
# 无头、RTSP 源、常驻运行；按需改 ExecStart
ExecStart=/opt/edge-vision/bin/opencv_edge_vision \
    -s rtsp://user:pass@192.168.1.64:554/stream1 \
    --max-frames 0
WorkingDirectory=/opt/edge-vision
Restart=on-failure
RestartSec=5
# 建议：限内存防泄漏拖垮系统
MemoryMax=512M
# 日志到 journald，可配 logrotate
StandardOutput=journal
StandardError=journal
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now opencv-edge-vision
```

常用操作：

```bash
sudo systemctl status opencv-edge-vision     # 状态
sudo journalctl -u opencv-edge-vision -f     # 实时日志
sudo systemctl restart opencv-edge-vision    # 重启
```

---

## 四、RTSP 推流建议

需要把处理结果（叠加画面 / 原始画面）推给下游（NVR、Web 播放器）时：

### 1. 方案：ffmpeg 二次推流（推荐）

程序输出原始帧/处理结果到管道或文件，ffmpeg 封装为 RTSP：

```bash
# 场景 A：程序本身不推流，另路 ffmpeg 转发原始摄像头/文件
ffmpeg -re -i rtsp://user:pass@cam:554/stream1 \
       -c:v libx264 -preset ultrafast -tune zerolatency -f rtsp rtsp://127.0.0.1:8554/out

# 场景 B：程序落盘帧序列（当前版本无该输出，属 roadmap），ffmpeg 转推
```

### 2. 协议与编码建议

| 项 | 建议 | 理由 |
|----|------|------|
| 编码 | H.264（`libx264`）+ `-preset ultrafast -tune zerolatency` | CPU 开销小、低延迟 |
| 传输 | RTSP over TCP（`-rtsp_transport tcp`） | 避免 UDP 丢包花屏 |
| 推流端 | 轻量 RTSP 服务器：`mediamtx`（原 rtsp-simple-server） | 单二进制、易部署 |
| 鉴权 | 启用 mediamtx 的 `authMethods` 与用户名密码 | 防未授权访问 |

### 3. mediamtx 极简示例

```bash
# 下载 mediamtx 单二进制，运行后默认监听 8554
./mediamtx

# 另一终端推流（此处用摄像头经 ffmpeg 推）
ffmpeg -f v4l2 -i /dev/video0 -c:v libx264 -preset ultrafast \
       -f rtsp rtsp://127.0.0.1:8554/cam0

# 播放端
ffplay rtsp://127.0.0.1:8554/cam0
```

### 4. 注意事项

- **CPU 预算**：端侧同时跑检测 + H.264 编码压力大，优先 `ultrafast` + 降低推流分辨率/帧率（如 15fps）。
- **不要用程序内 `--gui` 推流**：GUI 模式需显示器，且 `imshow` 不是推流通道。
- **网络**：RTSP 推流建议千兆网或同网段；弱网用 TCP + 低码率（`-b:v 1M` 起步）。

---

## 五、部署检查清单

- [ ] 构建为 `Release` 且 `opencv=1`（`--help` / 启动日志确认）
- [ ] 无头运行：SSH 会话中可启动、无 X 依赖
- [ ] 摄像头/RTSP 源可打开（启动日志 `[capture] source opened`）
- [ ] `--max-frames 0` 常驻不退出
- [ ] systemd 服务：`Restart=on-failure` 生效，journald 日志可查
- [ ] FPS 达标（见上表量级），记录实测值
- [ ] 如推流：mediamtx + ffmpeg 链路从启动到播放 < 2s
