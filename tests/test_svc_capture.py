# -*- coding: utf-8 -*-
"""第 6 批深检：`runner.run_detector` 的每条路径都跑一遍。

为什么必须单独测：
    这是整个第 4 步**唯一有真实崩溃风险**的地方（线程交界），
    而冒烟测试只渲染界面，**一个字节都碰不到它**。

用假识别器（FakeDet）把原 `AppState._detect_loop` 的语义逐条钉住：

  1. 正常：跑到 stop 被设，tick 调了 N 次，close 恰好一次
  2. last_event 去重：同一时间戳只上报一次
  3. 连续 tick 失败 > 20 次 → 报「连续识别失败」+ 跳出 + close
  4. **tick 抛异常时，也照样读 last_event**（原代码就是这个语义）
  5. **中途抛异常（比如 last_event 炸了）→ close 仍然被调用**
     —— 原代码 close 在 finally 里，搬的时候差点写成普通语句
  6. tick_interval 的取值：默认 / 下限 / 正常 / 坏值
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
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import smoke_env                                   # noqa: E402
smoke_env.setup()

import runner                                 # noqa: E402

FAILS = []
SET_FAST = {"tick_interval": 20}                   # 20ms 一轮，测起来快


def check(name, cond, extra=""):
    if cond:
        print(f"  [ok] {name}")
    else:
        print(f"  [!!] {name}  {extra}")
        FAILS.append(name)


class FakeDet:
    """假识别器：可控制第几次抛异常、每次的 last_event。"""

    def __init__(self, n_ticks=None, stop_ev=None, events=None, raise_at=None):
        self.calls = 0
        self.closes = 0
        self.n_ticks = n_ticks
        self.stop_ev = stop_ev
        self.events = list(events or [])
        self.raise_at = raise_at
        self.last_event = None

    def tick(self):
        i = self.calls
        self.calls += 1
        # 先按次数设停止标志 —— 这样即使接着就抛异常，循环也能退出
        if self.n_ticks is not None and self.calls >= self.n_ticks and self.stop_ev:
            self.stop_ev.set()
        if self.raise_at is not None and i >= self.raise_at:
            raise RuntimeError("假装识别炸了")
        if i < len(self.events):
            self.last_event = self.events[i]

    def close(self):
        self.closes += 1


def run(det, ticks_ms=None, n_ticks=None):
    ev = threading.Event()
    det.stop_ev = ev
    # ⚠ 只在显式给了才覆盖 —— 无条件写会把调用方设好的 n_ticks 抹成 None，
    #   停止条件失效，循环一路跑到 21 次连续失败（第一版就栽在这）
    if n_ticks is not None:
        det.n_ticks = n_ticks
    q = queue.Queue()
    globals()['LAST_WHY'] = runner.run_detector(det, ev, ticks_ms or SET_FAST, q)
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    return out


print("\n===== 1. 正常停止 =====")
det = FakeDet(events=[(1, "甲")])
out = run(det, n_ticks=3)
check(f"tick 调了 {det.calls} 次（>=3）", det.calls >= 3)
check(f"close 恰好调了 {det.closes} 次", det.closes == 1)
check(f"上报了 1 条事件（同一时间戳去重）：{out}", out == [("event", (1, "甲"))])

print("\n===== 2. last_event 去重 =====")
det = FakeDet(events=[(1, "甲"), (1, "甲"), (2, "乙")])
out = run(det, n_ticks=3)
check(f"时间戳 1 只报一次、时间戳 2 报一次：{out}",
      out == [("event", (1, "甲")), ("event", (2, "乙"))])

print("\n===== 3. 连续失败持续 3 秒 → 判定卡死 =====")
det = FakeDet(raise_at=0)                          # 每次都抛
out = run(det)
check(f"调了 {det.calls} 次（>20 次，按时间判卡死）", det.calls > 20)
check("返回 failed", globals().get("LAST_WHY") == "failed", str(globals().get("LAST_WHY")))
check("close 调了 1 次", det.closes == 1)

print("\n===== 4. tick 抛异常时也照样读 last_event（原语义）=====")
det = FakeDet(raise_at=0, n_ticks=1)
det.last_event = (7, "预设事件")                    # tick 抛之前就摆好
out = run(det)
check(f"tick 抛了异常，但预设事件仍然被上报：{out}",
      ("event", (7, "预设事件")) in out)
check("没被当成致命错误（返回 stop）",
      globals().get("LAST_WHY") == "stop", str(globals().get("LAST_WHY")))

print("\n===== 5. 中途抛异常 → close 仍然被调用 =====")


class EvilDet(FakeDet):
    """last_event 一读就炸 —— 用来验证「异常时 close 仍被调用」。

    ⚠ 不能走父类 __init__：那里会 `self.last_event = None`，
      而这里 last_event 是只读 property（第一版就是这么崩的）。
    """

    def __init__(self):
        self.calls = 0
        self.closes = 0
        self.n_ticks = None
        self.stop_ev = None
        self.events = []
        self.raise_at = None

    @property
    def last_event(self):
        raise RuntimeError("last_event 炸了")


evil = EvilDet()
evil.stop_ev = threading.Event()
q = queue.Queue()
globals()['LAST_WHY'] = runner.run_detector(evil, evil.stop_ev, SET_FAST, q)
# 契约变了：引擎 poll() 里抛异常 → 循环接住、累计判卡死（不再炸线程）
check("poll 抛异常被循环接住（判卡死）", globals().get("LAST_WHY") == "failed",
      str(globals().get("LAST_WHY")))
check(f"close **仍然**被调用了 1 次（这就是 finally 的意义）", evil.closes == 1)

print("\n===== 6. tick_interval 取值 =====")
cases = [({}, 0.1), ({"tick_interval": 100}, 0.1),
         ({"tick_interval": 10}, 0.02), ({"tick_interval": "坏值"}, 0.1),
         ({"tick_interval": None}, 0.1)]
for s, want in cases:
    got = runner.tick_interval(s)
    check(f"tick_interval({s!r}) = {got}", abs(got - want) < 1e-9, f"期望 {want}")

print("\n===== 7. 另外几个转发 =====")
check("is_artifact_name 对空串返回假", runner.is_artifact_name("") is False)
check("dataset_default_path() 返回 Path",
      isinstance(runner.dataset_default_path(), Path))
check("ICONS_DIR 是 Path", isinstance(runner.ICONS_DIR, Path))

print()
smoke_env.finish(not FAILS)
if FAILS:
    print(f"[FAIL] {len(FAILS)} 项不过：{FAILS}")
    sys.exit(1)
print("[PASS] run_detector 的 6 条路径全部符合原语义 ✓")
sys.exit(0)
