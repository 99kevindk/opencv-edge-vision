# -*- coding: utf-8 -*-
"""采集 + 推理线程（worker.py）
QThread 中运行：VideoCapture 读取 + YoloDetector 推理 + 边缘检测，
通过信号把标注帧 / 统计信息发回 UI 线程，不阻塞界面。
模式（detect/edge/both）与阈值等参数在运行中实时生效（锁保护）。
RTSP 断线自动重连（指数退避），文件播放完毕自动结束。
"""
from __future__ import annotations

import time
from typing import Optional, Tuple

import cv2
from PySide6.QtCore import QThread, Signal

from detector import YoloDetector, process_edge, edge_to_bgr


class CaptureWorker(QThread):
    """视频采集 + 推理工作线程。

    信号：
      frame_ready(np.ndarray)  展示帧（BGR），供 UI 显示
      stats(dict)              {"fps": float, "infer_ms": float, "w": int, "h": int}
      error(str)               致命错误（打开失败 / 重连失败）
      stopped()                线程结束（正常或用户停止）
    """

    frame_ready = Signal(object)
    stats = Signal(dict)
    error = Signal(str)
    stopped = Signal()
    file_finished = Signal()        # 本地文件播放完毕（供播放列表切下一个）
    detections = Signal(object)     # 每帧检测结果 list[Detection]（detect/both 模式）

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._source = "0"
        self._mode = "both"          # detect | edge | both
        self._edge_type = "canny"    # canny | sobel
        self._edge_view = "side"     # side | overlay（both 模式展示方式）
        self._conf = 0.5
        self._iou = 0.45
        self._input_size = 640
        self._threads = 0            # 0 = 自动
        self._model_path = ""
        self._classes_path = ""
        self._backend = "onnxruntime"
        self._running = False
        self._detector = YoloDetector()
        self._load_err = ""

    # ------------------------------------------------------------------
    # 运行期参数设置（UI 线程调用）
    # ------------------------------------------------------------------
    def set_source(self, source: str) -> None:
        self._source = source

    def set_mode(self, mode: str) -> None:
        self._mode = mode

    def set_edge_type(self, t: str) -> None:
        self._edge_type = t

    def set_edge_view(self, v: str) -> None:
        self._edge_view = v

    def set_conf(self, v: float) -> None:
        self._conf = v
        self._detector.update_params(v, self._iou, self._input_size, self._threads)

    def set_iou(self, v: float) -> None:
        self._iou = v
        self._detector.update_params(self._conf, v, self._input_size, self._threads)

    def set_input_size(self, v: int) -> None:
        self._input_size = v
        self._detector.update_params(self._conf, self._iou, v, self._threads)

    def set_threads(self, v: int) -> None:
        self._threads = v
        self._detector.update_params(self._conf, self._iou, self._input_size, v)

    def set_model_path(self, path: str) -> None:
        self._model_path = path

    def set_classes_path(self, path: str) -> None:
        self._classes_path = path

    # ------------------------------------------------------------------
    # 主循环
    # ------------------------------------------------------------------
    def run(self) -> None:  # noqa: C901
        if not self._load_model():
            self.error.emit(self._load_err)
            self.stopped.emit()
            return

        self._running = True
        cap: Optional[cv2.VideoCapture] = None
        try:
            cap, err = self._open_capture()
            if cap is None:
                self.error.emit(err)
                return

            fps_window: list[float] = []
            while self._running:
                ok, frame = cap.read()
                if not ok:
                    if self._is_rtsp(self._source) and self._running:
                        cap.release()
                        cap = None
                        cap, err = self._reconnect()
                        if cap is None:
                            self.error.emit(f"RTSP 重连失败: {err}")
                            break
                        continue
                    # 文件播放完毕：发信号（非 RTSP/摄像头），由 UI 侧决定是否播放下一个
                    if not self._is_rtsp(self._source) and not self._is_numeric(self._source):
                        self.file_finished.emit()
                    break

                now = time.perf_counter()
                fps_window = [t for t in fps_window if now - t < 2.0]
                fps_window.append(now)
                fps = len(fps_window) / 2.0 if len(fps_window) > 1 else 0.0

                mode = self._mode
                infer_ms = 0.0
                display = frame
                dets: list = []

                if mode in ("detect", "both"):
                    dets, annotated, infer_ms = self._detector.detect(frame)
                    display = annotated
                    self.detections.emit(dets)

                edges = None
                if mode in ("edge", "both"):
                    edges = process_edge(frame, self._edge_type)

                if mode == "edge" and edges is not None:
                    display = edge_to_bgr(edges)
                elif mode == "both" and edges is not None:
                    eb = edge_to_bgr(edges)
                    if self._edge_view == "side":
                        display = cv2.hconcat([display, eb])
                    else:
                        display = cv2.addWeighted(display, 0.7, eb, 0.3, 0)

                h, w = display.shape[:2]
                self.frame_ready.emit(display)
                self.stats.emit({"fps": fps, "infer_ms": infer_ms, "w": w, "h": h})
        finally:
            if cap is not None:
                cap.release()
            self.stopped.emit()

    def stop(self) -> None:
        self._running = False
        self.requestInterruption()

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------
    def _load_model(self) -> bool:
        if not self._model_path or not self._classes_path:
            self._load_err = "未指定模型/类别文件路径（请在左侧面板选择）"
            return False
        ok, err = self._detector.load(
            self._model_path, self._classes_path,
            self._input_size, self._conf, self._iou,
            self._threads, self._backend)
        if not ok:
            self._load_err = err
            return False
        return True

    @staticmethod
    def _is_numeric(s: str) -> bool:
        return s.strip().isdigit()

    @staticmethod
    def _is_rtsp(s: str) -> bool:
        s = s.strip()
        return s.startswith("rtsp://") or s.startswith("rtsps://")

    def _open_capture(self) -> Tuple[Optional[cv2.VideoCapture], str]:
        src = self._source.strip() or "0"
        try:
            if self._is_numeric(src):
                cap = cv2.VideoCapture(int(src))
            elif self._is_rtsp(src):
                cap = cv2.VideoCapture(src, cv2.CAP_FFMPEG)
                cap.set(cv2.CAP_PROP_OPENCV_FFMPEG_CAPTURE_OPTIONS,
                        "rtsp_transport;tcp")
            else:
                cap = cv2.VideoCapture(src)
        except Exception as e:  # noqa: BLE001
            return None, f"打开视频源失败: {e}"
        if not cap.isOpened():
            return None, f"无法打开视频源: {src}"
        return cap, ""

    def _reconnect(self) -> Tuple[Optional[cv2.VideoCapture], str]:
        """RTSP 断线重连：指数退避 1s,2s,4s,8s,16s。"""
        delay = 1
        for _ in range(5):
            if not self._running:
                return None, "已停止"
            time.sleep(delay)
            cap, err = self._open_capture()
            if cap is not None:
                return cap, ""
            delay = min(delay * 2, 30)
        return None, f"5 次重连失败（最后一次: {err}）"