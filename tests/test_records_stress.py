# -*- coding: utf-8 -*-
"""量一量「收益记录」页在**记录很多**的时候到底卡不卡（2026-09-29）。

用户要求：不要做成 App 里的功能，只要知道会不会卡。
所以这个脚本只在**临时数据目录**里灌假记录（`SMOKE_TMP` 指到 %TEMP%），
**绝不碰你真实的 data/sessions.json**。

量三件事：
  ① 切到「收益记录」页重建列表要多久（这就是"点开卡不卡"）
  ② 记录数一样、但每条材料种类从 5 种变 40 种，时间会不会跟着涨
     （懒加载之后**不应该**涨 —— 这是上一轮优化的关键）
  ③ 数据没变时再切回这一页（应该几乎不花时间）

跑法：
    $env:PYTHONDONTWRITEBYTECODE='1'
    $env:SMOKE_TMP="$env:TEMP\\statgi_smoke"
    python _morph\\test_records_stress.py
"""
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

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

APP = QApplication.instance() or QApplication([])

POOL = ["破损的面具", "牢固的箭簇", "脆弱的骨片", "士官的徽记", "霜仙花",
        "浊水的一掬", "地脉的旧枝", "导能绘卷", "混沌回路", "褪色红绸",
        "史莱姆凝液", "历战的箭簇", "微光花蜜", "骗骗花蜜", "寻宝鸦印"]


def make_records(n, mat_kinds=8):
    """造 n 条假记录（只在临时目录里）"""
    import records
    base = time.time() - n * 3600
    out = []
    for i in range(n):
        st = base + i * 3600
        en = st + random.randint(600, 7200)
        mats = {}
        for _ in range(random.randint(max(1, mat_kinds - 3), mat_kinds)):
            mats[random.choice(POOL)] = random.randint(1, 60)
        rec = records.make_record(st, en, int(en - st),
                                      random.randint(0, 300_000),
                                      random.randint(0, 60), mats)
        rec["name"] = f"压测#{i + 1:04d}"
        out.append(rec)
    records.save_sessions(out)
    return out


def time_refresh(page):
    t0 = time.perf_counter()
    page.refresh()
    t1 = time.perf_counter()
    APP.processEvents()
    return (t1 - t0) * 1000.0


def main():
    import qt_window
    import records

    win = qt_window.MainWindow()
    win.show()
    for _ in range(10):
        APP.processEvents()
    page = win.pages[2]                            # 第 2 页 = 收益记录

    print("=" * 72)
    print("收益记录页：记录越多，切过去要多久（毫秒）")
    print("=" * 72)
    print(f"{'记录数':>7} {'重建耗时':>10} {'页面控件数':>12}   感觉")
    print("-" * 72)

    rows = []
    for n in (0, 50, 100, 200, 300, 500, 800, 1200):
        make_records(n, mat_kinds=10)
        ms = time_refresh(page)
        widgets = len(page.findChildren(QWidget))
        if ms < 100:
            feel = "顺手，感觉不到"
        elif ms < 300:
            feel = "轻微延迟（还能接受）"
        elif ms < 800:
            feel = "明显卡一下"
        else:
            feel = "★ 卡顿（点了要等）"
        rows.append((n, ms, widgets, feel))
        print(f"{n:>7} {ms:>9.0f}ms {widgets:>12}   {feel}")

    print()
    print("=" * 72)
    print("同样 300 条记录，但每条材料种类不同（看懒加载有没有生效）")
    print("=" * 72)
    print(f"{'每条材料种类':>12} {'重建耗时':>10}")
    print("-" * 72)
    for kinds in (5, 15, 40):
        make_records(300, mat_kinds=kinds)
        ms = time_refresh(page)
        print(f"{kinds:>12} {ms:>9.0f}ms")

    print()
    print("=" * 72)
    print("数据没变时，再切回这一页（应该几乎不花时间）")
    print("=" * 72)
    make_records(500, mat_kinds=10)
    time_refresh(page)                             # 先建一次
    t0 = time.perf_counter()
    page.on_show()
    APP.processEvents()
    t1 = time.perf_counter()
    print(f"  第二次 on_show：{(t1 - t0) * 1000:.1f}ms"
          "   （以前的写法这里也要重建一遍）")

    print()
    print("=" * 72)
    print("展开一条记录的「查看明细」（懒加载：这时才真建材料行）")
    print("=" * 72)
    make_records(300, mat_kinds=40)
    time_refresh(page)
    key = None
    try:
        import records as sr
        items = page._current_items()
        if items:
            key = sr.record_key(items[0])
    except Exception:
        pass
    card = page._cards.get(key) if key else None
    btn = None
    if card is not None:
        from qt_widgets import IconButton
        for b in card.findChildren(IconButton):
            if b.label is not None and b.label.text() == "查看明细":
                btn = b
                break
    if btn is not None:
        t0 = time.perf_counter()
        btn.clicked.emit()
        APP.processEvents()
        t1 = time.perf_counter()
        print(f"  展开耗时：{(t1 - t0) * 1000:.1f}ms"
              f"（这条有 {len(items[0].get('materials') or {})} 种材料）")
    else:
        print("  （没找到卡片/按钮，跳过）")

    try:
        win._shutdown()
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    code = main()
    smoke_env.finish(code == 0)
    sys.exit(code)
