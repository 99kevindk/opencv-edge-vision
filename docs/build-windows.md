# Windows 构建指南（MSVC / MinGW）

本页说明 opencv_edge_vision 在 **Windows 10/11（x86_64）** 上的两种原生构建方式：

| 方式 | 编译器 | 适用场景 |
|------|--------|----------|
| **MSVC** | Visual Studio 2022 | 生产部署、性能最优、与 VS 生态集成 |
| **MinGW** | MinGW-w64 (UCRT64) | 免装 VS、MSYS2 环境、快速验证 |

> 前置：安装 **CMake ≥ 3.16**（[cmake.org](https://cmake.org/download/) 或 `winget install CMake.CMake`）。
> OpenCV 为**硬依赖**（推荐 **5.x**；4.x ≥4.9 降级兼容）。构建系统 `find_package(OpenCV 5)` 未命中时自动回退 `find_package(OpenCV 4)`。

---

## 一、MSVC 构建（Visual Studio 2022）

### 1. 安装工具链

- Visual Studio 2022，勾选工作负载 **「使用 C++ 的桌面开发」**（含 MSVC x64 编译器与 CMake 工具）
- 确认 `cl` 可用：打开 **x64 Native Tools Command Prompt for VS 2022**，运行 `cl` 有版本输出即 OK

### 2. 获取 OpenCV 5.x / 4.x

二选一：

**方式 A：官方预编译包（推荐）**

1. 下载 Windows 版：https://opencv.org/releases/ （5.x 如 `opencv-5.0.0-windows.exe`；4.x 如 `opencv-4.10.0-windows.exe`）
2. 解压到如 `C:\opencv`（得到 `C:\opencv\build`）
3. 记录 `OpenCVConfig.cmake` 位置：`C:\opencv\build\x64\vc16\lib`（不同版本 vc 目录名可能为 vc15/vc17）

**方式 B：vcpkg（自动构建）**

```bat
git clone https://github.com/microsoft/vcpkg C:\vcpkg
C:\vcpkg\bootstrap-vcpkg.bat
C:\vcpkg\vcpkg install opencv5:x64-windows   :: 或 4.x: opencv4:x64-windows
```

### 3. 配置与构建

在 **x64 Native Tools Command Prompt** 中：

```bat
cd /d E:\AI-Itemes\YOLO\OpenCV\edge-vision
mkdir build-msvc && cd build-msvc

:: 有 OpenCV（方式 A 示例；vcpkg 用户改 -DOPENCV_DIR=C:\vcpkg\installed\x64-windows\share\opencv5 或 ...\opencv4）
cmake .. -G "Visual Studio 17 2022" -A x64 ^
      -DCMAKE_BUILD_TYPE=Release ^
      -DOPENCV_DIR=C:\opencv\build ^
      -DOPENCV_EDGE_VISION_WITH_OPENCV=ON

:: 没有 OpenCV（仅桩编译，视频/检测功能不可用）
:: cmake .. -G "Visual Studio 17 2022" -A x64 -DOPENCV_EDGE_VISION_WITH_OPENCV=OFF

cmake --build . --config Release -j
```

### 4. 运行

```bat
build-msvc\bin\Release\opencv_edge_vision.exe --help
build-msvc\bin\Release\opencv_edge_vision.exe -s 0 --max-frames 100
```

> 提示：若提示缺少 `opencv_world5xx.dll`（4.x 为 `opencv_world4xx.dll`），将 OpenCV 的 `bin` 目录加入 PATH，或把 dll 复制到 exe 同目录。

---

## 二、MinGW 构建（MSYS2 UCRT64）

### 1. 安装 MSYS2

1. 下载安装：https://www.msys2.org/
2. 打开 **MSYS2 UCRT64** 终端（或 MINGW64），更新并安装工具链：

```bash
pacman -Syu
pacman -S --needed mingw-w64-ucrt-x86_64-gcc mingw-w64-ucrt-x86_64-cmake mingw-w64-ucrt-x86_64-ninja mingw-w64-ucrt-x86_64-make
```

### 2. 获取 OpenCV 5.x / 4.x

MSYS2 提供 MinGW 版 OpenCV 包（推荐 5.x；旧环境 4.x 亦可）（与 MSVC 预编译包**不兼容**，必须用本环境的）：

```bash
pacman -S --needed mingw-w64-ucrt-x86_64-opencv   # MSYS2 当前为 5.x；4.x 用旧镜像/自编译
```

> 无需 `-DOPENCV_DIR`，MSYS2 的 CMake 能自动找到（包内自带 `OpenCVConfig.cmake`）。

### 3. 配置与构建

在 MSYS2 UCRT64 终端中：

```bash
cd /e/AI-Itemes/YOLO/OpenCV/edge-vision
mkdir -p build-mingw && cd build-mingw

# 有 OpenCV
cmake .. -G Ninja -DCMAKE_BUILD_TYPE=Release -DOPENCV_EDGE_VISION_WITH_OPENCV=ON

# 没有 OpenCV（桩实现）
# cmake .. -G Ninja -DCMAKE_BUILD_TYPE=Release -DOPENCV_EDGE_VISION_WITH_OPENCV=OFF

cmake --build .
```

### 4. 运行

```bash
./bin/opencv_edge_vision.exe --help
./bin/opencv_edge_vision.exe -s 0 --max-frames 100
```

> MinGW 构建的 exe 运行时依赖 MSYS2 的 `libgcc_s_seh-1.dll`、`libstdc++-6.dll` 等（OpenCV 版还依赖 `libopencv_world5xx.dll`（4.x 为 `libopencv_world4xx.dll`））。分发时用 `ldd opencv_edge_vision.exe` 查看依赖并一并拷贝，或打包发布用 MSVC 版更省事。

---

## 三、常见问题

| 问题 | 处理 |
|------|------|
| `Could NOT find OpenCV` | 检查 `-DOPENCV_DIR` 指向含 `OpenCVConfig.cmake` 的目录；MinGW 环境勿用 MSVC 预编译包 |
| `cl` 不是内部或外部命令 | 未在 x64 Native Tools 命令行中执行，或 VS C++ 工作负载未装 |
| 链接错误 `unresolved external symbol` | 确认 OpenCV 位宽一致（x64↔x64），MSVC 版勿用于 MinGW |
| `--gui` 提示无 GUI | 需 `-DOPENCV_EDGE_VISION_BUILD_GUI=ON` 且 OpenCV 含 highgui 模块重新构建 |
| exe 启动报缺 dll | OpenCV bin 目录入 PATH，或把 dll 拷到 exe 旁；MinGW 还需 MSYS2 运行时 dll |

> 说明：GUI 显示需要 OpenCV `highgui` 模块（5.x 中 highgui 仍保留）。若 `-DOPENCV_EDGE_VISION_BUILD_GUI=ON` 构建时 highgui 缺失，请确认 OpenCV 安装包含该模块（官方预编译包默认包含）。

**旧硬件要点**：x86 旧 CPU 用默认 SSE2 基线即可（OpenCV 自动检测，无需手动关 AVX2）；32 位 ARM（armv7）需 `-DENABLE_NEON=ON` 自编译。弱设备推理用 YOLOv5n 或 `--input-size 320` 降低延迟。
