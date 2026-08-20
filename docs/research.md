# 平台调研与模型选型（research）

> 调研人：researcher（opencv-edge-vision 团队）
> 范围：OpenCV 4.x 各平台构建/RVV/NEON、DNN 纯 CPU 推理评估、轻量检测模型选型、边缘检测实时性
> 结论对齐项目：opencv_edge_vision（CPU 优先、无头、跨 x86 / ARM64 / RISC-V，C++17/CMake）

---

## 0. 版本现状（调研时点）

| 版本线 | 状态 |
|--------|------|
| OpenCV 4.x（4.10 / 4.11 / **4.12.0**，2025-06） | 4.x 最新稳定线，维护中 |
| OpenCV 5.0（2026-06 发布） | 重写 DNN 引擎（ONNX 算子覆盖约 80%）、原生 LLM/VLM 支持、Intel/Arm/RISC-V 优化；**本项目主线仍按 4.x 评估**，5.0 列为后续升级项；详细迁移要点见本文 [§6](#6-opencv-5-迁移要点2026-06-08-发布追加更新) |

> 提示：OpenCV 4.8.0 曾有 DNN 推理性能回归（约 -50%，见 [opencv#23911](https://github.com/opencv/opencv/issues/23911)），4.8.1 已修复。**本项目最低版本建议 OpenCV 4.9+，推荐 4.10/4.11/4.12。**

---

## 1. OpenCV 4.x 各平台构建 / 安装方式

### 1.1 Windows x86_64

| 方式 | 说明 | 适用 |
|------|------|------|
| **官方预编译包** | [opencv.org/releases](https://opencv.org/releases/) 下载 `opencv-4.12.0-windows.exe`（MSVC2019/2022，x64，含 opencv_world470.dll）。官方 Windows 包内置 **OpenVINO 运行时**（x64），DNN 可直接选 OpenVINO 后端 | 最快上手 |
| vcpkg | `vcpkg install opencv4:x64-windows`（可选 `opencv4[openvino]`） | 需要自管依赖/构建 |
| conda-forge | `conda install -c conda-forge opencv` | Python 场景 |
| pip | `pip install opencv-python`（官方 manylinux/win wheel，目前 4.12.0.88，cp37-abi3） | Python 场景 |
| 源码编译 | MSVC 2022 + CMake；注意勾选 `BUILD_opencv_world`、`WITH_OPENVINO`（若需要） | 定制裁剪 |

注意事项：
- 官方预编译包为 **x64**；**Windows ARM64** 官方二进制长期缺失（wheel CI 支持 2025 年才合入，[opencv-python#1143](https://github.com/opencv/opencv-python/pull/1143)），需 MSVC ARM64 工具链自行编译。
- MSVC 下 OpenCV 自动使用 SSE/AVX2/AVX512（Universal Intrinsics），无需额外配置。

### 1.2 Linux x86_64

| 方式 | 说明 |
|------|------|
| 发行版包 | Ubuntu 22.04→4.5.4 / 24.04→4.8.0；Debian bookworm→4.6.0；Fedora 40→4.9.0。**版本滞后**，仅适合快速验证 |
| pip | `pip install opencv-python` 官方 manylinux x86_64 wheel（最新 4.12.x） |
| conda-forge | 最新到 4.11/4.12，含 contrib |
| 源码编译 | 推荐生产使用：`cmake -DCMAKE_BUILD_TYPE=Release -DBUILD_LIST=core,imgproc,imgcodecs,videoio,dnn,highgui` |

### 1.3 ARM64 aarch64（树莓派 Raspberry Pi OS / Ubuntu ARM64）＋ NEON

NEON 现状：
- **aarch64 上 NEON/ASIMD 是基准指令集**，OpenCV 通过 Universal Intrinsics 默认启用 NEON 优化（图像处理/矩阵运算大量受益），无需手动开启。
- 32 位 ARM（armv7）需显式 `-DENABLE_NEON=ON`；本项目目标 aarch64 无此问题。

| 方式 | 说明 |
|------|------|
| 发行版包 | Raspberry Pi OS bookworm：`sudo apt install libopencv-dev`（4.6.0，较旧）；Ubuntu 24.04 ARM64：4.8.0。注意发行版构建通常**未启用 OpenMP/TBB 线程并行**，DNN 性能打折 |
| pip（RPi） | 官方 `opencv-python` 已有 `manylinux_2_17_aarch64` wheel（约 4.8 起，cp37-abi3），`pip install opencv-python` 直接可用；老版本可用社区包 `opencv-python-aarch64` |
| **源码编译（推荐生产）** | RPi 4/5 板端编译，关键 CMake 项：`-DCMAKE_BUILD_TYPE=Release -DWITH_TBB=ON(或 -DWITH_OPENMP=ON) -DCPU_BASELINE=NEON`；RPi5（A76×4）OpenCV 编译约 40–90 分钟（-j4），RPi4 约 2–4 小时 |

要点：
- 树莓派上 **OpenCV 官方 wheel 与发行版包均不带 TBB**，DNN 多线程靠 OpenMP（若编译时启用）；板端自编译开 `WITH_TBB` 后 Canny/DNN 可再提速。
- RPi5 的 A76 内核比 RPi4（A72）单线程强约 2.5–3×，同模型推理耗时按此折算。

### 1.4 RISC-V riscv64（Linux）＋ RVV 支持状态

#### RVV 支持状态（重点）

| 项目 | 状态 |
|------|------|
| OpenCV **HAL riscv-rvv**（Universal Intrinsics RVV 1.0 后端） | **4.10.0 引入**（官方博客 2024-12：[Introducing HAL riscv-rvv](https://opencv.org/blog/introducing-hal-riscv-rvv-unleashing-the-power-of-risc-v-cpus-with-rvv-1-0/)）；4.11 起部分内核启用 LMUL=2（[PR #26318](https://github.com/opencv/opencv/pull/26318)） |
| 覆盖范围 | core/imgproc 常用内核（cvtColor、resize、Sobel、阈值、积分图等）向量化；**DNN 模块 4.x 无 RVV 加速**（GSoC 2026 才立项 Winograd 优化，[论坛帖](https://forum.opencv.org/t/gsoc-2026-risc-v-optimizations-for-dnn-module-starting-with-winograd-winograd63/24238)） |
| 编译要求 | 编译器需支持 RVV intrinsics：**GCC 13+ 或 Clang 17+**，且以 `-march=rv64gcv`（含向量）编译 OpenCV。注意编译器版本敏感（GCC 13↔14 RVV intrinsics 有破坏性变更，见 [opencv#22608](https://github.com/opencv/opencv/issues/22608)），**锁定工具链版本** |
| **RVV 版本鸿沟（本项目关键）** | 主线 HAL 只支持 **RVV 1.0**。目标板中：**LicheePi 4A（TH1520，C910）与 Milk-V Pioneer（SG2042，C920）都是 RVV 0.7.1 草案**，主线上无法使用 RVV 1.0 代码 → 只能 `riscv64gc` 标量构建（功能完整、无向量加速）；**VisionFive 2（JH7110，U74）无向量单元**，同样标量。RVV 1.0 平台（如 BananaPi F3 / K1、Milk-V Oasis / SG2380、2025 后新板）可用 4.10+ 完整 RVV 加速 |
| 构建标志 | `cmake -DCMAKE_CXX_FLAGS="-march=rv64gcv" -DCMAKE_BUILD_TYPE=Release`；CMake 检测到 `__riscv_vector` 自动启用 RVV HAL（无需额外开关，可 `-DCPU_BASELINE=RVV` 显式指定） |
| 系统包 | Ubuntu RISC-V 23.10+ 有 `libopencv-dev`；Fedora RISC-V 有 `opencv-devel`；openSUSE Tumbleweed 端口提供 riscv64 的 OpenCV 4.10 RPM。**系统包最快但版本旧、且不一定按 RVV 1.0 标志构建** |

#### 建议（对齐本项目 build-riscv.md）

1. 目标板为 C910/C920/U74（RVV 0.7.1 或无向量）时：**RVV 不是可选项，直接按 riscv64gc 标量构建**；性能依赖标量代码 + 编译器优化（-O3）。
2. 若未来切换到 RVV 1.0 板卡：OpenCV ≥4.10 + GCC 13+/Clang 17+ + `-march=rv64gcv` 即可获得 core/imgproc 向量加速（典型内核 1.3–3× 提升，官方博客有基准）。
3. **DNN 推理在 RISC-V 上纯标量**，YOLO 系模型在 C920（2GHz）上预计比桌面 x86 慢一个数量级（数百 ms/帧），只适合低帧率或小输入（320px）场景——本项目检测线程应接受低 FPS 或做抽帧策略。
4. 交叉编译 OpenCV for riscv64 依赖 libjpeg/libpng/zlib 交叉版本，耗时长；**优先板端/系统包**（与 build-riscv.md 一致）。

### 1.5 通用构建选项建议（所有平台）

```bash
cmake -DCMAKE_BUILD_TYPE=Release \
      -DBUILD_LIST=core,imgproc,imgcodecs,videoio,dnn,highgui,features2d \
      -DBUILD_TESTS=OFF -DBUILD_PERF_TESTS=OFF -DBUILD_EXAMPLES=OFF \
      -DWITH_OPENMP=ON    # 或 -DWITH_TBB=ON（x86/ARM 推荐，DNN/图像并行）
```

- 裁剪模块可显著缩短交叉编译时间；本项目实际只需 core/imgproc/imgcodecs/videoio/dnn。
- 无头部署：不需要 highgui（GUI），可进一步 `-DBUILD_opencv_highgui=OFF`。

---

## 2. OpenCV DNN 模块：纯 CPU 实时推理评估

### 2.1 可用后端（OpenCV 4.x）

| 后端 | 说明 | CPU 实时性 |
|------|------|-----------|
| **默认 CPU（DNN_BACKEND_OPENCV）** | 自带实现，Universal Intrinsics 向量化 + 多线程（setNumThreads） | 基准，通常最慢 |
| **OpenVINO（DNN_BACKEND_OPENVINO）** | 需构建时 `-DWITH_OPENVINO=ON`；官方 Windows 包内置；Linux 需自编译或装 OpenVINO | 通常比默认 CPU 快 **2–4×**（x86 明显，ARM 视版本） |
| TFLite（DNN_BACKEND_TFLITE） | 4.4+ 可读 .tflite，需构建时集成 TFLite delegate | 读取 tflite 模型用；速度取决于模型 |
| CUDA / CANN / Vulkan(5.0) 等 | 4.x CUDA 在 contrib，需 GPU | 本项目纯 CPU 不考虑 |

> 注意：OpenCV DNN **没有 ONNX Runtime 后端**。要使用 ORT 需直接依赖 `onnxruntime`（C++/Python），两者是并列方案。本项目的 onnx 后端计划（models/README）即走 **ONNX Runtime CPU EP**，与 OpenCV DNN 二选一。

### 2.2 纯 CPU 性能量级（经验值，640 输入、现代桌面 x86，单帧推理）

| 方案 | YOLOv8n (640) | YOLOv5s (640) | 备注 |
|------|---------------|---------------|------|
| OpenCV DNN（默认 CPU） | ≈ 80–160 ms（6–12 FPS） | ≈ 120–250 ms | 官方 80.4ms 为 ONNX Runtime 基准，OpenCV DNN 通常再慢 1.3–2× |
| ONNX Runtime CPU | ≈ 50–90 ms | ≈ 70–130 ms | ultralytics 官方 "CPU ONNX 80.4ms" 即 ORT 数值 |
| OpenVINO CPU | ≈ 20–40 ms | ≈ 30–60 ms | x86 上明显最快 |
| 树莓派 5（aarch64, ORT） | ≈ 200–400 ms | ≈ 300–600 ms | 量级参考：A76 单核弱于桌面 |
| RISC-V C920（2GHz, ORT/标量） | ≈ 0.5–1.5 s（估计） | ≈ 1–2 s（估计） | DNN 无向量加速，仅适合低帧率 |

> 上述为量级估计，实际随线程数、输入分辨率、量化差异显著变化。**结论：640 输入下纯 CPU 无法在桌面以下设备稳定 30 FPS；实时策略 = 小模型（n）+ 低输入（320–416）+ 多线程（4–8 线程）+ 优先 ORT/OpenVINO。**

### 2.3 工程注意点

- **4.8.0 性能回归**：避开 4.8.0，用 ≥4.9（推荐 4.10/4.11/4.12）。
- YOLOv8 ONNX 在 OpenCV DNN 4.x 可加载，但 **NMS 后处理需手写**（4.x 无 YOLOv8 内置后处理）；ORT 下可用 ultralytics 导出时的内置 NMS（`format=onnx` 默认含 NMS 节点需 `nms=True` 选项）或自写。
- OpenVINO 后端在 RISC-V 上不可用（官方仅 x86/部分 ARM）。
- 线程数：`cv::setNumThreads(4)` 对 DNN 与 Canny 均有收益；树莓派/工控机建议 = 物理核数。

---

## 3. 轻量目标检测模型选型（ONNX）

### 3.1 官方基准对比（COCO val，输入 640）

| 模型 | 参数 | FLOPs | mAP 50-95 | CPU ONNX 推理 (ms, 桌面) | ONNX 大小 (fp32) | 适用 |
|------|------|-------|-----------|--------------------------|-------------------|------|
| **YOLOv8n** | 3.2M | 8.7G | **37.3** | **80.4**（ORT 官方值） | ≈ 12 MB | ✅ 默认推荐 |
| YOLOv5s | 7.2M | 16.5G | 37.4 | ≈ 98–130（官方 CPU b1 98ms） | ≈ 14.1 MB | ✅ 备选（v5 生态） |
| YOLOv5n | 1.9M | 4.5G | 28.0 | ≈ 73.6（官方 CPU b1） | ≈ 3.7 MB | 极弱设备 |
| YOLOv8s | 11.2M | 28.6G | 44.9 | 128.4（ORT 官方值） | ≈ 22 MB | 精度优先 |
| MobileNetSSD (ssdlite_mobilenet_v2, 300) | ≈ 4.4M | ≈ 1.5G(300px) | ≈ 22.1 | ≈ 20–40 ms（300 输入） | ≈ 19 MB (pb) | 旧生态/极低延迟 |

来源：ultralytics YOLOv8 官方表（YOLOv8n/s CPU ONNX 80.4/128.4ms、mAP 37.3/44.9）；ultralytics YOLOv5 v7.0 README（YOLOv5n/s/m 参数、FLOPs、mAP、CPU 耗时）；TF1 Model Zoo / ONNX Model Zoo（MobileNetSSD）。

### 3.2 结论与推荐

1. **默认推荐：YOLOv8n ONNX**（精度 37.3 mAP ≈ YOLOv5s，但体积/FLOPs 只有一半；官方导出链路完善）。输入建议 416 或 320 以换取实时性。
2. **备选：YOLOv5s ONNX**（14.1MB，v7.0 官方发布即带 .onnx 资产，无需自己导出；若项目偏好 YOLOv5 生态/已有工具链可选）。
3. 极弱设备（树莓派 3B、RISC-V 标量板）：**YOLOv5n ONNX**（3.7MB / 4.5 GFLOPs），精度 28.0 够用；或 YOLOv8n@320。
4. **不推荐 MobileNetSSD 作为新项目默认**：COCO mAP 仅 ≈22，远低于 YOLOv8n；300px 低分辨率在小目标场景吃亏。仅当需要极低延迟（<30ms）或必须复用 TF/Caffe 老资产时考虑。若确实用，用 Caffe 版 MobileNetSSD（VOC 20 类，72.7 mAP@VOC）注意类别集与 COCO 不同。

### 3.3 官方 / 可下载链接

| 模型 | 链接 |
|------|------|
| YOLOv8n.pt | [ultralytics/assets Releases](https://github.com/ultralytics/assets/releases)（`yolov8n.pt`）；导出 ONNX：`yolo export model=yolov8n.pt format=onnx imgsz=640` |
| YOLOv5s / YOLOv5n ONNX（官方预导出） | https://github.com/ultralytics/yolov5/releases/download/v7.0/yolov5s.onnx ；同目录 `yolov5n.onnx`（v7.0 发布资产） |
| YOLOv5 导出命令 | `python export.py --weights yolov5s.pt --include onnx`（v6.2+） |
| MobileNetSSD（Caffe，VOC） | https://github.com/chuanqi305/MobileNet-SSD （`MobileNetSSD_deploy.caffemodel` ≈ 23MB） |
| SSD-MobileNetV1 ONNX | [ONNX Model Zoo ssd-mobilenetv1](https://github.com/onnx/models/tree/main/validated/vision/object_detection_segmentation/ssd-mobilenetv1) / [HuggingFace onnxmodelzoo](https://huggingface.co/onnxmodelzoo/ssd_mobilenet_v1_10) |
| COCO 类别文件 | https://github.com/ultralytics/ultralytics/blob/main/ultralytics/cfg/datasets/coco.yaml （或下载 coco.names） |

---

## 4. 边缘检测能力确认（Canny / Sobel / Laplacian）

**结论：全部满足实时要求，边缘检测不是本项目性能瓶颈。**

| 算子 | 复杂度 | 1080p 灰图典型耗时（桌面 x86，多线程） | 640×480 典型耗时 | 说明 |
|------|--------|--------------------------------------|------------------|------|
| Canny | O(N)，含高斯 + Sobel + 双阈值 + 滞后连接 | ≈ 5–15 ms | ≈ 1–3 ms | 多线程（parallel_for）+ SIMD；**30 FPS 完全可行** |
| Sobel (3×3) | O(N) | ≈ 1–3 ms | < 1 ms | SIMD 向量化（SSE/NEON/RVV） |
| Laplacian (3×3) | O(N) | ≈ 1–3 ms | < 1 ms | 同上 |

工程注意：
- 输入用 `CV_8UC1` 灰图；RGB 输入需先 cvtColor（额外 ~1–2 ms @1080p）。
- 4K/大分辨率可先 `pyrDown` 降采样再做边缘，边缘结果按需放大（速度与质量权衡）。
- 阈值选择影响很大：Canny 低/高阈值（本项目默认配置项）建议 50/150 起步，随场景调。
- 树莓派 5（aarch64）上 1080p Canny 约 15–40 ms、640×480 约 2–5 ms，30 FPS 无压力；RISC-V 标量构建慢约 2–3×，但仍实时。

---

## 5. 结论与建议（对齐本项目）

1. **OpenCV 版本**：所有平台统一 ≥4.9，推荐 4.10/4.11/4.12（避开 4.8.0 DNN 回归）。
2. **平台构建**：
   - Windows x86_64 / Linux x86_64：官方包或发行版包即可；生产用源码编译 + OpenMP/TBB。
   - aarch64（树莓派 4/5）：板端源码编译 + `-DWITH_TBB=ON` 最佳；NEON 自动启用；wheel/apt 可快速验证。
   - riscv64：C910/C920/U74 板卡（LicheePi 4A / Pioneer / VisionFive 2）按 **riscv64gc 标量** 构建（RVV 0.7.1 或无向量，主线 RVV 1.0 不可用）；系统包优先；RVV 1.0 板卡（K1/SG2380）可用 4.10+ `-march=rv64gcv` 获得 core/imgproc 向量加速。**DNN 在 RISC-V 上无加速，接受低帧率**。
3. **推理引擎**：本项目 onnx 后端建议 **ONNX Runtime CPU EP**（比 OpenCV DNN 默认后端快 1.3–2×）；OpenCV DNN 作为零依赖备选（Windows 官方包可白嫖 OpenVINO 后端）。
4. **模型**：默认 **YOLOv8n ONNX @416**（弱设备降 320 或换 YOLOv5n）；备选 YOLOv5s ONNX；弃 MobileNetSSD（除非极低延迟/老资产）。
5. **边缘检测**：Canny 默认（带 Sobel 扩展点，符合 architecture.md），实时性无忧；建议每帧灰度图复用避免重复 cvtColor。

---

## 6. OpenCV 5 迁移要点（2026-06-08 发布，追加更新）

> 背景：OpenCV 5.0 于 2026-06-08（CVPR 同期）发布，为 2018 年以来首个大版本。本项目此前主线按 4.x 评估；本节给出 5.x 相对 4.x 的构建变化、DNN 变化、RVV/NEON/SVE 状态、旧硬件兼容性与模型/推理注意点，供升级决策参考。官方迁移指南：https://github.com/opencv/opencv/wiki/OpenCV-4-to-5-migration ；OpenCV 5 wiki：https://github.com/opencv/opencv/wiki/OpenCV-5

### 6.1 构建变化（相对 4.x）

| 项目 | 4.x | 5.x |
|------|-----|-----|
| 最低 C++ 标准 | C++11 | **C++17 必需**（官方讨论 #25039 定案；4.x 遗留 pre-C++11 兼容代码已清理，#23736） |
| 遗留 C API | 保留（部分弃用） | **移除 Legacy C API**（TechTimes 报道） |
| CMake | 要求较低 | 最低版本要求提高（建议 ≥3.20，以 5.0 官方文档为准） |
| 模块结构 | 单仓模块集 | 模块重组；**G-API 移出主仓库**（opencv#25000，迁往 opencv_contrib/独立仓）；Python 绑定与生成器重写；新增 N 维数组/标量支持 |
| 官方预编译 | x86/x64（+ARM 部分） | 转向 64 位（x64/ARM64）；32 位 x86 官方二进制不再提供，源码构建优化弱化（core GEMM SIMD 在 32 位 x86 被 gate 关闭，#29496） |
| CPU HAL | Universal Intrinsics + CPU 分派 | **HAL 重构**：引入非 CPU HAL 抽象（异构后端统一 + 动态调度，#25025；https://docs.opencv.org/5.0/main_modules/hal.html）；Universal Intrinsics 清理过时 API（#24371） |

### 6.2 DNN 模块变化 / ONNX Runtime 集成

- **新 DNN 引擎**（PR #26056，5.0 重写）：ONNX 算子覆盖从 4.x 约 22% 提升到 **约 80%**；推理性能大幅提升（中文社区实测报道 YOLOv8 CPU 推理较 PyTorch 快约 2.3×，较 4.x 默认引擎明显更快）。
- **内置 YOLO 后处理**：5.x 新引擎提供 YOLO 系内置 postprocessing 路径（samples/dnn/object_detection.cpp 含 yolo / yolonas 等选项），**不再需要像 4.x 那样手写 NMS**——对本项目检测链路是最大受益点之一。
- **可选 ONNX Runtime 集成**：PR #28444 将 ONNX Runtime 作为可选 wrapper 引入，形成「OpenCV 原生 DNN 引擎 / ONNX Runtime / OpenVINO」多引擎可选架构（DNN Engine Selection：https://docs.opencv.org/5.0/main_modules/dnn_engine_selection.html）。**若升级 5.x，可优先直接用 OpenCV DNN 引擎，不必单独引入 onnxruntime**。
- 原生 LLM/VLM 支持（GPT / Gemma / Qwen 可直接加载运行）——能力扩展，与 YOLO 检测无直接关系。
- 引擎选择 API 沿用 setPreferableBackend 体系扩展（如 face API 等加入 engine selection，#29460）。

### 6.3 RVV / NEON / SVE 在 5.x 的状态

- **RISC-V RVV**：延续 4.10 起的 **RVV 1.0** HAL，覆盖范围继续扩大（如 video 模块金字塔 LK 光流新增 RVV 路径，#29518）。**RVV 0.7.1 依旧不支持**（#22608 编译器兼容问题背景下无回退）：LicheePi 4A（C910）/ SG2042（C920）在 5.x 下仍只能 riscv64gc 标量构建，与 4.10+ 行为一致。
- **NEON（aarch64）**：基准支持不变，5.x 继续全面使用，无回归。
- **SVE（新增，ARM）**：5.x DNN 引入 **SVE（可伸缩向量扩展）优化**（fastGEMM1T + SVE 分派，#28055，富士通主导）——带 SVE 的 ARM 核 DNN GEMM 进一步提速；树莓派 A76 无 SVE，无感知。

### 6.4 旧硬件兼容性说明（5.x）

| 硬件 | 5.x 状态 | 对本项目建议 |
|------|----------|--------------|
| x86 SSE2 老 CPU（无 AVX，如早期工控机） | 标量/SSE2 可运行；官方预编译转 64 位；32 位 x86 优化被 gate（GEMM SIMD 关） | 现代工控机基本为 x64 + AVX2，无影响；老 32 位 IPC 建议停留 4.12 |
| ARMv7（32 位 ARM） | 官方二进制 64 位化；ARMv7 源码构建优先级低 | 树莓派建议 aarch64 用户态；确需 ARMv7 可用 nihui/opencv-mobile 或停留 4.x |
| aarch64 NEON（树莓派 4/5） | 完全支持，无回归 | 正常升级 |
| aarch64 + SVE | 5.x DNN GEMM 可用 SVE（仅带 SVE 的核） | 树莓派无 SVE，无感知 |
| RISC-V RVV 0.7.1（LicheePi 4A / SG2042） | **不支持**，标量构建 | 与 4.10+ 一致，无额外损失 |
| RISC-V RVV 1.0（K1 / SG2380 等） | 支持，覆盖扩大 | 可用 5.x 获取更多向量化收益 |

### 6.5 5.x 模型 / 推理注意点

1. **YOLOv8n / YOLOv5s ONNX 在 5.x 均可直接加载**（80% ONNX 算子覆盖），内置 YOLO 后处理省去手写 NMS；模型导出方式不变（yolo export / YOLOv5 v7.0 官方 onnx）。
2. 新引擎算子覆盖虽达 ~80%，**上线前仍需对本项目所用模型做逐算子验证**（动态 shape、opset 兼容性；新引擎早期版本可能仍有边缘算子缺失）。
3. 若 5.x 的 ONNX Runtime 集成稳定，本项目 onnx 后端可简化：**直接使用 OpenCV DNN 引擎，去掉单独 onnxruntime 依赖**（少一个第三方依赖）。
4. pip 侧 opencv-python 5.x 与 4.x 不能并存（同名包冲突），升级需显式指定版本；5.x Python 绑定已重写，接口以官方文档为准。
5. RISC-V 标量板上 5.x 的 DNN 依旧无向量加速，**性能预期与 4.x 相同**；DNN RVV/Winograd 加速仍在 GSoC 2026 路线中（与 4.x 同一立项）。
6. 本项目 CMake 工程当前按 4.x API 编写：5.x 有 API 清理（Legacy C API 移除、模块调整），**升级时需编译期适配**（对照迁移指南逐项排查）。

### 6.6 结论（升级与否）

- **x86 / aarch64（树莓派 4/5）**：强烈建议升级 5.x —— 新 DNN 引擎 + 内置 YOLO 后处理 + 可选 ORT 集成，检测链路显著简化且更快；Canny/Sobel 等边缘检测无回归。
- **RISC-V 标量板（C910 / C920 / U74）**：升级无额外收益也无损失（DNN 仍标量）；可保持 4.12 或随工具链一起升级。
- **老硬件（32 位 x86 / ARMv7）**：**不升级**，停留 4.12。

---
## 7. 参考链接

- OpenCV RVV HAL 官方博客：https://opencv.org/blog/introducing-hal-riscv-rvv-unleashing-the-power-of-risc-v-cpus-with-rvv-1-0/
- OpenCV RVV LMUL=2：https://github.com/opencv/opencv/pull/26318
- OpenCV RVV intrinsics 编译器兼容问题：https://github.com/opencv/opencv/issues/22608
- GSoC 2026 RISC-V DNN（Winograd）立项帖：https://forum.opencv.org/t/gsoc-2026-risc-v-optimizations-for-dnn-module-starting-with-winograd-winograd63/24238
- OpenCV 4.12 发布公告：https://opencv.org/opencv-4-12-0-is-now-available/
- OpenCV 5.0 发布（新 DNN 引擎 / RISC-V 优化）：https://www.cnx-software.com/2026/06/10/opencv-5-release-new-dnn-engine-with-enhanced-onnx-and-llm-vlm-support-intel-arm-and-risc-v-hardware-optimizations/
- OpenCV DNN 4.8 性能回归：https://github.com/opencv/opencv/issues/23911
- OpenCV DNN OpenVINO 教程（4.12）：https://docs.opencv.org/4.12.0/dc/dfe/tutorial_dnn_openvino.html
- YOLOv8 官方基准：https://docs.ultralytics.com/tasks/detect/ （YOLOv8n CPU ONNX 80.4ms / mAP 37.3）
- YOLOv5 v7.0 基准：https://github.com/ultralytics/yolov5 （YOLOv5n 1.9M/4.5G/28.0，YOLOv5s 7.2M/16.5G/37.4）
- opencv-python（官方 aarch64 wheel 支持）：https://pypi.org/project/opencv-python/
- opencv-python Windows ARM wheel CI PR：https://github.com/opencv/opencv-python/pull/1143
- openSUSE riscv64 OpenCV 4.10 RPM：http://fr2.rpmfind.net/linux/RPM/opensuse/ports/tumbleweed/riscv64/opencv-4.10.0-1.4.riscv64.html
- OpenCV 4→5 迁移指南（官方 wiki）：https://github.com/opencv/opencv/wiki/OpenCV-4-to-5-migration
- OpenCV 5 wiki：https://github.com/opencv/opencv/wiki/OpenCV-5
- OpenCV 5 DNN 引擎选择文档：https://docs.opencv.org/5.0/main_modules/dnn_engine_selection.html
- OpenCV 5 HAL 文档：https://docs.opencv.org/5.0/main_modules/hal.html
- OpenCV 5 新 DNN 引擎 PR：https://github.com/opencv/opencv/pull/26056
- OpenCV 5 ONNX Runtime 可选集成 PR：https://github.com/opencv/opencv/pull/28444
- OpenCV 5 SVE DNN GEMM 优化 PR：https://github.com/opencv/opencv/pull/28055
- OpenCV 5 RVV video 模块（LK 光流）PR：https://github.com/opencv/opencv/pull/29518
- OpenCV 5 非 CPU HAL 讨论：https://github.com/opencv/opencv/issues/25025
- OpenCV 5 G-API 移出讨论：https://github.com/opencv/opencv/issues/25000
- OpenCV 5 C++ 标准讨论：https://github.com/opencv/opencv/discussions/25039
- OpenCV 5.0 发布报道（CNX Software）：https://www.cnx-software.com/2026/06/10/opencv-5-release-new-dnn-engine-with-enhanced-onnx-and-llm-vlm-support-intel-arm-and-risc-v-hardware-optimizations/
- OpenCV 5 移除 Legacy C API / 要求 C++17（TechTimes）：https://www.techtimes.com/articles/318126/20260610/opencv-5-removes-legacy-c-api-requires-c17since-2018-first-major-computer-vision-release.htm
- OpenCV 5 ONNX 覆盖 22%→80%（byteiota）：https://byteiota.com/opencv-5-released-onnx-dnn-engine-upgrade/
- OpenCV 5 YOLO26 C++ 示例（learnopencv）：https://learnopencv.com/opencv-5-cpp-object-detection-yolo26/
