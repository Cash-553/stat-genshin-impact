# -*- coding: utf-8 -*-
"""子进程：打印当前 Qt 的缩放情况（给 test_ui_scale 用）。

跑法（父进程会用两种环境各跑一次）：
    python _morph\\_probe_scale_child.py
输出：一行 JSON
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtGui import QGuiApplication          # noqa: E402
from PySide6.QtWidgets import QApplication         # noqa: E402

app = QApplication.instance() or QApplication([])
scr = QGuiApplication.primaryScreen()
print(json.dumps({
    "env": os.environ.get("QT_SCALE_FACTOR", ""),
    "dpr": round(scr.devicePixelRatio(), 4) if scr else None,
    "dpi": round(scr.logicalDotsPerInch(), 2) if scr else None,
}, ensure_ascii=False))
