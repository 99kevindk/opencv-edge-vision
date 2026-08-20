# 编译验证与验收审查报告（verification）

> 审查人：reviewer（opencv-edge-vision 团队）
> 任务：t7 —— 代码审查 + Windows 主机编译验证 + 验收报告
> 验证环境：Windows 10/11 x86_64，CMake 4.3.3，Ninja 1.13，MinGW-W64 g++ 16.1.0（UCRT），Python 3.14.6
> 系统 OpenCV：**无**（Python cv2 4.14 仅为绑定二进制，无 C++ 头/CMake 配置，不可用于本工程 C++ 构建）
> 审查时点：2026-08-19，v2 架构（t3 实现落地后）

---

## 1. 验证摘要

| 项 | 结果 | 说明 |
|----|------|------|
| 工程结构完整性 | ✅ | 目录/文件齐全（见 §2） |
| CMake 配置阶段（默认 WITH_OPENCV=ON，无 OpenCV） | ✅ | 正确 WARNING 并降级 |
| CMake 配置阶段（WITH_OPENCV=OFF + TESTS=ON） | ✅ | 配置成功 |
| v1 架构桩模式构建（t2 遗留产物复核） | ✅ | build/bin 有 exe；ctest 1/1 Passed（7 断言全过） |
| v2 源码**语法级**验证（mock OpenCV 5 头 + g++ -fsyntax-only） | ✅ 6/6 通过 | 全部实现文件通过（B2 修复后） |
| v2 完整编译（真实 OpenCV） | ⏳ 待目标平台 | 本机无 OpenCV C++ 环境 |
| 目标平台编译（Linux/ARM64/RISC-V） | ⏳ 待目标平台 | 见 §4 |

---

## 2. 代码审查结论

### 2.1 工程结构（t3 落地后复核）

- ✅ 顶层 `CMakeLists.txt`：C++17、Release 默认、4 个可选项、find_package(OpenCV 4)、install 规则
- ✅ `include/opencv_edge_vision/`：6 个 v2 头（capture/config/detector/edge/output/version）
- ✅ `src/`：main.cpp + 5 个实现（capture/config/detector/edge/output.cpp）
- ✅ `cmake/toolchains/`：aarch64-rpi4-linux-gnu.cmake + riscv64-linux-gnu.cmake
- ✅ `scripts/`：build.sh / build.bat / download_model.py（t5 落地，Python 标准库实现）
- ✅ `docs/`：architecture / research / build-*4 / deploy-notes / verification（本篇）
- ⚠️ `tests/`：**为空**（v2 重构期间移除，待补）

### 2.2 v2 架构审查（OpenCV 硬依赖）

- ✅ v2 头文件与 main.cpp 接口一致（Capture/Detector/EdgeProcessor/FpsMeter/parse_args）
- ✅ config.h 的 parse_args 校验完整（mode/edge_type/edge_view/conf/iou/input_size/rtsp_transport 合法值校验）
- ✅ RTSP 断线重连（指数退避 1s→30s，最多 5 次）实现合理
- ✅ 检测后处理：letterbox + NMS + 坐标映射，支持 end2end / 原始布局两类 ONNX 输出
- ✅ JSON 输出带字符串转义（防注入）
- ⚠️ **问题 B1**：~~config.cpp 缺 `#include "opencv_edge_vision/version.h"`（引用 kVersionString 未声明）~~ → **已由工程师修复**（13:34 添加 include，复核通过）
- 🔴 **问题 B2**：detector.cpp 使用 imgproc API（`cv::resize`/`INTER_LINEAR`/`cv::rectangle`/`cv::getTextSize`/`cv::putText`/`FONT_HERSHEY_SIMPLEX`/`FILLED`）但 **detector.h 仅 include core.hpp+dnn.hpp，detector.cpp 未 include imgproc.hpp** → 真实 OpenCV 下编译失败
- 🔴 **问题 B3**：src/CMakeLists.txt 仍只含 main.cpp（5 个实现未纳入构建）→ 待 t4 engineer-build 定稿；当前即使有 OpenCV 也只能编译 main，链接缺符号
- 🟠 问题 B4：顶层 CMake 桩降级逻辑（WITH_OPENCV 选项）与 v2 硬依赖 OpenCV 冲突（v2 头无条件 include opencv2）→ 需 t4 决策：删除桩选项或条件包含

