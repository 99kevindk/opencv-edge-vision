cmake_minimum_required(VERSION 3.16)

project(opencv_edge_vision
    VERSION 1.2.0
    DESCRIPTION "Real-time object detection + edge detection for edge devices (CPU-first, headless-capable)"
    LANGUAGES CXX
)

# ===========================================================================
# 全局编译设置：C++17，跨平台
# ===========================================================================
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

# 统一输出目录
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
set(CMAKE_LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/lib")
set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/lib")

list(APPEND CMAKE_MODULE_PATH "${CMAKE_CURRENT_SOURCE_DIR}/cmake")

# ===========================================================================
# 可选项（headless 优先 + CPU 优先）
# ===========================================================================
option(OPENCV_EDGE_VISION_BUILD_GUI   "Enable GUI display (highgui always linked; default OFF: headless-first)" OFF)
option(OPENCV_EDGE_VISION_BUILD_TESTS  "Build unit tests" OFF)
option(OPENCV_EDGE_VISION_ENABLE_LTO   "Enable link-time optimization" OFF)
option(OPENCV_EDGE_VISION_CPU_BASELINE "Conservative CPU baseline flags for old hardware (SSE2 on x86)" OFF)

if(OPENCV_EDGE_VISION_ENABLE_LTO AND NOT MSVC)
    include(CheckIPOSupported)
    check_ipo_supported(RESULT _oev_ipo_supported)
    if(_oev_ipo_supported)
        set(CMAKE_INTERPROCEDURAL_OPTIMIZATION ON)
    endif()
endif()

# 旧硬件兼容：仅对 x86 加最保守的 SSE2 基线（OpenCV 自身会按 CPU 选择 SIMD，
# 此处保证老 CPU（无 AVX2）也能跑；ARM/RISC-V 由 OpenCV HAL 处理，不强制。）
if(OPENCV_EDGE_VISION_CPU_BASELINE AND NOT MSVC)
    if(CMAKE_SYSTEM_PROCESSOR MATCHES "^(x86_64|AMD64|i[3-6]86)$")
        add_compile_options(-msse2)
        message(STATUS "opencv_edge_vision: CPU baseline SSE2 enabled (old x86 compatible)")
    endif()
endif()

# ===========================================================================
# 依赖：OpenCV（硬依赖）— 5.x 优先，4.x(>=4.9) 降级兼容
# 说明：DNN 目标检测(YOLO ONNX) 与边缘检测(Canny/Sobel) 均依赖 OpenCV，
#       不再提供桩实现；找不到时给出明确安装指引。
# ===========================================================================
set(OPENCV_EDGE_VISION_OPENCV_MAJOR "" CACHE INTERNAL "major version of found OpenCV")

find_package(OpenCV 5 QUIET COMPONENTS core imgproc videoio dnn highgui)
if(OpenCV_FOUND)
    set(OPENCV_EDGE_VISION_OPENCV_MAJOR 5 CACHE INTERNAL "" FORCE)
else()
    message(STATUS "OpenCV 5.x not found, falling back to OpenCV 4.x (legacy/old-hardware support)...")
    find_package(OpenCV 4 QUIET COMPONENTS core imgproc videoio dnn highgui)
    if(OpenCV_FOUND)
        set(OPENCV_EDGE_VISION_OPENCV_MAJOR 4 CACHE INTERNAL "" FORCE)
    endif()
endif()

if(NOT OpenCV_FOUND)
    message(FATAL_ERROR
        "OpenCV 5.x (recommended) or 4.x (>=4.9, legacy) not found. "
        "Install it first:\n"
        "  - Windows: download prebuilt OpenCV 5.x from https://opencv.org/releases/ "
        "or use vcpkg: vcpkg install opencv5[dnn]\n"
        "  - Debian/Ubuntu: sudo apt install libopencv-dev (5.x) or build from source "
        "(https://github.com/opencv/opencv, branch 5.x) with -DBUILD_opencv_dnn=ON\n"
        "  - Raspberry Pi (ARM64): build from source with -DWITH_TBB=ON (NEON auto-enabled)\n"
        "  - RISC-V: build from source (see docs/build-riscv.md for RVV/scalar notes)\n"
        "Then reconfigure with -DOpenCV_DIR=<path-to-opencv>.")
endif()

message(STATUS "OpenCV ${OpenCV_VERSION} found (major ${OPENCV_EDGE_VISION_OPENCV_MAJOR}): ${OpenCV_INCLUDE_DIRS}")

# GUI：highgui 已作为必选组件（imshow/waitKey 由 --gui 运行时开关控制）
if(OPENCV_EDGE_VISION_BUILD_GUI)
    add_compile_definitions(OPENCV_EDGE_VISION_BUILD_GUI)
endif()

if(OPENCV_EDGE_VISION_BUILD_TESTS)
    enable_testing()
endif()

add_subdirectory(src)

# ===========================================================================
# 安装规则
# ===========================================================================
include(GNUInstallDirs)
install(DIRECTORY include/ DESTINATION ${CMAKE_INSTALL_INCLUDEDIR})