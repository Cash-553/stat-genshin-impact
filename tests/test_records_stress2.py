# -*- coding: utf-8 -*-
"""补测：材料种类多少对「重建耗时」的影响（每次都先 GC + 把事件排空）。

前一次测量里「300 条 × 5 种材料 = 7601ms」明显不合理 —— 那是紧跟在
1200 条之后跑的，上一批 2 万多个控件的延迟销毁（deleteLater）算到了它头上。
这里每条都重新造数据、先 gc.collect() + processEvents() 再计时。
"""
import gc
import random
import sys
from pathlib import Path as _P
_ROOT = _P(__file__).resolve().parent.parent
for _d in ("core", "services", "ui", "tests"):
    _p = str(_ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import smoke_env                                   # noqa: E402
smoke_env.setup()

from PySide6.QtWidgets import QApplication         # noqa: E402

APP = QApplication.instance() or QApplication([])

sys.path.insert(0, str(HERE))
from test_records_stress import make_records, time_refresh   # noqa: E402


def settle():
    for _ in range(6):
        APP.processEvents()
    gc.collect()
    for _ in range(4):
        APP.processEvents()


def main():
    import qt_window
    win = qt_window.MainWindow()
    win.show()
    settle()
    page = win.pages[2]

    print("=" * 60)
    print("300 条记录：每条材料种类 vs 重建耗时（干净测量）")
    print("=" * 60)
    print(f"{'每条材料种类':>12} {'重建耗时':>12}   {'页面控件数':>10}")
    print("-" * 60)
    for kinds in (5, 40, 5, 40):
        make_records(300, mat_kinds=kinds)
        settle()
        t0 = time.perf_counter()
        page.refresh()
        t1 = time.perf_counter()
        settle()
        widgets = len(page.findChildren(__import__("PySide6.QtWidgets",
                                                   fromlist=["QWidget"]).QWidget))
        print(f"{kinds:>12} {(t1 - t0) * 1000:>10.0f}ms {widgets:>10}")
        # 顺便报一下材料行到底建了没有（懒加载的话应该是 0）
        filled = sum(1 for c in page._cards.values()
                     if getattr(getattr(c, "mats_box", None), "_filled", False))
        print(f"{'':>12} （其中已展开材料行的卡片：{filled} 张 —— 应该是 0）")

    try:
        win._shutdown()
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    code = main()
    smoke_env.finish(code == 0)
    sys.exit(code)
