# -*- coding: utf-8 -*-
"""识别引擎接口 —— **显式契约**。

以前 services/runner.py 跟 Detector 之间是"默契"：调 det.tick()、读 det.last_event、
还读私有属性 det._grab_miss …… 换实现得猜要哪些属性。现在把这些定成公开接口：

    start()                 开始（有的引擎要预热）
    stop()                  停止
    poll() -> list[dict]    跑一轮识别，返回**这一轮新产生的事件**（events.py 的形状，
                            每项还带 "t" 时间戳 与 "desc" 给界面看的一句话）；没新事件 = []
    drain_events() -> []    只取已经产生、还没报出去的事件（不跑新一轮；精确模式用）
    status() -> dict        {"grab_miss": 连续抓不到画面的次数, ...}
    close()                 释放资源（必须能重复调用）
    apply_external(name, count=1, kind="", source="精确模式") -> bool
                            外部模块喂一笔（走统一事件契约 → 记账）

以后换识别实现（哪怕用别的语言写个进程按事件契约吐数据），只要提供这套接口，
services/runner.py 的循环与界面都不用改。
"""


class RecognitionEngine:
    """识别引擎接口（继承它是可选的：鸭子类型也行，只要有这几个方法）。"""

    def start(self):
        return self

    def stop(self):
        pass

    def poll(self):
        """跑一轮，返回这一轮的新事件（list[dict]）。"""
        raise NotImplementedError

    def drain_events(self):
        """只取已产生、还没报出去的事件。"""
        return []

    def status(self):
        """{"grab_miss": int, ...}"""
        return {}

    def close(self):
        pass

    def apply_external(self, name, count=1, kind="", source="精确模式",
                       elite=False):
        raise NotImplementedError


class DetectorEngine(RecognitionEngine):
    """把 Detector（OCR 识别器）包成 Engine 接口。

    · poll()：调 det.tick()，取走这一轮记进 `det.events` 的**结构化事件**
      （老的假对象没有 events 队列 → 退回读 last_event，行为跟以前一样）
    · status()：把 grab_miss 作为公开字段给出（adapter 负责读 det 的内部状态）
    · apply_external()：转给 det.apply_external()（走统一事件契约）
    """

    def __init__(self, det):
        self.det = det
        self._last_ts = None
        self._started = False

    def start(self):
        self._started = True
        return self

    def stop(self):
        self._started = False

    def _drain(self):
        evs = getattr(self.det, "events", None)
        # 只把「结构化事件（dict）列表」当事件队列 —— 测试里的假 Detector 也有
        # 叫 events 的属性（那是它自己的输入数据，元素是元组），别认错
        if isinstance(evs, list) and evs and all(isinstance(x, dict) for x in evs):
            out = list(evs)
            evs.clear()
            return out
        # 兼容没有 events 队列的旧对象 / 测试里的假 Detector
        le = getattr(self.det, "last_event", None)
        try:
            if le is not None and len(le) >= 2 and le[0] != self._last_ts:
                self._last_ts = le[0]
                return [{"t": le[0], "desc": str(le[1]), "type": "", "key": "",
                         "name": "", "count": 1, "amount": 0}]
        except Exception:
            pass
        return []

    def poll(self):
        self.det.tick()
        return self._drain()

    def drain_events(self):
        return self._drain()

    def status(self):
        try:
            miss = int(getattr(self.det, "_grab_miss", 0) or 0)
        except Exception:
            miss = 0
        return {"grab_miss": miss}

    def close(self):
        try:
            self.det.close()
        except Exception:
            pass

    def apply_external(self, name, count=1, kind="", source="精确模式",
                       elite=False):
        fn = self.det.apply_external
        if elite:
            try:
                return bool(fn(name, count, kind, source=source, elite=True))
            except TypeError:
                pass
        return bool(fn(name, count, kind, source=source))
