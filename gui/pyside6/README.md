# opencv_edge_vision — PySide6 桌面 GUI

本机（Windows/Linux 桌面）用的实时视觉检测界面。采集 + 推理在 **QThread** 中运行，
UI 不阻塞；参数滑块**实时生效**（无需重启）；配置自动保存、启动加载。

> Python 侧实现复用与 C++ 核心（`src/detector.cpp`）**相同的检测逻辑**
> （letterbox → blob → ONNX 推理 → 解码 → NMS → 映射回原图）与**同一模型文件**
> （`models/yolov8n.onnx` + `models/coco80.names`）。C++ 核心保持端侧无头部署路径，二者并存。

## 安装

```bash
cd gui/pyside6
pip install -r requirements.txt        # PySide6 opencv-python numpy onnxruntime
```

Python 3.9+（本机验证 3.14 / PySide6 6.11 / cv2 4.14 / onnxruntime 1.28）。

## 运行

```bash
python app.py
```

启动后自动加载 `~/.opencv_edge_vision_gui.json` 配置（首次运行使用默认值）。

## 功能

| 区域 | 功能 |
|------|------|
| 视频源 | 摄像头索引（`0`/`1`…）、本地视频文件路径、RTSP URL（`rtsp://…`，TCP + 断线自动重连） |
| 模式 | `detect` / `edge` / `both` 即时切换；边缘类型 `canny` / `sobel`；`both` 视图 `side`（并排）/ `overlay`（叠加） |
| 参数滑块 | 置信度 `conf`(0.05–0.95)、NMS `iou`(0.1–0.9)、输入尺寸 `320/416/640`、推理线程 `1–32`（0=自动）——**实时生效** |
| 模型路径 | 文件对话框选择 ONNX / 类别文件，默认指向项目 `models/` |
| FPS 曲线 | QPainter 自绘最近 N 帧折线 + 当前 FPS 数字（无额外绘图依赖） |
| 状态栏 | 分辨率 / FPS / 推理耗时 |
| 配置 | `~/.opencv_edge_vision_gui.json`：源/模式/阈值/输入尺寸/线程/模型路径，启动自动加载 |

## 播放控制

- **▶ 开始**：启动采集 + 推理线程（模型缺失/文件不存在会弹窗提示）
- **■ 停止**：停止线程；RTSP 断线自动指数退避重连（1s→16s，5 次）
- 窗口缩放自动适应画面（保持宽高比）；关闭窗口自动停止并保存配置

## 弱设备建议

- 输入尺寸选 **320**，线程数调低（如 2–4）避免过订阅；模型用 `yolov5n.onnx`（≈3.7MB，从 ModelScope 下载）可进一步降延迟
- 旧 CPU 上帧率预期：640@yolov8n 约 20 FPS 级 → 320 可提升 2–3 倍（以实机为准）

## 代码结构

```
gui/pyside6/
├── app.py          # 主窗口：控制面板 + 布局 + 配置保存
├── worker.py       # CaptureWorker(QThread)：采集+推理+边缘，信号回传
├── detector.py     # YoloDetector：与 C++ 相同的 letterbox/解码/NMS 逻辑
├── captioner.py    # 智能解说（VLM）：MiniCPM-V-4.6 + mtmd-cli，CPU 推理
├── widgets.py      # FpsChart（QPainter 自绘）+ VideoView（自适应显示）
├── requirements.txt
└── README.md
```

## 模型获取

默认模型 `models/yolov8n.onnx`（13MB）与类别文件已随仓库提供；
弱设备模型 `yolov5n.onnx` 请从国内模搭社区（ModelScope）下载后放入 `models/`：
```bash
# 示例（ModelScope CLI）：
# pip install modelscope
# modelscope download --model 'AI-ModelScope/yolov5n' --local_dir models/
```

---

## 打包为 Windows exe（PyInstaller）

```bat
cd gui\pyside6
pip install pyinstaller
pyinstaller --noconfirm --clean --onefile --windowed --name opencv_edge_vision_gui app.py
```

- 产物：`dist\opencv_edge_vision_gui.exe`（单文件，免 Python 环境）
- 首次启动自动解压到临时目录，稍慢属正常
- 模型/类别文件不打进 exe：运行时用「选择模型/类别」按钮指向项目 `models\` 下的 `yolov8n.onnx` 与 `coco80.names`（或用 `scripts/download_model.py` 获取）
- 配置保存于 `~/.opencv_edge_vision_gui.json`（首次运行自动创建）
## 视频文件导入

- **按钮导入**：控制面板「📂 导入视频文件…」→ 文件对话框选择（mp4/avi/mkv/mov/wmv/flv/webm 等）
- **拖拽导入**：直接把视频文件拖进窗口即可设为视频源
- 导入后点「▶ 开始」播放；也支持手动在「源」输入框填写文件路径或 RTSP URL
## 高级功能

- **播放列表循环**：「➕ 加入」多选视频加入列表（或一次拖入多个文件），勾选「循环播放」后播完自动切下一个、播完循环
- **📷 截图**：保存当前画面为 PNG/JPG（默认 `~/opencv_edge_vision_时间戳.png`）
- **导出 CSV**：选择保存路径后开始写入每帧检测结果（frame,class_id,label,conf,x,y,w,h），再点一次「■ 停止导出」结束
## 🧠 智能解说（VLM 内容理解）

- **定时解说**：勾选「定时解说画面内容」并设间隔（5-300 秒），自动对当前画面生成中文解说（场景/物体/活动）；「⏸ 暂停/▶ 继续」按钮可随时暂停/恢复定时解说（手动「解说当前帧」不受暂停影响）
- **手动解说**：点「💬 解说当前帧」立即解说
- **输出**：右侧解说区实时显示 + 「💾 保存解说日志」导出 txt
- 引擎：MiniCPM-V-4.6 GGUF（Q4_K_M）+ llama.cpp mtmd-cli，纯 CPU（-ngl 0），单帧约 5-20 秒
- 模型路径默认 `E:\AI-Itemes\Mage-VL\models\minicpm-v\`（可在 captioner.py 的 DEFAULT_* 常量修改）