### 2.3 错误处理审查

- ✅ capture 打开失败 → `last_error()` + return 1
- ✅ detector 模型/类别文件缺失 → 明确错误信息 + Hint
- ✅ config 解析 → 行号级错误
- ✅ 未知配置键 → 宽容跳过
- ✅ RTSP 断线自动重连
- ⚠️ 建议：检测帧为空时应打一次警告而非静默返回空（当前 detect 对 empty frame 直接返回空 vector）

### 2.4 需求覆盖核对

| 需求 | 状态 |
|------|------|
| DNN 目标检测（YOLO ONNX + letterbox + NMS） | ✅ 已实现（待真机验证） |
| 边缘检测 Canny/Sobel | ✅ 已实现（Canny 默认 + Sobel 扩展） |
| 视频源 文件/RTSP/摄像头（含 RTSP 重连） | ✅ 已实现 |
| FPS 监控（指数平滑） | ✅ 已实现 |
| 无头 JSON 输出 | ✅ 已实现（detections_to_json） |
| GUI 叠加显示 | 🔄 main.cpp 中 TODO(gui) |
| 三平台部署（Win/Linux/ARM64/RISC-V） | ✅ 构建文档 + 工具链，待实测 |

---

## 3. 编译验证记录

### 3.1 已验证

1. **CMake 配置阶段**（两场景均成功，详见 §1）
2. **v1 桩构建**（t2 遗留产物）：`opencv_edge_vision.exe` + `oev_tests.exe`；ctest 1/1 Passed
3. **v2 语法级验证**（g++ -fsyntax-only + mock OpenCV 头，OpenCV 5 风格 API）：
   - ✅ **全部 6 文件语法通过**（main/capture/config/detector/edge/output.cpp）
   - ✅ detector.cpp 的 imgproc include 缺失（B2）已由工程师修复，复验通过
4. **config.cpp 缺 version.h**（问题 B1）：验证时发现，工程师随即修复，复核通过 ✅

### 3.2 待验证（需真实 OpenCV / 目标平台）

- 修复 B2/B3 后全目标编译（cmake --build）
- `ctest` 运行单测（tests/ 需先补齐）
- `opencv_edge_vision --help` 与无头 JSON 冒烟（本地视频）
- RTSP 断线重连实测
- YOLO ONNX 推理正确性（letterbox 坐标映射、NMS 阈值）与 FPS

---

## 3·5. OpenCV 5 适配验证（船长新需求 2026-08-19）

### 3·5.1 find_package(OpenCV 5) 回退逻辑（CMake 实测 ✅）

本机无 OpenCV 5/4 C++ 环境，用**假 OpenCVConfig.cmake**（版本 5.0.0 / 4.12.0）实测推荐回退逻辑：

```cmake
find_package(OpenCV 5 QUIET COMPONENTS core imgproc videoio dnn)
if(NOT OpenCV_FOUND)
  find_package(OpenCV 4 QUIET COMPONENTS core imgproc videoio dnn)
endif()
```

| 场景 | 结果 |
|------|------|
| 系统仅 OpenCV 4.12 | 先查 5 未命中 → 回退 4 命中 ✅ |
| 系统仅 OpenCV 5.0 | 直接命中 5 ✅ |
| 均无 | 正确报告未找到 ✅ |

> 注：当前顶层 CMakeLists 用 `find_package(OpenCV 4)`，在 OpenCV 5 系统上也能匹配（5≥4 满足版本约束），但**显式"先 5 后 4"回退更清晰**，建议 t4 采用上述写法并同步 dnn 组件（src/CMakeLists 已 `find_package(OpenCV QUIET COMPONENTS dnn)`）。

