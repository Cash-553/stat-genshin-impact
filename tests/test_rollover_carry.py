# -*- coding: utf-8 -*-
"""跨天挂机的记账结转（2026-09-30 修 `编辑器交接说明.md` 待修 1）。

**要钉住的 bug**：
    `stats.check_day()` 到点换日会把今日计数清零，但 `app_state` 里
    「本次会话基线」`_sess_snapshot` 不跟着重设 → 结束时算增量成了
    `max(0, 0 - 5000) = 0` → 挂一晚上，收益记录里「时长 12 小时 / 摩拉 0」。

**修法**：换日那一刻做结转（`AppState._carry_session`），
    收益 = 换日前的 `_sess_carry` + 换日后的增量。

这里验的是**行为**，不是实现：
    ① 晚上 8 点挂到早上 8 点（跨天）→ 记录里两段收益都在、时长是一整段
    ② 材料（怪物掉落 + 普通材料）也照样结转，不会丢一半
    ③ 换日**没有**重置 `_sess_start_ts`（时长要照旧从头算）
    ④ 换日时没在挂机 → 不记结转，也不该凭空造出一段收益
    ⑤ 结转只在**当前这一段**有效：下一次 start 从零开始（不会串到下一天）
    ⑥ 暂停中跨天也一样结转（暂停只是不写记录，会话还在）
    ⑦ 没有 `_sess_snapshot` 时 `_carry_session` 不炸（防御性）

跑法：python _morph\\test_rollover_carry.py
"""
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

from PySide6.QtTest import QTest                    # noqa: E402
from PySide6.QtWidgets import QApplication         # noqa: E402

APP = QApplication.instance() or QApplication([])
RESULTS = []


def tick(ms=250):
    """等一次 `_tick`。

    ⚠ **不能只 `APP.processEvents()`** —— 那是"把此刻已经排队的消息处理掉"，
      并不会让 200ms 的 QTimer 到点。定时器要靠**真的过墙上时间**
      （`qt_widgets.Switch` 动画那条坑同理，见开发备忘第六节）。
      这里用 QTest.qWait：转事件循环 + 真等。
    """
    QTest.qWait(ms)


def check(title, got, want, note=""):
    ok = (got == want)
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {title}")
    print(f"        实际 {got!r}")
    if not ok:
        print(f"        期望 {want!r}")
    if note:
        print(f"        备注 {note}")


class FakeDet:
    def __init__(self):
        self.last_event = None

    def tick(self):
        pass

    def close(self):
        pass


def fake_run_detector(det, stop_ev, settings, out_queue):
    while not stop_ev.is_set():
        time.sleep(0.01)


import runner                                  # noqa: E402

runner.prewarm_ocr = lambda: None
runner.find_game_window = lambda: 12345
runner.make_detector = lambda region, settings, stats: FakeDet()
runner.run_detector = fake_run_detector
runner.apply_live_settings = lambda det, settings: None

import records                                  # noqa: E402
from app_state import AppState                        # noqa: E402


def new_state():
    """起一个「正在监测」的 AppState（识别线程是假的，只跑 _tick 那套逻辑）。

    ⚠ 临时目录里可能有用户真实 `today.json` 的种子，日期是"昨天" ——
      那样 `_tick` 第一次就会换日、把种子归档掉，把测试的时序搅乱。
      所以 start 之后先把 stats 的日期对齐成今天。
    """
    s = {"region": {"x": 0, "y": 0, "w": 10, "h": 10},
         "rollover_enabled": True, "rollover_hour": 0,
         "obs_api_enabled": False, "stop_summary": False}
    st = AppState(s)
    st.start(on_error=lambda m: None)
    tick(50)
    st.stats.date = st.stats._day_key()
    st.stats.mora = 0
    st.stats.materials = {}
    st.stats.normal_materials = {}
    st.stats.artifact = 0
    st.stats.running_seconds = 0
    return st


def session_start_values(st):
    """本次会话开始时的基线（= start() 里存下来的那份）"""
    snap = st._sess_snapshot or (0, 0, {}, {})
    return snap[0], snap[1]


def rollover(st):
    """模拟"到点换日"：把 stats 的日期调回过去，然后让 `_tick` 走**真实**的
    `stats.check_day()`（清零是 check_day 自己干的 —— 测试不能替它清零，
    否则就变成了"先清零再留快照"，跟我们修的时序正好相反，永远验不到东西）。
    """
    st.stats.date = "2000-01-01"
    tick(250)
    return st.stats.date != "2000-01-01"


def last_rec():
    recs = records.load_sessions()
    return recs[-1] if recs else {}


