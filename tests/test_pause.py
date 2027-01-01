# -*- coding: utf-8 -*-
"""实测「暂停 / 继续」：真的建窗口、真的点按钮、真的看数据有没有被清。"""
import os
import pathlib
import queue
import shutil
import sys
from pathlib import Path as _P
_ROOT = _P(__file__).resolve().parent.parent
for _d in ("core", "services", "ui", "tests"):
    _p = str(_ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import tempfile
import threading
import time

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QPA_FONTDIR"] = r"C:\Windows\Fonts"      # 必须在 import PySide6 之前
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, r"E:\收益识别(新)\core")
sys.path.insert(0, r"E:\收益识别(新)\ui")

TMP = pathlib.Path(tempfile.mkdtemp())
import config_manager as cm                       # noqa: E402
cm.CONFIG_DIR = TMP
cm.SETTINGS_FILE = TMP / "settings.json"
import paths
paths.app_dir = lambda: TMP
import json                                        # noqa: E402
s = dict(cm.DEFAULT_SETTINGS)
s["bg_color"] = "经典深黑"
s["region"] = {"x": 0, "y": 0, "w": 100, "h": 100}   # 让它不用真找游戏窗口
json.dump(s, open(TMP / "settings.json", "w", encoding="utf-8"), ensure_ascii=False)

import bar_items, detect_log, materials_db, names_db  # noqa: E402
for m in (bar_items, detect_log, materials_db, names_db):
    if hasattr(m, "DATA_DIR"):
        m.DATA_DIR = TMP / "data"
    for attr in ("ITEMS_FILE", "PRESETS_FILE", "LOG_FILE"):
        if hasattr(m, attr):
            setattr(m, attr, TMP / "data" / pathlib.Path(getattr(m, attr)).name)
(TMP / "data").mkdir(parents=True, exist_ok=True)

from PySide6.QtWidgets import QApplication        # noqa: E402
app = QApplication([])

import runner                                 # noqa: E402
import qt_window                                   # noqa: E402


class FakeDet:
    last_event = None

    def tick(self):
        time.sleep(0.01)

    def close(self):
        pass


runner.find_game_window = lambda: 12345
runner.make_detector = lambda region, settings, stats: FakeDet()
runner.prewarm_ocr = lambda: None
runner.apply_live_settings = lambda det, settings: None

w = qt_window.MainWindow()
w.show()
for _ in range(6):
    app.processEvents()

page = None
for p in w.pages:
    if type(p).__name__ == "PageLaunch":
        page = p
w.show_page(0)
for _ in range(4):
    app.processEvents()
print("  找到启动页:", page is not None and type(page).__name__)
print()

st = w.state
print("  初始:      monitoring=%s paused=%s  按钮=%r/%r" % (
    st.monitoring, st.paused, page.start_btn.text(), page.pause_btn.text()))
assert page.pause_btn.isVisible() is False, "未监测时不该显示暂停按钮"

# ---- 开始 ----
page._on_start()
for _ in range(6):
    app.processEvents()
print("  开始后:    monitoring=%s paused=%s  按钮=%r/%r  暂停键可见=%s" % (
    st.monitoring, st.paused, page.start_btn.text(), page.pause_btn.text(),
    page.pause_btn.isVisible()))

sess0 = st._sess_start_ts
snap0 = st._sess_snapshot
nrec0 = len(w.state.stats.materials)
time.sleep(0.4)

# ---- 暂停 ----
page._on_pause()
for _ in range(6):
    app.processEvents()
print("  暂停后:    monitoring=%s paused=%s  按钮=%r/%r" % (
    st.monitoring, st.paused, page.start_btn.text(), page.pause_btn.text()))
print("             会话没被清: _sess_start_ts 没变 = %s" % (st._sess_start_ts == sess0))
print("             快照没被清:  _sess_snapshot 没变 = %s" % (st._sess_snapshot == snap0))
print("             统计卡片还在显示 = %s" % page.stat_card.isVisible())

# ---- 继续 ----
page._on_pause()
for _ in range(6):
    app.processEvents()
print("  继续后:    monitoring=%s paused=%s  按钮=%r/%r" % (
    st.monitoring, st.paused, page.start_btn.text(), page.pause_btn.text()))
print("             还是同一段会话 = %s" % (st._sess_start_ts == sess0))

# ---- 停止 ----
before = len(w.state.stats.materials)
page._on_start()
for _ in range(6):
    app.processEvents()
print("  停止后:    monitoring=%s paused=%s  按钮=%r/%r  暂停键可见=%s" % (
    st.monitoring, st.paused, page.start_btn.text(), page.pause_btn.text(),
    page.pause_btn.isVisible()))
print()

# 暂停期间有没有误写收益记录？
import records                                 # noqa: E402
try:
    recs = records.load_sessions()
    print("  收益记录条数:", len(recs) if hasattr(recs, '__len__') else recs)
except Exception as e:
    print("  收益记录读取:", e)

shutil.rmtree(TMP, ignore_errors=True)
print("\n  ✅ 全部跑通，没有崩溃")
