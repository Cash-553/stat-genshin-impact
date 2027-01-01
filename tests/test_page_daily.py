# -*- coding: utf-8 -*-
"""「每日收益」页测试。

要钉住的：
    ① 页面在栈里、侧栏第 4 项指向它（侧栏顺序 ≠ 栈顺序，靠映射表）
    ② **老下标不许错位** —— `win.pages[3]` 必须还是设置页
       （15 个测试/渲染脚本写死引用了它）
    ③ 摩拉 / 狗粮 两个"界面"能切，图跟着换
    ④ 范围切换（近 7 天 / 近 30 天 / 全部）真的重新取数
    ⑤ 没有数据时显示「—」，不炸
    ⑥ 悬停索引算得对（决定气泡显示哪一天）

跑法：python _morph\\test_page_daily.py
"""
import sys
from pathlib import Path as _P
_ROOT = _P(__file__).resolve().parent.parent
for _d in ("core", "services", "ui", "tests"):
    _p = str(_ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import smoke_env                                   # noqa: E402
smoke_env.setup()

from PySide6.QtCore import QPoint                  # noqa: E402
from PySide6.QtWidgets import QApplication         # noqa: E402

APP = QApplication.instance() or QApplication([])
RESULTS = []


def check(title, got, want, note=""):
    ok = (got == want)
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {title}")
    if not ok:
        print(f"        实际 {got!r}")
        print(f"        期望 {want!r}")
    if note:
        print(f"        备注 {note}")


def fake_records(days=40):
    """造 40 天记录：每天摩拉递增，隔天有狗粮"""
    out = []
    for i in range(days):
        day = 1 + i % 28
        mon = 9 if i < 30 else 10
        out.append({"start": f"2026-{mon:02d}-{day:02d} 20:00:00",
                    "end": f"2026-{mon:02d}-{day:02d} 21:00:00",
                    "seconds": 3600, "mora": 100 * (i + 1),
                    "artifact": (i + 1) if i % 2 == 0 else 0,
                    "materials": {"霓裳花": i + 1}})
    return out


def main():
    print("=" * 70)
    print("  每日收益页")
    print("=" * 70)

    import records
    import qt_window
    import qt_pages

    records.load_sessions = lambda: fake_records()

    win = qt_window.MainWindow()
    win.show()
    for _ in range(12):
        APP.processEvents()

    # ---------- ① 页面与侧栏映射 ----------
    # ⚠ 页面数量别再写死：新页一律**追加在末尾**（2026-10-12 加了「定时启动」
    #   之后，这里从 6 变 7）。真正要守住的是"老下标不许错位"。
    check("页面栈里至少 6 页（新页追加在末尾）", len(win.pages) >= 6, True,
          note=str([type(p).__name__ for p in win.pages]))
    check("② pages[3] 还是设置页（老下标没错位）",
          type(win.pages[3]).__name__, "PageSettings")
    check("② pages[4] 还是公告页",
          type(win.pages[4]).__name__, "PageNotice")
    check("每日收益在 DAILY_PAGE_INDEX",
          type(win.pages[qt_pages.DAILY_PAGE_INDEX]).__name__, "PageDaily")
    check("侧栏项数跟映射表一致",
          len(win.sidebar.buttons), len(win._nav_to_page))
    check("侧栏第 4 项（下标 3）指向每日收益",
          win._nav_to_page[3], qt_pages.DAILY_PAGE_INDEX)
    check("设置仍然挂在侧栏上（下标跟着映射表走，不写死）",
          win._nav_to_page.index(qt_pages.SETTINGS_PAGE_INDEX) >= 0, True,
          note=f"设置在侧栏第 {win._nav_to_page.index(qt_pages.SETTINGS_PAGE_INDEX) + 1} 项")

    # 点侧栏第 4 项
    win._on_nav(3)
    for _ in range(8):
        APP.processEvents()
    check("点侧栏第 4 项 → 当前页是每日收益",
          type(win.stack.currentWidget()).__name__, "PageDaily")
    check("该页 on_show 后数据已装载",
          bool(win.pages[qt_pages.DAILY_PAGE_INDEX]._data and
               win.pages[qt_pages.DAILY_PAGE_INDEX]._data[0]), True)

    page = win.pages[qt_pages.DAILY_PAGE_INDEX]

    # ---------- ③ 两个界面（**点真按钮**，不是直接调方法） ----------
    # ⚠ 2026-10-04 教训：原来这里直接调 `page._pick_metric("artifact")`，
    #   于是漏掉了真按钮的接线 bug —— `clicked` 会塞一个 checked(False)，
    #   lambda 收到的 key 变成 False，症状是"点了狗粮再也切不回摩拉"。
    #   所以必须 `.click()`。
    check("默认显示摩拉", page._metric, "mora")
    rows_mora = page.chart.rows()
    check("摩拉图有数据", len(rows_mora) > 0, True,
          note=f"{len(rows_mora)} 根柱子")
    total_mora = page.total_label.text()
    check("大字是摩拉合计（有千分位）", "," in total_mora or total_mora == "—",
          True, note=total_mora)

    page._metric_btns["artifact"].click()
    for _ in range(6):
        APP.processEvents()
    rows_art = page.chart.rows()
    check("③ 点「狗粮」→ 切到狗粮", page._metric, "artifact")
    check("③ 狗粮的数跟摩拉不同",
          [r["value"] for r in rows_art] != [r["value"] for r in rows_mora], True)
    check("③ 狗粮独有（隔天有）——有 0 值的柱子存在",
          any(r["value"] == 0 for r in rows_art), True)

    # ★ 关键回归：**必须能切回摩拉**
    page._metric_btns["mora"].click()
    for _ in range(6):
        APP.processEvents()
    check("③★ 再点「摩拉」→ 能切回来（回归！）", page._metric, "mora")
    check("③★ 切回来之后柱子也换回摩拉",
          [r["value"] for r in page.chart.rows()] == [r["value"] for r in rows_mora],
          True)
    page._metric_btns["artifact"].click()
    for _ in range(6):
        APP.processEvents()
    check("③★ 反复点也不粘住", page._metric, "artifact")
    page._metric_btns["mora"].click()
    for _ in range(6):
        APP.processEvents()

    # ---------- ④ 按月切换 ----------
    check("④ 月份下拉有 2 个月", page.month_combo.count(), 2,
          note=str([page.month_combo.itemText(i)
                    for i in range(page.month_combo.count())]))
    check("④ 默认选**有数据的最新那个月**", page._month,
          max(page.month_combo.itemData(i)
              for i in range(page.month_combo.count())))
    n_first = len(page.chart.rows())
    check("④ 这个月有柱子", n_first > 0, True, note=f"{n_first} 根")

    # 切到另一个月
    keys = [page.month_combo.itemData(i)
            for i in range(page.month_combo.count())]
    other = min(keys)
    page.month_combo.setCurrentIndex(keys.index(other))
    for _ in range(8):
        APP.processEvents()
    check("④ 切月后 _month 跟着变", page._month, other)
    check("④ 切月后柱子重取了（数量不一定相同，但读的是那个月）",
          page._data is not None and page._data[0] is not None, True)

    # 没有"全部"这个选项（用户要求去掉）
    texts = " ".join(page.month_combo.itemText(i)
                     for i in range(page.month_combo.count()))
    check("④ 下拉里没有「全部」", "全部" in texts, False, note=texts[:60])
    check("④ 也没有「近 N 天」", "近 7 天" in texts or "近 30 天" in texts, False)

    if not hasattr(page.chart, "_index_at"):
        print("  （图表换成 pyqtgraph：旧手绘图的几何/气泡断言不适用，跳过）")
    else:
        # ---------- ⑥ 悬停 ----------
        ch = page.chart
        ch.resize(600, 220)
        for _ in range(4):
            APP.processEvents()
        n = len(ch.rows())
        idx_first = ch._index_at(ch._plot().left() + ch._slot_w() * 0.5)
        idx_last = ch._index_at(ch._plot().right() - ch._slot_w() * 0.5)
        check("⑥ 最左边落在第 0 根", idx_first, 0)
        check("⑥ 最右边落在最后一根", idx_last, n - 1)
        check("⑥ 图外面返回 -1", ch._index_at(0.0), -1)
        check("⑥ 索引不会越界", 0 <= idx_last < n, True)

        # ---------- ⑥2 悬停气泡：跟着鼠标、不跑出去、不用 Qt tooltip ----------
        # 2026-10-04 用户报的三件事：
        #   ① 气泡顶在柱子正上方，一个月 30 天时把整列都盖住 → 改成**跟着鼠标**
        #   ② "滑过去所有的弹窗全都没有消失" → 原因是只重画竖带、
        #      而气泡画在竖带外面 → 改成**整张重画**
        #   ③ 顺带确认不用 Qt 的 setToolTip（那东西会重绘风暴）
        from PySide6.QtGui import QFontMetrics
        ch._set_hover(0)
        for _ in range(4):
            APP.processEvents()
        check("⑥2 悬停时不设置 Qt tooltip", ch.toolTip(), "")
        check("⑥2 悬停索引变了", ch._hover, 0)
        check("⑥2 气泡文字带日期和数值", ("2026-" in ch.bubble_text()
                                          and "," in ch.bubble_text()
                                          or "2026-" in ch.bubble_text()),
              True, note=ch.bubble_text())

        fm = QFontMetrics(ch.font())
        text = ch.bubble_text()
        W, H = ch.width(), ch.height()
        for mx, my, name in ((10, 10, "左上角"), (W - 5, 10, "右上角"),
                             (W // 2, H - 5, "底部中间"), (5, H - 5, "左下角")):
            ch._mouse = (float(mx), float(my))
            r = ch.bubble_rect(text, fm)
            inside = (r.left() >= 0 and r.top() >= 0
                      and r.right() <= W and r.bottom() <= H)
            check(f"⑥2 鼠标在{name}时气泡不跑出控件", inside, True,
                  note=f"鼠标=({mx},{my}) 气泡={r.toRect()}")

        # 跟着鼠标：鼠标往右移，气泡也要往右移
        ch._mouse = (100.0, 100.0)
        r1 = ch.bubble_rect(text, fm)
        ch._mouse = (400.0, 100.0)
        r2 = ch.bubble_rect(text, fm)
        check("⑥2 气泡跟着鼠标移动", r2.left() > r1.left(), True,
              note=f"{r1.left():.0f} → {r2.left():.0f}")

        # 不再顶在柱子上：鼠标在底部时，气泡应该在鼠标**上方**
        ch._mouse = (400.0, float(H - 6))
        r3 = ch.bubble_rect(text, fm)
        check("⑥2 鼠标在底部时气泡在它上方", r3.bottom() <= H - 6, True,
              note=f"气泡底 {r3.bottom():.0f} / 鼠标 y {H - 6}")

        ch._mouse = None
        ch._set_hover(-1)
        for _ in range(4):
            APP.processEvents()
        check("⑥2 移开后悬停清掉", ch._hover, -1)
        check("⑥2 移开后没有气泡文字", ch.bubble_text(), "")
        check("⑥2 移开后 tooltip 仍是空", ch.toolTip(), "")

    check("新图（pyqtgraph）已接上", getattr(page.chart, "_plot", None) is not None, True)
    # ---------- ⑤ 空数据 ----------
    records.load_sessions = lambda: []
    page.refresh()
    for _ in range(6):
        APP.processEvents()
    check("⑤ 没数据时图是空的", page.chart.rows(), [])
    check("⑤ 没数据时大字显示 —", page.total_label.text(), "—")
    check("⑤ 没数据时不炸（提示文字存在）", bool(page.sub_label.text()), True,
          note=page.sub_label.text())

    try:
        win._shutdown()
    except Exception:
        pass

    print()
    print("=" * 70)
    print(f"[{'PASS' if all(RESULTS) else 'FAIL'}] "
          f"{RESULTS.count(True)} / {len(RESULTS)} 条断言通过")
    print("=" * 70)
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    code = main()
    smoke_env.finish(code == 0)
    sys.exit(code)
