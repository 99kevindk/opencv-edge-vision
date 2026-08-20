# opencv_edge_vision

轻量级实时视觉处理应用：**实时目标检测（YOLO 系）+ 边缘检测（Canny/Sobel）**，面向边缘设备。
**CPU 优先、无头（headless）优先**，纯 C++17 / CMake 工程，跨 x86 / ARM64 / RISC-V。

## 功能特性

### 目标检测（DNN）

- 单进程主循环 `capture → detect → edge → output`，模块化接口（`Detector`）
- 检测后端由 `Detector::load` 按模型类型选择：`darknet` / `onnx`（YOLO 系，CPU 推理）
- 每帧输出检测结果：类别 ID / 置信度 / bbox 像素坐标（`Detection`），并生成标注帧
- 置信度（`--conf`，默认 0.5）与 NMS IoU（`--iou`，默认 0.45）阈值可配置

### 边缘检测

- Canny 边缘检测（OpenCV `imgproc`，CPU 实时）
- 边缘算法可配置（`--edge-type`：canny | sobel）
- 返回单通道边缘图（cv::Mat，CV_8UC1），支持 `side` / `overlay` 展示（`--edge-view`）

### 视频采集与输出

- 视频源：本地文件 / RTSP URL / 摄像头索引（OpenCV `VideoCapture`）
- **无头运行**（默认）：不依赖任何 GUI，可在工控机 / 树莓派 / 嵌入式无显示器部署
- 可选 GUI 叠加显示（`-DOPENCV_EDGE_VISION_BUILD_GUI=ON`）
- FPS 监控与平均帧耗时统计

## 目标平台

| 平台 | 架构 | 系统 | 构建方式 | 状态 |
|------|------|------|----------|------|
| Windows | x86_64 | Win10/11 | MSVC / MinGW 原生 | ✅ 支持 |
| Linux | x86_64 | Ubuntu/Debian/CentOS | 原生 | ✅ 支持 |
| 树莓派 4/5 | aarch64 | Raspberry Pi OS | 板端原生 / 交叉编译 | ✅ 支持 |
| RISC-V 64 | riscv64 | Ubuntu RISC-V / Fedora RISC-V | 交叉编译 / 板端编译 | 🚧 支持 |

## 目录结构

```
edge-vision/
├── CMakeLists.txt              # 顶层构建（C++17，可选项）
├── README.md
├── cmake/
│   └── toolchains/             # 交叉编译工具链（ARM64 / RISC-V）
├── include/opencv_edge_vision/ # 公共接口头（扁平命名，接口定稿）
│   ├── version.h               #   版本
│   ├── config.h                #   AppConfig + parse_args（CLI 契约）
│   ├── capture.h               #   Capture：文件/RTSP/摄像头
│   ├── detector.h              #   Detection + Detector（YOLO 系）
│   ├── edge.h                  #   EdgeProcessor（canny/sobel）
│   └── output.h                #   FpsMeter + JSON + GUI 绘制
├── src/                        # 实现（对应各模块）
├── scripts/                    # 构建 / 模型下载脚本
├── models/                     # 模型目录（不入库；由 download_model.py 从 ModelScope 获取）
├── docs/                       # 文档
│   ├── architecture.md         #   架构说明
│   ├── build-windows.md        #   Windows 构建
│   ├── build-linux-x86.md      #   Linux x86 构建
│   ├── build-rpi-arm64.md      #   树莓派 ARM64 构建
│   ├── build-riscv.md          #   RISC-V 构建
│   └── deploy-notes.md         #   端侧部署实践
└── tests/                      # 单元测试（可选）
```

## 快速开始