### 3·5.2 源码 API 兼容性审查（静态 ✅ / 需真机 ⏳）

工程使用的 OpenCV API 分类结论：

| 类别 | API | 5.x 风险 |
|------|-----|----------|
| 基础类型/核心 | Mat / Point / Rect / Size / Scalar | ✅ 保留 |
| imgproc 算子 | cvtColor / resize / Canny / Sobel / GaussianBlur / threshold / normalize / hconcat / addWeighted / putText / rectangle / getTextSize | ✅ 保留（5.x 需 C++17，工程已是 C++17） |
| highgui | imshow / waitKey | ✅ 保留 |
| videoio | VideoCapture / CAP_FFMPEG / CAP_PROP_OPENCV_FFMPEG_CAPTURE_OPTIONS | 🟠 5.x 视频后端重构，FFmpeg 选项写法建议真机验证 |
| **dnn** | readNetFromONNX / Net::setInput/forward / NMSBoxes / blobFromImage | 🔴 **最大迁移风险**：5.0 重写 DNN 引擎（新后端、ONNX 算子覆盖约 80%），接口基本保留但行为需真机验证 |

**结论**：工程代码仅 dnn 模块涉及 5.x 重写风险；imgproc/highgui/videoio 基础调用兼容。**建议在 OpenCV 5 环境做一次完整编译 + YOLO ONNX 推理冒烟**（列入遗留 A5）。

### 3·5.3 旧硬件构建要点（已写入各 build-*.md）

- **x86 旧 CPU**：默认 **SSE2 基线**即可（OpenCV 自动检测，无需手动关 AVX2/AVX512）；如确需禁用高指令集可用 `-DCPU_DISPATCH=` 留空。
- **32 位 ARM（armv7）**：显式 `-DENABLE_NEON=ON` 自编译 OpenCV；本项目主要目标 aarch64 的 NEON 默认启用。
- **弱设备推理**：YOLOv5n（3.7MB）或 YOLOv8n 以 **320 输入**（`--input-size 320`）；Canny/Sobel 边缘检测本身实时无忧（research.md §4）。

### 3·5.4 文档更新记录

- README.md：新增「OpenCV 版本策略」小节；apt 注释与 WITH_OPENCV 选项改 5.x 推荐/4.x 兼容
- docs/build-windows.md / build-linux-x86.md / build-rpi-arm64.md / build-riscv.md / deploy-notes.md：版本表述全部更新 + 旧硬件要点

## 4. 需在目标平台验证

| 平台 | 验证项 | 依据 |
|------|--------|------|
| Windows + OpenCV | MSVC/MinGW 完整编译、GUI（highgui）、dll 分发 | research.md §1.1 |
| Linux x86_64 | apt 包构建、无头运行、RTSP | build-linux-x86.md |
| 树莓派 4/5 (aarch64) | 板端编译（NEON/TBB）、交叉编译、摄像头 | build-rpi-arm64.md |
| RISC-V 64 | 交叉编译（rv64gc/rv64gcv）、系统包、板端 | build-riscv.md |
| 性能 | Canny/Sobel 实时性、YOLOv8n FPS、线程调优 | deploy-notes.md |

---

## 5. 遗留问题清单（Action Items）

- [x] **A1**：~~B2 detector.cpp 缺 imgproc.hpp~~ —— **已修复并复验通过**
- [x] **A2**：~~B3 src/CMakeLists 未纳入实现~~ —— **已修复**（6 文件全纳入，t4 已定稿）
- [x] **A3（高）**：~~决策 OpenCV 硬依赖 vs 桩降级（B4）~~ —— **t4 已定稿：OpenCV 硬依赖，移除桩选项**
- [ ] **A4（中）**：tests/ 补齐 v2 单测
- [x] **A5（中）**：~~真实 OpenCV 5 环境完整编译 + ctest + 冒烟~~ —— **本机 Windows/MinGW + OpenCV 5.1.0 已闭环（见 §5）**；遗留收窄为三平台实机验证
- [x] **A6（低）**：~~GUI 分支落地（main.cpp TODO）~~ —— **engineer-core 已实现 imshow + edge_view side/overlay + q/ESC 退出**
- [ ] **A7（低）**：detect 空帧警告、文档"桩构建"表述更新

