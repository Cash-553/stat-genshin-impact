# -*- coding: utf-8 -*-
"""「未登记」同名去重（2026-10-04 加的）。

背景：用户关录屏那 20 秒，录屏浮层的 4 个词（麦克风/亮点/游戏镜/配件门）
被反复认到，**同一个词被记了 8 条**，把识别日志和「识别明细」刷满。

要钉住的：
    ① 同一个名字 60 秒内只写一条日志（30 次 → 1 条）
    ② 不同名字各记各的（不能被"同名"规则连坐）
    ③ 窗口过了之后再出现，会写一条，并且带上"期间又出现 N 次"
    ④ 记账那几条**不受影响**（只是未登记的少写）

跑法：python _morph\\test_reject_dedupe.py
"""
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / "core"), str(ROOT / "tests")]
import smoke_env  # noqa: E402
smoke_env.setup()

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import detect_log                                     # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="statgi_reject_"))
detect_log.LOG_DIR = TMP
detect_log._current = None
detect_log._quiet = False

import stats as stats_mod                             # noqa: E402
from detect_accounting import Accounting              # noqa: E402

RESULTS = []


def check(title, got, want, note=""):
    ok = (got == want)
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {title}")
    print(f"        实际 {got!r}")
    if not ok:
        print(f"        期望 {want!r}")
    if note:
        print(f"        备注 {note}")


def log_lines():
    out = []
    for p in TMP.glob("*.log"):
        out += [ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
    return out


def main():
    print("=" * 66)
    print("  「未登记」同名去重")
    print("=" * 66)

    st = stats_mod.DailyStats(base_dir=TMP / "d")
    acc = Accounting(st, None, {"log_detections": True})

    print("\n---- ① 同一个词来 30 次 ----")
    for _ in range(30):
        acc.log_rejected("麦克风", 1, "麦克风")
    lines = log_lines()
    check("只写了 1 条", len(lines), 1, note=lines[0] if lines else "")

    print("\n---- ② 另一个词各记各的 ----")
    acc.log_rejected("亮点", 1, "亮点")
    lines = log_lines()
    check("现在 2 条（不同名字不连坐）", len(lines), 2)

    print("\n---- ③ 窗口过了之后再来 ----")
    # 直接把"上次记录时间"往前拨 61 秒，模拟时间流逝（不真等）
    acc._rejected["麦克风"][0] -= 61
    acc.log_rejected("麦克风", 1, "麦克风")
    lines = log_lines()
    check("又写了一条（共 3 条）", len(lines), 3)
    last = lines[-1]
    check("并且告诉你了合并了多少条", "已合并" in last and "29" in last,
          True, note=last)
    # 前面 30 次里记了 1 次、之后又攒了 29 次（第 2~30 次）→ 应写「又出现 29 次」
    check("合并数量对得上（30 次里写了 1 次，剩 29 次）", "29" in last, True)

    print("\n---- ④ 真正的记账不受影响 ----")
    acc._rejected.clear()
    n0 = len(log_lines())
    st2 = stats_mod.DailyStats(base_dir=TMP / "d2")
    acc2 = Accounting(st2, None, {"log_detections": True})
    acc2.record({"type": "material", "name": "霓裳花", "count": 2,
                 "category": "monster", "raw": "霓裳花×2"}, None, "行队列")
    check("材料照记（统计里 +2）", st2.materials.get("霓裳花"), 2)
    acc2.record({"type": "mora", "amount": 20, "raw": "摩拉×20"}, None, "行队列")
    check("摩拉照记", st2.mora, 20)
    n1 = len(log_lines())
    check("这些也照写日志了", n1 - n0, 2,
          note=f"新增 {n1 - n0} 条")

    print()
    print("=" * 66)
    print(f"[{'PASS' if all(RESULTS) else 'FAIL'}] "
          f"{RESULTS.count(True)} / {len(RESULTS)} 条断言通过")
    print("=" * 66)
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
