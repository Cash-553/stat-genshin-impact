# -*- coding: utf-8 -*-
"""验证「卡死 3 秒 → 自动重启，最多 3 次」。

不需要真游戏窗口 —— 用一个假 Detector 强制 tick() 抛异常，
看 run_detector 是不是在 3 秒左右返回 "failed"，
以及 _detect_loop 是不是按 3 次上限重试。
"""
import queue
import sys
from pathlib import Path as _P
_ROOT = _P(__file__).resolve().parent.parent
for _d in ("core", "services", "ui", "tests"):
    _p = str(_ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import threading
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, r"E:\收益识别(新)\core")
sys.path.insert(0, r"E:\收益识别(新)\ui")

import tempfile as _tf
import paths as _pa
_pa.app_dir = lambda: __import__("pathlib").Path(_tf.mkdtemp(prefix="statgi_restart_"))

import runner as S


class FakeDet:
    """tick() 必定抛异常；last_event 恒为 None。"""

    def __init__(self):
        self.last_event = None
        self.closed = False
        self._grab_miss = 0

    def tick(self):
        raise ValueError("模拟卡死")

    def close(self):
        self.closed = True


print("  STUCK_SECONDS =", S.STUCK_SECONDS)
print("  MAX_RESTARTS  =", S.MAX_RESTARTS)
print("  RESTART_WAIT  =", S.RESTART_WAIT)
print()

# ---- ① run_detector：卡死多久才返回 "failed" ----
det = FakeDet()
stop_ev = threading.Event()
q = queue.Queue()
t0 = time.time()
why = S.run_detector(det, stop_ev, {"tick_interval": 50}, q)
dt = time.time() - t0
print(f"  ① run_detector 返回 {why!r}，耗时 {dt:.2f} 秒")
print(f"     期望：'failed' 且耗时约 {S.STUCK_SECONDS} 秒")
print(f"     det.close() 被调用: {det.closed}")
print(f"     队列里的消息: {[m for m in list(q.queue)]}")
print()

# ---- ② 用户点停止 → 立刻返回 "stop" ----
det2 = FakeDet()
stop_ev2 = threading.Event()


class StopSoon(FakeDet):
    def tick(self):
        stop_ev2.set()
        raise ValueError("x")


why2 = S.run_detector(StopSoon(), stop_ev2, {"tick_interval": 50},
                      queue.Queue())
print(f"  ② 用户停止时返回 {why2!r}（期望 'stop'，不该触发重启）")
print()

# ---- ③ _detect_loop 的重试次数上限 ----
import config_manager  # noqa: E402
import paths            # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
import app_state  # noqa: E402

st = app_state.AppState.__new__(app_state.AppState)
app_state.QObject.__init__(st)
st.settings = {"tick_interval": 10}
st.stats = None
st.detector = None
st._detect_queue = queue.Queue()
st._detect_stop = threading.Event()

made = []


def fake_make(region, settings, stats):
    made.append(1)
    return FakeDet()


S.make_detector = fake_make
S.STUCK_SECONDS = 0.15        # 测试时缩短，不然等太久
S.RESTART_WAIT = 0.05

t0 = time.time()
st._detect_loop({"x": 0, "y": 0, "w": 10, "h": 10})
dt = time.time() - t0
msgs = [m for m in list(st._detect_queue.queue)]
print(f"  ③ _detect_loop 结束，耗时 {dt:.2f} 秒")
print(f"     创建 Detector 次数: {len(made)}（期望 {1 + S.MAX_RESTARTS} = 4）")
print("     上报的消息:")
for kind, payload in msgs:
    print(f"       ({kind!r}, {payload!r})")
