# -*- coding: utf-8 -*-
"""模拟检测到新版本，把提示效果渲染出来看看。

顺便验证：
- 侧栏左下角文字变成「检测到新版本」
- 颜色确实在 白 ↔ 红 之间来回
- 设置里「其它」标签 + 「版本更新」那一行都挂上了红点
- 关掉之后能恢复成 V0.9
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

TMP = pathlib.Path(HERE) / "_morph" / "_tmp_upd"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)
cm.CONFIG_DIR = TMP
cm.SETTINGS_FILE = TMP / "settings.json"
import paths
paths.app_dir = lambda: TMP

from PySide6.QtCore import Qt, QRect                 # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter   # noqa: E402
from PySide6.QtWidgets import QApplication           # noqa: E402

app = QApplication(sys.argv)

import qt_window                                      # noqa: E402
import qt_pages                                       # noqa: E402
import updater_client                                      # noqa: E402

RESULTS = []


def check(tag, got, want):
    ok = got == want
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {tag}")
    if not ok:
        print(f"      实际 {got!r}   期望 {want!r}")


print("=" * 64)
print("多渠道路径")
print("=" * 64)
srcs = updater_client.sources_for("auto")
chs = [c for c, _ in srcs]
check("自动模式会同时试 Gitee 和 GitHub", ("gitee" in chs and "github" in chs), True)
print(f"    尝试顺序：{chs}")
check("单渠道模式只试那一个", [c for c, _ in updater_client.sources_for("github")],
      ["github"])

print()
print("=" * 64)
print("侧栏提示")
print("=" * 64)

w = qt_window.MainWindow()
w.resize(1180, 820)
w.show()
for _ in range(6):
    app.processEvents()

sb = w.sidebar
check("初始文字是 V+版本号", sb.ver_label.text(), "V" + qt_pages.VERSION)

w.set_update_available(True, "9.9")
for _ in range(3):
    app.processEvents()
check("检测到新版本后文字变了", sb.ver_label.text(), "检测到新版本")
check("闪烁定时器在跑", sb._upd_timer.isActive(), True)
check("提示气泡写了版本号", "9.9" in sb.ver_label.toolTip(), True)

# 采 4 个阶段的颜色
strip = []
sb._upd_t = 0.0
for i in range(5):
    sb._blink_tick()
    m = sb.ver_label.styleSheet()
    col = m.split("color:")[1].split(";")[0] if "color:" in m else "?"
    strip.append(col)
    for _ in range(8):
        sb._blink_tick()
print(f"    一个来回的颜色：{strip}")
check("颜色确实在变（不是固定色）", len(set(strip)) > 1, True)
check("出现过接近白色和接近红色", 
      any(c.upper().startswith("#F") or c.upper().startswith("#E") for c in strip)
      and any(c.upper().startswith("#D") or c.upper().startswith("#C") or
              c.upper().startswith("#E0") for c in strip), True)

print()
print("=" * 64)
print("设置页红点")
print("=" * 64)
# ⚠ 先切到设置页 —— 页面没显示时，里面的控件 isVisible() 永远是 False
w.show_page(3)
sp = w.pages[3]
sp._on_tab(sp.TABS.index("升级"))
for _ in range(6):
    app.processEvents()
check("「升级」标签的红点显示了", sp._tab_dots["升级"].isVisible(), True)
check("「版本更新」那一行的红点显示了", sp._tabs["升级"].update_dot.isVisible(), True)
check("侧栏「设置」导航项的红点显示了",
      sb.nav_dots["设置"].isVisible(), True)
print(f"    「升级」标签红点位置：{sp._tab_dots['升级'].geometry()}")
print(f"    标签按钮尺寸：{sp._tab_btns[sp.TABS.index('升级')].size()}")

print()
print("=" * 64)
print("渲染截图")
print("=" * 64)
out = pathlib.Path(HERE) / "_morph"
out.mkdir(parents=True, exist_ok=True)

# 1) 侧栏左下角：闪 4 个阶段，横向拼一张
sb._upd_t = 0.0
phase_w, phase_h = 200, 54
strip_img = QImage(phase_w * 4, phase_h, QImage.Format_ARGB32)
strip_img.fill(QColor("#0F1115"))
sp2 = QPainter(strip_img)
for i in range(4):
    sb._blink_tick()
    for _ in range(8):
        sb._blink_tick()
    for _ in range(3):
        app.processEvents()
    full = QImage(w.width(), w.height(), QImage.Format_ARGB32)
    full.fill(0)
    w.render(full)
    crop = full.copy(QRect(0, w.height() - phase_h - 10, phase_w, phase_h))
    sp2.drawImage(i * phase_w, 0, crop)
sp2.end()
strip_img.save(str(out / "_upd_blink.png"))
print("  闪烁四个阶段 →", out / "_upd_blink.png")

# 2) 整窗（侧栏是红的 + 设置页红点）
w.show_page(3)
for _ in range(6):
    app.processEvents()
full = QImage(w.width(), w.height(), QImage.Format_ARGB32)
full.fill(0)
w.render(full)
full.save(str(out / "_upd_full.png"))
print("  整窗效果 →", out / "_upd_full.png")

# 3) 开发者选项折叠卡片（展开）
sp._tabs["开发"].dev_acc.setVisible(True)
if not sp._tabs["开发"].dev_acc._open:
    sp._tabs["开发"].dev_acc._toggle()
for _ in range(8):
    app.processEvents()
print(f"    开发者折叠卡片有 {len(sp._tabs["开发"].dev_acc.item_cards)} 张子卡片：")
for c in sp._tabs["开发"].dev_acc.item_cards:
    print(f"      · {c.title_label.text()}")
full = QImage(w.width(), w.height(), QImage.Format_ARGB32)
full.fill(0)
w.render(full)
full.save(str(out / "_upd_dev.png"))
print("  开发者选项 →", out / "_upd_dev.png")

print()
print("=" * 64)
print("关掉之后恢复")
print("=" * 64)
w.set_update_available(False)
for _ in range(3):
    app.processEvents()
check("文字恢复成 V+版本号", sb.ver_label.text(), "V" + qt_pages.VERSION)
check("闪烁定时器停了", sb._upd_timer.isActive(), False)
check("「升级」红点隐藏了", sp._tab_dots["升级"].isVisible(), False)

shutil.rmtree(TMP, ignore_errors=True)
print()
print("=" * 64)
print("全部通过 ✓" if all(RESULTS) else f"有 {RESULTS.count(False)} 项失败 ✗")
print("=" * 64)
raise SystemExit(0 if all(RESULTS) else 1)