> 步骤：**下载模型 → 构建 → 运行**。以下为通用流程，分平台细节见 [文档索引](#文档索引)。

### 1. 下载模型

> **注意：本仓库仅含源码，不含模型二进制**（`models/*.onnx`、`*.pt`、`*.gguf` 均不入库）。
> 模型权重按项目规则一律从 **ModelScope（模搭社区，modelscope.cn）** 获取，不使用 HuggingFace / GitHub 直链。
> 下载后放在 `models/` 目录（模型加载由 `Detector::load` 按类型处理）。

```bash
# 方式 A（推荐）：使用模型下载脚本 —— 从 ModelScope 下载官方 .pt 并自动导出 ONNX
python scripts/download_model.py --model yolo8n    # YOLOv8n（默认推荐）
python scripts/download_model.py --model yolo5s    # 备选 YOLOv5s
python scripts/download_model.py --list            # 查看全部可下载模型

# 方式 B：手动获取
#   1) 从 ModelScope 下载官方权重：
#      https://modelscope.cn/models/ultralytics/YOLOv8  （yolov8n.pt）
#      https://modelscope.cn/models/ultralytics/yolov5  （yolov5s.pt）
#   2) 本机导出 ONNX（需 ultralytics）：
#      python -c "from ultralytics import YOLO; YOLO('yolov8n.pt').export(format='onnx', dynamic=True)"
#   3) 把生成的 yolov8n.onnx 与类别文件（coco80.names）放入 models/
```

### 2. 构建（以 Linux x86_64 为例）

```bash
# 快捷方式（等价于下面手动命令）：
#   ./scripts/build.sh build            # Linux/macOS
#   scripts\build.bat build             # Windows
sudo apt install -y cmake g++ libopencv-dev    # OpenCV 5.x（推荐）；4.x 亦可（降级兼容，见 docs/）
mkdir -p build && cd build
cmake .. -DCMAKE_BUILD_TYPE=Release
cmake --build . -j$(nproc)
```

### 3. 运行

```bash
# 无头模式：处理本地视频文件前 100 帧
./build/bin/opencv_edge_vision -s ./test.mp4 --max-frames 100

# 摄像头实时检测
./build/bin/opencv_edge_vision -s 0

# 仅边缘检测模式
./build/bin/opencv_edge_vision -s 0 -m edge --edge-type sobel

# RTSP 视频流（TCP 传输）
./build/bin/opencv_edge_vision -s rtsp://user:pass@192.168.1.64:554/stream1 --rtsp-transport tcp

# 查看全部参数
./build/bin/opencv_edge_vision --help
```

> 📌 接口定稿：CLI 与配置契约见 [docs/architecture.md](docs/architecture.md) §5；核心实现（src/*.cpp）进行中。

## CMake 可选项

| 选项 | 默认 | 说明 |
|------|------|------|
| `OPENCV_EDGE_VISION_WITH_OPENCV` | ON | 使用 OpenCV 后端（OpenCV 5.x 推荐；4.x 降级兼容；OFF = 桩编译，功能受限） |
| `OPENCV_EDGE_VISION_BUILD_GUI` | OFF | 构建可选 GUI 显示（headless 优先） |
| `OPENCV_EDGE_VISION_BUILD_TESTS` | OFF | 单元测试 |
| `OPENCV_EDGE_VISION_ENABLE_LTO` | OFF | 链接期优化 |
| `OPENCV_DIR` | 自动查找 | 指定 OpenCV 安装路径（`OpenCVConfig.cmake` 所在目录） |

## 配置

命令行参数（`--help` 查看）：

| 参数 | 说明 |
|------|------|
| `-s, --source <path|url|index>` | 视频源：文件 / RTSP / 摄像头索引（默认 0） |
| `-m, --mode <detect|edge|both>` | 处理模式（默认 both） |
| `--model <path>` | YOLO 模型路径（ONNX / Darknet） |
| `--classes <path>` | 类别名文件 |
| `--conf <f>` / `--iou <f>` | 置信度阈值（0.5）/ NMS IoU（0.45） |
| `--input-size <n>` | 推理输入边长（640） |
| `--edge-type <canny|sobel>` | 边缘算法（canny） |
| `--edge-view <side|overlay>` | 边缘展示方式（overlay） |
| `--headless` / `--gui` | 无头（默认）/ GUI 叠加显示 |
| `--rtsp-transport <tcp|udp>` | RTSP 传输（自动） |
| `-c, --config <file>` | 配置文件（key=value，键名=CLI 长选项去 --） |
| `-h, --help` | 帮助 |

配置文件键：

```ini
# config.ini 示例（键名 = CLI 长选项去掉前导 --）
source=0
mode=both
model=models/yolov8n.onnx
classes=models/coco.names
conf=0.5
iou=0.45
input-size=640
edge-type=canny
edge-view=overlay
headless=1
rtsp-transport=tcp
```

## OpenCV 版本策略

- **推荐：OpenCV 5.x**（2026-06 发布，DNN 引擎重写、ONNX 算子覆盖约 80%、原生 RISC-V 优化）
- **降级兼容：OpenCV 4.x（≥4.9）** —— 工程 API 均为 4.x/5.x 通用调用；构建系统 `find_package(OpenCV 5)` 未命中时自动回退 `find_package(OpenCV 4)`
- **旧硬件构建要点**：
  - x86 旧 CPU：默认 SSE2 基线即可（OpenCV 自动检测；禁用 AVX2 可用 `-DCPU_DISPATCH=` 控制）
  - 32 位 ARM（armv7）：显式 `-DENABLE_NEON=ON`；本项目主要目标为 aarch64，NEON 默认启用
  - 弱设备推理：YOLOv5n（3.7MB）或 YOLOv8n 以 **320 输入**运行（`--input-size 320`），显著降低延迟
- 完整迁移与构建细节见 [docs/verification.md](docs/verification.md) §OpenCV 5 适配 与各平台文档

## 桌面版 GUI（PySide6）

本机桌面用的实时视觉检测界面（可选组件，与 C++ 无头版并存）：

- **功能**：视频源（摄像头/文件/RTSP）、模式（detect/edge/both）、参数滑块**实时生效**（conf/iou/输入尺寸/线程数）、FPS 曲线、配置自动保存、**🧠 智能解说**（MiniCPM-V-4.6 VLM 中文解说，定时/手动，详见 [gui/pyside6/README.md](gui/pyside6/README.md)）
- **检测核心**：Python 侧复用与 C++ 核心（`src/detector.cpp`）相同的算法（letterbox → blob → ONNX 推理 → 解码 → NMS → 映射回原图）与同一模型文件（`models/yolov8n.onnx`）
- **定位区别**：C++ 无头版 → 端侧部署（工控机/树莓派/RISC-V，systemd 常驻）；桌面 GUI → 开发调试/本地演示/可视化调参

### 安装与运行

```bash
cd gui/pyside6
pip install -r requirements.txt        # PySide6 opencv-python numpy onnxruntime
python app.py
```

详见 [gui/pyside6/README.md](gui/pyside6/README.md)。

## 文档索引

| 文档 | 内容 |
|------|------|
| [docs/architecture.md](docs/architecture.md) | 架构说明、模块划分与数据流 |
| [docs/build-windows.md](docs/build-windows.md) | Windows 构建（MSVC / MinGW） |
| [docs/build-linux-x86.md](docs/build-linux-x86.md) | Linux x86_64 构建 |
| [docs/build-rpi-arm64.md](docs/build-rpi-arm64.md) | 树莓派 4/5（ARM64）构建 |
| [docs/build-riscv.md](docs/build-riscv.md) | RISC-V 64 构建（交叉 / 板端） |
| [docs/deploy-notes.md](docs/deploy-notes.md) | 端侧部署实践（无头 / FPS 调优 / systemd / RTSP） |
| [docs/verification.md](docs/verification.md) | 编译验证与验收审查报告（含 v1.2 解说验证 §8） |

## License

待定。

---

## 开源声明（Open Source）

- **许可证**：本项目代码采用 [MIT License](LICENSE)
- **第三方开源技术清单与致敬**：[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)（OpenCV / Qt-PySide6 / onnxruntime / llama.cpp / ultralytics 等，含模型独立许可说明）
- **重要**：本项目使用的模型权重（YOLOv8n: AGPL-3.0、MiniCPM-V: Apache-2.0）遵循各自许可；模型一律从 ModelScope（modelscope.cn）获取，不使用 HuggingFace
- GitHub 仓库仅包含**源码**，不含编译产物 / 发布包（exe/zip/msi）与模型二进制；
  模型请运行 `python scripts/download_model.py --model yolo8n` 获取