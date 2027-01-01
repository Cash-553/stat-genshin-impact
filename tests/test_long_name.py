# -*- coding: utf-8 -*-
"""验证：超长文件名不会再撑宽卡片。"""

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

TMP = pathlib.Path(HERE) / "_morph" / "_tmp_name"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)
cm.CONFIG_DIR = TMP
cm.SETTINGS_FILE = TMP / "settings.json"
import paths
paths.app_dir = lambda: TMP

from PySide6.QtWidgets import QApplication        # noqa: E402

app = QApplication(sys.argv)

import qt_window                                   # noqa: E402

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

RESULTS = []


def check(tag, got, want):
    ok = got == want
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {tag}")
    if not ok:
        print(f"      实际 {got}")
        print(f"      期望 {want}")


# 找到「自定义背景图片」那一行
row = None
lay = atab.v
for i in range(lay.count()):
    it = lay.itemAt(i)
    wd = it.widget()
    if wd is not None and getattr(wd, "title_label", None) is not None:
        if wd.title_label.text() == "自定义背景图片":
            row = wd
            break

check("找到「自定义背景图片」那一行", row is not None, True)

LONG = ("C:/Users/ASUS/Pictures/原神截图收藏/2026年09月/"
        "一个特别特别长的背景图文件名_测试用_abcdefghijklmnopqrstuvwxyz0123456789.png")
LONGER = LONG + "再长一截" * 20 + ".png"

atab._set_bg_name("")
for _ in range(4):
    app.processEvents()
w1 = row.minimumSizeHint().width()
t1 = atab.bg_name.text()

atab._set_bg_name(LONG)
for _ in range(4):
    app.processEvents()
w2 = row.minimumSizeHint().width()
t2 = atab.bg_name.text()

atab._set_bg_name(LONGER)
for _ in range(4):
    app.processEvents()
w3 = row.minimumSizeHint().width()
t3 = atab.bg_name.text()

print(f"    未设置：  行最小宽度 {w1}  标签 {t1!r}")
print(f"    长文件名：行最小宽度 {w2}  标签 {t2!r}")
print(f"    更长：    行最小宽度 {w3}  标签 {t3!r}")

check("文件名再长也不会把行撑得更宽（省略到固定长度）", w3, w2)
check("超长名字被省略显示", len(t3) <= 16, True)
check("完整文件名放进了提示气泡", atab.bg_name.toolTip(),
      os.path.basename(LONGER))
check("行最小宽度明显小于可视宽度（留足余量）",
      w3 < atab.width() - 100, True)

# 顺带看看整页最宽的一行有没有超出可视宽度
inner = atab
widest = 0
for i in range(lay.count()):
    it = lay.itemAt(i)
    wd = it.widget()
    if wd is not None:
        widest = max(widest, wd.minimumSizeHint().width())
print(f"    外观栏最宽一行 {widest}px，可视区 {inner.width()}px")
check("没有任何一行超出可视宽度", widest <= inner.width(), True)

shutil.rmtree(TMP, ignore_errors=True)
print()
print("=" * 64)
print("全部通过 ✓" if all(RESULTS) else f"有 {RESULTS.count(False)} 项失败 ✗")
print("=" * 64)
raise SystemExit(0 if all(RESULTS) else 1)
