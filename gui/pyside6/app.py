# -*- coding: utf-8 -*-
"""opencv_edge_vision 桌面 GUI（PySide6）
左侧控制面板（源/模式/滑块/模型路径），右侧实时画面，底部 FPS 曲线。
采集+推理在 QThread 中运行，UI 不阻塞；参数滑块实时生效。
配置保存到 ~/.opencv_edge_vision_gui.json，启动自动加载。
"""
from __future__ import annotations

import csv
import json
import os
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import cv2

from PySide6.QtCore import Qt, QTimer, QObject, Signal
from PySide6.QtGui import QAction, QFont, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGroupBox, QFormLayout, QComboBox, QLineEdit, QPushButton,
    QSlider, QLabel, QFileDialog, QMessageBox, QStatusBar,
    QListWidget, QListWidgetItem, QCheckBox, QAbstractItemView,
    QSpinBox, QPlainTextEdit,
)

from worker import CaptureWorker
from widgets import FpsChart, VideoView
from captioner import Captioner, DEFAULT_PROMPT


class _CaptionSignals(QObject):
    """解说线程 → UI 线程信号桥。"""
    text_ready = Signal(str)
    caption_error = Signal(str)

APP_NAME = "opencv_edge_vision_gui"
CONFIG_PATH = Path.home() / ".opencv_edge_vision_gui.json"


def time_str() -> str:
    """YYYYMMDD_HHMMSS 时间戳，用于默认文件名。"""
    return datetime.now().strftime("%Y%m%d_%H%M%S")

