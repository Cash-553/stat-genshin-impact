# -*- coding: utf-8 -*-
"""core/engine.py 全量测试：显式引擎接口 + Detector 适配器 + 统一记账入口。"""
import queue
import sys
import threading

import _env
from _env import check, summary


class LegacyDet:
    """老的假 Detector：只有 tick / last_event / close / _grab_miss（没有 events 队列）"""

    def __init__(self):
        self.calls = 0
        self.closes = 0
        self.last_event = None
        self._grab_miss = 0

    def tick(self):
        self.calls += 1
        if self.calls == 1:
            self.last_event = (1.0, "甲")
        elif self.calls == 2:
            self.last_event = (1.0, "甲")   # 同一时间戳 → 不该重复报
        elif self.calls == 3:
            self.last_event = (2.0, "乙")

    def close(self):
        self.closes += 1


class EventsDet(LegacyDet):
    """新 Detector 形状：带结构化事件队列 det.events（dict 列表）"""

    def __init__(self):
        super().__init__()
        self.events = []

    def tick(self):
        self.calls += 1
        self.events.append({"t": float(self.calls), "desc": f"事件{self.calls}",
                            "type": "material", "key": "material:x",
                            "name": "x", "count": 1})


def main():
    rs = []
    _env.setup()
    engine_mod, runner = _env.fresh("engine", "runner")
    DetectorEngine = engine_mod.DetectorEngine

    for m in ("start", "stop", "poll", "drain_events", "status", "close",
              "apply_external"):
        check(rs, f"RecognitionEngine 有 {m}",
              hasattr(engine_mod.RecognitionEngine, m), True)

    # ---------- 旧假对象：退回 last_event，行为跟以前一样 ----------
    det = LegacyDet()
    eng = DetectorEngine(det)
    eng.start()
    seq = []
    for _ in range(3):
        seq += [(e["t"], e["desc"]) for e in eng.poll()]
    check(rs, "poll 返回这一轮的事件（同一时间戳去重）",
          seq, [(1.0, "甲"), (2.0, "乙")])

    # ---------- 新形状：结构化事件队列 ----------
    det2 = EventsDet()
    eng3 = DetectorEngine(det2)
    got = eng3.poll()
    check(rs, "有结构化队列时返回结构化事件",
          (got[0]["type"], got[0]["name"], got[0]["desc"]),
          ("material", "x", "事件1"))
    check(rs, "poll 取走后队列清空", det2.events, [])
    check(rs, "drain_events 不再跑一轮（队列空 → 空列表）", eng3.drain_events(), [])

    # ---------- status / close / apply_external ----------
    det3 = LegacyDet()
    det3._grab_miss = 7
    check(rs, "status 给出 grab_miss", DetectorEngine(det3).status()["grab_miss"], 7)

    eng4 = DetectorEngine(LegacyDet())
    eng4.close()
    check(rs, "close 转给 det", eng4.det.closes, 1)

    called = {}

    class ExtDet(LegacyDet):
        def apply_external(self, name, count=1, kind="", source="精确模式"):
            called["args"] = (name, count, kind, source)
            return True

    check(rs, "apply_external 转给 det",
          DetectorEngine(ExtDet()).apply_external("摩拉", 5, "mora"), True)
    check(rs, "apply_external 参数原样", called["args"],
          ("摩拉", 5, "mora", "精确模式"))

    # ---------- run_engine 循环（假引擎，实现 RecognitionEngine 接口） ----------
    class FakeEngine(engine_mod.RecognitionEngine):
        def __init__(self, fail=False, miss=0):
            self.n = 0
            self.closed = 0
            self.fail = fail
            self.miss = miss
            self.stop = None

        def poll(self):
            self.n += 1
            if self.fail:
                raise RuntimeError("boom")
            if self.n >= 3:
                self.stop.set()
            return [{"t": float(self.n), "desc": f"第{self.n}笔"}]

        def status(self):
            return {"grab_miss": self.miss}

        def close(self):
            self.closed += 1

    q = queue.Queue()
    e = FakeEngine()
    e.stop = threading.Event()
    why = runner.run_engine(e, e.stop, {"tick_interval": 20}, q)
    check(rs, "run_engine 正常停 → stop", why, "stop")
    msgs = list(q.queue)
    check(rs, "事件按 (时间戳,描述) 上报",
          [m for m in msgs if m[0] == "event"],
          [("event", (1.0, "第1笔")), ("event", (2.0, "第2笔")),
           ("event", (3.0, "第3笔"))])
    check(rs, "engine.close 被调用", e.closed, 1)

    q2 = queue.Queue()
    e2 = FakeEngine(miss=1)

    def _stop_poll():
        e2.stop.set()
        return []

    e2.stop = threading.Event()
    e2.poll = _stop_poll
    runner.run_engine(e2, e2.stop, {"tick_interval": 20}, q2)
    check(rs, "抓不到画面 → 报状态提示",
          ("status", "找不到游戏窗口，已暂停识别") in list(q2.queue), True)

    q3 = queue.Queue()
    e3 = FakeEngine(fail=True)
    e3.stop = threading.Event()
    old = runner.STUCK_SECONDS
    runner.STUCK_SECONDS = 0.2
    try:
        why3 = runner.run_engine(e3, e3.stop, {"tick_interval": 20}, q3)
    finally:
        runner.STUCK_SECONDS = old
    check(rs, "连续失败 → failed", why3, "failed")
    check(rs, "失败退出也 close 了", e3.closed, 1)

    # ---------- 统一入口：_apply_event 产结构化事件 / apply_external 走同一条路 ----------
    detector, detect_accounting = _env.fresh("detector", "detect_accounting")

    class FakeStats:
        def __init__(self):
            self.calls = []

        def add_mora(self, a):
            self.calls.append(("add_mora", a))

        def add_material(self, n, c, cat):
            self.calls.append(("add_material", n, c, cat))

        def add_artifact(self):
            self.calls.append(("add_artifact",))

        def add_kill(self, c=1, elite=False):
            self.calls.append(("add_kill", c, bool(elite)))

    class FakeTracker:
        def __init__(self):
            self.keys = []

        def is_new_event(self, k):
            self.keys.append(k)
            return True

    class FakeDS:
        def capture_gameplay(self, f, n):
            pass

    def make_det():
        d = detector.Detector.__new__(detector.Detector)
        d.settings = {"enable_mora": True, "enable_material": True,
                      "enable_artifact": True, "mora_max_amount": 3000}
        d.stats = FakeStats()
        d.tracker = FakeTracker()
        d.dataset = FakeDS()
        d.last_event = None
        d.events = []
        d.ledger = detect_accounting.Accounting(d.stats, d.dataset, d.settings)
        d._dbg = lambda *a: False
        d._log = lambda *a: None
        return d

    d = make_det()
    ok = d._apply_event({"type": "material", "name": "霜仙花", "count": 3,
                         "raw": "霜仙花×3"}, "F", use_tracker=False)
    check(rs, "_apply_event 成功", ok, True)
    check(rs, "stats 记账", d.stats.calls,
          [("add_material", "霜仙花", 3, "monster")])
    check(rs, "结构化事件进了 det.events",
          [(e["type"], e["name"], e["count"]) for e in d.events],
          [("material", "霜仙花", 3)])

    d2 = make_det()
    ok1 = d2.apply_external("摩拉", 30, "mora")
    ok2 = d2.apply_external("", 2, "kill")
    ok3 = d2.apply_external("史莱姆凝液", 2, "material")
    check(rs, "apply_external 三种都记了", (ok1, ok2, ok3), (True, True, True))
    check(rs, "apply_external 走统一记账（同一个 _apply_event / ledger）",
          [(c[0], c[-1] if c[0] == "add_kill" else None) for c in d2.stats.calls],
          [("add_mora", None), ("add_kill", False), ("add_material", None)])
    check(rs, "apply_external 也进结构化事件队列",
          [(e["type"], e.get("amount", 0), e["count"]) for e in d2.events],
          [("mora", 30, 1), ("kill", 0, 2), ("material", 0, 2)])

    _env.cleanup()
    return summary("test_engine", rs)


if __name__ == "__main__":
    sys.exit(main())
