# -*- coding: utf-8 -*-
"""精英怪 / 普通怪 击杀分开记（精确模式 is_elite → 事件 elite → stats.elite_kills）。"""
import json
import sys

import _env
from _env import check, summary


def main():
    rs = []
    tmp = _env.setup()
    events, stats_mod, acc_mod, precise = _env.fresh(
        "events", "stats", "detect_accounting", "precise_module")

    # ---------- 1. 事件契约 ----------
    k1 = events.normalize({"type": "kill", "count": 1, "elite": True})
    check(rs, "normalize：精英标记保留", k1.get("elite"), True)
    k2 = events.normalize({"type": "kill", "count": 1})
    check(rs, "normalize：没给 elite → False", k2.get("elite"), False)
    mk = events.make_kill(2, elite=True)
    check(rs, "make_kill(elite=True)", (mk["elite"], mk["count"]), (True, 2))
    mk2 = events.make_kill(1)
    check(rs, "make_kill 默认普通", mk2["elite"], False)
    pv = events.public_view((1.0, "精英击杀 +1"), k1)
    check(rs, "事件流视图带 elite", pv.get("elite"), True)

    # ---------- 2. stats：kills / elite_kills ----------
    ds = stats_mod.DailyStats(base_dir=tmp / "s1")
    ds.add_kill(3)
    check(rs, "普通击杀 ×3", (ds.kills, ds.elite_kills), (3, 0))
    ds.add_kill(2, elite=True)
    check(rs, "精英击杀 ×2", (ds.kills, ds.elite_kills), (5, 2))
    saved = json.loads((tmp / "s1" / "today.json").read_text(encoding="utf-8"))
    check(rs, "today.json 存了 elite_kills",
          (saved.get("kills"), saved.get("elite_kills")), (5, 2))

    ds2 = stats_mod.DailyStats(base_dir=tmp / "s1")
    check(rs, "读回来 elite_kills 还在", (ds2.kills, ds2.elite_kills), (5, 2))

    ds.clear_today()
    check(rs, "clear_today 两个都归零", (ds.kills, ds.elite_kills), (0, 0))

    # 换日清零
    ds3 = stats_mod.DailyStats(base_dir=tmp / "s3")
    ds3.kills, ds3.elite_kills = 4, 1
    ds3.date = "2000-01-01"
    changed = ds3.check_day()
    check(rs, "换日清零 elite", (bool(changed), ds3.kills, ds3.elite_kills),
          (True, 0, 0))

    # ---------- 3. 记账：描述 / 日志里分「精英击杀」 ----------
    ds4 = stats_mod.DailyStats(base_dir=tmp / "s4")
    acc = acc_mod.Accounting(ds4, None, {"log_detections": False})
    _ts, desc = acc.record({"type": "kill", "key": "kill", "count": 1,
                            "elite": True, "raw": "x"}, None, "精确模式")
    check(rs, "精英的描述", desc, "精英击杀 +1")
    _ts, desc2 = acc.record({"type": "kill", "key": "kill", "count": 1,
                             "raw": "y"}, None, "精确模式")
    check(rs, "普通的描述", desc2, "击杀 +1")
    check(rs, "记账结果", (ds4.kills, ds4.elite_kills), (2, 1))

    # ---------- 4. 精确模式转换器：is_elite → elite ----------
    es = precise.EventSource(enabled=True)
    ev, why = es._conv_module_event({"kind": "kill", "is_elite": True,
                                     "ts": "2027-01-01T00:00:01+08:00"})
    check(rs, "is_elite=True → elite=True",
          (ev or {}).get("elite") if ev else ("err", why), True)
    ev2, _ = es._conv_module_event({"kind": "kill", "is_elite": False,
                                    "ts": "2027-01-01T00:00:02+08:00"})
    check(rs, "is_elite=False → elite=False",
          (ev2 or {}).get("elite") if ev2 else "err", False)
    ev3, _ = es._conv_module_event({"kind": "kill",
                                    "ts": "2027-01-01T00:00:03+08:00"})
    check(rs, "没有 is_elite 字段 → False",
          (ev3 or {}).get("elite") if ev3 else "err", False)
    ev4, _ = es._conv_module_event({"kind": "kill", "is_elite": "true",
                                    "ts": "2027-01-01T00:00:04+08:00"})
    check(rs, "字符串 'true' 也算精英",
          (ev4 or {}).get("elite") if ev4 else "err", True)

    # ---------- 5. Detector.apply_external(elite=...) ----------
    detector = _env.fresh("detector")[0]
    ds5 = stats_mod.DailyStats(base_dir=tmp / "s5")

    class FakeTracker:
        def is_new_event(self, k):
            return True

    class FakeDS:
        def capture_gameplay(self, f, n):
            pass

    d = detector.Detector.__new__(detector.Detector)
    d.settings = {"enable_mora": True, "enable_material": True,
                  "enable_artifact": True, "mora_max_amount": 3000}
    d.stats = ds5
    d.tracker = FakeTracker()
    d.dataset = FakeDS()
    d.last_event = None
    d.events = []
    d.ledger = acc_mod.Accounting(ds5, d.dataset, d.settings)
    d._dbg = lambda *a: False
    d._log = lambda *a: None
    check(rs, "apply_external 精英击杀返回 True",
          d.apply_external("", 1, "kill", elite=True), True)
    check(rs, "apply_external 普通击杀返回 True",
          d.apply_external("", 2, "kill"), True)
    check(rs, "两种都进了 stats", (ds5.kills, ds5.elite_kills), (3, 1))
    check(rs, "结构化事件也带 elite",
          [(e.get("type"), e.get("elite"), e.get("count")) for e in d.events],
          [("kill", True, 1), ("kill", False, 2)])

    _env.cleanup()
    return summary("test_kills_elite", rs)


if __name__ == "__main__":
    sys.exit(main())