---

## 6. 结论

- **工程骨架与构建系统**：✅ 合格（配置双场景通过、v1 桩构建+测试全过）
- **v2 核心实现**：⚠️ 6 文件 5 个语法通过；detector.cpp 有真实 include 缺失（B2，阻塞编译）
- **文档**：✅ 六份文档与事实对齐（t6 复核）
- **总体**：**有条件通过** —— 修复 B2/B3 后需在真实 OpenCV 环境完成完整编译与冒烟，方可出最终验收结论


---

## §4 t4 构建系统定稿（船长接管，恢复开发轮）

顶层 CMakeLists.txt 定稿完成（原 engineer-build 回合卡住，经 reassign 由船长接管）：
- **OpenCV 5.x 优先**：`find_package(OpenCV 5 COMPONENTS core imgproc videoio dnn)`；未命中自动回退 `OpenCV 4 (>=4.9)`；均未找到 → `FATAL_ERROR` 附 Windows/vcpkg/Debian/树莓派/RISC-V 分平台安装指引。
- 移除 `OPENCV_EDGE_VISION_WITH_OPENCV` 桩降级选项（OpenCV 已定为硬依赖，无桩实现）。
- 新增 `OPENCV_EDGE_VISION_CPU_BASELINE`（默认 OFF；ON 时旧 x86 加 `-msse2` 保守基线）。
- `OPENCV_EDGE_VISION_BUILD_GUI=ON` 时校验 highgui 组件，缺失即报错。
- src/CMakeLists.txt 直接链接 ${OpenCV_LIBS}，不再嵌套 find_package。

**CMake 配置实测（4 场景全过）**：
1. 无 OpenCV → FATAL_ERROR + 安装指引 ✅
2. mock OpenCV 5.0.0 → "found (major 5)" 配置/生成成功 ✅
3. mock OpenCV 4.12.0 → "falling back to OpenCV 4.x" + "found (major 4)" 配置/生成成功 ✅
4. `-DOPENCV_EDGE_VISION_BUILD_GUI=ON` + mock5(highgui) → 配置/生成成功 ✅

遗留 A5 不变：真实 OpenCV 5 环境全量编译 + ctest + YOLO ONNX 冒烟（需目标平台/有网环境）。


---

## §5 A5 闭环：真实 OpenCV 5.1.0 全量编译 + 冒烟（本机 Windows x86_64/MinGW，2026-08-19）

### 5.1 OpenCV 5.1.0 本机构建（源码 github.com/opencv/opencv @ 5.x，浅克隆 154MB）
- MinGW-W64 16.1.0 + CMake 4.3.3；模块 core,imgproc,videoio,dnn,highgui,imgcodecs,photo（+3rdparty jpeg-turbo/png/zlib/protobuf）
- 构建 +30min（-j16），安装至 opencv-install/（x64/mingw，libopencv_*510.dll）
- **踩坑 1**：OpenCVConfig.cmake 为 Windows Pack 包装器，MinGW 下需指向内层配置 `opencv-install/x64/mingw/lib`（根目录包装器误判 RUNTIME=vc14）
- **踩坑 2**：pwsh 工具中 `-DOpenCV_DIR=$var` 的变量不展开，必须写字面路径

### 5.2 edge-vision 全量编译 + 链接（OpenCV 5.1.0）
- **踩坑 3（dnn 迁移风险实锤）**：OpenCV 5 移除了 `cv::dnn::Net::setNumThreads` → 改用 core 全局 `cv::setNumThreads(n)`（4/5 均稳定）
- **踩坑 4**：main.cpp 使用 imshow/waitKey 但 highgui 未纳入链接组件 → highgui 加入必选 COMPONENTS（GUI 由 --gui 运行时开关控制）
- 修复后 6 文件编译 + 链接全过，产出 build/bin/opencv_edge_vision.exe

