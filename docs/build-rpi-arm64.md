# 树莓派 4/5（ARM64）构建指南

本页说明 opencv_edge_vision 在 **树莓派 4 / 5（aarch64 / ARM64）** 上的构建，两种方式：

| 方式 | 适用场景 | 耗时 |
|------|----------|------|
| **板端原生编译** | 直接在树莓派上编译，简单可靠 | 5–20 分钟 |
| **交叉编译** | 在 x86 PC 上构建，产物拷到树莓派 | 数分钟（首次装工具链略久） |

> 系统要求：**64 位 Raspberry Pi OS（Bookworm 及以上）**。确认架构：`uname -m` 输出 `aarch64`。

---

## 一、板端原生编译（推荐入门）

### 1. 系统包安装

```bash
sudo apt update
sudo apt full-upgrade -y
sudo apt install -y build-essential cmake git \
    libopencv-dev          # OpenCV 5.x（推荐）或 4.x 系统包（含 core/imgproc/videoio/highgui）
```

> 树莓派 OS Bookworm 系统包为 OpenCV 4.6（4.x 降级兼容可用）；推荐 **5.x 板端源码编译**（新 DNN 引擎，`-DWITH_TBB=ON`）。仅验证结构时可用桩编译（`-DOPENCV_EDGE_VISION_WITH_OPENCV=OFF`，功能不可用）。

### 2. 构建

```bash
cd ~/edge-vision          # 把工程拷到树莓派（git clone 或 scp）
mkdir -p build && cd build
cmake .. -DCMAKE_BUILD_TYPE=Release
cmake --build . -j$(nproc)
```

> 树莓派 4 建议 `-j2`（内存 4GB 以下避免 OOM）：`cmake --build . -j2`。编译 OpenCV 相关目标时峰值内存较高，可临时加大 swap（见附录）。

### 3. 运行

```bash
./build/bin/opencv_edge_vision --help
./build/bin/opencv_edge_vision -s 0 --max-frames 100          # CSI/USB 摄像头
./build/bin/opencv_edge_vision -s rtsp://user:pass@host:554/stream1   # RTSP
```

---

## 二、交叉编译（在 x86_64 PC 上）

### 1. 安装交叉工具链（Ubuntu/Debian PC）

```bash
sudo apt install -y g++-aarch64-linux-gnu cmake
```

### 2. 准备 ARM64 版 OpenCV（可选）

两种办法：

**方式 A：直接在树莓派上装好系统包，把 /usr 同步到 PC 作 sysroot（较繁琐，略）。**
**方式 B（推荐先用桩）：** 交叉编译阶段先关 OpenCV，产物在树莓派上用系统 OpenCV 重新链接：

```bash
mkdir -p build-rpi && cd build-rpi
cmake .. -DCMAKE_TOOLCHAIN_FILE=../cmake/toolchains/aarch64-rpi4-linux-gnu.cmake \
         -DOPENCV_EDGE_VISION_WITH_OPENCV=OFF
cmake --build . -j$(nproc)
```

> ⚠️ 交叉编译默认输出**桩实现**（无 OpenCV 交叉链接）。工具链支持 `RPI_SYSROOT` 环境变量指向树莓派根文件系统 sysroot（推荐用 rsync 同步 `/usr`、`/lib`），设置后即可在编译期链接目标板上的 OpenCV 等库：
>
> ```bash
> export RPI_SYSROOT=/path/to/rpi-sysroot   # rsync 同步的树莓派根文件系统
> cmake .. -DCMAKE_TOOLCHAIN_FILE=../cmake/toolchains/aarch64-rpi4-linux-gnu.cmake -DOPENCV_EDGE_VISION_WITH_OPENCV=ON
> ```
>
> 完整交叉链接首次搭建工作量较大，**推荐先在树莓派板端原生编译**获得完整功能；交叉编译用于 CI 或快速验证桩。

### 3. 拷贝产物到树莓派

```bash
scp build-rpi/bin/opencv_edge_vision pi@<rpi-ip>:~/edge-vision/bin/
```

> 桩实现二进制在树莓派上直接运行即可；完整功能二进制需在树莓派上确保 `libopencv_*` 已装（`sudo apt install libopencv-dev`）。

---

## 三、验证

```bash
./build/bin/opencv_edge_vision -s 0 --max-frames 30
# 期望：
# [main] opencv_edge_vision v0.1.0 | headless=yes | opencv=1
# [capture] source opened: 0 (640x480 @ ~30.0 fps)
# [detect] frame 1: 1 object(s)
# [main] done: 30 frame(s) in X ms
```

> 无头运行无需显示器；检测/边缘结果为控制台统计输出。部署与性能调优见 [deploy-notes.md](deploy-notes.md)。

## 三·五、旧硬件与弱设备要点

- **ARMv7（32 位，如树莓派 2/3B）**：OpenCV 需显式 `-DENABLE_NEON=ON` 自编译（aarch64 上 NEON 默认启用，本项目主要目标）。
- **弱设备推理**：用 YOLOv5n（3.7MB）或 YOLOv8n 以 320 输入（`--input-size 320`）；Canny 边缘检测本身实时无忧。

## 四、常见问题

| 问题 | 处理 |
|------|------|
| 编译 OOM / 卡死 | `-j2`；临时扩大 swap：`sudo dphys-swapfile swapoff && sudo sed -i 's/CONF_SWAPSIZE=.*/CONF_SWAPSIZE=2048/' /etc/dphys-swapfile && sudo dphys-swapfile setup && sudo dphys-swapfile swapon`（2GB swap） |
| `Could NOT find OpenCV` | `sudo apt install libopencv-dev`；或 `-DOPENCV_DIR` 指定 |
| 摄像头权限 | 确认 `libcamera`/V4L2 驱动可用，用户加入 `video` 组 |
| 交叉编译链接器报错 | 确认工具链文件存在（`cmake/toolchains/aarch64-rpi4-linux-gnu.cmake`，由构建系统提供），如缺失改用板端编译 |

## 附录：CSI 摄像头与 USB 摄像头

- **USB 摄像头**：默认 `-s 0` 即可。
- **CSI（libcamera）**：OpenCV 5.x/4.x 直接打开 `/dev/video0` 通常可用；如为 `libcamera-apps` 独占设备，可先 `sudo pkill libcamera` 或用 gstreamer 管道作为 RTSP/文件源。
