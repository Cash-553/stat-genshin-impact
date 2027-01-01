# -*- coding: utf-8 -*-
"""日历选择弹窗测试。

要钉住的：
    ① 标题/大标题写法（跟用户参考图一致：`2026年10月12日周一`）
    ② 初始选中 = 传进去那天
    ③ ‹ › 换月；跨年要正确（1 月往前 = 上一年 12 月）
    ④ 点某一天 → 选中它、大标题跟着变、`selected_text()` 是 ISO 格式
    ⑤ 每个月的天数对（含闰年 2 月 29 天）—— 少一天就选不到那天了
    ⑥ 日期格子是**正方形**（圆角一半 = 正圆，跟参考图那个圆一样）

跑法：python _morph\\test_calendar.py
"""
import calendar
import datetime as dt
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

import smoke_env                                   # noqa: E402  ★ 必须第一个
smoke_env.setup()

from PySide6.QtWidgets import QApplication          # noqa: E402
APP = QApplication.instance() or QApplication([])

import qt_dlg_calendar as CAL                      # noqa: E402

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


def mk(d):
    dlg = CAL.CalendarDialog(None, 150, date=d)
    dlg.show()
    for _ in range(6):
        APP.processEvents()
    return dlg


def main():
    print("=" * 70)
    print("  日历选择弹窗")
    print("=" * 70)

    # ① ②
    d = mk(dt.date(2026, 10, 12))
    check("① 窗口标题是「选择日期」", d.title_label.text(), "选择日期")
    check("① 大标题写法", d.head.text(), "2026年10月12日周一")
    check("② 初始选中 = 传进去那天", d.selected_text(), "2026-10-12")
    check("① 月份按钮写着年月", d.month_btn.text().startswith("2026年10月"), True,
          note=d.month_btn.text())

    # ⑤ 天数对得上（10 月 31 天、闰年 2 月 29 天、平年 2 月 28 天）
    check("⑤ 2026-10 有 31 个日期格子", len(d._day_btns), 31)
    d2 = mk(dt.date(2024, 2, 1))
    check("⑤ 2024-02（闰年）有 29 个格子", len(d2._day_btns), 29)
    d3 = mk(dt.date(2026, 2, 1))
    check("⑤ 2026-02（平年）有 28 个格子", len(d3._day_btns), 28)
    d2.hide()
    d3.hide()

    # ⑥ 正方形格子（圆角一半 → 正圆）
    b = list(d._day_btns.values())[0]
    check("⑥ 日期格子是正方形（宽=高）", b.width() == b.height(), True,
          note=f"{b.width()}x{b.height()}")
    check("⑥ 选中那天是强调色圆底",
          "border-radius" in d._day_btns[12].styleSheet()
          and "background" in d._day_btns[12].styleSheet(), True)

    # ③ 换月 / 跨年
    d._shift_month(1)
    check("③ 下一月", d.month_btn.text().startswith("2026年11月"), True,
          note=d.month_btn.text())
    d._shift_month(-3)
    check("③ 往回跨年（11 月 -3 = 8 月）",
          d.month_btn.text().startswith("2026年8月"), True, note=d.month_btn.text())
    d._goto_month(2026, 1)
    d._shift_month(-1)
    check("③ 1 月往前 = 上一年 12 月",
          d.month_btn.text().startswith("2025年12月"), True, note=d.month_btn.text())
    d._goto_month(2026, 12)
    d._shift_month(1)
    check("③ 12 月往后 = 下一年 1 月",
          d.month_btn.text().startswith("2027年1月"), True, note=d.month_btn.text())

    # ④ 选一天
    d._goto_month(2026, 10)
    d._choose(dt.date(2026, 10, 1))
    check("④ 点 1 号 → 选中它", d.selected_text(), "2026-10-01")
    check("④ 大标题跟着变", d.head.text(), "2026年10月1日周四")
    d._choose(dt.date(2026, 10, 31))
    check("④ 点 31 号 → 选中它", d.selected_text(), "2026-10-31")
    check("④ ISO 格式（10 位、带短横线）",
          len(d.selected_text()) == 10 and d.selected_text().count("-") == 2, True)

    # ⑤ 星期列对齐：1 号落在正确的星期几那一列
    d._goto_month(2026, 11)      # 2026-11-01 是周日 → 第 0 列
    b1 = d._day_btns[1]
    idx = d.grid.indexOf(b1)
    row, col, _rs, _cs = d.grid.getItemPosition(idx)
    check("⑤ 2026-11-01（周日）在第 0 列（日）",
          col, (dt.date(2026, 11, 1).weekday() + 1) % 7,
          note=f"周日={0}")
    d.hide()

    print()
    print("=" * 70)
    ok = all(RESULTS)
    print(f"[{'PASS' if ok else 'FAIL'}] {RESULTS.count(True)} / {len(RESULTS)} 条断言通过")
    print("=" * 70)
    return 0 if ok else 1


if __name__ == "__main__":
    code = main()
    smoke_env.finish(code == 0)
    sys.exit(code)
