#!/usr/bin/env bash
# 模型下载脚本（占位骨架）
# 目标：把 YOLO 权重/配置下载到 models/ 目录。
# 说明：具体模型 URL 待检测后端确定后填写（Darknet cfg/weights 或 ONNX）。
set -euo pipefail

MODELS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/models"
mkdir -p "$MODELS_DIR"

echo "fetch_models.sh: placeholder - no model URLs configured yet."
echo "Drop YOLO model files into: $MODELS_DIR"
echo "Then run: opencv_edge_vision --config config.txt (detect.model=models/...)"

# 示例（取消注释使用）：
# wget -P "$MODELS_DIR" https://example.com/yolov4.cfg
# wget -P "$MODELS_DIR" https://example.com/yolov4.weights
