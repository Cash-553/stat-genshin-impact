# -*- coding: utf-8 -*-
"""第 11 批的安全带：`_apply_event`（记账 + 识别日志 + 样本采集）的特征测试。

⚠ 为什么 10 场景那套不够：
    `_morph\\test_detector_tracks.py` 把 `_apply_event` **打了桩**
    （它只关心"什么时候算新事件"）。而第 11 批要抽的正是**桩底下那一段**：
    记账写哪个对象、识别日志写什么、什么时候存样本。
    所以必须另有一把尺子，把这些副作用逐条钉住。

做法：跟 `test_counting.py` 一样用 `__new__` 造 Detector，
把 stats / tracker / dataset / detect_log 全换成**只记调用**的假对象，
然后看着"到底调了哪些方法、参数是什么"。

⚠ 这个脚本必须**在重构之前就是绿的** —— 先量现状，再抽代码。

用法：
    python _morph\\test_detector_apply.py

退出码：0 = 全过；1 = 有断言挂了。
"""
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import smoke_env                                   # noqa: E402  ★ 必须第一个
smoke_env.setup()

import detector                                    # noqa: E402
import detect_accounting                           # noqa: E402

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


# ---------------------------------------------------------------- 假对象
class FakeStats:
    def __init__(self):
        self.calls = []

    def add_mora(self, amount):
        self.calls.append(("add_mora", amount))

    def add_material(self, name, count, category):
        self.calls.append(("add_material", name, count, category))

    def add_artifact(self):
        self.calls.append(("add_artifact",))


class FakeTracker:
    """is_new_event 是**去重**那道闸；这里只关心它收的 key。"""

    def __init__(self, allow=True):
        self.allow = allow
        self.keys = []

    def is_new_event(self, key):
        self.keys.append(key)
        return self.allow


class FakeDataset:
    def __init__(self, boom=False):
        self.boom = boom
        self.calls = []

    def capture_gameplay(self, frame, name):
        if self.boom:
            raise RuntimeError("采集样本炸了")
        self.calls.append((frame, name))


class FakeLog:
    def __init__(self, boom=False):
        self.boom = boom
        self.calls = []

    def log_event(self, *args):
        if self.boom:
            raise RuntimeError("写日志炸了")
        self.calls.append(args)


def install_fake_log(boom=False):
    """把 `import detect_log` 换成假的（`_apply_event` 里是**局部 import**）"""
    mod = types.ModuleType("detect_log")
    fake = FakeLog(boom)
    mod.log_event = fake.log_event
    sys.modules["detect_log"] = mod
    return fake


def make(allow=True, dataset_boom=False, log_boom=False):
    d = detector.Detector.__new__(detector.Detector)
    d.settings = {"x": 1}
    d.stats = FakeStats()
    d.tracker = FakeTracker(allow)
    d.dataset = FakeDataset(dataset_boom)
    d.last_event = None
    d._dbg = lambda *a, **k: False
    d._log = lambda *a, **k: None
    # ⚠ 这一行是 `Detector.__init__` 里那一步的**镜像**（第 11 批加的装配）：
    #   记账 / 日志 / 样本走 `ledger`。`__init__` 改了这里也要跟着改，
    #   不然这个测试台测的就是个残缺对象（第一版就是这么崩的）。
    d.ledger = detect_accounting.Accounting(d.stats, d.dataset, d.settings)
    return d, install_fake_log(log_boom)


def ev_mora(amount=400, raw="摩拉 +400"):
    return {"type": "mora", "key": "mora", "amount": amount, "raw": raw}


def ev_mat(name="霜仙花", count=3, cat="monster", raw="霜仙花×3"):
    return {"type": "material", "key": "material:" + name, "name": name,
            "count": count, "category": cat, "raw": raw}


def ev_art(raw="教官的茶壶"):
    return {"type": "artifact", "key": "artifact", "count": 1, "raw": raw}


