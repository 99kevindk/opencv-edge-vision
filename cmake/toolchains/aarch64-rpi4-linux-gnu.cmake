# 树莓派 4/5 (ARM64, aarch64) Linux 交叉编译工具链
#
# 用法：
#   mkdir -p build-rpi && cd build-rpi
#   cmake .. -DCMAKE_TOOLCHAIN_FILE=../cmake/toolchains/aarch64-rpi4-linux-gnu.cmake \
#            -DOPENCV_EDGE_VISION_WITH_OPENCV=OFF
#   cmake --build . -j$(nproc)
#
# 说明：
#   - 需要宿主机安装交叉编译器：sudo apt install gcc-aarch64-linux-gnu g++-aarch64-linux-gnu
#   - 如需在编译期链接树莓派上的 OpenCV 等依赖，设置环境变量 RPI_SYSROOT
#     指向树莓派根文件系统（如 rsync 同步出来的 sysroot），本文件自动启用。

set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR aarch64)

set(CMAKE_C_COMPILER   aarch64-linux-gnu-gcc)
set(CMAKE_CXX_COMPILER aarch64-linux-gnu-g++)
set(CMAKE_AR           aarch64-linux-gnu-ar)
set(CMAKE_RANLIB       aarch64-linux-gnu-ranlib)
set(CMAKE_STRIP        aarch64-linux-gnu-strip)

# 目标 sysroot（可选）：export RPI_SYSROOT=/path/to/rpi-sysroot
set(SYSROOT "$ENV{RPI_SYSROOT}" CACHE PATH "Raspberry Pi target sysroot path")
if(SYSROOT)
    set(CMAKE_SYSROOT "${SYSROOT}")
    set(CMAKE_FIND_ROOT_PATH "${SYSROOT}")
    set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
    set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
    set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
    set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE ONLY)
else()
    message(STATUS
        "aarch64 toolchain: RPI_SYSROOT not set; building without target libraries "
        "(stub mode recommended).")
endif()

# CPU 优化（树莓派 4: Cortex-A72；树莓派 5: Cortex-A76）
set(RPI_CPU "cortex-a72" CACHE STRING "Raspberry Pi CPU target (cortex-a72 / cortex-a76)")
set(CMAKE_C_FLAGS   "${CMAKE_C_FLAGS} -mcpu=${RPI_CPU}")
set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -mcpu=${RPI_CPU}")