def main():
    print("=" * 70)
    print("跨天挂机 → 收益记录结转")
    print("=" * 70)

    # ============================================================ ① 摩拉 / 时长
    print("\n---- ① 晚上 8 点挂到早上 8 点：两段收益都要记上 ----")
    st = AppState({"region": {"x": 0, "y": 0, "w": 10, "h": 10},
                   "rollover_enabled": True, "rollover_hour": 0,
                   "obs_api_enabled": False, "stop_summary": False})
    st.stats.date = st.stats._day_key()
    st.stats.mora = 1500            # 今天挂机之前就已经赚到的（**不算**本次会话）
    st.start(on_error=lambda m: None)
    tick(50)
    ts0 = st._sess_start_ts
    n0 = len(records.load_sessions())
    check("会话基线里带着「今天已有 1500」", session_start_values(st)[0], 1500)

    st.stats.mora += 5000           # 晚上 8 点 → 半夜：这一段赚了 5000
    st.stats.add_artifact()         # 狗粮 ×1
    st.stats.add_artifact()
    # 测试跑起来只有一两秒，模拟不出「晚上 8 点挂到早上 8 点」的时长 ——
    # 直接把会话起点挪到 12 小时前（收益记录里 seconds 走墙上时间）。
    st._sess_start_ts = time.time() - 12 * 3600
    ts0 = st._sess_start_ts

    check("换日真的发生了", rollover(st), True)

    check("换日时留下了结转", st._sess_carry is not None, True)
    check("结转的摩拉 = 换日前那一段", (st._sess_carry or {}).get("mora"), 5000)
    check("结转的狗粮 = 换日前那一段", (st._sess_carry or {}).get("artifact"), 2)
    check("会话基线被重设成 0", st._sess_snapshot, (0, 0, {}, {}))
    check("⚠ `_sess_start_ts` **没有**被重置（时长照旧一整段）",
          st._sess_start_ts == ts0, True)

    st.stats.mora += 7000           # 半夜 → 早上 8 点：又赚 7000
    st.stats.add_artifact()
    st.stop()
    tick(50)

    rec = last_rec()
    check("收益记录多了一条", len(records.load_sessions()), n0 + 1)
    check("摩拉 = 5000 + 7000（以前这里是 0）", rec.get("mora"), 12000)
    check("狗粮 = 2 + 1", rec.get("artifact"), 3)
    check("时长是一整段（> 0 秒，不是被换日截断的 0）",
          (rec.get("seconds") or 0) > 0, True,
          note=f"seconds={rec.get('seconds')}")
    check("换日前的「今日已有 1500」没被算进本次收益", rec.get("mora"), 12000)

    # ============================================================ ② 材料结转
    print("\n---- ② 材料（怪物掉落 + 普通材料）也要结转 ----")
    st = new_state()
    st.stats.add_material("霜仙花", 3, "monster")       # 换日前
    st.stats.add_material("甜甜花", 2, "normal")        # 换日前

    rollover(st)
    tick(250)

    check("结转里怪物 + 普通合并成一份（收益记录本来就不分家）",
          (st._sess_carry or {}).get("materials"),
          {"霜仙花": 3, "甜甜花": 2})

    st.stats.add_material("霜仙花", 1, "monster")       # 换日后
    st.stats.add_material("甜甜花", 4, "normal")
    st.stats.add_artifact()                            # 让"什么都没干"的闸放行
    st.stop()
    tick(50)

    rec = last_rec()
    check("材料明细 = 换日前 + 换日后", rec.get("materials"),
          {"霜仙花": 4, "甜甜花": 6})

    # ============================================================ ③ 换日时没在挂机
    print("\n---- ③ 换日时没在挂机 → 不该凭空结转 ----")
    st = new_state()
    st.stop()                       # 先停掉这一段（会写一条 0 收益的记录）
    tick(50)
    st._sess_carry = None           # 上一段已经结算过了
    st.stats.mora += 3000           # 停止之后今天又涨了（比如手动改数据）

    check("换日真的发生了", rollover(st), True)
    check("没在挂机 → 不产生结转", st._sess_carry, None)

    st.start(on_error=lambda m: None)
    tick(50)
    check("重新开始后结转也是空的", st._sess_carry,
          {"mora": 0, "artifact": 0, "materials": {}})
    st.stats.add_artifact()
    st.stop()
    tick(50)
    check("这一段只记换日后的收益（没把换日前那 3000 串进来）",
          last_rec().get("mora"), 0)

    # ============================================================ ④ 暂停中跨天
    print("\n---- ④ 暂停中跨天：会话还在，照样要结转 ----")
    st = new_state()
    st.stats.mora += 4000
    st.pause()
    tick(50)

    rollover(st)
    tick(250)
    check("暂停中换日也结转了", (st._sess_carry or {}).get("mora"), 4000)

    st.stats.mora += 1000
    st.stop()
    tick(50)
    check("暂停前后那两段都算上", last_rec().get("mora"), 5000)

    # ============================================================ ⑤ 防御
    print("\n---- ⑤ 没有会话快照时 `_carry_session` 不该炸 ----")
    st = AppState({"region": None, "obs_api_enabled": False})
    st._sess_snapshot = None
    st._sess_carry = None
    try:
        st._carry_session((100, 1, {"a": 1}, {}))
        ok = True
    except Exception as e:                                # pragma: no cover
        ok = f"炸了: {e!r}"
    check("没有快照 → 安静返回", ok, True)
    check("也没留下野结转", st._sess_carry, None)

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
