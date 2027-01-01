# -*- coding: utf-8 -*-
"""第 10 批（= 第 6 步的 6.0）：**10 个必测场景**的 detector 回归测试。

出处：`新建文件夹\\StatGI_最终版_5行FIFO拾取Track_素材库性能优化_DeepSeek_Harness.md`
      第 43~50 章（Test 1 ~ Test 10）。

为什么必须先有它：
    `重构步骤细化.md` 写着「**没有这 10 个测试，不许动 `detector.py`**」——
    第 6 步要抽日志 / 记账 / Track 生命周期，抽的时候必须能证明
    「识别结果一个都没变」。这个脚本就是那把尺子。

⚠ 两种记录，分得很清楚：

    [必过]   回归网。**钉住的是"现在的行为"**（不是文档理想值）。
             它红了 = 行为变了 —— 要么是 bug，要么是你有意改的，
             那就要来改这里，并且顺手看下面对应的 [文档] 行。
    [文档]   文档要求 vs 现在的差距。**不影响退出码**，但会大声打出来。
             缺口被修好时它会自动变成"符合"。

用法：
    python _morph\\test_detector_tracks.py

退出码：0 = [必过] 全过；1 = 有 [必过] 挂了。
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import smoke_env                                   # noqa: E402  ★ 必须第一个
smoke_env.setup()

import detector                                    # noqa: E402
import track_manager                               # noqa: E402

RESULTS = []          # (编号, 标题, 实际, 期望, 类别, 通过, 备注)
_STEPS = [0]


# ---------------------------------------------------------------- 测试台
class Clock:
    """假的墙上时间 —— Track 的 MISSING / ENDED 全靠它，不然只能靠 sleep。"""

    def __init__(self):
        self.t = 1000.0

    def time(self):
        return self.t

    def advance(self, seconds):
        self.t += seconds


_REAL_TIME = detector.time


def use_clock():
    c = Clock()
    detector.time = c
    return c


def make_detector(absence=1.5):
    """造一个**只装 Track 逻辑**的 Detector（不启动线程、不开画面）。

    跟 `_morph\\test_counting.py` 是同一套造法：
      · `__new__` 绕过 `__init__`（那里面要建 OCR / 线程）
      · `_apply_event` 换成只记账的桩 —— 入账的**时机和次数**才是被测对象

    ⚠ 第 12 批之后，Track 状态机住在 `track_manager.TrackManager` 里，
      所以这里要**按 `Detector.__init__` 的接法**把它装上去 ——
      这一行就是那一步的镜像，`__init__` 改了这儿也得改。
    """
    d = detector.Detector.__new__(detector.Detector)
    d._dbg = lambda *a, **k: False
    d._log = lambda *a, **k: None
    d.counted = []

    def fake_apply(ev, frame, score=0.0, use_tracker=True):
        d.counted.append(ev.get("name"))
        return True

    d._apply_event = fake_apply
    d.tracks = track_manager.TrackManager(
        absence_seconds=absence,
        report=lambda ev, frame: fake_apply(ev, frame, 0.0, use_tracker=False),
    )
    return d


def mat(name, count=1):
    return {"type": "material", "name": name, "count": count,
            "key": "material:" + name}


def feed(d, rows):
    """喂一帧 OCR 结果（rows 就是"当前可见的那几行"，最多 5 行）"""
    return d._observe_row_snapshot(list(rows), None)


def ids(d):
    """当前活跃 Track 的 id，按显示顺序（原来的 `_last_row_order`）"""
    return d.tracks.order


def check(cid, title, got, want, kind="必过", note=""):
    _STEPS[0] += 1
    ok = (got == want)
    RESULTS.append((cid, title, got, want, kind, ok, note))
    mark = "✓" if ok else ("✗" if kind == "必过" else "△")
    print(f"  {mark} [{kind}] {title}")
    print(f"        实际 {got}")
    if not ok:
        print(f"        期望 {want}")
    if note:
        print(f"        备注 {note}")
    return ok


# ---------------------------------------------------------------- 10 个场景
def test1_同一行连续_ocr():
    """Test 1：`霜仙花 ×1` 连续 10 帧 → +1"""
    d = make_detector()
    for _ in range(10):
        feed(d, [mat("霜仙花", 1)])
    check("T1", "同一行连续 OCR 10 帧 → 只记 1 次", d.counted, ["霜仙花"])


def test2_数量丢失():
    """Test 2：`×1 / × / ×1` 不断链 → +1（数量不是身份）"""
    d = make_detector()
    feed(d, [mat("霜仙花", 1)])
    feed(d, [mat("霜仙花", 0)])          # OCR 只读到「霜仙花 ×」
    feed(d, [mat("霜仙花", 1)])
    check("T2", "数量丢失（×1 → × → ×1）不断链 → 1 次", d.counted, ["霜仙花"])


def test3_ocr_名称抖动():
    """Test 3：`稻仙花 / 霜仙花 / 仙花岗` → 纠错后都是 `霜仙花` → +1

    分两步验：① 纠错层真的把三种错字都归到「霜仙花」；
              ② 归到同一个名字之后，Track 只记 1 次。
    第 ① 步用**受控的小名单**（{"霜仙花"}），不依赖用户真实的 names.json。
    """
    d = make_detector()
    pool = {"霜仙花"}
    variants = ["稻仙花", "霜仙花", "仙花岗", "霜仙花"]
    fixed = []
    for v in variants:
        got = d._fuzzy_match(v, pool)
        fixed.append(got or v)
    check("T3a", "纠错层把 稻仙花/霜仙花/仙花岗 都归到「霜仙花」",
          fixed, ["霜仙花"] * 4)

    for name in fixed:
        feed(d, [mat(name, 1)])
    check("T3b", "名称抖动（同一个 Track）→ 只记 1 次", d.counted, ["霜仙花"])


def test4_同名快速连续拾取():
    """Test 4：5 次同名快速拾取 → +5（绝不能去重成 +1）"""
    d = make_detector()
    for n in range(1, 6):
        feed(d, [mat("霜仙花", 1)] * n)          # 每捡一个，列表长一行
    check("T4", "同名快速连续拾取 5 次 → +5", d.counted, ["霜仙花"] * 5)


def test5_同名同数量超过_5_个():
    """Test 5：第 6 个同名同数量的快速拾取

    文档要求 +6；按 FIFO 建模，第 6 个会把第 1 行挤出屏幕，
    于是「出队 + 入队」之后**列表内容完全一样** → LCS 全配上，
    新的那一次数不出来。这是模型的**固有盲区**（备忘「五之二」规则 11）。
    """
    d = make_detector()
    feed(d, [mat("霜仙花", 1)] * 5)              # 1~5 个：满 5 行
    feed(d, [mat("霜仙花", 1)] * 5)              # 第 6 个：前部退出 + 尾部新增
    check("T5", "【钉住现状】第 6 个同名同数量 → 只多记 0 次", len(d.counted), 5)
    check("T5-doc", "第 6 个同名同数量 → 文档要求 +6", len(d.counted), 6,
          kind="文档", note="规则 11 固有盲区，见开发状态备忘「五之二」")


def test6_补位():
    """Test 6：A 退出、B/C 上移补位 → B/C 的 Track **不变**（Y 变了不算新 Track）"""
    d = make_detector()
    feed(d, [mat("A"), mat("B"), mat("C")])
    before = ids(d)
    feed(d, [mat("B"), mat("C")])
    after = ids(d)
    check("T6a", "补位后 B/C 还是原来那两个 Track（身份没变）",
          after, before[1:])
    check("T6b", "补位不产生新拾取", d.counted, ["A", "B", "C"])


def test7_批量消失():
    """Test 7：[A,B,C,D,E] → [F,G,H,I,J] = 5 个 END + 5 个 NEW，不能按名字错配"""
    d = make_detector()
    feed(d, [mat(x) for x in "ABCDE"])
    before = set(ids(d))
    feed(d, [mat(x) for x in "FGHIJ"])
    after = ids(d)
    check("T7a", "整批换掉之后，一个旧 Track 都没被继承",
          len(before & set(after)), 0)
    check("T7b", "5 个新的都入账", d.counted, list("ABCDE") + list("FGHIJ"))


def test8_单帧漏读():
    """Test 8：`A B C` → `A C` → `A B C`（B 只是漏读一帧）

    文档要求：B 的 Track 必须**恢复**，不能新建一个 B（否则多记一次）。
    """
    d = make_detector()
    feed(d, [mat("A"), mat("B"), mat("C")])
    feed(d, [mat("A"), mat("C")])               # B 漏读一帧（没超 absence 窗口）
    feed(d, [mat("A"), mat("B"), mat("C")])
    check("T8", "【钉住现状】中间那行漏读一帧就重现 → 现在的记数",
          len(d.counted), 4,
          note="第 3 帧把 B 当成队尾新增了（多记 1 个）")
    check("T8-doc", "漏读一帧 → 文档要求 B 恢复原 Track、不新建", len(d.counted), 3,
          kind="文档",
          note="现在的匹配池只含上一帧出现的 Track，漏读的那行就掉出池子了")


def test9_真正消失后重新出现():
    """Test 9：A 完全结束（超过 absence 窗口）后再出现 → 新 Track → +2"""
    clock = use_clock()
    d = make_detector(absence=1.5)
    feed(d, [mat("A")])
    first = ids(d)
    clock.advance(2.0)                          # 超过 Track 生命周期窗口
    feed(d, [mat("A")])
    second = ids(d)
    check("T9a", "隔了 2 秒再出现 → 是新 Track，不是原来那个",
          bool(set(first) & set(second)), False)
    check("T9b", "同一个名字出现两次 → +2", d.counted, ["A", "A"])


def test10_同名_track_不串号():
    """Test 10：三个同名的 Track，第一个退出后，**剩下来的必须是后两个**

    文档要求：不能变成「Track 1 / Track 2」（即不能把身份往前错位继承）。
    """
    d = make_detector()
    feed(d, [mat("霜仙花")] * 3)
    before = ids(d)
    feed(d, [mat("霜仙花")] * 2)
    after = ids(d)
    check("T10-doc", "同名序列：退出的是**第一个**，留下的是后两个",
          after, before[1:], kind="文档",
          note="LCS 在内容完全相同时取的是靠前的匹配，所以现在留下的是前两个")
    check("T10", "【钉住现状】三个同名 Track 退一个之后留下的是哪些",
          after, before[:2])


# ---------------------------------------------------------------- 报告
def main():
    print("=" * 70)
    print("第 10 批：10 个必测场景（5 行 FIFO 拾取 Track）")
    print("=" * 70)

    for fn in (test1_同一行连续_ocr, test2_数量丢失, test3_ocr_名称抖动,
               test4_同名快速连续拾取, test5_同名同数量超过_5_个, test6_补位,
               test7_批量消失, test8_单帧漏读, test9_真正消失后重新出现,
               test10_同名_track_不串号):
        print()
        fn()

    detector.time = _REAL_TIME

    must = [r for r in RESULTS if r[4] == "必过"]
    docs = [r for r in RESULTS if r[4] == "文档"]
    bad = [r for r in must if not r[5]]
    gaps = [r for r in docs if not r[5]]

    print()
    print("=" * 70)
    print(f"[必过] {len(must) - len(bad)} / {len(must)} 通过")
    print(f"[文档] {len(docs) - len(gaps)} / {len(docs)} 符合文档要求")
    if gaps:
        print("\n⚠ 跟文档不一致的地方（现状已钉住，不影响退出码）：")
        for cid, title, got, want, _k, _ok, note in gaps:
            print(f"  {cid}  {title}")
            print(f"        文档要求 {want}，现在是 {got}")
            if note:
                print(f"        {note}")
    if bad:
        print("\n[FAIL] 这些【必过】挂了 —— 说明行为变了：")
        for cid, title, got, want, _k, _ok, note in bad:
            print(f"  {cid}  {title}\n        实际 {got}\n        期望 {want}")
    print("=" * 70)

    # 名单是不是真的加载了（T3 之外的信息，方便排查）
    try:
        print(f"[info] 材料名单 {len(detector.MATERIAL_NAME_SET)} 个 / "
              f"圣遗物 {len(detector.ARTIFACT_NAME_SET)} 个")
    except Exception:
        pass
    return 1 if bad else 0


def _reset():
    RESULTS.clear()
    _STEPS[0] = 0


def selftest():
    """自检：**故意把 LCS 匹配弄坏**，确认【必过】真的会变红。

    ⚠ 绿灯必须见过红灯才算数 —— 一个永远绿的测试等于没有。
      弄坏的办法：`lcs_pairs` 永远返回空 = 每帧都当"队尾新增"
      （这正是"按 Y 坐标认身份"会退化成的那种行为）。

    ⚠ 第 12 批之后要打的是 `track_manager.TrackManager.lcs_pairs` ——
      识别器上那个 `Detector._lcs_pairs` 只剩一层转发，打它没用。
    """
    print("=" * 70)
    print("自检：把 `lcs_pairs` 弄成永远返回空，确认【必过】会变红")
    print("=" * 70)
    real = track_manager.TrackManager.lcs_pairs
    track_manager.TrackManager.lcs_pairs = staticmethod(
        lambda old_labels, new_labels: [])
    _reset()
    import contextlib
    import io
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            code = main()
    finally:
        track_manager.TrackManager.lcs_pairs = real
        detector.time = _REAL_TIME

    red = [r[0] for r in RESULTS if r[4] == "必过" and not r[5]]
    ok = (code == 1) and bool(red)
    print(f"  退出码 {code}（期望 1）")
    print(f"  变红的【必过】项：{len(red)} 个 {red}")
    print("  [ok] 尺子会响 ✓" if ok else "  [!!] 尺子坏了：弄坏代码它居然还是绿的 ✗")
    _reset()
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _code = selftest()
    else:
        _code = main()
    smoke_env.finish(_code == 0)
    sys.exit(_code)
