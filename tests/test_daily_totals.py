# -*- coding: utf-8 -*-
"""「每日收益」汇总的测试（svc_daily.daily_totals）。

要钉住的：
    ① 同一天的多段挂机**加起来**
    ② 没有收益的那天**直接跳过**（不出现零高柱子）
    ③ 范围过滤（近 7 天 / 近 30 天 / 全部）
    ④ 跨零点的段算在**开始那天**
    ⑤ 平均 / 合计 / 最高那天算得对
    ⑥ 空数据、坏记录不许炸

跑法：python _morph\\test_daily_totals.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / "core"), str(ROOT / "services"), str(ROOT / "tests")]

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import records as svc_records                                     # noqa: E402
import daily as svc_daily                                       # noqa: E402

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


def rec(start, mora=0, artifact=0, materials=None, seconds=600):
    return {"start": start, "end": start, "seconds": seconds, "mora": mora,
            "artifact": artifact, "materials": materials or {}}


FAKE = [
    # 今天：两段，要加起来
    rec("2026-10-04 09:00:00", mora=100, artifact=1, materials={"霓裳花": 2}),
    rec("2026-10-04 20:00:00", mora=200, artifact=2, materials={"薄荷": 3}),
    # 昨天：只有时长、没有收益 → 要跳过
    rec("2026-10-03 10:00:00", mora=0, artifact=0, materials={}),
    # 前天
    rec("2026-10-02 23:50:00", mora=50, artifact=0, materials={"琉璃百合": 1}),
    # 跨零点：22:00 开始、次日结束 —— 算在 10-01
    rec("2026-10-01 22:00:00", mora=10, artifact=0, materials={}, seconds=7200),
    # 很久以前（超出近 7 天）
    rec("2026-09-01 12:00:00", mora=999, artifact=9, materials={"薄荷": 1}),
    # 坏记录：没有 start
    {"mora": 777, "materials": {"薄荷": 1}},
    rec("", mora=888),
]


def main():
    print("=" * 68)
    print("  每日收益汇总")
    print("=" * 68)
    svc_records.load_sessions = lambda: list(FAKE)     # 打桩，不碰真数据

    rows, s = svc_daily.daily_totals(days=30, today="2026-10-04")
    print("\n  近 30 天：")
    for r in rows:
        print(f"    {r['date']}  摩拉 {r['mora']:>5}  狗粮 {r['artifact']}  "
              f"材料 {r['materials']}")
    print(f"    合计：摩拉 {s['mora']} 狗粮 {s['artifact']} 材料 {s['materials']}")

    check("① 同一天两段加起来（100+200）", rows[-1]["mora"], 300)
    check("① 同一天材料也加了（2+3）", rows[-1]["materials"], 5)
    check("① 同一天狗粮加了（1+2）", rows[-1]["artifact"], 3)
    check("② 没有收益的那天被跳过（10-03 不在里面）",
          [r["date"] for r in rows].count("2026-10-03"), 0)
    check("近 30 天里没有 09-01", any(r["date"] == "2026-09-01" for r in rows), False)
    check("④ 跨零点的段算在开始那天（10-01 有 10）",
          [r["mora"] for r in rows if r["date"] == "2026-10-01"], [10])
    check("⑥ 坏记录被忽略（没有 777/888）",
          any(r["mora"] in (777, 888) for r in rows), False)
    check("行数 = 4（10-01/02/04 有收益，10-03 跳过）", len(rows), 3,
          note=f"实际 {[r['date'] for r in rows]}")
    check("合计摩拉 = 100+200+50+10", s["mora"], 360)
    check("合计狗粮 = 1+2", s["artifact"], 3)
    check("合计材料 = 2+3+1", s["materials"], 6)
    check("有数据天数 = 3", s["days"], 3)
    check("平均摩拉 = 360/3", s["avg_mora"], 120)
    check("最高那天 = 10-04（300）", s["peak"]["date"], "2026-10-04")

    print("\n  近 7 天（截止 10-04 → 从 09-28 起）：")
    rows7, s7 = svc_daily.daily_totals(days=7, today="2026-10-04")
    check("近 7 天还是 3 天（09-01 被排除）", len(rows7), 3)
    check("近 7 天合计 = 360", s7["mora"], 360)

    print("\n  按月看（用户 2026-10-04 要求改成的口径）：")
    only10, s10 = svc_daily.daily_totals(month="2026-10", today="2026-10-04")
    check("2026-10 只剩 10-04 / 10-02 / 10-01 三天", len(only10), 3,
          note=str([r["date"] for r in only10]))
    check("2026-10 合计 = 100+200+50+10", s10["mora"], 360)
    check("2026-10 不含 09-01", any(r["date"].startswith("2026-09") for r in only10),
          False)
    only09, s09 = svc_daily.daily_totals(month="2026-09", today="2026-10-04")
    check("2026-09 只剩 09-01", [r["date"] for r in only09], ["2026-09-01"])
    check("2026-09 合计 = 999", s09["mora"], 999)
    empty, sE0 = svc_daily.daily_totals(month="2026-08", today="2026-10-04")
    check("没有数据的月份为空", (empty, sE0["mora"]), ([], 0))

    print("\n  月份下拉的选项（有收益的月份，新的在前）：")
    opts = svc_daily.month_options()
    check("选项 = [2026-10, 2026-09]", [o["key"] for o in opts],
          ["2026-10", "2026-09"])
    check("标签是人话", opts[0]["label"], "2026年10月")
    check("10 月摩拉合计 = 360", opts[0]["mora"], 360)
    check("9 月摩拉合计 = 999", opts[1]["mora"], 999)
    check("没有收益的月份不进选项（不含 2026-08）",
          any(o["key"] == "2026-08" for o in opts), False)
    check("选项里带天数（有数据的几天）", opts[0]["days"], 3)

    print("\n  近 2 天（10-03~10-04 → 只有 10-04 有收益）：")
    rows2, s2 = svc_daily.daily_totals(days=2, today="2026-10-04")
    check("只剩 1 天", [r["date"] for r in rows2], ["2026-10-04"])
    check("合计 = 300", s2["mora"], 300)

    print("\n  不限范围（days=None）：")
    rowsA, sA = svc_daily.daily_totals(today="2026-10-04")
    check("全部 4 天", len(rowsA), 4)
    check("含 09-01 的 999", sA["mora"], 360 + 999)

    print("\n  空数据：")
    svc_records.load_sessions = lambda: []
    rowsE, sE = svc_daily.daily_totals(days=30, today="2026-10-04")
    check("没有数据时 rows 为空", rowsE, [])
    check("合计 0", sE["mora"], 0)
    check("平均 0（不能除零）", sE["avg_mora"], 0)
    check("最高那天为 None", sE["peak"], None)
    check("日期区间为空字符串", (sE["from"], sE["to"]), ("", ""))

    print()
    print("=" * 68)
    print(f"[{'PASS' if all(RESULTS) else 'FAIL'}] "
          f"{RESULTS.count(True)} / {len(RESULTS)} 条断言通过")
    print("=" * 68)
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