# ---------------------------------------------------------------- 用例
def main():
    print("=" * 70)
    print("第 11 批：`_apply_event` 的副作用（记什么、写什么日志、存不存样本）")
    print("=" * 70)

    print("\n---- 摩拉 ----")
    d, log = make()
    added = d._apply_event(ev_mora(400), "FRAME", use_tracker=False)
    check("返回值 added", added, True)
    check("stats 调用", d.stats.calls, [("add_mora", 400)])
    check("last_event 的描述", (d.last_event or (None, None))[1], "摩拉 +400")
    check("last_event 的时间戳是浮点", isinstance((d.last_event or (0,))[0], float), True)
    check("识别日志", log.calls,
          [("摩拉", "", 1, 400, "摩拉 +400", "行队列", {"x": 1})])
    check("样本采集（名字是空串）", d.dataset.calls, [("FRAME", "")])

    print("\n---- 材料 ----")
    d, log = make()
    d._apply_event(ev_mat("霜仙花", 3, "monster", "霜仙花×3"), "F", use_tracker=False)
    check("stats 调用（category 原样传）", d.stats.calls,
          [("add_material", "霜仙花", 3, "monster")])
    check("last_event 的描述", d.last_event[1], "霜仙花 ×3")
    check("识别日志", log.calls,
          [("材料", "霜仙花", 3, 0, "霜仙花×3", "行队列", {"x": 1})])
    check("样本采集带名字", d.dataset.calls, [("F", "霜仙花")])

    print("\n---- 材料：category 缺省是 monster ----")
    d, log = make()
    e = ev_mat("霜仙花", 1)
    e.pop("category")
    d._apply_event(e, "F", use_tracker=False)
    check("category 缺省", d.stats.calls, [("add_material", "霜仙花", 1, "monster")])

    print("\n---- 狗粮（圣遗物）----")
    d, log = make()
    d._apply_event(ev_art(), "F", use_tracker=False)
    check("stats 调用", d.stats.calls, [("add_artifact",)])
    check("last_event 的描述", d.last_event[1], "狗粮 +1")
    check("识别日志", log.calls,
          [("狗粮", "", 1, 0, "教官的茶壶", "行队列", {"x": 1})])

    print("\n---- 去重闸（use_tracker=True）----")
    d, log = make(allow=False)
    added = d._apply_event(ev_mora(400), "F", use_tracker=True)
    check("tracker 说不新 → 不记账", d.stats.calls, [])
    check("tracker 说不新 → 不写日志、不存样本",
          (log.calls, d.dataset.calls), ([], []))
    check("tracker 说不新 → added=False", added, False)
    check("tracker 收到的 key", d.tracker.keys, ["mora"])

    d, log = make(allow=True)
    d._apply_event(ev_mora(400), "F", use_tracker=True)
    check("tracker 说新 → 记账", d.stats.calls, [("add_mora", 400)])
    check("tracker 说新 → 日志来源是「区域扫描」",
          log.calls[0][5], "区域扫描")

    d, log = make(allow=True)
    d._apply_event(ev_mat("霜仙花", 1), "F", use_tracker=True)
    check("材料的去重 key", d.tracker.keys, ["material:霜仙花"])

    d, log = make(allow=True)
    d._apply_event(ev_art(), "F", use_tracker=True)
    check("狗粮的去重 key", d.tracker.keys, ["artifact"])

    print("\n---- 副作用炸了不能影响记账 ----")
    d, log = make(dataset_boom=True)
    added = d._apply_event(ev_mora(400), "F", use_tracker=False)
    check("样本采集抛异常 → 照样记账", d.stats.calls, [("add_mora", 400)])
    check("样本采集抛异常 → added 仍为 True", added, True)

    d, log = make(log_boom=True)
    added = d._apply_event(ev_mora(400), "F", use_tracker=False)
    check("写日志抛异常 → 照样记账", d.stats.calls, [("add_mora", 400)])
    check("写日志抛异常 → added 仍为 True", added, True)

    print("\n---- 未登记的名字（只写日志）----")
    d, log = make()
    d._log_rejected("编编花蜜", 1, "编编花蜜×1")
    check("走的是「未登记 / 不在名单里」那条", log.calls,
          [("未登记", "编编花蜜", 1, 0, "编编花蜜×1", "不在名单里", {"x": 1})])
    check("不记账", d.stats.calls, [])

    d, log = make(log_boom=True)
    d._log_rejected("编编花蜜", 1, "编编花蜜×1")      # 不该抛出去
    check("写日志炸了也不往外抛", True, True)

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
