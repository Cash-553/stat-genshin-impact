# -*- coding: utf-8 -*-
"""「摩拉单次计数上限」的回归测试（2026-09-29 加的功能）。

需求（用户原话）：
    摩拉如果超过某一个数就不统计（默认 3000）—— 因为战斗时角色的**伤害数字**
    会跟「获得」栏的摩拉读数叠在一起，OCR 可能一次读出「摩拉 12500」这种，
    一笔就把摩拉统计顶上天（几万、几十万）。

⚠ 关键点：**三条**产出摩拉的路径都要装闸，漏一条就等于没装 ——
    ① `_parse_pickup_text_inner` 的「摩」分支（行队列主路径）
    ② `_parse_pickup_text_inner` 的「大数字兜底」分支
       （名字不在任何名单、但数量 ≥20 → 极可能是摩拉被读丢了"摩"字）
    ③ `_parse_text_event_inner` 的摩拉分支（手动区域那条）

用法：
    python _morph\\test_mora_limit.py
退出码：0 = 全过；1 = 有断言挂了。
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import smoke_env                                   # noqa: E402  ★ 必须第一个
smoke_env.setup()

import detector                                    # noqa: E402

RESULTS = []


def check(title, got, want, note=""):
    ok = (got == want)
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {title}")
    print(f"        实际 {got}")
    if not ok:
        print(f"        期望 {want}")
    if note:
        print(f"        备注 {note}")


class FakeLedger:
    """只记调用，不写文件"""

    def __init__(self):
        self.dropped = []
        self.rejected = []

    def log_dropped(self, kind, name, count, amount, raw, reason):
        self.dropped.append((kind, name, count, amount, raw, reason))

    def log_rejected(self, name, count, raw):
        self.rejected.append((name, count, raw))


def make(limit=3000):
    d = detector.Detector.__new__(detector.Detector)
    d.settings = {"enable_mora": True, "enable_material": True,
                  "enable_artifact": True, "mora_max_amount": limit}
    d.ledger = FakeLedger()
    return d


def amount(ev):
    return ev.get("amount") if ev else None


def main():
    print("=" * 70)
    print("摩拉单次计数上限（超过就当误读丢掉，不统计）")
    print("=" * 70)

    print("\n---- ① 行队列主路径：摩拉+800 / 摩拉+12500 ----")
    d = make(3000)
    ev = d._parse_pickup_text_inner("摩拉+800")
    check("800 ≤ 3000 → 正常统计", amount(ev), 800)
    check("而且**不**写「未统计」日志", d.ledger.dropped, [])

    d = make(3000)
    ev = d._parse_pickup_text_inner("摩拉+12500")
    check("12500 > 3000 → 丢掉（不产生事件）", ev, None)
    check("丢的时候写了识别日志", len(d.ledger.dropped), 1)
    if d.ledger.dropped:
        k, nm, cnt, amt, raw, why = d.ledger.dropped[0]
        check("日志里的金额是原始读数", amt, 12500)
        check("日志的「来源」列标明未统计", why.startswith("未统计"), True)
        check("日志里带上限值（方便事后核对）", "3000" in why, True)
        check("日志里的原始文字是这一行", raw, "摩拉+12500")

    print("\n---- 边界：正好等于上限不算超 ----")
    check("摩拉+3000 → 统计", amount(make(3000)._parse_pickup_text_inner("摩拉+3000")), 3000)
    check("摩拉+3001 → 丢掉", make(3000)._parse_pickup_text_inner("摩拉+3001"), None)

    print("\n---- 上限改成别的值 ----")
    check("上限 0（不限制）→ 99999 照样统计",
          amount(make(0)._parse_pickup_text_inner("摩拉+99999")), 99999)
    check("上限 20000 → 12500 统计",
          amount(make(20000)._parse_pickup_text_inner("摩拉+12500")), 12500)
    check("上限写坏了（abc）→ 回落到 3000，12500 丢掉",
          make("abc")._parse_pickup_text_inner("摩拉+12500"), None)

    print("\n---- ② 「大数字兜底」那条路也要装闸 ----")
    # 名字不在任何名单、数量 ≥20 → 会被当成"摩拉被读丢了摩字"
    d = make(0)
    ev = d._parse_pickup_text_inner("啊哦咦×1250")
    check("不限制时：这条会变成摩拉 1250", (ev or {}).get("type"), "mora")
    check("金额跟着数量走 1250", amount(ev), 1250)

    d = make(3000)
    ev = d._parse_pickup_text_inner("啊哦咦×9999")
    check("上限 3000 时：这条被丢掉", ev, None)
    check("并且写了日志", len(d.ledger.dropped), 1)
    check("日志里的金额跟着数量走", (d.ledger.dropped[0][3]
                                     if d.ledger.dropped else None), 9999)

    print("\n---- ③ 手动区域那条路径（_parse_text_event_inner）----")
    check("摩拉+800 → 统计",
          amount(make(3000)._parse_text_event_inner("摩拉+800")), 800)
    check("摩拉+12500 → 丢掉",
          make(3000)._parse_text_event_inner("摩拉+12500"), None)
    d = make(3000)
    d._parse_text_event_inner("摩拉 12500")
    check("不带 + 号的写法也拦得住", len(d.ledger.dropped), 1)

    print("\n---- 别误伤：材料和其它路径照旧 ----")
    d = make(3000)
    ev = d._parse_pickup_text_inner("破损的面具×3")
    check("材料照常解析", (ev or {}).get("type"), "material")
    check("材料不受上限影响", (ev or {}).get("count"), 3)
    check("材料没被写进「未统计」日志", d.ledger.dropped, [])

    d = make(3000)
    d.settings["enable_mora"] = False
    check("摩拉开关关掉时依旧不认（老行为没变）",
          d._parse_pickup_text_inner("摩拉+800"), None)

    print("\n---- 设置页那个输入框真的写进设置了吗 ----")
    try:
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        import qt_window
        win = qt_window.MainWindow()
        win.show()
        for _ in range(20):
            app.processEvents()
        ps = win.pages[3]                      # 第 3 页 = 设置
        ps._on_tab(3)                          # 第 3 个标签 = 统计
        tab = ps._tabs["识别"]
        check("输入框初值 = 默认 3000", tab.mora_cap_entry.text(), "3000")
        tab.mora_cap_entry.setText("5000")
        tab._on_mora_cap()
        check("改完写进了设置", ps.cfg.raw.get("mora_max_amount"), 5000)
        tab.mora_cap_entry.setText("abc")
        tab._on_mora_cap()
        check("写坏了回落到 3000", ps.cfg.raw.get("mora_max_amount"), 3000)
        check("输入框也跟着回正", tab.mora_cap_entry.text(), "3000")
        tab.mora_cap_entry.setText("-5")
        tab._on_mora_cap()
        check("负数按 0 处理（= 不限制）", ps.cfg.raw.get("mora_max_amount"), 0)
        try:
            win._shutdown()
        except Exception:
            pass

    except ModuleNotFoundError as _e:
        print("  （跳过：界面还没迁过来 → %s）" % _e)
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
