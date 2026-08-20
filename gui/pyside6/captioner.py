# -*- coding: utf-8 -*-
"""视频/图像内容理解解说模块（captioner.py）
基于 MiniCPM-V-4.6 GGUF + llama.cpp mtmd-cli（纯 CPU，-ngl 0）：
对图像帧生成中文文字解说（场景/物体/活动描述）。

来源说明：输出清洗逻辑（clean_answer 等）按项目约定从
Mage-VL/magevision_ipc/core/minicpm46_engine.py 只读复制（read+copy，不 import）。
"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
import threading
import time

import cv2

# ---------------- 默认路径（可被 GUI 覆盖） ----------------
DEFAULT_CLI = r"E:\AI-Itemes\Mage-VL\runtime\llama-mtmd-cli.exe"
DEFAULT_MODEL_DIR = r"E:\AI-Itemes\Mage-VL\models\minicpm-v"
DEFAULT_MODEL = os.path.join(DEFAULT_MODEL_DIR, "MiniCPM-V-4_6-Q4_K_M.gguf")
DEFAULT_MMPROJ = os.path.join(DEFAULT_MODEL_DIR, "mmproj-model-f16.gguf")

DEFAULT_PROMPT = (
    "请用中文简要描述这张图片中的场景、主要物体、人物活动和环境，"
    "输出一段自然的解说文字（50-100字），不要输出 markdown 或列表。"
)

# ---------------- 输出清洗（只读复制） ----------------
_LLAMA_LOG_PREFIXES = (
    "llama_", "ggml_", "system_info", "main:", "build:", "load_tensors",
    "print_info", "sampler", "generate:", "sample:", "n_predict", "repeat_last_n",
    "n_ctx", "n_batch", "n_ubatch", "kv cache", "model size", "arch =",
    "encode :", "decode :", "prompt eval", "eval time", "load time",
    "total time", "timings", "llama_perf", "count of tokens", "special tokens",
    "vocab", "eos", "bos", "blank", "usage", "mtmd:", "image_min", "image_max",
    "clip_", "mmproj",
)
_SPECIAL_TOKENS = (
    "<|im_start|>assistant", "<|im_start|>user", "<|im_start|>system",
    "<|im_end|>", "<|im_start|>", "</s>", "<s>",
    "<vision_start>", "<vision_end>", "<user>", "<assistant>",
)
_ROLE_WORDS = ("user", "assistant", "system")
_TIMESTAMP_RE = re.compile(r"^\s*\d{1,2}:\d{2}(:\d{2})?(\.\d+)?(\s|$)")
_DATETIME_RE = re.compile(r"^\s*\d{4}-\d{2}-\d{2}")


def _is_log_line(line: str) -> bool:
    s = line.strip()
    low = s.lower()
    if not s:
        return True
    if _TIMESTAMP_RE.match(s) or _DATETIME_RE.match(s) or s.startswith("0."):
        return True
    return any(low.startswith(p) for p in _LLAMA_LOG_PREFIXES)


def _is_role_line(line: str) -> bool:
    return line.strip().lower() in _ROLE_WORDS


def clean_answer(raw: str) -> str:
    if not raw:
        return ""
    out = raw
    if "<think>" in out and "</think>" in out:
        out = out.split("</think>", 1)[1]
    for tok in _SPECIAL_TOKENS:
        out = out.replace(tok, "")
    lines = []
    for l in out.splitlines():
        s = l.strip()
        if not s or _is_log_line(l) or _is_role_line(l):
            continue
        low = s.lower()
        if low.startswith("user:"):
            continue
        if low.startswith(("assistant:", "system:")):
            s = s.split(":", 1)[1].strip()
            if not s:
                continue
        lines.append(s)
    return "\n".join(lines).strip()


# ---------------- Captioner ----------------
class Captioner:
    """MiniCPM-V-4.6 图像解说器（llama.cpp mtmd-cli 子进程，CPU）。"""

    def __init__(self, cli: str = DEFAULT_CLI, model: str = DEFAULT_MODEL,
                 mmproj: str = DEFAULT_MMPROJ, n_predict: int = 160,
                 ngl: int = 0, timeout: float = 180.0) -> None:
        self.cli = cli
        self.model = model
        self.mmproj = mmproj
        self.n_predict = n_predict
        self.ngl = ngl
        self.timeout = timeout
        self._lock = threading.Lock()
        self._last_elapsed = 0.0

    def missing(self) -> list[str]:
        m: list[str] = []
        if not os.path.isfile(self.cli):
            m.append(f"CLI 不存在: {self.cli}")
        if not os.path.isfile(self.model):
            m.append(f"模型不存在: {self.model}")
        if not os.path.isfile(self.mmproj):
            m.append(f"mmproj 不存在: {self.mmproj}")
        return m

    def ready(self) -> bool:
        return not self.missing()

    def status(self) -> str:
        m = self.missing()
        return "captioner-ready (CPU)" if not m else "captioner-unavailable(" + "; ".join(m) + ")"

    @property
    def last_elapsed(self) -> float:
        return self._last_elapsed

    def caption(self, frame, prompt: str = DEFAULT_PROMPT) -> str:
        """对 BGR 帧生成中文解说；失败抛 RuntimeError。"""
        if frame is None or frame.size == 0:
            raise ValueError("空帧无法解说")
        if not self.ready():
            raise RuntimeError("解说模型未就绪: " + self.status())
        with self._lock:   # 串行化推理（模型单实例）
            fd, tmp = tempfile.mkstemp(suffix=".jpg")
            os.close(fd)
            try:
                cv2.imwrite(tmp, frame)
                if not os.path.isfile(tmp):
                    raise RuntimeError("临时图片写入失败")
                cmd = [
                    self.cli, "-m", self.model, "--mmproj", self.mmproj,
                    "--image", tmp, "--prompt", prompt,
                    "-ngl", str(self.ngl), "-n", str(self.n_predict),
                ]
                t0 = time.time()
                try:
                    proc = subprocess.run(cmd, capture_output=True, text=True,
                                          timeout=self.timeout,
                                          encoding="utf-8", errors="replace")
                except subprocess.TimeoutExpired:
                    raise TimeoutError(f"解说推理超时（{self.timeout}s）") from None
                self._last_elapsed = time.time() - t0
                if proc.returncode != 0:
                    raise RuntimeError(
                        f"mtmd-cli 失败（rc={proc.returncode}）: {(proc.stderr or '')[:200]}")
                out = proc.stdout or ""
                ans = clean_answer(out)
                if not ans:
                    raise RuntimeError(
                        "解说无输出（stderr: %s）" % (proc.stderr or "")[:200])
                return ans
            finally:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