# 默认模型/类别路径：指向项目 models/（gui/pyside6/ 向上两级）
def _find_base_dir():
    """定位资源根目录：打包 exe 用 exe 所在目录；源码用项目根。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent.parent


_PROJECT_ROOT = _find_base_dir()


def _find_default_paths():
    """默认模型/类别路径：发布包布局 models/ 与 bin/ 同级（或 exe 旁）。"""
    for base in (_PROJECT_ROOT, _PROJECT_ROOT.parent):
        m = base / "models" / "yolov8n.onnx"
        c = base / "models" / "coco80.names"
        if m.is_file() and c.is_file():
            return str(m), str(c)
    return "", ""


DEFAULT_MODEL, DEFAULT_CLASSES = _find_default_paths()


def _load_config() -> dict:
    try:
        if CONFIG_PATH.exists():
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:  # noqa: BLE001
        pass
    return {}


def _save_config(cfg: dict) -> None:
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:  # noqa: BLE001
        pass


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("opencv_edge_vision — 实时视觉检测")
        self.resize(1100, 720)

        self.worker: CaptureWorker | None = None
        self.cfg = _load_config()
        self._build_ui()
        self._apply_config()
        self._refresh_running_state()

    # ------------------------------------------------------------------
    # UI 构建
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget()
        root = QHBoxLayout(central)

        # ---------- 左侧控制面板 ----------
        panel = QVBoxLayout()
        panel.setSpacing(10)

        # 视频源
        src_box = QGroupBox("视频源")
        form = QFormLayout(src_box)
        self.src_combo = QComboBox()
        self.src_combo.setEditable(True)
        self.src_combo.addItems(["0", "1", "2", "RTSP URL…"])
        self.src_edit = self.src_combo.lineEdit()
        form.addRow("源:", self.src_combo)
        self.import_btn = QPushButton("📂 导入视频文件…")
        self.import_btn.clicked.connect(self._import_video)
        self.import_btn.setToolTip("选择本地视频文件（mp4/avi/mkv/mov 等）；也可直接把视频拖进窗口")
        form.addRow("", self.import_btn)
        panel.addWidget(src_box)

        # 播放列表（多视频循环）
        pl_box = QGroupBox("播放列表")
        plv = QVBoxLayout(pl_box)
        self.playlist_widget = QListWidget()
        self.playlist_widget.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.playlist_widget.setMaximumHeight(110)
        self.loop_check = QCheckBox("循环播放（播完自动下一个）")
        self.loop_check.setChecked(True)
        pl_btns = QHBoxLayout()
        add_btn = QPushButton("➕ 加入")
        add_btn.clicked.connect(self._add_videos_to_playlist)
        rm_btn = QPushButton("🗑 移除")
        rm_btn.clicked.connect(self._remove_selected)
        clr_btn = QPushButton("清空")
        clr_btn.clicked.connect(self._clear_playlist)
        pl_btns.addWidget(add_btn); pl_btns.addWidget(rm_btn); pl_btns.addWidget(clr_btn)
        plv.addWidget(self.playlist_widget)
        plv.addWidget(self.loop_check)
        plv.addLayout(pl_btns)
        panel.addWidget(pl_box)

        # 智能解说（VLM）
        cap_box = QGroupBox("🧠 智能解说（VLM）")
        capv = QVBoxLayout(cap_box)
        self.caption_check = QCheckBox("定时解说画面内容")
        self.caption_check.setChecked(False)
        self.caption_interval = QSpinBox()
        self.caption_interval.setRange(5, 300)
        self.caption_interval.setValue(15)
        self.caption_interval.setSuffix(" 秒")
        capv.addWidget(self.caption_check)
        capv.addWidget(self._slider_row(self.caption_interval, QLabel("间隔")))
        cap_btn_row = QHBoxLayout()
        self.caption_now_btn = QPushButton("💬 解说当前帧")
        self.caption_now_btn.clicked.connect(self._caption_now)
        self.caption_pause_btn = QPushButton("⏸ 暂停")
        self.caption_pause_btn.setEnabled(False)
        self.caption_pause_btn.clicked.connect(self._on_caption_pause)
        cap_btn_row.addWidget(self.caption_now_btn)
        cap_btn_row.addWidget(self.caption_pause_btn)
        capv.addLayout(cap_btn_row)
        panel.addWidget(cap_box)

        # 模式
        mode_box = QGroupBox("模式")
        mform = QFormLayout(mode_box)
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["detect", "edge", "both"])
        self.edge_type_combo = QComboBox()
        self.edge_type_combo.addItems(["canny", "sobel"])
        self.edge_view_combo = QComboBox()
        self.edge_view_combo.addItems(["side", "overlay"])
        mform.addRow("模式:", self.mode_combo)
        mform.addRow("边缘类型:", self.edge_type_combo)
        mform.addRow("边缘视图:", self.edge_view_combo)
        panel.addWidget(mode_box)

        # 参数滑块
        param_box = QGroupBox("检测参数（实时生效）")
        pform = QFormLayout(param_box)

        self.conf_slider, self.conf_label = self._make_slider(5, 95, 50, "%.2f", 0.01)
        self.iou_slider, self.iou_label = self._make_slider(10, 90, 45, "%.2f", 0.01)
        self.size_combo = QComboBox()
        self.size_combo.addItems(["320", "416", "640"])
        self.threads_slider, self.threads_label = self._make_slider(0, 32, 0, "%d", 1)

        pform.addRow("置信度 conf:", self._slider_row(self.conf_slider, self.conf_label))
        pform.addRow("NMS IoU:", self._slider_row(self.iou_slider, self.iou_label))
        pform.addRow("输入尺寸:", self.size_combo)
        pform.addRow("线程数:", self._slider_row(self.threads_slider, self.threads_label))
        panel.addWidget(param_box)

        # 模型/类别路径
        path_box = QGroupBox("模型文件")
        pf = QFormLayout(path_box)
        self.model_edit = QLineEdit()
        self.classes_edit = QLineEdit()
        model_btn = QPushButton("浏览…")
        model_btn.clicked.connect(lambda: self._browse(self.model_edit,
                                                       "选择 ONNX 模型", "*.onnx"))
        classes_btn = QPushButton("浏览…")
        classes_btn.clicked.connect(lambda: self._browse(self.classes_edit,
                                                         "选择类别文件", "*.names"))
        mrow = QHBoxLayout()
        mrow.addWidget(self.model_edit)
        mrow.addWidget(model_btn)
        crow = QHBoxLayout()
        crow.addWidget(self.classes_edit)
        crow.addWidget(classes_btn)
        pf.addRow("模型:", mrow)
        pf.addRow("类别:", crow)
        panel.addWidget(path_box)

        # 播放控制
        self.start_btn = QPushButton("▶ 开始")
        self.start_btn.clicked.connect(self._on_start)
        self.stop_btn = QPushButton("■ 停止")
        self.stop_btn.clicked.connect(self._on_stop)
        self.stop_btn.setEnabled(False)
        btn_row = QHBoxLayout()
        btn_row.addWidget(self.start_btn)
        btn_row.addWidget(self.stop_btn)
        panel.addLayout(btn_row)

        tool_row = QHBoxLayout()
        self.screenshot_btn = QPushButton("📷 截图")
        self.screenshot_btn.clicked.connect(self._take_screenshot)
        self.csv_btn = QPushButton("导出 CSV…")
        self.csv_btn.clicked.connect(self._toggle_csv_export)
        tool_row.addWidget(self.screenshot_btn)
        tool_row.addWidget(self.csv_btn)
        panel.addLayout(tool_row)

        panel.addStretch(1)
        root.addLayout(panel, 0)

        # ---------- 右侧画面 + 底部 FPS ----------
        right = QVBoxLayout()
        self.video_view = VideoView()
        right.addWidget(self.video_view, 1)

        self.fps_chart = FpsChart()
        right.addWidget(self.fps_chart, 0)

        # 解说输出区
        self.caption_view = QPlainTextEdit()
        self.caption_view.setReadOnly(True)
        self.caption_view.setPlaceholderText("智能解说输出区：定时解说或点「解说当前帧」…")
        self.caption_view.setMaximumHeight(130)
        save_cap_btn = QPushButton("💾 保存解说日志")
        save_cap_btn.clicked.connect(self._save_caption_log)
        cap_row = QHBoxLayout()
        cap_row.addWidget(QLabel("解说："))
        cap_row.addWidget(save_cap_btn, 0, Qt.AlignRight)
        right.addLayout(cap_row)
        right.addWidget(self.caption_view, 0)
        root.addLayout(right, 1)

        self.setCentralWidget(central)
        self.setAcceptDrops(True)   # 支持拖拽视频文件到窗口导入
        self.statusBar().showMessage("就绪（可拖入视频文件，或点「导入视频文件…」）")

        # 信号连接
        self.src_combo.currentIndexChanged.connect(self._on_source_preset)
        self.mode_combo.currentTextChanged.connect(lambda _: self._push_params())
        self.edge_type_combo.currentTextChanged.connect(lambda _: self._push_params())
        self.edge_view_combo.currentTextChanged.connect(lambda _: self._push_params())
        self.size_combo.currentTextChanged.connect(lambda _: self._push_params())
        self.conf_slider.valueChanged.connect(lambda _: self._push_params())
        self.iou_slider.valueChanged.connect(lambda _: self._push_params())
        self.threads_slider.valueChanged.connect(lambda _: self._push_params())
        self.caption_check.toggled.connect(self._on_caption_toggled)
        self.caption_interval.valueChanged.connect(self._restart_caption_timer)

        # ---- 运行状态 ----
        self.worker = None
        self._playlist: list[str] = []
        self._play_index = 0
        self._last_frame = None          # 最近一帧（截图用）
        self._frame_no = 0               # 检测帧计数（CSV 用）
        self._csv_file = None
        self._csv_writer = None
        self._csv_path = ""
        self._captioner = None        # Captioner（懒加载）
        self._caption_busy = False
        self._caption_paused = False   # 定时解说暂停标志
        self._caption_log: list[str] = []
        self._cap_sig = _CaptionSignals()
        self._cap_sig.text_ready.connect(self._on_caption_text)
        self._cap_sig.caption_error.connect(self._on_caption_error)
        self._caption_timer = QTimer(self)
        self._caption_timer.timeout.connect(self._caption_now)
        self._refresh_caption_state()   # 初始化解说可用状态（无模型时禁用解说，识别不受影响）

    def _make_slider(self, lo: int, hi: int, val: int, fmt: str, scale: float):
        slider = QSlider(Qt.Horizontal)
        slider.setRange(lo, hi)
        slider.setValue(val)
        label = QLabel(fmt % (val * scale))
        label.setMinimumWidth(48)
        label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        return slider, label

    @staticmethod
    def _slider_row(slider: QSlider, label: QLabel) -> QWidget:
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(slider, 1)
        lay.addWidget(label)
        return row

    def _on_source_preset(self, _idx: int) -> None:
        if self.src_combo.currentText() == "RTSP URL…":
            self.src_edit.setText("rtsp://")
            self.src_edit.setFocus()

    def _browse(self, edit: QLineEdit, title: str, filt: str) -> None:
        path, _ = QFileDialog.getOpenFileName(self, title,
                                              str(_PROJECT_ROOT / "models"), filt)
        if path:
            edit.setText(path)

    # ------------------------------------------------------------------
    # 视频文件导入（按钮 + 拖拽）
    # ------------------------------------------------------------------
    _VIDEO_FILTER = (
        "视频文件 (*.mp4 *.avi *.mkv *.mov *.wmv *.flv *.webm *.m4v *.mpg *.mpeg);;"
        "所有文件 (*.*)"
    )

    def _import_video(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "导入视频文件",
                                                str(_PROJECT_ROOT / "tests"), self._VIDEO_FILTER)
        if paths:
            self._add_to_playlist(paths)
            self._set_source(paths[0])

    def _add_videos_to_playlist(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "加入播放列表",
                                                str(_PROJECT_ROOT / "tests"), self._VIDEO_FILTER)
        if paths:
            self._add_to_playlist(paths)

    def _add_to_playlist(self, paths: list[str]) -> None:
        for p in paths:
            p = p.strip().strip('"')
            if not p or not os.path.isfile(p):
                continue
            if p in self._playlist:
                continue
            self._playlist.append(p)
            item = QListWidgetItem(f"{os.path.basename(p)}  ({p})")
            item.setData(0x0100, p)   # Qt.UserRole
            self.playlist_widget.addItem(item)
        if self._playlist:
            self.statusBar().showMessage(f"播放列表 {len(self._playlist)} 个视频（点 ▶ 开始循环播放）")

    def _remove_selected(self) -> None:
        for item in self.playlist_widget.selectedItems():
            path = item.data(0x0100)
            if path in self._playlist:
                self._playlist.remove(path)
            self.playlist_widget.takeItem(self.playlist_widget.row(item))

    def _clear_playlist(self) -> None:
        self._playlist.clear()
        self.playlist_widget.clear()

    def _current_playlist_path(self) -> str:
        item = self.playlist_widget.currentItem()
        return item.data(0x0100) if item else ""

    def _set_source(self, path: str) -> None:
        """把文件/URL 设为视频源并提示。"""
        path = path.strip().strip('"')
        if not path:
            return
        self.src_edit.setText(path)
        if self.src_combo.findText(path) < 0:
            self.src_combo.addItem(path)
        self.src_combo.setCurrentText(path)
        if os.path.isfile(path):
            self.statusBar().showMessage(f"已导入视频：{os.path.basename(path)}（点击 ▶ 开始）")
        else:
            self.statusBar().showMessage(f"视频源：{path}（点击 ▶ 开始）")

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        urls = event.mimeData().urls()
        files = [u.toLocalFile() for u in urls if u.isLocalFile()]
        if files:
            if len(files) == 1:
                self._set_source(files[0])
            else:
                self._add_to_playlist(files)
            event.acceptProposedAction()
            return
        event.ignore()

    # ------------------------------------------------------------------
    # 配置读写
    # ------------------------------------------------------------------
    def _apply_config(self) -> None:
        c = self.cfg
        self.src_edit.setText(str(c.get("source", "0")))
        mode = c.get("mode", "both")
        if mode in ("detect", "edge", "both"):
            self.mode_combo.setCurrentText(mode)
        et = c.get("edge_type", "canny")
        if et in ("canny", "sobel"):
            self.edge_type_combo.setCurrentText(et)
        ev = c.get("edge_view", "side")
        if ev in ("side", "overlay"):
            self.edge_view_combo.setCurrentText(ev)
        self.conf_slider.setValue(int(round(float(c.get("conf", 0.5)) * 100)))
        self.iou_slider.setValue(int(round(float(c.get("iou", 0.45)) * 100)))
        sz = str(c.get("input_size", 640))
        if sz in ("320", "416", "640"):
            self.size_combo.setCurrentText(sz)
        self.threads_slider.setValue(int(c.get("threads", 0)))
        self.model_edit.setText(str(c.get("model_path", DEFAULT_MODEL)))
        self.classes_edit.setText(str(c.get("classes_path", DEFAULT_CLASSES)))
        self._refresh_labels()

    def _collect_config(self) -> dict:
        return {
            "source": self.src_edit.text().strip(),
            "mode": self.mode_combo.currentText(),
            "edge_type": self.edge_type_combo.currentText(),
            "edge_view": self.edge_view_combo.currentText(),
            "conf": self.conf_slider.value() / 100.0,
            "iou": self.iou_slider.value() / 100.0,
            "input_size": int(self.size_combo.currentText()),
            "threads": self.threads_slider.value(),
            "model_path": self.model_edit.text().strip(),
            "classes_path": self.classes_edit.text().strip(),
        }

    def _refresh_labels(self) -> None:
        self.conf_label.setText(f"{self.conf_slider.value() / 100.0:.2f}")
        self.iou_label.setText(f"{self.iou_slider.value() / 100.0:.2f}")
        self.threads_label.setText(f"{self.threads_slider.value()}")

    def _refresh_running_state(self) -> None:
        running = self.worker is not None and self.worker.isRunning()
        self.start_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)

    # ------------------------------------------------------------------
    # 播放控制
    # ------------------------------------------------------------------
    def _on_start(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        cfg = self._collect_config()
        _save_config(cfg)   # 启动即保存（含当前面板状态）

        if not cfg["model_path"] or not cfg["classes_path"]:
            QMessageBox.warning(self, "缺少模型", "请先选择模型与类别文件路径")
            return
        if not os.path.isfile(cfg["model_path"]):
            QMessageBox.warning(self, "模型不存在", f"模型文件不存在:\n{cfg['model_path']}")
            return
        if not os.path.isfile(cfg["classes_path"]):
            QMessageBox.warning(self, "类别文件不存在", f"类别文件不存在:\n{cfg['classes_path']}")
            return

        self.fps_chart.reset()
        self._frame_no = 0
        self.worker = CaptureWorker()

        # 播放列表优先：源指向列表第一个（或双击选中的项）
        if self._playlist:
            self._play_index = 0
            cur = self._current_playlist_path()
            if cur in self._playlist:
                self._play_index = self._playlist.index(cur)
            cfg["source"] = self._playlist[self._play_index]
            self.src_edit.setText(cfg["source"])

        self._push_params()
        self.worker.frame_ready.connect(self._on_frame_ready)
        self.worker.stats.connect(self._on_stats)
        self.worker.error.connect(self._on_error)
        self.worker.stopped.connect(self._on_worker_stopped)
        self.worker.file_finished.connect(self._on_file_finished)
        self.worker.detections.connect(self._on_detections)
        self.worker.start()
        self._refresh_running_state()
        if self._playlist:
            self.statusBar().showMessage(f"播放列表 {self._play_index + 1}/{len(self._playlist)}：{os.path.basename(cfg['source'])}")
        else:
            self.statusBar().showMessage("启动中…")

    def _on_stop(self) -> None:
        if self.worker is not None:
            self.worker.stop()
            self.worker.wait(3000)
        self.statusBar().showMessage("已停止")

    def _push_params(self) -> None:
        if self.worker is None:
            return
        self._refresh_labels()
        w = self.worker
        w.set_source(self.src_edit.text().strip())
        w.set_mode(self.mode_combo.currentText())
        w.set_edge_type(self.edge_type_combo.currentText())
        w.set_edge_view(self.edge_view_combo.currentText())
        w.set_conf(self.conf_slider.value() / 100.0)
        w.set_iou(self.iou_slider.value() / 100.0)
        w.set_input_size(int(self.size_combo.currentText()))
        w.set_threads(self.threads_slider.value())
        w.set_model_path(self.model_edit.text().strip())
        w.set_classes_path(self.classes_edit.text().strip())

    # ------------------------------------------------------------------
    # 信号槽
    # ------------------------------------------------------------------
    def _on_stats(self, st: dict) -> None:
        self.fps_chart.add_sample(float(st.get("fps", 0.0)))
        msg = (f"分辨率 {st.get('w', 0)}×{st.get('h', 0)}   "
               f"FPS {st.get('fps', 0.0):.1f}   "
               f"推理 {st.get('infer_ms', 0.0):.1f} ms")
        self.statusBar().showMessage(msg)

    def _on_error(self, msg: str) -> None:
        self.statusBar().showMessage(f"错误: {msg}")
        QMessageBox.critical(self, "错误", msg)

    def _on_worker_stopped(self) -> None:
        self._refresh_running_state()
        if self.statusBar().currentMessage().startswith("启动中"):
            self.statusBar().showMessage("就绪")

    # ------------------------------------------------------------------
    # 智能解说（VLM）
    # ------------------------------------------------------------------
    def _refresh_caption_state(self) -> bool:
        """按解说模型可用性更新解说 UI（基础版无模型时禁用解说，视频识别不受影响）。"""
        try:
            cap = Captioner()
            ok = cap.ready()
        except Exception as e:  # noqa: BLE001
            ok = False
            cap = None
        self._captioner = cap if ok else None
        self.caption_check.setEnabled(ok)
        self.caption_now_btn.setEnabled(ok)
        if not ok:
            self.caption_pause_btn.setEnabled(False)
            self._caption_timer.stop()
            self.caption_view.setPlaceholderText(
                "智能解说不可用：未找到解说模型（基础版不含 VLM）。\n"
                "视频识别/检测/边缘功能不受影响，可正常使用；\n"
                "如需智能解说请使用解说版发布包，或将 VLM 模型放入 vlm/ 目录。")
        return ok

    def _ensure_captioner(self) -> bool:
        if self._captioner is None:
            return self._refresh_caption_state()
        if not self._captioner.ready():
            self._refresh_caption_state()
            return False
        return True

    def _on_caption_toggled(self, on: bool) -> None:
        if on:
            if not self._ensure_captioner():
                self.caption_check.setChecked(False)
                return
            self._caption_paused = False
            self.caption_pause_btn.setEnabled(True)
            self.caption_pause_btn.setText("⏸ 暂停")
            self._caption_timer.start(self.caption_interval.value() * 1000)
            self.statusBar().showMessage(f"智能解说已开启（每 {self.caption_interval.value()} 秒解说一次）")
        else:
            self._caption_timer.stop()
            self._caption_paused = False
            self.caption_pause_btn.setEnabled(False)
            self.caption_pause_btn.setText("⏸ 暂停")
            self.statusBar().showMessage("智能解说已关闭")

    def _on_caption_pause(self) -> None:
        """暂停/继续定时解说（手动「解说当前帧」不受影响）。"""
        self._caption_paused = not self._caption_paused
        if self._caption_paused:
            self._caption_timer.stop()
            self.caption_pause_btn.setText("▶ 继续")
            self.statusBar().showMessage("智能解说已暂停（点「▶ 继续」恢复）")
        else:
            if self.caption_check.isChecked():
                self._caption_timer.start(self.caption_interval.value() * 1000)
            self.caption_pause_btn.setText("⏸ 暂停")
            self.statusBar().showMessage("智能解说已继续")

    def _restart_caption_timer(self) -> None:
        if self.caption_check.isChecked() and not self._caption_paused:
            self._caption_timer.start(self.caption_interval.value() * 1000)

    def _caption_now(self) -> None:
        if self._caption_busy:
            return
        if self._last_frame is None:
            self.statusBar().showMessage("当前无画面，无法解说（请先 ▶ 开始或导入视频）")
            return
        if not self._ensure_captioner():
            return
        self._caption_busy = True
        frame = self._last_frame.copy()
        cap = self._captioner

        def work() -> None:
            try:
                text = cap.caption(frame)
                self._cap_sig.text_ready.emit(text)
            except Exception as e:  # noqa: BLE001
                self._cap_sig.caption_error.emit(str(e))
            finally:
                self._caption_busy = False

        threading.Thread(target=work, daemon=True).start()
        self.statusBar().showMessage("解说推理中…（CPU 约 5-20 秒）")

    def _on_caption_text(self, text: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        entry = f"[{ts}] {text}"
        self._caption_log.append(entry)
        if len(self._caption_log) > 500:
            self._caption_log = self._caption_log[-500:]
        self.caption_view.appendPlainText(entry)
        elapsed = self._captioner.last_elapsed if self._captioner else 0.0
        self.statusBar().showMessage(f"解说完成（{elapsed:.1f}s）：{text[:40]}…")

    def _on_caption_error(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        entry = f"[{ts}] ⚠ {msg}"
        self._caption_log.append(entry)
        self.caption_view.appendPlainText(entry)
        self.statusBar().showMessage(f"解说失败: {msg[:60]}")

    def _save_caption_log(self) -> None:
        if not self._caption_log:
            QMessageBox.information(self, "保存解说日志", "当前没有解说内容")
            return
        default = str(Path.home() / f"opencv_edge_vision_caption_{time_str()}.txt")
        path, _ = QFileDialog.getSaveFileName(self, "保存解说日志", default,
                                              "文本文件 (*.txt);;所有文件 (*.*)")
        if not path:
            return
        if not path.lower().endswith(".txt"):
            path += ".txt"
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(self._caption_log) + "\n")
        except OSError as e:
            QMessageBox.critical(self, "保存失败", str(e))
            return
        self.statusBar().showMessage(f"解说日志已保存：{path}")

    def _on_frame_ready(self, frame) -> None:
        self._last_frame = frame
        self.video_view.set_frame(frame)

    def _on_file_finished(self) -> None:
        """本地文件播完：按播放列表/循环逻辑切下一个。"""
        if not self._playlist:
            return
        nxt = self._play_index + 1
        if nxt >= len(self._playlist):
            if not self.loop_check.isChecked():
                self.statusBar().showMessage("播放列表播完")
                return
            nxt = 0
        self._play_index = nxt
        src = self._playlist[nxt]
        self.src_edit.setText(src)
        self._push_params()
        self.worker.set_source(src)
        self.statusBar().showMessage(
            f"播放列表 {nxt + 1}/{len(self._playlist)}：{os.path.basename(src)}")
        # 文件播放完毕后 worker 已退出循环，重启线程继续播下一个
        self.worker = None
        self._on_start()

    def _on_detections(self, dets: list) -> None:
        """每帧检测结果：写入 CSV（若导出开启）。"""
        if not self._csv_writer:
            return
        self._frame_no += 1
        for d in dets:
            label = getattr(d, "label", "") or ""
            self._csv_writer.writerow([
                self._frame_no,
                getattr(d, "class_id", -1),
                label,
                f"{getattr(d, 'conf', 0.0):.4f}",
                int(getattr(d, "x", 0)), int(getattr(d, "y", 0)),
                int(getattr(d, "w", 0)), int(getattr(d, "h", 0)),
            ])
        self._csv_file.flush()

    # ------------------------------------------------------------------
    # 截图 / CSV 导出
    # ------------------------------------------------------------------
    def _take_screenshot(self) -> None:
        if self._last_frame is None:
            QMessageBox.information(self, "截图", "当前无画面（请先 ▶ 开始）")
            return
        default = str(Path.home() / f"opencv_edge_vision_{time_str()}.png")
        path, _ = QFileDialog.getSaveFileName(self, "保存截图", default,
                                              "PNG 图片 (*.png);;JPEG 图片 (*.jpg);;所有文件 (*.*)")
        if not path:
            return
        if not path.lower().endswith((".png", ".jpg", ".jpeg")):
            path += ".png"
        ok = cv2.imwrite(path, self._last_frame)
        self.statusBar().showMessage(f"截图已保存：{path}" if ok else f"截图保存失败：{path}")

    def _toggle_csv_export(self) -> None:
        if self._csv_writer is not None:
            self._close_csv()
            self.csv_btn.setText("导出 CSV…")
            self.statusBar().showMessage(f"CSV 已保存：{self._csv_path}")
            return
        default = str(Path.home() / "opencv_edge_vision_detections.csv")
        path, _ = QFileDialog.getSaveFileName(self, "导出检测结果 CSV", default,
                                              "CSV 文件 (*.csv);;所有文件 (*.*)")
        if not path:
            return
        if not path.lower().endswith(".csv"):
            path += ".csv"
        try:
            self._csv_file = open(path, "w", newline="", encoding="utf-8-sig")
        except OSError as e:
            QMessageBox.critical(self, "CSV 导出失败", str(e))
            return
        self._csv_path = path
        self._csv_writer = csv.writer(self._csv_file)
        self._csv_writer.writerow(["frame", "class_id", "label", "conf", "x", "y", "w", "h"])
        self._csv_file.flush()
        self.csv_btn.setText("■ 停止导出")
        self.statusBar().showMessage(f"CSV 导出中：{path}（检测帧自动写入）")

    def _close_csv(self) -> None:
        if self._csv_file is not None:
            try:
                self._csv_file.close()
            except OSError:
                pass
        self._csv_file = None
        self._csv_writer = None

    # ------------------------------------------------------------------
    def closeEvent(self, event) -> None:  # noqa: N802
        self._caption_timer.stop()
        if self.worker is not None:
            self.worker.stop()
            self.worker.wait(3000)
        self._close_csv()
        _save_config(self._collect_config())
        event.accept()


def _install_crash_log() -> None:
    """全局异常钩子：未捕获异常写入 exe/脚本旁的 crash.log（诊断 windowed 闪退）。"""
    base = os.path.dirname(os.path.abspath(
        sys.executable if getattr(sys, "frozen", False) else __file__))
    log = os.path.join(base, "crash.log")

    def write(etype, evalue, tb):
        try:
            import traceback
            with open(log, "a", encoding="utf-8") as f:
                f.write("\n==== " + datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " ====\n")
                f.write("".join(traceback.format_exception(etype, evalue, tb)))
        except Exception:  # noqa: BLE001
            pass

    sys.excepthook = write
    try:
        threading.excepthook = lambda args: write(args.exc_type, args.exc_value, args.exc_traceback)
    except AttributeError:
        pass


def main() -> int:
    _install_crash_log()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    win = MainWindow()
    win.show()

    # ---- 自动化测试钩子（仅 OEV_AUTOTEST_CAPTION=1 时生效；用于打包调试/回归） ----
    if os.environ.get("OEV_AUTOTEST_CAPTION") == "1":
        from PySide6.QtCore import QTimer

        def autotest() -> None:
            win.model_edit.setText(os.environ.get("OEV_MODEL", DEFAULT_MODEL))
            win.classes_edit.setText(os.environ.get("OEV_CLASSES", DEFAULT_CLASSES))
            win.src_edit.setText(os.environ.get("OEV_SRC",
                                               r"E:\AI-Itemes\YOLO\OpenCV\edge-vision\tests\media\bus.avi"))
            win.mode_combo.setCurrentText("detect")
            win._on_start()
            QTimer.singleShot(5000, lambda: (
                print("AUTOTEST has_frame:", win._last_frame is not None, flush=True),
                win._caption_now(),
                print("AUTOTEST caption_now called", flush=True),
            ))
            def finish() -> None:
                try:
                    with open(os.environ.get("OEV_RESULT_FILE",
                                             os.path.join(os.path.dirname(sys.executable), "autotest_result.txt")),
                              "w", encoding="utf-8") as f:
                        f.write("has_frame=" + str(win._last_frame is not None) + "\n")
                        f.write("captioner_ready=" + str(bool(win._captioner and win._captioner.ready())) + "\n")
                        f.write("caption_view=" + win.caption_view.toPlainText()[:500] + "\n")
                        f.write("status=" + win.statusBar().currentMessage() + "\n")
                except Exception as e:  # noqa: BLE001
                    pass
                app.quit()

            QTimer.singleShot(45000, finish)

        QTimer.singleShot(800, autotest)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())