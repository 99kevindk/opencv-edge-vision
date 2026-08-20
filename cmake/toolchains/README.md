# 交叉编译工具链说明

本目录提供目标平台交叉编译的 CMake toolchain 文件。所有文件均保持
**无依赖可编译**：不设置 sysroot 时按桩模式构建（OPENCV_EDGE_VISION_WITH_OPENCV=OFF）。

## aarch64-rpi4-linux-gnu.cmake —— 树莓派 4/5 (ARM64)

```bash
sudo apt install gcc-aarch64-linux-gnu g++-aarch64-linux-gnu
mkdir -p build-rpi && cd build-rpi
cmake .. -DCMAKE_TOOLCHAIN_FILE=../cmake/toolchains/aarch64-rpi4-linux-gnu.cmake \
         -DOPENCV_EDGE_VISION_WITH_OPENCV=OFF
cmake --build . -j$(nproc)
# 产物在 build-rpi/bin/opencv_edge_vision，拷贝到树莓派即可运行
```

可选：把树莓派根文件系统同步到宿主机并设置 RPI_SYSROOT，
即可在编译期链接目标板上的 OpenCV 等库（推荐用 rsync 同步 /usr /lib 等目录）。

## riscv64-linux-gnu.cmake —— RISC-V 64 Linux

```bash
sudo apt install gcc-riscv64-linux-gnu g++-riscv64-linux-gnu
mkdir -p build-riscv && cd build-riscv
cmake .. -DCMAKE_TOOLCHAIN_FILE=../cmake/toolchains/riscv64-linux-gnu.cmake \
         -DOPENCV_EDGE_VISION_WITH_OPENCV=OFF
cmake --build . -j$(nproc)
```

指令集基线默认 rv64gc（-march=rv64gc -mabi=lp64d），
可通过 -DRISCV_ARCH=rv64gcv 开启向量扩展。

## 常见问题

- **toolchain 文件里的编译器找不到**：确认交叉编译器的可执行名与 PATH。
  不同发行版/厂商工具链前缀可能不同（如 riscv64-unknown-linux-gnu-gcc），
  在命令行用 -DCMAKE_CXX_COMPILER=... 覆盖。
- **find_package(OpenCV) 卡住或误找到宿主版本**：设置 sysroot 后
  CMAKE_FIND_ROOT_PATH_MODE_* = ONLY 会强制只在 sysroot 中查找。
- **x86 宿主环境交叉编译验证**：可先用 OPENCV_EDGE_VISION_WITH_OPENCV=OFF
  验证工程结构本身（桩模式）。