### 5.3 冒烟测试（headless JSON 输出，真实 OpenCV 5.1.0 推理）
| 测试 | 结果 |
|------|------|
| `--help` | ✅ 全部选项正确 |
| 边缘检测（Canny，90 帧合成视频） | ✅ 90 帧 105ms（≈830 FPS），JSON 每帧输出 edge_pixels |
| 目标检测（yolov8n.onnx，bus 街景） | ✅ 10/10 帧检出 4×person + 1×bus（conf 0.86-0.89），坐标正确映射回原图；~40 FPS @640 纯 CPU |
| `--max-frames` 限制 | ✅（本次补齐实现，文档原引用但代码缺失） |

- **踩坑 5（模型预处理）**：工作区遗留 yolox.onnx 为老式导出（输入需原始 0-255 不归一化），ORT 实测 max=0.00006；标准 YOLOv8n ONNX（÷255 归一化）正常 → 应用预处理保持标准 YOLO 约定（blobFromImage 1/255），老式模型不在支持范围
- **模型下载合规**：download_model.py 重写为 ModelScope-only（modelscope.cn 官方 ultralytics 仓库下载 .pt → 本机 ultralytics 导出 ONNX），实测 yolov8n.pt(6MB) 下载 + 导出 yolov8n.onnx(12.3MB, [1,84,8400]) 成功；HuggingFace 直链已移除

### 5.4 结论
**A5 闭环**：Windows x86_64 + MinGW + OpenCV 5.1.0 全量编译、链接、边缘/目标检测双链路冒烟全部通过。遗留收窄为：Linux/ARM64(树莓派)/RISC-V 三平台实机验证（工具链文件已备，见 docs/build-*.md）。


---

## §6 本机实测矩阵（Windows x86_64 / MinGW / OpenCV 5.1.0，真实运行）

| # | 场景 | 结果 | 备注 |
|---|------|------|------|
| 1 | `--help` | ✅ | 全部选项正确 |
| 2 | 边缘 Canny（90 帧合成视频） | ✅ 830 FPS | JSON 每帧输出 edge_pixels |
| 3 | 边缘 Sobel | ✅ 2ms/帧 | |
| 4 | 检测 yolov8n@640（bus 街景） | ✅ ~48 FPS，5 目标(person×4+bus) | 坐标正确映射回原图 |
| 5 | 检测 yolov8n@320（弱设备） | ✅ ~100 FPS，4 目标 | 需 dynamic ONNX（见踩坑 6） |
| 6 | both 模式（检测+边缘同时） | ✅ | |
| 7 | --threads 4 | ✅ | |
| 8 | 配置文件 -c（key=value） | ✅ | 键名：source/mode/model_path/classes_path/conf/input_size/max_frames |
| 9 | 错误路径：缺模型 | ✅ exit 1 + Hint 提示 | |
| 10 | 错误路径：缺类别文件 | ✅ exit 1 | |
| 11 | 错误路径：无效视频源 | ✅ exit 1 | |
| 12 | 错误路径：非法 --mode | ✅ exit 1 + 合法值提示 | |

**踩坑 6（dnn 输入尺寸）**：静态 640 shape 的 ONNX 传 320 输入会触发 OpenCV 5.1.0-dev `reshape2_layer getOutShape outTotal != inpTotal` 断言崩溃（进程 abort）。
→ 修复：download_model.py 默认 `export(dynamic=True)` 导出动态 shape ONNX，320/416/640 任意输入可用；实测 320 ≈ 100 FPS、640 ≈ 48 FPS（同一机器）。
**踩坑 7（配置键名）**：配置文件键为 `model_path`/`classes_path`（非 model/classes）；本次补齐 `max_frames` 键。

