# RISC-V 64 Linux 构建指南

本页说明 opencv_edge_vision 在 **RISC-V 64（riscv64gc）Linux** 上的构建。RISC-V 生态相对年轻，请重点阅读「依赖注意事项」。

| 方式 | 适用场景 |
|------|----------|
| **交叉编译**（推荐） | 在 x86_64 PC 上构建，产物拷贝到 RISC-V 开发板 |
| **板端编译** | 开发板性能足够（8 核 + 8GB 内存以上）时直接编译 |

> 目标板示例：SiFive HiFive Unmatched、VisionFive 2、LicheePi 4A、Milk-V 系列，运行 Ubuntu RISC-V / Fedora RISC-V。

---

## 一、交叉编译（在 x86_64 PC 上）

### 1. 安装交叉工具链

```bash
# Ubuntu / Debian
sudo apt install -y g++-riscv64-linux-gnu cmake

# Fedora
sudo dnf install -y gcc-riscv64-linux-gnu g++-riscv64-linux-gnu cmake
```

### 2. 构建（桩实现，无 OpenCV）

RISC-V 上 OpenCV 依赖复杂（见下文），**首次建议先编译桩实现验证工程本身**：

```bash
cd /path/to/edge-vision
mkdir -p build-riscv && cd build-riscv
cmake .. -DCMAKE_TOOLCHAIN_FILE=../cmake/toolchains/riscv64-linux-gnu.cmake \
         -DOPENCV_EDGE_VISION_WITH_OPENCV=OFF
cmake --build . -j$(nproc)
```

产物：`build-riscv/bin/opencv_edge_vision`（ELF riscv64）。`file bin/opencv_edge_vision` 应输出 `ELF 64-bit LSB executable, UCB RISC-V, RVC, double-float ABI`。

### 3. 拷贝到开发板并运行

```bash
scp build-riscv/bin/opencv_edge_vision root@<board-ip>:~/
ssh root@<board-ip>
./opencv_edge_vision --help
```

---

## 二、板端编译

RISC-V 开发板直接编译（需先安装依赖）：

```bash
# Ubuntu RISC-V
sudo apt update && sudo apt install -y build-essential cmake git
# Fedora RISC-V
# sudo dnf install -y gcc-c++ cmake make git

cd edge-vision && mkdir -p build && cd build
cmake .. -DCMAKE_BUILD_TYPE=Release -DOPENCV_EDGE_VISION_WITH_OPENCV=OFF
cmake --build . -j$(nproc)
```

> 无 OpenCV 时桩实现无需额外依赖，板端编译轻松完成。需要 OpenCV 的完整功能见下节。

---

## 三、依赖注意事项（RISC-V 特有）

### 1. OpenCV 在 RISC-V 上的现状

- **系统包**：Ubuntu RISC-V（23.10+）提供 `libopencv-dev`；Fedora RISC-V 部分版本有 `opencv-devel`。**装系统包最省事**：

  ```bash
  sudo apt install -y libopencv-dev    # Ubuntu RISC-V（确认 apt 里有 opencv 5.x 或 4.x）
  ```

  装好后板端编译：`cmake .. -DCMAKE_BUILD_TYPE=Release`（自动找到 OpenCV）。

- **交叉编译 OpenCV**：若 PC 端 sysroot 没有 ARM 版 OpenCV，需先为 riscv64 交叉编译 OpenCV 5.x/4.x（耗时长、依赖 `libjpeg`/`libpng`/`zlib` 等交叉版本）。**不推荐首次就这么干**——先桩验证，再考虑完整链路。

- **RVV（RISC-V Vector）加速**：OpenCV 主线对 RVV 的支持仍在发展中（部分函数有 `RVV` 优化，需 `-march=rv64gcv` 且 OpenCV 编译时启用）。本项目纯 CPU 路径默认不依赖 RVV，**功能不受影响，性能提升属于后续优化项**。

### 1·5. OpenCV 5.x 说明

- **RISC-V 优化**：OpenCV 5.0 起强化 RISC-V 支持（RVV 1.0 后端随 4.10 引入、5.x 继续完善），编译要求同 4.10+（GCC 13+/Clang 17+，`-march=rv64gcv`）。
- **DNN 引擎重写**：5.0 重写 DNN 后端（ONNX 算子覆盖约 80%），RISC-V 上 DNN 仍以标量为主，弱设备建议 YOLOv5n + 320 输入（`--input-size 320`）。
- **降级**：RISC-V 发行版若无 5.x 包，用 4.x（≥4.9）亦可，功能接口一致。

### 2. 构建选项建议

工具链默认指令集基线 `rv64gc`（`-march=rv64gc -mabi=lp64d`）；支持向量扩展的板子可改用 `rv64gcv`：

```bash
cmake .. -DCMAKE_TOOLCHAIN_FILE=../cmake/toolchains/riscv64-linux-gnu.cmake \
         -DRISCV_ARCH=rv64gcv \
         -DOPENCV_EDGE_VISION_WITH_OPENCV=OFF
```

```bash
# 板端编译完整功能时：
cmake .. -DCMAKE_BUILD_TYPE=Release \
         -DOPENCV_EDGE_VISION_WITH_OPENCV=ON    # 默认
# 若要 LTO：
# -DOPENCV_EDGE_VISION_ENABLE_LTO=ON
```

### 3. 其他注意事项

- **内存**：板端编译建议 ≥4GB 内存 + 2GB swap；交叉编译在 PC 上无此问题。
- **工具链文件**：交叉编译使用 `cmake/toolchains/riscv64-linux-gnu.cmake`（已随工程提供）；如工具链前缀不同（如 `riscv64-unknown-linux-gnu-gcc`），可在命令行覆盖：
  ```bash
  cmake .. -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=riscv64 \
           -DCMAKE_C_COMPILER=riscv64-linux-gnu-gcc -DCMAKE_CXX_COMPILER=riscv64-linux-gnu-g++ \
           -DOPENCV_EDGE_VISION_WITH_OPENCV=OFF
  ```
- **运行库**：桩实现二进制是纯静态链接的 C++（仅依赖 libc/libstdc++/libgcc），开发板系统自带，无需额外拷贝。

---

## 四、验证

```bash
./opencv_edge_vision --help
# 桩实现（无 OpenCV）运行时：
# [main] opencv_edge_vision v0.1.0 | headless=yes | opencv=0
# [capture] stub build (no OpenCV): cannot open '0'   ← 桩实现无法真正采集，仅验证工程可运行
```

> 桩实现仅验证「编译/运行/参数解析」链路；**真实视频处理需 OpenCV 后端**（`opencv=1`）。RISC-V 上建议优先使用系统 OpenCV 包。
