# Linux x86_64 构建指南

本页说明 opencv_edge_vision 在 **Linux x86_64**（Ubuntu / Debian / CentOS / Fedora 等）上的原生构建。

## 1. 安装依赖

### Ubuntu / Debian

```bash
sudo apt update
sudo apt install -y build-essential cmake git \
    libopencv-dev          # OpenCV 5.x（推荐）；4.x 降级兼容（硬依赖）
```

> 发行版包通常为 4.x（Ubuntu 20.04=4.2 / 22.04=4.5.x / 24.04=4.8.x），满足 4.x 降级兼容；推荐生产用 **OpenCV 5.x 源码编译**（新 DNN 引擎）或官方包。

### CentOS / RHEL / Fedora

```bash
# CentOS 7（epel + scl 提供较新工具链，建议 CentOS 8+/Rocky）
sudo yum install -y gcc-c++ make cmake git
sudo yum install -y opencv-devel    # CentOS 8/9 为 opencv-devel，Fedora 为 opencv-devel

# Fedora
sudo dnf install -y gcc-c++ cmake git opencv-devel
```

> CentOS 7 自带 OpenCV 3.4 不满足 4.9+ 要求，请用官方 OpenCV 5.x/4.x 源码编译或换用 CentOS 8+（见文末）。

## 2. 构建

```bash
cd /path/to/edge-vision
mkdir -p build && cd build

# 完整功能（推荐，检测到系统 OpenCV 5.x 或 4.x）
cmake .. -DCMAKE_BUILD_TYPE=Release
cmake --build . -j$(nproc)

# 无 OpenCV：仅桩编译（视频/检测不可用，用于验证工程结构）
# cmake .. -DCMAKE_BUILD_TYPE=Release -DOPENCV_EDGE_VISION_WITH_OPENCV=OFF
# cmake --build . -j$(nproc)
```

构建产物：`build/bin/opencv_edge_vision`

## 3. 运行

```bash
./build/bin/opencv_edge_vision --help

# 本地视频文件（处理前 100 帧，无头）
./build/bin/opencv_edge_vision -s ./test.mp4 --max-frames 100

# 摄像头（无头模式仅统计，不弹窗）
./build/bin/opencv_edge_vision -s 0

# RTSP 流
./build/bin/opencv_edge_vision -s rtsp://user:pass@192.168.1.64:554/stream1
```

> 无显示器（SSH / 无头服务器）直接运行即可，默认 `--headless` 不依赖 X11。
> 如需 GUI 叠加显示：`cmake .. -DOPENCV_EDGE_VISION_BUILD_GUI=ON` 重建，运行时加 `--gui`（需 X/Wayland 会话）。

## 4. 验证构建成功

```bash
# 期望看到 opencv=1（OpenCV 后端已启用）
./build/bin/opencv_edge_vision -s 0 --max-frames 10
# 输出示例：
# [main] opencv_edge_vision v0.1.0 | headless=yes | opencv=1
# [capture] source opened: 0 (640x480 @ ~30.0 fps)
# [detect] frame 1: 1 object(s)
# [edge]   frame 1: N edge pixels
# [main] done: 10 frame(s) in X ms (avg X.X ms/frame)
```

## 5. 常见问题

| 问题 | 处理 |
|------|------|
| `Could NOT find OpenCV` | 安装 `libopencv-dev`（Debian 系）/ `opencv-devel`（RPM 系）；或加 `-DOPENCV_DIR=/path/to/opencv` |
| OpenCV 版本 < 4.9 | 系统包过旧（如 CentOS 7），用官方源码编译 OpenCV 5.x/4.x 并设 `OPENCV_DIR` |
| 运行时 `error while loading shared libraries: libopencv_*.so` | `sudo ldconfig` 或 `export LD_LIBRARY_PATH=/usr/local/lib` |
| 摄像头打不开 | 确认 `video4linux` 驱动与设备权限（`sudo usermod -aG video $USER` 后重登） |

## 附：源码编译 OpenCV 5.x（生产推荐；旧硬件降级 4.x）

> **旧硬件要点**：x86 旧 CPU 保持默认 SSE2 基线（OpenCV 自动检测，无需手动关 AVX2/AVX512）；如确需禁用高指令集可 `-DCPU_DISPATCH=` 留空。自编译命令同上，分支选 5.0.0 或 4.10.0。

```bash
# 系统无 OpenCV 4 时，编译桩实现即可先用；需要真实检测则编译 OpenCV：
sudo yum install -y gcc-c++ make cmake3 git
git clone --depth 1 --branch 5.0.0 https://github.com/opencv/opencv.git   # 或 4.10.0 分支降级
cd opencv && mkdir build && cd build
cmake3 .. -DCMAKE_BUILD_TYPE=Release -DBUILD_LIST=core,imgproc,videoio,highgui
make -j$(nproc) && sudo make install && sudo ldconfig
# 之后配置本项目时加 -DOPENCV_DIR=/usr/local/lib/cmake/opencv4
```
