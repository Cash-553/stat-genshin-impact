# -*- coding: utf-8 -*-
"""收益记录「写进文件了才算数」（2026-09-30 修）。

**要钉住的 bug**：
    落盘那一步（`sessions._save`）**出错也不吭声**（`except Exception: pass`），
    而 `_record_session` 以前不管成没成功，`finally` 都把
    基线 / 起点 / 结转擦干净。于是：
        · 文件里什么都没有，界面却照样弹「本次小结」
        · 现场已清空 → 一整晚**再也补不回来**
        · 报错日志里一个字都没有 → 事后查不出发生过

**修法**：写完**数一下记录条数有没有真的涨**；
    涨了才擦现场，没涨就留着（下次停止还能再试）+ 写进报错日志。

这里验的是行为，不是实现：
    ① 正常写成功 → 记一条、弹小结、现场照旧清空（别把好路弄坏）
    ② 落盘静默失败（不抛异常、文件没变）→ **不弹小结**、
       现场**保留**、报错日志里**有**这条
    ③ `add_session` 直接抛异常 → 同上（现场保留 + 有日志）
    ④ 失败之后现场还在：下一次 stop 仍会尝试落盘（丢不了）
    ⑤ 真的什么都没干 → 照旧不记、也不留现场（老行为不变）

跑法：python _morph\\test_record_failure.py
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
    last_event = None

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

import errlog                                       # noqa: E402
import records                                  # noqa: E402
from app_state import AppState                        # noqa: E402


def new_state(mora=0):
    st = AppState({"region": {"x": 0, "y": 0, "w": 10, "h": 10},
                   "rollover_enabled": True, "rollover_hour": 0,
                   "obs_api_enabled": False, "stop_summary": True,
                   "mora_max_amount": 0})
    st.start(on_error=lambda m: None)
    QTest.qWait(50)
    st.stats.date = st.stats._day_key()
    st.stats.mora = mora
    st.stats.materials = {}
    st.stats.normal_materials = {}
    st.stats.artifact = 0
    # 会话起点挪到 1 小时前：不然"几秒内停止"会被当成"什么都没干"不记
    st._sess_start_ts = time.time() - 3600
    st._sess_snapshot = (mora, 0, {}, {})
    return st


def errlog_text():
    """临时目录里所有日志的文字（报错 / 识别 / 诊断 都算）"""
    out = []
    for p in (smoke_env.TMP / "data").rglob("*.log"):
        try:
            out.append(p.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            pass
    return "\n".join(out)


def main():
    print("=" * 70)
    print("收益记录：写进文件了才算数")
    print("=" * 70)

    # ============================================================ ① 正常路
    print("\n---- ① 正常写成功：照旧记一条 + 弹小结 + 清现场 ----")
    st = new_state(mora=1000)
    got = []
    st.session_ended.connect(lambda r: got.append(r))
    n0 = len(records.load_sessions())
    st.stats.mora += 5000
    st.stop()
    QTest.qWait(50)

    check("收益记录多了一条（好路没被弄坏）",
          len(records.load_sessions()), n0 + 1)
    check("弹了一次小结", len(got), 1)
    check("小结里摩拉对", (got[0] or {}).get("mora") if got else None, 5000)
    check("现场照旧被清空（成功就该清）", st._sess_snapshot, None)
    check("结转也清了", st._sess_carry, None)

    # ============================================================ ② 静默失败
    print("\n---- ② 落盘静默失败（不抛异常、文件没变）----")
    print("     —— 这就是最难发现的那种：以前完全看不出来")
    st = new_state(mora=2000)
    st.stats.mora += 8000
    got = []
    st.session_ended.connect(lambda r: got.append(r))
    n1 = len(records.load_sessions())

    real_add = records.add_session
    records.add_session = lambda rec: None      # 假装写了，其实没落盘
    st.stop()
    QTest.qWait(50)
    records.add_session = real_add

    check("文件里没多记录（确实失败了）",
          len(records.load_sessions()), n1)
    check("⚠ 失败就**不弹**小结（不能骗用户说记好了）", len(got), 0)
    check("⚠ 现场**保留**（还能再试，不是永久丢）",
          st._sess_snapshot is not None, True,
          note=f"snapshot={st._sess_snapshot!r}")
    check("起点也留着", st._sess_start_ts is not None, True)
    _log = errlog_text()
    check("⚠ 报错日志里记了一笔「写收益记录」",
          "写收益记录" in _log, True,
          note=_log.strip().splitlines()[-1] if _log.strip() else "(日志是空的)")

    # ---- ④ 失败之后现场还在 → 再记一次就能补上 ----
    print("\n---- ④ 失败后现场还在：下次停止还能补上 ----")
    st.stats.mora += 1000               # 现场还在，这次连新的 1000 一起算
    st.monitoring = True                # 正常退出时 stop() 已把它置 False
    retry = st._record_session()        # 现场还在 → 再记一次就该成功
    QTest.qWait(50)

    check("这一次写进去了", len(records.load_sessions()), n1 + 1)
    check("补记的收益是完整的（8000 + 1000，不是只剩后一半）",
          retry.get("mora") if retry else None, 9000)
    check("补记成功了才清现场", st._sess_snapshot, None)

    # ============================================================ ③ 抛异常
    print("\n---- ③ `add_session` 直接抛异常 ----")
    st = new_state(mora=3000)
    st.stats.mora += 4000
    # 报错日志对同一个位置有 5~30 秒去重（errlog._seen）——
    # 不清掉的话这一条会被上一条挡掉，看起来像"没记"。测试必须自己清。
    errlog._seen.clear()

    def _boom(rec):
        raise OSError("假装磁盘满了")

    records.add_session = _boom
    try:
        st.stop()
        QTest.qWait(50)
        crashed = False
    except Exception as e:                                # pragma: no cover
        crashed = f"炸了: {e!r}"
    finally:
        records.add_session = real_add

    check("没有把程序带崩", crashed, False)
    check("现场保留", st._sess_snapshot is not None, True)
    _log2 = errlog_text()
    check("报错日志里有这一笔", "写收益记录" in _log2, True)

    # ============================================================ ⑤ 什么都没干
    print("\n---- ⑤ 真的什么都没干：照旧不记、也不留现场 ----")
    st = new_state(mora=5000)
    st._sess_start_ts = time.time()          # 几秒内停止 = 什么都没干
    n2 = len(records.load_sessions())
    got3 = []
    st.session_ended.connect(lambda r: got3.append(r))
    st.stop()
    QTest.qWait(50)
    check("没多记一条", len(records.load_sessions()), n2)
    check("没弹小结", len(got3), 0)
    check("现场也没留（老行为不变）", st._sess_snapshot, None)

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