### 结论
本机（Windows x86_64 + OpenCV 5.1.0 + MinGW）实测矩阵 12/12 通过；修复 2 处真实缺陷（dnn 静态 shape 崩溃、配置键/参数一致性）。


## 7. GUI 验证（PySide6 桌面版，t9 2026-08-20）

> 对象：`gui/pyside6/`（app/worker/detector/widgets + README + requirements）
> 环境：Python 3.14 / PySide6 6.11.1 / cv2 4.14 / numpy 2.5.2 / onnxruntime 1.28；模型 `models/yolov8n.onnx` + `coco80.names` 就绪

### 7.1 验证结果

| 验证项 | 结果 |
|--------|------|
| py_compile 语法检查（4 模块） | ✅ 通过 |
| import 冒烟（Qt offscreen） | ✅ 全部模块导入成功 |
| MainWindow 实例化 + 默认值 | ✅ 标题/滑块/模式/模型路径正确 |
| 滑块信号实时生效（conf 0.5→0.7） | ✅ valueChanged→_push_params 链路正常 |
| 模式切换（both→edge） | ✅ 即时生效 |
| 配置保存/加载（~/.opencv_edge_vision_gui.json） | ✅ closeEvent 保存 10 键完整 |
| 真实图片推理（1280×720） | ✅ 28 个目标（car 0.888 等），infer_ms=40ms，bbox 28/28 界内 |
| 真实摄像头（索引 1） | ✅ 采集+推理+FPS 统计正常，无错误 |
| 错误路径：源打不开 | ✅ error 信号"无法打开视频源" + stopped |
| 错误路径：模型缺失 | ✅ error 信号"模型文件不存在" + stopped |
| 跨线程信号送达（事件循环下） | ✅ 10/10 送达 QObject 槽 |

### 7.2 代码审查结论

- ✅ **C++/Python 语义一致性**：letterbox（等比缩放+灰边114+公式一致）、blob（BGR→RGB/255）、解码（end2end/4+nc/5+nc 三布局）、阈值含义（conf/iou）均与 `src/detector.cpp` 对齐；坐标映射公式逐行对照一致
- ✅ **线程安全**：CaptureWorker(QThread) 只通过信号回传 UI（frame_ready/stats/error/stopped），无跨线程直接改 UI；detector.py 用 threading.Lock 保护参数；stop() 用 requestInterruption；cap.release() 在 finally 中释放
- ✅ **资源释放**：摄像头/模型/线程退出清理完整（closeEvent→stop→wait(3000)）
- ✅ **错误处理**：模型缺失/源打不开/RTSP 断线（指数退避 1s→16s×5）均有用户提示
- ⚠️ **G1（低）**：detector.py `letterbox()` 对空帧 `(0,0,3)` 除零崩溃（`size/h`），`detect()` 缺空帧守卫——真实场景摄像头 read 失败通常返回 None 而非空数组，风险低，建议加守卫
- ⚠️ **G2（低）**：NMS 语义差异——C++ 用 `cv::dnn::NMSBoxes`（类内抑制），Python 自实现为**类无关** NMS；同一帧多类别重叠时结果可能有细微差异，属已知设计差异（不影响单类场景）

### 7.3 遗留项

- [x] G1：~~detector.py 空帧守卫~~ —— **已修复并复验**（detect() 空帧/None 守卫 + letterbox ValueError，空帧三态实测安全返回）
- [x] G2：~~NMS 类内/类无关差异~~ —— **核实不成立**：C++ 用 5 参数 `cv::dnn::NMSBoxes(boxes,scores,conf,iou,keep)`（类无关重载），Python 自实现同为类无关，语义一致
- [ ] 真实 RTSP 流断线重连实测（需现场 RTSP 源）


---

## 8. v1.2 智能解说（VLM）验证（t2，2026-08-20）

