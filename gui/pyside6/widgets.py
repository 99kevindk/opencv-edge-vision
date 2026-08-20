# -*- coding: utf-8 -*-
"""自定义控件（widgets.py）
- FpsChart:  QPainter 自绘 FPS 折线图（不依赖 matplotlib/pyqtgraph）
- VideoView: 视频显示控件（自动缩放适应窗口、保持宽高比）
"""
from __future__ import annotations

import math
from collections import deque
from typing import Deque

import numpy as np
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QImage, QPainter, QPen, QColor, QFont, QPolygonF
from PySide6.QtWidgets import QWidget


class FpsChart(QWidget):
    """最近 N 帧 FPS 折线 + 当前 FPS 数字（QPainter 自绘）。"""

    MAX_POINTS = 180

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._history: Deque[float] = deque(maxlen=self.MAX_POINTS)
        self._max_fps: float = 0.0
        self._current_fps: float = 0.0
        self.setMinimumHeight(90)

    def add_sample(self, fps: float) -> None:
        """追加一个 FPS 采样点（UI 线程调用）。"""
        self._history.append(fps)
        self._current_fps = fps
        self._max_fps = max(self._max_fps, fps)
        self.update()

    def reset(self) -> None:
        self._history.clear()
        self._max_fps = 0.0
        self._current_fps = 0.0
        self.update()

    # ------------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()
        margin = 8
        plot = QRectF(margin, margin, w - 2 * margin, h - 2 * margin - 18)

        # 背景
        painter.fillRect(self.rect(), QColor(24, 24, 28))

        # 标题
        painter.setPen(QColor(200, 200, 200))
        painter.setFont(QFont("Microsoft YaHei", 9))
        painter.drawText(QRectF(margin, 2, w - 2 * margin, 16),
                         Qt.AlignLeft | Qt.AlignVCenter,
                         f"FPS 曲线   当前: {self._current_fps:.1f}")

        # 网格（横向 4 条参考线：0 / max/2 / max）
        if self._max_fps > 1.0:
            grid_pen = QPen(QColor(60, 60, 70))
            grid_pen.setStyle(Qt.DashLine)
            for frac in (0.25, 0.5, 0.75, 1.0):
                y = plot.top() + plot.height() * (1.0 - frac)
                painter.setPen(grid_pen)
                painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
                painter.setPen(QColor(120, 120, 130))
                painter.drawText(QRectF(plot.left(), y - 8, 44, 16),
                                 Qt.AlignLeft | Qt.AlignVCenter,
                                 f"{self._max_fps * frac:.0f}")

        # 折线
        n = len(self._history)
        if n >= 2:
            span = max(self._max_fps, 1e-6)
            pts: list[QPointF] = []
            step = plot.width() / (self.MAX_POINTS - 1)
            for i, v in enumerate(self._history):
                x = plot.left() + i * step
                y = plot.bottom() - (v / span) * plot.height()
                pts.append(QPointF(x, y))

            # 填充（半透明）
            fill = QPolygonF(pts)
            fill.append(QPointF(plot.right(), plot.bottom()))
            fill.append(QPointF(plot.left(), plot.bottom()))
            painter.setBrush(QColor(0, 180, 120, 40))
            painter.setPen(Qt.NoPen)
            painter.drawPolygon(fill)

            # 折线
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(0, 220, 150), 2))
            painter.drawPolyline(QPolygonF(pts))

        painter.end()


class VideoView(QWidget):
    """视频显示控件：自动缩放适应窗口，保持宽高比，黑底。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._frame: QImage | None = None
        self._info_text = ""
        self.setMinimumSize(320, 240)
        self.setAutoFillBackground(True)
        p = self.palette()
        p.setColor(self.backgroundRole(), QColor(10, 10, 12))
        self.setPalette(p)

    def set_frame(self, bgr: np.ndarray) -> None:
        """接收 BGR ndarray 并转 QImage 显示。"""
        h, w = bgr.shape[:2]
        rgb = np.ascontiguousarray(bgr[:, :, ::-1])
        img = QImage(rgb.data, w, h, rgb.strides[0], QImage.Format_RGB888)
        self._frame = img.copy()   # 持有拷贝，避免 ndarray 被回收
        self._info_text = f"{w}×{h}"
        self.update()

    def set_info(self, text: str) -> None:
        self._info_text = text
        self.update()

    # ------------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(10, 10, 12))

        if self._frame is not None and not self._frame.isNull():
            # 保持宽高比缩放适应控件
            target = self._frame.size()
            target.scale(self.size(), Qt.KeepAspectRatio)
            x = (self.width() - target.width()) // 2
            y = (self.height() - target.height()) // 2
            painter.drawImage(QRectF(x, y, target.width(), target.height()),
                              self._frame)
        else:
            painter.setPen(QColor(140, 140, 150))
            painter.setFont(QFont("Microsoft YaHei", 11))
            painter.drawText(self.rect(), Qt.AlignCenter, "未启动 / 无画面")

        if self._info_text:
            painter.setPen(QColor(180, 255, 200))
            painter.setFont(QFont("Microsoft YaHei", 9))
            painter.drawText(QRectF(10, 8, 200, 18), Qt.AlignLeft,
                             self._info_text)
        painter.end()
