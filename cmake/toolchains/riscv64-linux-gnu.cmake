# RISC-V 64 (riscv64) Linux 交叉编译工具链
#
# 用法：
#   mkdir -p build-riscv && cd build-riscv
#   cmake .. -DCMAKE_TOOLCHAIN_FILE=../cmake/toolchains/riscv64-linux-gnu.cmake \
#            -DOPENCV_EDGE_VISION_WITH_OPENCV=OFF
#   cmake --build . -j$(nproc)
#
# 说明：
#   - 需要宿主机安装 RISC-V 交叉编译器，例如：
#     sudo apt install gcc-riscv64-linux-gnu g++-riscv64-linux-gnu
#   - 如使用其他工具链（如 xPack riscv-none-elf / 厂商 SDK），
#     覆盖 CMAKE_C_COMPILER / CMAKE_CXX_COMPILER 即可。

set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR riscv64)

set(CMAKE_C_COMPILER   riscv64-linux-gnu-gcc)
set(CMAKE_CXX_COMPILER riscv64-linux-gnu-g++)
set(CMAKE_AR           riscv64-linux-gnu-ar)
set(CMAKE_RANLIB       riscv64-linux-gnu-ranlib)
set(CMAKE_STRIP        riscv64-linux-gnu-strip)

# 目标 sysroot（可选）：export RISCV_SYSROOT=/path/to/riscv-sysroot
set(SYSROOT "$ENV{RISCV_SYSROOT}" CACHE PATH "RISC-V target sysroot path")
if(SYSROOT)
    set(CMAKE_SYSROOT "${SYSROOT}")
    set(CMAKE_FIND_ROOT_PATH "${SYSROOT}")
    set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
    set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
    set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
    set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE ONLY)
endif()

# RISC-V 指令集基线（RV64GC；如需向量扩展可改为 rv64gcv）
set(RISCV_ARCH "rv64gc" CACHE STRING "RISC-V ISA baseline (rv64gc / rv64gcv)")
set(CMAKE_C_FLAGS   "${CMAKE_C_FLAGS} -march=${RISCV_ARCH} -mabi=lp64d")
set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -march=${RISCV_ARCH} -mabi=lp64d")
