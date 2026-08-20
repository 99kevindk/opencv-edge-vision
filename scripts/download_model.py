#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
opencv_edge_vision 模型下载脚本（t5，ModelScope 合规版）

从国内「模搭社区 ModelScope」(modelscope.cn) 下载官方权重（.pt），
再用本机 ultralytics 自动导出为 ONNX（若已安装 torch+ultralytics），
否则打印导出命令由用户手动完成。

用法:
  python scripts/download_model.py --model yolo8n      # YOLOv8n（推荐默认）
  python scripts/download_model.py --model yolo5s      # YOLOv5s
  python scripts/download_model.py --model yolo5n      # YOLOv5n（更小更快）
  python scripts/download_model.py --model all         # 全部
  python scripts/download_model.py --list              # 列出可用模型（不下载）
  python scripts/download_model.py --model yolo8n --output-dir /path/to/models
  python scripts/download_model.py --model yolo8n --force

说明:
  * 权重来源仅 ModelScope（modelscope.cn），符合项目"模型一律从 ModelScope 下载"约定，
    不使用 HuggingFace。
  * 下载的是官方 .pt 权重，ONNX 由本机导出：
      - 本机装有 ultralytics + torch 时自动导出（开发机建议 pip install ultralytics）；
      - 无 torch 的边缘设备/离线环境会打印导出命令，在开发机导出后拷入 models/。
  * 仅依赖 Python 3 标准库（urllib）下载；导出步骤才需要第三方包。
"""

import argparse
import os
import sys
import urllib.request
import urllib.error

# ModelScope 官方仓库（resolve/master/<file> 直链模式，302 到 CDN）
MS_YOLOv5 = "https://modelscope.cn/models/ultralytics/yolov5/resolve/master"
MS_YOLOv8 = "https://modelscope.cn/models/ultralytics/YOLOv8/resolve/master"

# 模型清单：file=目标 ONNX 名；pt=ModelScope 上的官方权重；min_bytes=最小有效体积；
# imgsz=导出输入尺寸；note=备注
MODELS = {
    "yolo8n": {
        "file": "yolov8n.onnx",
        "pt": f"{MS_YOLOv8}/yolov8n.pt",
        "min_bytes": 10_000_000,   # fp32 ONNX ≈ 12.8 MB
        "imgsz": 640,
        "note": "推荐默认：37.3 mAP@COCO / 8.7 GFLOPs；官方不发布预导出 ONNX，脚本自动导出",
    },
    "yolo5s": {
        "file": "yolov5s.onnx",
        "pt": f"{MS_YOLOv5}/yolov5s.pt",
        "min_bytes": 10_000_000,   # ≈ 14.1 MB
        "imgsz": 640,
        "note": "备选：37.4 mAP@COCO / 16.5 GFLOPs；v7.0 官方权重 + 导出",
    },
    "yolo5n": {
        "file": "yolov5n.onnx",
        "pt": f"{MS_YOLOv5}/yolov5n.pt",
        "min_bytes": 2_000_000,    # ≈ 3.7 MB
        "imgsz": 640,
        "note": "弱设备首选：28.4 mAP@COCO / 4.5 GFLOPs；配合 --input-size 320 更省",
    },
}


def _default_outdir():
    # 脚本位于 <项目根>/scripts/，默认输出 <项目根>/models/
    return os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "models"))


def download(url, dest, force=False, min_bytes=0):
    """下载文件（带进度条），返回 True=成功。"""
    if os.path.exists(dest) and not force:
        print(f"已存在（--force 可覆盖）: {dest}")
        return os.path.getsize(dest) >= min_bytes
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "opencv-edge-vision/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as f:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if total:
                    pct = done * 100 // total
                    print(f"  {os.path.basename(dest)}: {pct}% ({done // (1 << 20)}MB/{total // (1 << 20)}MB)", end="", flush=True)
        print()
    except (urllib.error.URLError, OSError) as e:
        print(f"下载失败: {e}")
        if os.path.exists(tmp):
            os.remove(tmp)
        return False
    size = os.path.getsize(tmp)
    if min_bytes and size < min_bytes:
        print(f"文件过小({size}B < {min_bytes}B)，疑似错误页面，已删除")
        os.remove(tmp)
        return False
    os.replace(tmp, dest)
    return True


def export_onnx(pt_path, out_onnx, imgsz=640):
    """用本机 ultralytics 把 .pt 导出为 ONNX；无环境时打印指引。"""
    try:
        import ultralytics  # noqa: F401
    except ImportError:
        print("未安装 ultralytics/torch，无法自动导出。请在有网络/开发机执行：")
        print(f"  pip install ultralytics")
        print(f"  python -c \"from ultralytics import YOLO; YOLO(r'{pt_path}').export(format='onnx', imgsz={imgsz}, dynamic=True)\"")
        print(f"然后把生成的 .onnx 拷到 {os.path.dirname(out_onnx)} 并命名为 {os.path.basename(out_onnx)}")
        return False
    try:
        from ultralytics import YOLO
        model = YOLO(pt_path)
        # dynamic=True：输入尺寸不固定，--input-size 320/416/640 均可直接用（固定 640 时改 320 会触发 OpenCV 5 dnn reshape 断言）
        exported = model.export(format="onnx", imgsz=imgsz, dynamic=True, opset=12)
        if os.path.abspath(str(exported)) != os.path.abspath(out_onnx):
            os.replace(str(exported), out_onnx)
        print(f"ONNX 导出完成: {out_onnx}")
        return os.path.exists(out_onnx)
    except Exception as e:  # noqa: BLE001
        print(f"导出失败: {e}")
        return False


def fetch(name, outdir, force):
    info = MODELS[name]
    pt_path = os.path.join(outdir, os.path.basename(info["pt"]))
    onnx_path = os.path.join(outdir, info["file"])
    print(f"== {name}: {info['note']}")
    if not download(info["pt"], pt_path, force=force, min_bytes=1_000_000):
        return False
    if os.path.exists(onnx_path) and not force:
        print(f"ONNX 已存在: {onnx_path}")
        return True
    return export_onnx(pt_path, onnx_path, imgsz=info["imgsz"])


def main():
    ap = argparse.ArgumentParser(description="从 ModelScope 下载 YOLO 权重并导出 ONNX（模型一律 ModelScope，禁用 HuggingFace）")
    ap.add_argument("--model", choices=list(MODELS) + ["all"], default="yolo8n")
    ap.add_argument("--output-dir", default=None, help="模型输出目录（默认 <项目根>/models）")
    ap.add_argument("--force", action="store_true", help="覆盖已存在文件")
    ap.add_argument("--list", action="store_true", help="仅列出模型清单")
    args = ap.parse_args()

    if args.list:
        print(f"{'name':<8}{'onnx':<16}{'source(pt, ModelScope)':<60}note")
        for n, i in MODELS.items():
            print(f"{n:<8}{i['file']:<16}{i['pt']:<60}{i['note']}")
        return 0

    outdir = os.path.abspath(args.output_dir or _default_outdir())
    names = list(MODELS) if args.model == "all" else [args.model]
    ok = all(fetch(n, outdir, args.force) for n in names)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())