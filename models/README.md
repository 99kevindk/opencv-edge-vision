# models/

模型文件存放目录（YOLO ONNX 权重等，**大文件不入库**，见根目录 .gitignore）。

## 快速开始

```bash
# 下载默认模型 YOLOv8n ONNX 到 models/
python scripts/download_model.py --model yolo8n

# 下载 YOLOv5s（官方预导出 ONNX）
python scripts/download_model.py --model yolo5s

# 全部模型
python scripts/download_model.py --model all

# 查看可用模型与下载 URL（不下载）
python scripts/download_model.py --list

# 指定输出目录 / 强制重下
python scripts/download_model.py --model yolo8n --output-dir /path/to/models --force
```

> 脚本仅依赖 Python 3 标准库（urllib），无第三方依赖，适配无外网 pip 的边缘设备。

## 模型清单与下载 URL

| 参数值 | 文件（models/ 下） | 大小 (fp32) | 参数/FLOPs | mAP 50-95 (COCO) | 官方/下载源 |
|--------|--------------------|-------------|------------|------------------|-------------|
| **yolo8n**（默认） | yolov8n.onnx | ≈ 12 MB | 3.2M / 8.7G | 37.3 | 官方不发布预导出 ONNX：脚本先尝试 [HF 镜像](https://huggingface.co/Ultralytics/YOLOv8/resolve/main/yolov8n.onnx) 与 [assets 发布](https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8n.onnx)；失败则下载官方 [yolov8n.pt](https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8n.pt) 并自动导出（需本机 ultralytics），或手动 `yolo export model=yolov8n.pt format=onnx imgsz=640`） |
| yolo5s | yolov5s.onnx | ≈ 14.1 MB | 7.2M / 16.5G | 37.4 | [yolov5 v7.0 官方预导出](https://github.com/ultralytics/yolov5/releases/download/v7.0/yolov5s.onnx)（最可靠，无需导出） |
| yolo5n | yolov5n.onnx | ≈ 3.7 MB | 1.9M / 4.5G | 28.0 | [yolov5 v7.0 官方预导出](https://github.com/ultralytics/yolov5/releases/download/v7.0/yolov5n.onnx)（弱设备首选） |

**选型建议**（详见 docs/research.md）：
- 默认 **yolo8n**：精度/速度均衡（37.3 mAP 与 YOLOv5s 相当，但体积与 FLOPs 减半）。
- 备选 **yolo5s**：偏好 YOLOv5 生态/工具链时使用。
- 弱设备（树莓派 3B、RISC-V 标量板）用 **yolo5n**，或 yolo8n 以 320 输入运行。
- MobileNetSSD（~22 mAP）精度明显落后，不推荐新项目默认，仅极低延迟/老资产场景考虑。

## 目录约定

```
models/
├── yolov8n.onnx        # YOLOv8n（默认推荐）
├── yolov5s.onnx        # YOLOv5s（备选）
├── yolov5n.onnx        # YOLOv5n（弱设备）
└── labels/
    └── coco.names      # COCO 80 类类别名（检测输出用；可从 ultralytics 仓库获取）
```

## 与检测后端的关系

- 本项目 ONNX 后端：**ONNX Runtime CPU EP**（计划）/ OpenCV DNN（零依赖备选），加载 models/ 下 ONNX 即可，详见 docs/architecture.md 与 docs/research.md。
- Darknet（.cfg/.weights）后端为后续扩展项，本目录暂不涉及。
> 说明：下载脚本默认导出 **dynamic=True** 的动态输入 ONNX，`--input-size 320/416/640` 均可直接使用；
> 若手头是固定 640 shape 的 ONNX，请勿用 320 输入（OpenCV 5 dnn 会断言崩溃）。
