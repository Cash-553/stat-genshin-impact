# -*- coding: utf-8 -*-
"""「停止监测弹本次小结」的行为测试（2026-09-29 加的功能）。

要钉住：
    ① 手动停止 → 写一条收益记录，并把这条记录交给 `session_ended` 信号
    ② **退出程序**（_shutdown）那条路**不弹**小结（不然关软件还弹窗）
    ③ 设置里关掉 `stop_summary` 就不弹
    ④ 什么都没干（几秒内停止、没有收益）→ 既不记记录也不弹

跑法：python _morph\\test_stop_summary.py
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

from PySide6.QtWidgets import QApplication         # noqa: E402

APP = QApplication.instance() or QApplication([])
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


def main():
    import qt_dialogs
    import qt_window
    import records
    from qt_dlg_record import StopSummaryDialog as RealSummary   # 真身（做文字断言用）

    # ---- 把小结弹窗换成一个"只记调用次数"的替身 ----
    shown = []

    class FakeSummary:
        def __init__(self, parent, rec, alpha=150):
            shown.append(rec)

        def exec(self):
            return 1

    qt_dialogs.StopSummaryDialog = FakeSummary

    print("=" * 70)
    print("停止监测 → 本次小结")
    print("=" * 70)

    win = qt_window.MainWindow()
    win.show()
    for _ in range(15):
        APP.processEvents()
    st = win.state

    def fake_session(mora=5000, mats=None, secs=60):
        """造一次"正在监测"的现场（不真的开识别线程）"""
        st.monitoring = True
        st._monitor_start = time.monotonic() - secs
        st._sess_start_ts = time.time() - secs
        st._sess_snapshot = (st.stats.mora, st.stats.artifact,
                             dict(st.stats.materials),
                             dict(st.stats.normal_materials))

    print("\n---- ① 手动停止：记一条记录 + 弹小结 ----")
    n0 = len(records.load_sessions())
    fake_session()
    st.stats.mora += 5000
    st.stats.add_material("霜仙花", 3, "monster")
    got = []
    st.session_ended.connect(lambda r: got.append(r))
    st.stop()
    for _ in range(8):
        APP.processEvents()
    check("弹了一次小结", len(shown), 1)
    check("信号带出了那条记录", len(got), 1)
    check("记录里摩拉对", (got[0] or {}).get("mora") if got else None, 5000)
    check("记录里材料对",
          (got[0] or {}).get("materials") if got else None, {"霜仙花": 3})
    check("收益记录多了一条", len(records.load_sessions()), n0 + 1)
    _txt = RealSummary(win, got[0])._as_text()
    check("小结内容能摊成纯文字", "本次监测小结" in _txt, True)
    check("小结里时长写出来了", "时长" in _txt, True)
    # 用户 2026-09-29 要求：材料**只报数量**，不列具体物品（挂机久了种类太多）
    check("材料只写总数 + 种类数",
          "材料　+3（1 种）" in _txt, True, note=_txt.replace("\n", " | "))
    check("不再列具体物品", "霜仙花×" not in _txt, True)

    print("\n---- ② 退出程序：不该弹 ----")
    shown.clear()
    fake_session()
    st.stats.mora += 100
    win._quitting = True                 # _shutdown 会置这个标记
    st.stop()
    for _ in range(8):
        APP.processEvents()
    check("退出时一次都不弹", len(shown), 0)
    win._quitting = False

    print("\n---- ③ 设置里关掉就不弹 ----")
    shown.clear()
    old = st.settings.get("stop_summary", True)
    st.settings["stop_summary"] = False
    fake_session()
    st.stats.mora += 100
    st.stop()
    for _ in range(8):
        APP.processEvents()
    check("关掉开关后不弹", len(shown), 0)
    st.settings["stop_summary"] = old

    print("\n---- ④ 什么都没干：不记也不弹 ----")
    shown.clear()
    n1 = len(records.load_sessions())
    fake_session(secs=2)
    got2 = []
    st.session_ended.connect(lambda r: got2.append(r))
    st.stop()
    for _ in range(8):
        APP.processEvents()
    check("没弹", len(shown), 0)
    check("没多记一条", len(records.load_sessions()), n1)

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
