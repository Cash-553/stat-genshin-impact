# -*- coding: utf-8 -*-
"""实测：msg_info 弹出的窗口是不是真的在主窗口正中间。

把主窗口故意挪到偏一点的位置，看弹窗跟不跟着走。
"""

import os
import pathlib
import shutil
import sys

from pathlib import Path as _P
_ROOT = _P(__file__).resolve().parent.parent
for _d in ("core", "services", "ui", "tests"):
    _p = str(_ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = r"E:\收益识别(新)\core"
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "ui"))

import config_manager as cm          # noqa: E402

TMP = pathlib.Path(HERE) / "_morph" / "_tmp_msg"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)
cm.CONFIG_DIR = TMP
cm.SETTINGS_FILE = TMP / "settings.json"
import paths
paths.app_dir = lambda: TMP

from PySide6.QtCore import QTimer                 # noqa: E402
from PySide6.QtWidgets import QApplication        # noqa: E402

app = QApplication(sys.argv)

import qt_window                                   # noqa: E402
from qt_widgets import msg_info                    # noqa: E402

w = qt_window.MainWindow()
w.resize(1180, 820)
w.show()
for _ in range(6):
    app.processEvents()

RESULTS = []


def check(tag, got, want):
    ok = got is want
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {tag}")
    if not ok:
        print(f"      实际 {got}")
        print(f"      期望 {want}")


def _probe_box(tag, box):
    g = w.frameGeometry()
    want = g.center()
    got = box.frameGeometry().center()
    dx, dy = abs(got.x() - want.x()), abs(got.y() - want.y())
    ok = dx <= 3 and dy <= 3
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {tag}")
    print(f"      主窗口中心 ({want.x()}, {want.y()})  弹窗中心 ({got.x()}, {got.y()})"
          f"  偏差 ({dx}, {dy})")
    box.accept()


def run_modal(tag, fn):
    """弹窗真的进 exec() 之后才量位置（旧版 singleShot 可能在 exec 之前就跑了 → 卡死）"""
    t = QTimer()
    seen = {"hit": False}

    def tick():
        box = QApplication.activeModalWidget()
        if box is None:
            return
        if not seen["hit"]:
            seen["hit"] = True
            _probe_box(tag, box)      # 量位置 + accept（第一次）
        else:
            box.accept()             # exec() 可能再弹一次 —— 继续关掉

    t.timeout.connect(tick)
    t.start(80)
    try:
        fn()
    finally:
        t.stop()
    if not seen["hit"]:
        print(f"  ✗ {tag}: 没找到弹窗")
        RESULTS.append(False)


print("=" * 64)
print("弹窗居中实测")
print("=" * 64)

for pos in ((200, 120), (700, 300), (0, 0)):
    w.move(*pos)
    for _ in range(4):
        app.processEvents()
    print(f"\n主窗口移到 {pos}，窗口几何 {w.frameGeometry()}")
    run_modal(str(pos), lambda: msg_info(w.pages[3], "测试", "这是一条测试提示"))

print()
print("=" * 64)
print("关键场景：改颜色 → rebuild_ui() 先把旧页面摘掉 → 再弹窗")
print("=" * 64)
for pos in ((250, 150), (650, 350)):
    if w.stack.currentIndex() != 3:
        w.show_page(3)
    w.move(*pos)
    for _ in range(6):
        app.processEvents()
    page = w.pages[3]
    print(f"\n主窗口移到 {pos}，窗口几何 {w.frameGeometry()}")
    # 这一步内部会 rebuild_ui()，旧页面会被摘掉 —— 就是线上出问题的路径
    run_modal(f"改颜色@{pos}",
              lambda: page._tabs["外观"]._apply_colors("bg_color", "深夜蓝",
                                                       display="深夜蓝"))

print()
print("=" * 64)
print("根因复现：传进去的控件已经跟窗口脱开了")
print("=" * 64)
from PySide6.QtWidgets import QWidget              # noqa: E402
from qt_widgets import _find_window                # noqa: E402

detached = QWidget()          # 没有父窗口，跟 rebuild_ui 之后的旧页面一样
check("没有父窗口时，也能找到主窗口当参照", _find_window(detached), w)

w.move(400, 250)
for _ in range(4):
    app.processEvents()
run_modal("脱开的控件", lambda: msg_info(detached, "测试", "父控件已经脱开窗口了"))

shutil.rmtree(TMP, ignore_errors=True)
print()
print("=" * 64)
print("全部通过 ✓" if all(RESULTS) else f"有 {RESULTS.count(False)} 项失败 ✗")
print("=" * 64)
raise SystemExit(0 if all(RESULTS) else 1)
