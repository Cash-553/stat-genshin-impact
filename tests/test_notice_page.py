# -*- coding: utf-8 -*-
"""验证：公告页有内容时也能正常建卡片。

之前这里崩过 —— Accordion 第 5 个位置参数从 body_widget 改成了 items，
公告页还在用位置传，QWidget 被当成 items 去遍历 → TypeError。
开发时公告列表是空的，所以没暴露；打包版带了 notice.json 才崩。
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

TMP = pathlib.Path(HERE) / "_morph" / "_tmp_notice"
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

page = w.pages[4]          # 公告页
print(f"公告页类：{type(page).__name__}")

FAKE = [
    {"id": "t1", "title": "测试公告一", "time": "2026-09-21",
     "body": "这是正文。", "url": ""},
    {"id": "t2", "title": "测试公告二（很长很长的标题用来测试换行）",
     "time": "2026-09-20", "body": "第二段正文。\n支持换行。",
     "url": "https://example.com"},
]

ok = True
try:
    page.set_notices(FAKE)
    for _ in range(6):
        app.processEvents()
    print(f"  ✓ 有 2 条公告时建卡片成功")
except Exception as e:
    import traceback
    traceback.print_exc()
    print(f"  ✗ 崩了：{type(e).__name__}: {e}")
    ok = False

try:
    # 收起 / 展开一下，确认交互没坏
    acc = page.accs[0] if hasattr(page, "accs") and page.accs else None
    if acc is not None:
        acc._toggle()
        for _ in range(4):
            app.processEvents()
        print("  ✓ 展开公告卡片成功")
    else:
        print("  · 没找到 accs 列表，跳过展开测试")
except Exception as e:
    print(f"  ✗ 展开崩了：{type(e).__name__}: {e}")
    ok = False

try:
    page.set_notices([])         # 空列表要能清空
    for _ in range(4):
        app.processEvents()
    print("  ✓ 清空公告成功")
except Exception as e:
    print(f"  ✗ 清空崩了：{type(e).__name__}: {e}")
    ok = False

shutil.rmtree(TMP, ignore_errors=True)
print()
print("全部通过 ✓" if ok else "有失败 ✗")
raise SystemExit(0 if ok else 1)
