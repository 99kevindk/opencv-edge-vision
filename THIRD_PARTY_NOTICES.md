# 第三方开源技术声明与致谢（Third-Party Notices & Acknowledgments）

本软件基于以下开源技术与模型构建。向所有开源社区与贡献者致敬！

## 运行时依赖（打包进发布包）

| 技术 | 用途 | 许可证 | 项目/组织 |
|------|------|--------|-----------|
| OpenCV 5.1.0 | 视觉内核：视频采集 / 图像处理 / DNN 推理（C++ 与 Python） | Apache-2.0 | [opencv/opencv](https://github.com/opencv/opencv) |
| Qt 6 / PySide6 | 桌面 GUI 框架 | LGPL-3.0 / GPL-3.0 | [qt/qtbase](https://github.com/qt/qtbase) · [Qt-for-Python/pyside-setup](https://github.com/Qt-for-Python/pyside-setup) |
| opencv-python | Python OpenCV 绑定 | MIT（绑定层）+ Apache-2.0（OpenCV） | [opencv/opencv-python](https://github.com/opencv/opencv-python) |
| numpy | 数值计算（特征解码 / NMS） | BSD-3-Clause | [numpy/numpy](https://github.com/numpy/numpy) |
| ONNX Runtime | ONNX 模型推理加速（GUI 默认后端） | MIT | [microsoft/onnxruntime](https://github.com/microsoft/onnxruntime) |
| llama.cpp | VLM 解说引擎（GGUF 推理运行时） | MIT | [ggerganov/llama.cpp](https://github.com/ggerganov/llama.cpp) |

## 模型与算法（独立许可，请注意）

| 模型 | 用途 | 许可证 | 出处 |
|------|------|--------|------|
| YOLOv8n / YOLOv5 系列 | 目标检测（COCO 80 类） | **AGPL-3.0** | [ultralytics/ultralytics](https://github.com/ultralytics/ultralytics) |
| MiniCPM-V-4.6（GGUF） | VLM 智能解说（图像/视频内容理解） | Apache-2.0 | [OpenBMB/MiniCPM-V](https://github.com/OpenBMB/MiniCPM-V) |
| COCO 类别名（coco80.names） | 检测类别映射 | CC BY 4.0（COCO 数据集标注） | [cocodataset](https://cocodataset.org) |

> 模型权重一律从国内「模搭社区 ModelScope」(modelscope.cn) 获取，
> 不使用 HuggingFace。下载与导出脚本：`scripts/download_model.py`。

## 构建 / 打包工具（开发期）

| 工具 | 用途 | 许可证 |
|------|------|--------|
| CMake | C++ 跨平台构建 | BSD-3-Clause |
| MinGW-w64 | Windows C++ 编译器工具链 | 多许可（Zlib / 公共域等） |
| PyInstaller | Python 打包 exe | GPL-2.0+（bootloader 特殊例外） |
| PyArmor | GUI 源码混淆（trial） | 商业许可（trial 版运行时有限期） |
| WiX Toolset | MSI 安装包构建 | MIT（v4） |
| ultralytics | ONNX 导出（开发期） | AGPL-3.0 |

## 平台与服务

| 平台 | 用途 | 说明 |
|------|------|------|
| ModelScope（模搭社区） | 模型权重分发 | 阿里巴巴开源模型平台 |
| GitHub | 代码托管 | 本项目源码发布地 |

## 特别致敬（Acknowledgments）

- **OpenCV 团队**：二十余年如一日的开源计算机视觉基础设施，让"万物可视觉"成为现实。
- **Qt / PySide 团队**：优雅的跨平台 UI 框架，桌面应用开发的基石。
- **Microsoft ONNX Runtime**：高性能跨平台推理引擎，CPU 边缘推理的利器。
- **ultralytics（Glenn Jocher 及团队）**：YOLO 系列目标检测的持续创新与易用生态。
- **ggerganov 与 llama.cpp 社区**：让大模型在纯 CPU 上高效运行的工程奇迹。
- **OpenBMB / ModelBest（MiniCPM 团队）**：高质量端侧多模态模型的杰出工作。
- **阿里巴巴 ModelScope 团队**：为国内开发者提供稳定、合规的模型分发平台。
- 以及所有为这些项目贡献代码、文档与测试的开发者们——**致敬！** 🙏

---
本项目发布说明：GitHub 仓库仅包含**源码**（不含编译产物/发布包/模型二进制）；
模型请按上文说明自行获取。
