# -*- coding: utf-8 -*-
"""验证自定义颜色：下拉框里有「自定义颜色…」，hex 值能正确回显。"""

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

TMP = pathlib.Path(HERE) / "_morph" / "_tmp_color"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)
cm.CONFIG_DIR = TMP
cm.SETTINGS_FILE = TMP / "settings.json"
import paths
paths.app_dir = lambda: TMP

from PySide6.QtWidgets import QApplication       # noqa: E402

app = QApplication(sys.argv)

import qt_window                                   # noqa: E402
import qt_pages                                    # noqa: E402

RESULTS = []


def check(title, got, want):
    ok = got == want
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {title}")
    if not ok:
        print(f"      实际 {got!r}")
        print(f"      期望 {want!r}")


w = qt_window.MainWindow()
w.resize(1180, 820)
w.show()
for _ in range(6):
    app.processEvents()
w.show_page(3)
page = w.pages[3]
atab = page._tabs["外观"]
page._on_tab(0)
for _ in range(6):
    app.processEvents()

print("=" * 60)
print("下拉框内容")
print("=" * 60)
bg_items = [atab.bg_dd.itemText(i) for i in range(atab.bg_dd.count())]
ac_items = [atab.accent_dd.itemText(i) for i in range(atab.accent_dd.count())]
check("背景颜色最后一项是「自定义颜色…」", bg_items[-1], qt_pages.CUSTOM_COLOR)
check("强调色最后一项是「自定义颜色…」", ac_items[-1], qt_pages.CUSTOM_COLOR)
print(f"    背景颜色选项：{bg_items}")
print(f"    强调色选项：  {ac_items}")

print()
print("=" * 60)
print("自定义 hex 回显")
print("=" * 60)
atab._set_combo_silently(atab.bg_dd, "#336699")
check("设成 #336699 后下拉框显示自定义项",
      atab.bg_dd.currentText(), "自定义 #336699")
check("自定义项被插在「自定义颜色…」前面",
      atab.bg_dd.itemText(atab.bg_dd.count() - 1), qt_pages.CUSTOM_COLOR)

atab._set_combo_silently(atab.bg_dd, "经典深黑")
check("切回预设名", atab.bg_dd.currentText(), "经典深黑")

print()
print("=" * 60)
print("颜色真的生效")
print("=" * 60)
before = qt_pages.T.BG
atab.cfg.set("bg_color", "#336699")
qt_pages.T.reload_colors(atab.cfg.raw)
after = qt_pages.T.BG
check("reload_colors 之后主题背景色变了", before != after, True)
print(f"    {before} → {after}")

shutil.rmtree(TMP, ignore_errors=True)
print()
print("=" * 60)
print("全部通过 ✓" if all(RESULTS) else f"有 {RESULTS.count(False)} 项失败 ✗")
print("=" * 60)
raise SystemExit(0 if all(RESULTS) else 1)
