# -*- coding: utf-8 -*-
"""检测核心（detector.py）
与 C++ 核心（src/detector.cpp）保持相同的算法与约定：
  letterbox(等比缩放+灰边) -> blobFromImage(BGR->RGB, /255) ->
  ONNX 推理 -> 解码(兼容三种输出布局) -> 阈值过滤 + NMS -> 坐标映射回原图。

输出布局兼容（与 C++ decodeOutput 一致）：
  1) end2end   [1, N, 6]          每行 x1,y1,x2,y2,conf,class_id
  2) 原始行主序 [1, N, 4+nc] 或 [1, N, 5+nc]（含 objectness，YOLOv5/YOLOX）
  3) 原始列主序 [1, C, N]（YOLOv8 常见，无 objectness）
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import List, Tuple

import cv2
import numpy as np


@dataclass
class Detection:
    class_id: int = -1
    conf: float = 0.0
    x: float = 0.0          # 左上角 x（原图像素）
    y: float = 0.0          # 左上角 y
    w: float = 0.0          # 宽
    h: float = 0.0          # 高
    label: str = ""         # 类别名（由 classes 文件映射）


@dataclass
class LetterBox:
    scale: float = 1.0      # 原图 -> 推理图缩放比
    dw: int = 0             # 水平 padding（推理图坐标）
    dh: int = 0             # 垂直 padding


class YoloDetector:
    """YOLO ONNX 检测器（OpenCV DNN 或 ONNXRuntime 后端，CPU 优先）。"""

    def __init__(self) -> None:
        self._session = None
        self._net = None
        self._names: List[str] = []
        self._input_size = 640
        self._conf_thr = 0.5
        self._iou_thr = 0.45
        self._threads = 0            # 0 = 自动
        self._loaded = False
        self._lock = threading.Lock()
        self._backend = "onnxruntime"   # onnxruntime | opencv

    # ------------------------------------------------------------------
    # 加载
    # ------------------------------------------------------------------
    def load(self, model_path: str, classes_path: str, input_size: int,
             conf: float, iou: float, threads: int = 0,
             backend: str = "onnxruntime") -> Tuple[bool, str]:
        """加载 ONNX 模型与类别文件。成功返回 (True, "")。"""
        import os

        if not os.path.isfile(model_path):
            return False, f"模型文件不存在: {model_path}"
        if not os.path.isfile(classes_path):
            return False, f"类别文件不存在: {classes_path}"

        names: List[str] = []
        with open(classes_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    names.append(line)
        if not names:
            return False, f"类别文件为空: {classes_path}"

        try:
            if backend == "opencv":
                self._net = cv2.dnn.readNetFromONNX(model_path)
                if self._net.empty():
                    return False, f"OpenCV 无法加载 ONNX: {model_path}"
            else:
                import onnxruntime as ort
                so = ort.SessionOptions()
                so.log_severity_level = 3
                if threads > 0:
                    so.intra_op_num_threads = threads
                so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                self._session = ort.InferenceSession(
                    model_path, sess_options=so,
                    providers=["CPUExecutionProvider"])
        except Exception as e:  # noqa: BLE001
            return False, f"加载模型失败: {e}"

        with self._lock:
            self._names = names
            self._input_size = input_size if input_size > 0 else 640
            self._conf_thr = conf
            self._iou_thr = iou
            self._threads = threads
            self._backend = backend
            self._loaded = True
        return True, ""

    def is_loaded(self) -> bool:
        return self._loaded

    # ------------------------------------------------------------------
    # 参数更新（实时生效）
    # ------------------------------------------------------------------
    def update_params(self, conf: float, iou: float, input_size: int,
                      threads: int) -> None:
        with self._lock:
            self._conf_thr = conf
            self._iou_thr = iou
            self._input_size = input_size if input_size > 0 else 640
            self._threads = threads

    # ------------------------------------------------------------------
    # 预处理 / 解码 / NMS（与 C++ 一致）
    # ------------------------------------------------------------------
    @staticmethod
    def letterbox(src: np.ndarray, size: int) -> Tuple[np.ndarray, LetterBox]:
        h, w = src.shape[:2]
        if h <= 0 or w <= 0:
            raise ValueError("letterbox: empty frame")
        scale = min(size / h, size / w)
        nw = max(1, int(round(w * scale)))
        nh = max(1, int(round(h * scale)))
        dw = (size - nw) // 2
        dh = (size - nh) // 2
        resized = cv2.resize(src, (nw, nh), interpolation=cv2.INTER_LINEAR)
        canvas = np.full((size, size, 3), 114, np.uint8)
        canvas[dh:dh + nh, dw:dw + nw] = resized
        return canvas, LetterBox(scale=scale, dw=dw, dh=dh)

    @staticmethod
    def _decode(out: np.ndarray, lb: LetterBox, names: List[str],
                conf_thr: float) -> Tuple[List[Detection], List[Tuple[float, ...]], List[float]]:
        """解码单路输出 -> (dets, boxes_xyxy, scores)。boxes 为原图坐标。"""
        dets: List[Detection] = []
        boxes: List[Tuple[float, float, float, float]] = []
        scores: List[float] = []

        if out.ndim != 3 or out.shape[0] != 1:
            return dets, boxes, scores
        s1, s2 = out.shape[1], out.shape[2]
        nc = len(names)

        # 布局判定：通道数匹配优先（6 / 4+nc / 5+nc），尺寸兜底
        s2_is_ch = (s2 == 6) or (nc > 0 and (s2 == 4 + nc or s2 == 5 + nc)) or (nc == 0 and s2 >= 6)
        s1_is_ch = (s1 == 6) or (nc > 0 and (s1 == 4 + nc or s1 == 5 + nc)) or (nc == 0 and s1 >= 6)
        if s2_is_ch and not s1_is_ch:
            row_major = True
        elif s1_is_ch and not s2_is_ch:
            row_major = False
        else:
            row_major = (s1 >= s2)

        N = s1 if row_major else s2
        C = s2 if row_major else s1

        if C == 6:
            kind = "end2end"
            has_obj = False
        elif nc > 0 and C == 4 + nc:
            kind = "raw"; has_obj = False
        elif nc > 0 and C == 5 + nc:
            kind = "raw"; has_obj = True
        else:
            return dets, boxes, scores  # 通道数不匹配，放弃该输出

        def to_orig(cx: float, cy: float, w: float, h: float):
            x1 = (cx - w / 2.0 - lb.dw) / lb.scale
            y1 = (cy - h / 2.0 - lb.dh) / lb.scale
            x2 = (cx + w / 2.0 - lb.dw) / lb.scale
            y2 = (cy + h / 2.0 - lb.dh) / lb.scale
            return x1, y1, x2, y2

        # 取内存视图：out0 形状 (C, N)（列主序）或 (N, C)（行主序）
        out0 = out[0]
        if row_major:
            # out0: (N, C)
            for i in range(N):
                base = out0[i]
                if kind == "end2end":
                    conf = float(base[4])
                    if conf < conf_thr:
                        continue
                    cid = int(base[5])
                    x1 = (float(base[0]) - lb.dw) / lb.scale
                    y1 = (float(base[1]) - lb.dh) / lb.scale
                    x2 = (float(base[2]) - lb.dw) / lb.scale
                    y2 = (float(base[3]) - lb.dh) / lb.scale
                else:
                    cx, cy, w, h = (float(base[0]), float(base[1]),
                                    float(base[2]), float(base[3]))
                    cls_start = 5 if has_obj else 4
                    obj = float(base[4]) if has_obj else 1.0
                    cls = base[cls_start:]
                    cid = int(np.argmax(cls))
                    conf = obj * float(cls[cid])
                    if conf < conf_thr:
                        continue
                    x1, y1, x2, y2 = to_orig(cx, cy, w, h)
                boxes.append((x1, y1, x2, y2))
                scores.append(conf)
                dets.append(Detection(class_id=cid, conf=conf,
                                      x=x1, y=y1, w=x2 - x1, h=y2 - y1,
                                      label=names[cid] if 0 <= cid < len(names) else f"class_{cid}"))
        else:
            # out0: (C, N) 列主序：第 i 列的通道 c 元素 = out0[c, i]
            cls_start = 5 if has_obj else 4
            for i in range(N):
                cx, cy, w, h = (float(out0[0, i]), float(out0[1, i]),
                                float(out0[2, i]), float(out0[3, i]))
                if has_obj:
                    obj = float(out0[4, i])
                else:
                    obj = 1.0
                cls = out0[cls_start:, i]
                cid = int(np.argmax(cls))
                conf = obj * float(cls[cid])
                if conf < conf_thr:
                    continue
                x1, y1, x2, y2 = to_orig(cx, cy, w, h)
                boxes.append((x1, y1, x2, y2))
                scores.append(conf)
                dets.append(Detection(class_id=cid, conf=conf,
                                      x=x1, y=y1, w=x2 - x1, h=y2 - y1,
                                      label=names[cid] if 0 <= cid < len(names) else f"class_{cid}"))
        return dets, boxes, scores

    @staticmethod
    def _nms(boxes: List[Tuple[float, float, float, float]],
             scores: List[float], iou_thr: float) -> List[int]:
        """类无关 NMS（按置信度降序 + IoU 抑制）。返回保留索引。"""
        order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        keep: List[int] = []
        while order:
            i = order.pop(0)
            keep.append(i)
            x1, y1, x2, y2 = boxes[i]
            remaining = []
            for j in order:
                xx1 = max(x1, boxes[j][0]); yy1 = max(y1, boxes[j][1])
                xx2 = min(x2, boxes[j][2]); yy2 = min(y2, boxes[j][3])
                inter = max(0.0, xx2 - xx1) * max(0.0, yy2 - yy1)
                union = ((x2 - x1) * (y2 - y1) +
                         (boxes[j][2] - boxes[j][0]) * (boxes[j][3] - boxes[j][1]) - inter)
                if union <= 0 or inter / union <= iou_thr:
                    remaining.append(j)
            order = remaining
        return keep

    # ------------------------------------------------------------------
    # 推理
    # ------------------------------------------------------------------
    def detect(self, frame_bgr: np.ndarray) -> Tuple[List[Detection], np.ndarray, float]:
        """对单帧检测，返回 (dets, annotated, infer_ms)。
        annotated 为带框标注帧（BGR）。
        空帧 / 未加载时安全返回空结果（不抛异常）。"""
        import time

        if frame_bgr is None or frame_bgr.size == 0:
            return [], np.empty((0, 0, 3), np.uint8), 0.0
        with self._lock:
            if not self._loaded:
                return [], frame_bgr.copy(), 0.0
            size = self._input_size
            conf_thr = self._conf_thr
            iou_thr = self._iou_thr

        t0 = time.perf_counter()
        lb_img, lb = self.letterbox(frame_bgr, size)
        blob = lb_img[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255.0

        with self._lock:
            names = list(self._names)
            backend = self._backend
            net = self._net
            session = self._session

        if backend == "opencv" and net is not None:
            net.setInput(blob)
            outs = net.forward()
            if isinstance(outs, np.ndarray):
                outs = [outs]
        elif session is not None:
            inp = session.get_inputs()[0].name
            out = session.run(None, {inp: blob})[0]
            outs = [out]
        else:
            return [], frame_bgr.copy(), 0.0

        dets: List[Detection] = []
        boxes: List[Tuple[float, float, float, float]] = []
        scores: List[float] = []
        for o in outs:
            d, b, s = self._decode(o, lb, names, conf_thr)
            dets.extend(d); boxes.extend(b); scores.extend(s)

        if boxes:
            keep = self._nms(boxes, scores, iou_thr)
            dets = [dets[k] for k in keep]

        infer_ms = (time.perf_counter() - t0) * 1000.0
        annotated = self.draw(frame_bgr, dets)
        return dets, annotated, infer_ms

    @staticmethod
    def draw(frame_bgr: np.ndarray, dets: List[Detection]) -> np.ndarray:
        out = frame_bgr.copy()
        for d in dets:
            x1, y1 = int(round(d.x)), int(round(d.y))
            x2, y2 = int(round(d.x + d.w)), int(round(d.y + d.h))
            cv2.rectangle(out, (x1, y1), (x2, y2), (0, 255, 0), 2)
            label = d.label if d.label else f"class_{d.class_id}"
            text = f"{label} {d.conf:.2f}"
            (tw, th), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 1)
            ty = max(y1, th + base + 2)
            cv2.rectangle(out, (x1, ty - th - base - 2),
                          (x1 + tw + 6, ty + 2), (0, 0, 0), cv2.FILLED)
            cv2.putText(out, text, (x1 + 3, ty), cv2.FONT_HERSHEY_SIMPLEX,
                        0.6, (0, 255, 0), 1, cv2.LINE_AA)
        return out


# 边缘检测（与 C++ src/edge.cpp 逻辑一致）
def process_edge(frame_bgr: np.ndarray, edge_type: str = "canny") -> np.ndarray:
    """返回 CV_8UC1 二值边缘图。edge_type: canny | sobel"""
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    if edge_type == "sobel":
        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, 3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, 3)
        mag = cv2.magnitude(gx, gy)
        mag8 = cv2.normalize(mag, None, 0, 255, cv2.NORM_MINMAX, cv2.CV_8U)
        _, edges = cv2.threshold(mag8, 80, 255, cv2.THRESH_BINARY)
        return edges
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blur, 50, 150, 3)
    return edges


def edge_to_bgr(edges: np.ndarray) -> np.ndarray:
    if edges.ndim == 2:
        return cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR)
    return edges