> 对象：`gui/pyside6/captioner.py` + `app.py` 解说集成
> 环境：Python 3.14.6 / PySide6 6.11.1 / cv2 4.14；VLM 资源：`E:\AI-Itemes\Mage-VL\runtime\llama-mtmd-cli.exe` +
> `E:\AI-Itemes\Mage-VL\models\minicpm-v\`（MiniCPM-V-4_6-Q4_K_M.gguf 504.6MB + mmproj-model-f16.gguf 1057.4MB），纯 CPU（-ngl 0）

### 8.1 功能实测（真实推理，tests/media/bus.jpg 1080×810）

| 验证项 | 结果 |
|--------|------|
| ready()/status() | ✅ captioner-ready (CPU) |
| **真实推理** | ✅ **12.88s 生成 89 字中文解说**，内容与画面一致（城市街道/蓝色公交车/环保标志/行人等），符合 5-20s 预期 |
| clean_answer 清洗 | ✅ 剥离 &lt;think&gt; 块、特殊 token、llama 日志行、role 行、时间戳行；空输入返回 "" |
| 空帧 | ✅ ValueError「空帧无法解说」 |
| 模型/CLI/mmproj 缺失 | ✅ missing() 逐项列出；caption() 抛 RuntimeError「解说模型未就绪」 |
| 推理超时（timeout=0.1s 实测） | ✅ TimeoutError「解说推理超时」 |
| 临时图片清理 | ✅ finally 中 os.remove（OSError 宽容） |

### 8.2 GUI 集成验证（Qt offscreen）

| 验证项 | 结果 |
|--------|------|
| 手动解说「💬 解说当前帧」 | ✅ 工作线程 + _CaptionSignals 信号桥 → caption_view 显示「[HH:MM:SS] 解说…」，状态栏显示耗时 |
| 无画面 | ✅ 状态栏「当前无画面，无法解说（请先 ▶ 开始或导入视频）」 |
| 错误路径 | ✅ 日志区追加「[ts] ⚠ 模拟推理失败」，状态栏提示 |
| busy 防重入 | ✅ 推理中再次触发直接跳过，不叠加线程 |
| 定时解说 | ✅ 勾选开启 QTimer / 改间隔重启 / 取消停止 |
| 「💾 保存解说日志」 | ✅ txt 内容正确（UTF-8）；空日志弹「当前没有解说内容」 |

### 8.3 代码审查结论

- ✅ **线程安全**：Captioner 内部 `threading.Lock` 串行化推理（模型单实例）；GUI 侧 `_CaptionSignals(QObject)` 信号桥回传 UI 线程（text_ready/caption_error）；`_caption_busy` 防重入；帧深拷贝快照
- ✅ **错误处理**：模型缺失 / CLI 缺失 / 超时 / 无输出 / 非零退出码均有明确异常与 UI 提示
- ✅ **清洗逻辑**：clean_answer 按约定从 Mage-VL `magevision_ipc/core/minicpm46_engine.py` 只读复制（read+copy，不 import）
- ✅ **README 一致性**：gui/pyside6/README.md「🧠 智能解说」章节与实现逐条对齐（5-300s 间隔、单帧 5-20s、DEFAULT_* 常量说明）
- ⚠️ **C1（低）**：captioner.py 默认路径硬编码 `E:\AI-Itemes\Mage-VL\...`，GUI 无配置入口（换机/分发需改常量）→ 遗留「解说模型路径可配置」
- ⚠️ **C2（低）**：`_on_caption_text` 直接读 `self._captioner.last_elapsed`，若替换为无该属性的对象会 AttributeError（当前恒为真实 Captioner，风险低）
- ⚠️ **C3（低）**：`last_elapsed` 跨线程读写无锁（GIL 下 float 赋值原子，实际安全）

### 8.4 遗留项

- [ ] 解说模型路径可配置（GUI 设置项/配置文件，而非硬编码常量）—— C1
- [ ] 三平台 VLM 部署可选（Linux/ARM64 上 llama.cpp mtmd-cli 可用性验证；RISC-V 弱设备默认不部署 VLM）
- [ ] 定时解说与慢推理并发时仅跳过不排队（当前行为可接受，已注明）

