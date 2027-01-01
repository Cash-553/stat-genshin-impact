# -*- coding: utf-8 -*-
"""第 6 批端到端：真的跑一次 AppState 的「启动监测 / 停止监测」。

为什么还要这一层：
    `test_svc_capture.py` 验的是 `run_detector` 本身（用假识别器）。
    但**接线**（AppState 到底有没有用 runner、有没有起线程、
    停止时有没有收尾）它验不到 —— 那要靠真的调一次。

真识别器太重（要加载 onnx 模型），所以把 `runner` 的三个函数打桩：
    prewarm_ocr      不加载模型
    find_game_window 假装没找到 / 假装找到了
    make_detector    给个假识别器
    run_detector     等被叫停

⚠ 走 smoke_env 的临时目录，不碰真实 data\\。
"""
import sys
from pathlib import Path as _P
_ROOT = _P(__file__).resolve().parent.parent
for _d in ("core", "services", "ui", "tests"):
    _p = str(_ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import smoke_env                                   # noqa: E402
smoke_env.setup()

from PySide6.QtWidgets import QApplication         # noqa: E402

APP = QApplication.instance() or QApplication([])

import config_manager                              # noqa: E402
import runner                                 # noqa: E402
from app_state import AppState                       # noqa: E402

FAILS = []
calls = {"err": [], "status": [], "det": 0, "close": 0, "stop_seen": 0}


def check(name, cond, extra=""):
    if cond:
        print(f"  [ok] {name}")
    else:
        print(f"  [!!] {name}  {extra}")
        FAILS.append(name)


def pump(n=6):
    for _ in range(n):
        APP.processEvents()


# ============================================================ 1) 没游戏窗口
print("\n===== 1. 没游戏窗口、也没手动框选 → 不该起线程 =====")
runner.prewarm_ocr = lambda: calls.__setitem__("prewarmed", True)
runner.find_game_window = lambda: None

s1 = dict(config_manager.load_settings())
s1.pop("region", None)

st1 = AppState(s1)
st1.status_changed.connect(lambda t, c: calls["status"].append(t))
st1.start(on_error=lambda m: calls["err"].append(m))
pump()

check("monitoring 仍是 False", st1.monitoring is False)
check("没有起识别线程", st1._detect_thread is None)
check("调了预热 OCR", calls.get("prewarmed") is True)
check(f"报了「没有找到原神游戏窗口」：{calls['err'][:1]}",
      any("没有找到原神游戏窗口" in str(m) for m in calls["err"]))
check(f"状态回到「未开始」：{calls['status']}", "未开始" in calls["status"])


# ============================================================ 2) 有 region
print("\n===== 2. 有手动框选的区域 → 起线程、能停 =====")


class FakeDet:
    def __init__(self):
        self.last_event = None

    def tick(self):
        pass

    def close(self):
        calls["close"] += 1


def fake_make_detector(region, settings, stats):
    calls["region"] = region
    return FakeDet()


def fake_run_detector(det, stop_ev, settings, out_queue):
    calls["det"] += 1
    while not stop_ev.is_set():
        time.sleep(0.01)
    calls["stop_seen"] += 1
    det.close()


runner.make_detector = fake_make_detector
runner.run_detector = fake_run_detector

s2 = dict(config_manager.load_settings())
s2["region"] = {"x": 1, "y": 2, "w": 30, "h": 40}

st2 = AppState(s2)
st2.status_changed.connect(lambda t, c: calls["status"].append(t))
st2.start(on_error=lambda m: calls["err"].append(m))
pump(10)

check("monitoring = True", st2.monitoring is True)
check("起了识别线程", st2._detect_thread is not None
      and st2._detect_thread.is_alive())
check("run_detector 被调了 1 次", calls["det"] == 1)
check(f"region 原样传给了 make_detector：{calls.get('region')}",
      calls.get("region") == s2["region"])
check(f"状态是「正在监测」：{calls['status']}",
      any("正在监测" in t for t in calls["status"]))

th = st2._detect_thread
st2.stop()
pump(10)
th.join(timeout=2)

check("停止后 monitoring = False", st2.monitoring is False)
check("后台线程看到了停止信号并退出", calls["stop_seen"] == 1)
check("detector.close() 被调了 1 次", calls["close"] == 1)
check("线程真的结束了", not th.is_alive())
check(f"状态是「已停止」：{calls['status']}", "已停止" in calls["status"])


# ============================================================ 3) 重复 start
print("\n===== 3. 已经在监测时再点一次 → 不该起第二个线程 =====")
before = calls["det"]
st2.start(on_error=lambda m: calls["err"].append(m))   # 上一段停过了，这次真的起
pump(8)
after_first = calls["det"]
check("第一次 start 真的起了线程", after_first == before + 1,
      f"{before} -> {after_first}")

st2.start(on_error=lambda m: calls["err"].append(m))   # 已经在跑
pump(8)
check("已经在跑时再 start 不会再起一个", calls["det"] == after_first,
      f"{after_first} -> {calls['det']}")

st2.stop()
pump()
check("停止后 monitoring = False", st2.monitoring is False)

print()
if FAILS:
    print(f"[FAIL] {len(FAILS)} 项不过：{FAILS}")
    smoke_env.finish(False)
    sys.exit(1)
print("[PASS] 启动 / 停止 / 重复启动 都正常 ✓")
smoke_env.finish(True)
sys.exit(0)
