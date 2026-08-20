# 手动测试手册（Manual Testing Guide）

> 适用：opencv_edge_vision v0.1.0（OpenCV 5.x 优先，4.x 降级兼容）
> 目的：在真实环境由人工验证 GUI 可视化、摄像头/RTSP 实时、弱设备配置等自动化难以覆盖的场景。
> 每条含「操作 / 预期结果 / 勾选」三要素；测试前请先完成构建与模型下载（见 README 快速开始）。

---

## 0. 准备

- [ ] 构建成功（各平台见 docs/build-*.md），可执行文件路径记为 `<BIN>`
- [ ] 模型就位：`python scripts/download_model.py --model yolo8n`（ModelScope 下载 + 导出 ONNX）
- [ ] 测试视频就位：`tests/media/bus.avi`（含 person/bus 街景）、`sample.avi`（合成图形）
- [ ] Windows 需把 OpenCV DLL 目录加入 PATH（如 `set PATH=<opencv-install>\x64\mingw\bin;%PATH%`）

---

## 1. 基础冒烟

| # | 操作 | 预期结果 | ✅ |
|---|------|----------|----|
| 1.1 | `<BIN> --help` | 打印全部选项（source/mode/model/classes/conf/iou/input-size/threads/edge-type/edge-view/headless/gui/max-frames/config） | ☐ |
| 1.2 | 无参数直接运行（默认 source=0 摄像头） | 无摄像头时报 `[capture] failed to open` + exit 1；有摄像头则进入实时循环 | ☐ |

## 2. 边缘检测（文件 + 可视化）

| # | 操作 | 预期结果 | ✅ |
|---|------|----------|----|
| 2.1 | `<BIN> --source tests/media/sample.avi --mode edge --headless --max-frames 30` | stdout 每帧一行 JSON：`{"frame":N,"fps":...,"edge_type":"canny","edge_pixels":...}`，FPS 很高（>200） | ☐ |
| 2.2 | `<BIN> --source tests/media/sample.avi --mode edge --edge-type sobel --headless --max-frames 10` | edge_type=sobel，像素数合理（非 0） | ☐ |
| 2.3 | **GUI**：`<BIN> --source tests/media/sample.avi --mode edge --gui` | 弹出窗口：左侧原图/右侧或叠加边缘图；按 `q` 或 `ESC` 退出 | ☐ |
| 2.4 | **GUI overlay**：`... --edge-view overlay --gui` | 边缘以半透明方式叠加在原图上 | ☐ |

## 3. 目标检测（文件 + 可视化）

| # | 操作 | 预期结果 | ✅ |
|---|------|----------|----|
| 3.1 | `<BIN> --source tests/media/bus.avi --mode detect --model models/yolov8n.onnx --classes models/coco80.names --conf 0.3 --headless --max-frames 10` | JSON 检出 `class_id=0`(person)×4、`class_id=5`(bus)，conf 0.8+；坐标在 0..原图宽高内 | ☐ |
| 3.2 | **GUI**：`... --mode detect --gui`（去掉 --headless） | 窗口显示绿色框 + 标签（person 0.89 等），框贴合人物/巴士 | ☐ |
| 3.3 | **320 弱设备**：`... --input-size 320 --headless --max-frames 10` | 帧率约为 640 的 2 倍；仍能检出人/车（置信度略降） | ☐ |
| 3.4 | **线程**：`... --threads 2` | 正常运行，`[detector] dnn threads = 2` 提示 | ☐ |
| 3.5 | **阈值**：`--conf 0.9` vs `--conf 0.2` | 高阈值检出更少目标，低阈值更多 | ☐ |

## 4. both 模式（检测 + 边缘同时）

| # | 操作 | 预期结果 | ✅ |
|---|------|----------|----|
| 4.1 | `<BIN> --source tests/media/bus.avi --mode both --model ... --classes ... --conf 0.3 --headless --max-frames 10` | JSON 同时含 `detections` 与 `edge_pixels` | ☐ |
| 4.2 | **GUI**：`... --mode both --gui` | 窗口同时显示检测框与边缘图 | ☐ |

## 5. 摄像头实时（USB/内建）

| # | 操作 | 预期结果 | ✅ |
|---|------|----------|----|
| 5.1 | `<BIN> --source 0 --mode edge --gui` | 弹出窗口实时显示摄像头画面边缘，按 q 退出 | ☐ |
| 5.2 | `<BIN> --source 0 --mode detect --model ... --classes ... --conf 0.3 --gui` | 对镜头前物体实时画框（人/手机/杯子等 COCO 类） | ☐ |
| 5.3 | 多摄像头：`--source 1` | 使用第二路摄像头（如存在） | ☐ |

## 6. RTSP（可选，有网络摄像头/推流源时）

| # | 操作 | 预期结果 | ✅ |
|---|------|----------|----|
| 6.1 | `<BIN> --source rtsp://<ip>:<port>/<path> --mode detect --model ... --classes ... --headless` | JSON 持续输出，RTSP 断线后自动重连（指数退避，最多 5 次） | ☐ |
| 6.2 | `--rtsp-transport tcp` | 强制 TCP 传输 | ☐ |

## 7. 配置文件

| # | 操作 | 预期结果 | ✅ |
|---|------|----------|----|
| 7.1 | 编辑 `tests/config_test.txt` 后 `<BIN> -c tests/config_test.txt` | 按文件配置运行（source/mode/model_path/classes_path/conf/input_size/max_frames） | ☐ |
| 7.2 | `<BIN> -c tests/config_test.txt --conf 0.1` | CLI 覆盖文件中的 conf（CLI 优先级最高） | ☐ |

## 8. 错误路径（负向测试）

| # | 操作 | 预期结果 | ✅ |
|---|------|----------|----|
| 8.1 | `--model 不存在.onnx` | `[detector] model file not found` + Hint + exit 1 | ☐ |
| 8.2 | `--classes 不存在.txt` | `[detector] classes file not found` + exit 1 | ☐ |
| 8.3 | `--source 不存在.avi` | `[capture] failed to open video source` + exit 1 | ☐ |
| 8.4 | `--mode bogus` | `[config] invalid --mode 'bogus' (expected detect|edge|both)` + exit 1 | ☐ |
| 8.5 | `--conf 1.5` | 校验失败提示 + exit 1 | ☐ |
| 8.6 | `--source 0 --mode detect`（缺模型） | `[detector] model path is empty` + exit 1 | ☐ |

## 9. 平台专项（如当前不在目标平台，标注待测）

| # | 平台 | 专项 | ✅ |
|---|------|------|----|
| 9.1 | Windows | 摄像头(5.x)、GUI(2.x)、MinGW/MSVC 两构建 | ☐ |
| 9.2 | Linux x86 | `apt install libopencv-dev`、无头运行、systemd（deploy-notes） | ☐ |
| 9.3 | 树莓派 ARM64 | 板端编译（NEON/TBB）、摄像头 CSI/USB | ☐ |
| 9.4 | RISC-V | 交叉编译 rv64gc/rv64gcv、板端运行（见 build-riscv.md） | ☐ |

---

## 测试记录表

| 日期 | 平台/OS | OpenCV 版本 | 测试人 | 通过/失败 | 备注（失败项与现象） |
|------|---------|-------------|--------|-----------|----------------------|
|      |         |             |        |           |                      |
|      |         |             |        |           |                      |

> 完成手动测试后，将结果（含失败项现象）回填此处，或告知 AI 助手代记入 verification.md。
