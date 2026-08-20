# opencv_edge_vision 架构说明

> 阶段：接口定稿（Interfaces Frozen）—— 公共头文件与 CLI 契约已定，核心实现进行中。

## 1. 系统目标

轻量级实时视觉应用：**实时目标检测（YOLO 系）+ 边缘检测（Canny/Sobel）**，面向边缘设备，
**CPU 优先、无头（headless）优先**。

## 2. 总体架构

单进程、主循环模型，数据流为单向管线：

```
+---------------------------+
| main（参数解析框架+主循环） |
|  parse_args -> 管线组装    |
+---------------------------+
      |        |        |        |
      v        v        v        v
+--------+ +--------+ +--------+ +--------+
| config | |capture | |detector| |  edge  |
| AppConfig |Capture | |Detector| |EdgeProc|
| parse_ | |open/   | |load/   | |process |
| args   | |read    | |detect  | |        |
+--------+ +--------+ +--------+ +--------+
              |            |         |
              +-----+------+---------+
                    v
             +------------+
             |   output   |
             | FpsMeter / |
             | JSON / GUI |
             +------------+
```

**依赖方向**：main → 各模块（include/opencv_edge_vision/ 下公共头）；模块间仅 output 依赖 detector
（JSON 序列化 Detection）。OpenCV 为**硬依赖**（core/videoio/imgproc/highgui）。

## 3. 模块划分（接口定稿）

| 模块 | 公共头（include/opencv_edge_vision/） | 核心类型/类 | 职责 |
|------|--------------------------------------|-------------|------|
| config | config.h | AppConfig + parse_args + load_config_file | 配置：默认值 < 配置文件 < CLI |
| capture | capture.h | Capture（open/read/close/last_error/is_rtsp） | 视频源：文件 / RTSP / 摄像头，read 直通 cv::Mat |
| detector | detector.h | Detection + Detector（load/detect） | YOLO 系目标检测，CPU 推理；输出标注帧 annotated |
| edge | edge.h | EdgeProcessor（process） | 边缘检测：canny / sobel，返回单通道边缘图 |
| output | output.h | FpsMeter + detections_to_json + draw_fps | FPS 计量、headless JSON 输出、GUI 绘制 |
| core | version.h | kVersion* | 版本信息 |

### 关键设计决策

1. **无头优先（headless-first）**：核心管线不依赖任何 GUI。`headless=true`（默认），
   结果经 `detections_to_json` 输出到 stdout/日志；GUI 叠加显示仅为可选构建
   （`--gui` / BUILD_GUI），工控机 / 树莓派无显示器可直接部署。
2. **CPU 优先**：不依赖 CUDA/OpenCL；YOLO 用 OpenCV DNN / ONNX Runtime CPU EP。
3. **OpenCV 硬依赖 + cv::Mat 直通**：本项目目标平台（x86/ARM64/RISC-V）均以 OpenCV 为
   视觉底座；capture/detector/edge 接口直接使用 cv::Mat，避免逐帧像素拷贝与格式转换，
   保证实时性（架构上不再提供无 OpenCV 的桩编译路径）。
4. **接口务实具体类**：Capture / Detector / EdgeProcessor 为具体类而非抽象接口——
   后端可插拔通过配置实现（model 后端 darknet/onnx 由 Detector::load 内部选择），
   避免为单一实现引入无谓抽象层。
5. **CLI 契约统一在 config.h**：`parse_args` 集中解析全部参数
   （--source/--mode/--model/--classes/--conf/--iou/--input-size/--edge-type/
   --edge-view/--headless/--gui/--rtsp-transport/--config/--help），main 只做组装。
6. **模式可裁剪**：`mode` = detect | edge | both，按需加载检测器/边缘处理器。

## 4. 数据流（单帧）

```
Capture::read(frame: cv::Mat BGR)
      │
      ├─ mode∈{detect,both}:  Detector::detect(frame, annotated, &infer_ms)
      │        └─► vector<Detection>{class_id, conf, cv::Rect}  + annotated 标注帧
      ├─ mode∈{edge,both}:    EdgeProcessor::process(frame, edge_type)
      │        └─► cv::Mat 单通道边缘图
      │
      ▼
output:  headless ──► detections_to_json / 边缘统计 → stdout
         GUI     ──► imshow(annotated/overlay) + draw_fps（BUILD_GUI）
      ▼
（循环，FpsMeter 每帧 tick）
```

## 5. 配置体系

优先级：**默认值 < 配置文件（key=value，键名=CLI 长选项去 --）< 命令行参数**。

`AppConfig` 字段与 CLI 对照：

| 字段 | CLI | 默认 | 说明 |
|------|-----|------|------|
| source | -s/--source | "0" | 摄像头索引 / 文件 / RTSP URL |
| mode | -m/--mode | both | detect | edge | both |
| model_path | --model | "" | YOLO 模型路径 |
| classes_path | --classes | "" | 类别名文件 |
| conf | --conf | 0.5 | 置信度阈值 |
| iou | --iou | 0.45 | NMS IoU 阈值 |
| input_size | --input-size | 640 | 推理输入边长 |
| edge_type | --edge-type | canny | canny | sobel |
| edge_view | --edge-view | overlay | side | overlay |
| headless | --headless / --gui | true | 无头（默认）/ GUI |
| rtsp_transport | --rtsp-transport | "" | 自动 | tcp | udp |

## 6. 构建矩阵

| 目标 | 构建方式 | 依赖 |
|------|----------|------|
| x86_64 Windows | MSVC / MinGW 原生 | CMake ≥3.16 + OpenCV 4.x（必需） |
| x86_64 Linux | gcc/clang 原生 | 同上 |
| ARM64 树莓派 | 交叉编译 toolchain / 板端 | 同上（aarch64 版 OpenCV） |
| RISC-V 64 | 交叉编译 toolchain / 板端 | 同上（riscv64 版 OpenCV） |

## 7. 扩展点（Roadmap）

- [ ] detector：Darknet（YOLOv4）/ ONNX Runtime（YOLOv8）CPU 后端落地
- [ ] GUI：BUILD_GUI 构建下的窗口叠加显示（annotated/overlay + draw_fps）
- [ ] capture：RTSP 断线重连、多路源
- [ ] output：落盘 / Webhook / MJPEG 推流（保持无头）
- [ ] edge：Sobel 变体、形态学后处理
- [ ] config：热加载、JSON/YAML
- [ ] tests：config 解析单测、管线冒烟测试
