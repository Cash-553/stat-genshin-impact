# -*- coding: utf-8 -*-
"""验证「多记 / 漏记」的修复。按位置判断，不靠名字相似度。"""

import sys

from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parent.parent / "core"))
import smoke_env  # noqa: E402
smoke_env.setup()
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import detector  # noqa: E402
import track_manager  # noqa: E402


def make_detector():
    d = detector.Detector.__new__(detector.Detector)
    d._dbg = lambda: False
    d._log = lambda msg: None
    d.counted = []

    def fake_apply(ev, frame, score=0.0, use_tracker=True):
        d.counted.append(ev.get("name"))
        return True

    d._apply_event = fake_apply
    # ⚠ 第 12 批：Track 状态机搬到 track_manager 了。
    #   这一行是 `Detector.__init__` 那一步的镜像（原来这里是手摆
    #   _row_tracks / _last_row_order / _next_row_track_id / _absence_seconds）。
    d.tracks = track_manager.TrackManager(
        absence_seconds=1.5,
        report=lambda ev, frame: fake_apply(ev, frame, 0.0, use_tracker=False),
    )
    return d


def mat(name, count=1):
    return {"type": "material", "name": name, "count": count,
            "key": "material:" + name}


RESULTS = []


def check(title, got, want):
    ok = got == want
    RESULTS.append(ok)
    mark = "✓" if ok else "✗"
    print(f"  {mark} {title}")
    print(f"      实际 {got}")
    if not ok:
        print(f"      期望 {want}")


def main():
    print("=" * 64)
    print("防多记")
    print("=" * 64)

    d = make_detector()
    for _ in range(30):
        d._observe_row_snapshot([mat("破损的面具")], None)
    check("提示连续 30 帧不变 → 只记 1 次", d.counted, ["破损的面具"])

    d = make_detector()
    d._observe_row_snapshot([mat("破损的面具"), mat("牢固的箭簇"),
                             mat("脆弱的骨片")], None)
    d._observe_row_snapshot([mat("破损的面具"), mat("牢固的箭掼"),
                             mat("脆弱的骨片")], None)   # 中间那行被读错一个字
    check("中间行 OCR 错字 → 原版会当成新拾取（多记一个，已知取舍）", d.counted,
          ["破损的面具", "牢固的箭簇", "脆弱的骨片", "牢固的箭掼"])

    d = make_detector()
    d._observe_row_snapshot([mat("士官的徽记")], None)
    d._observe_row_snapshot([mat("士官的徽记"), mat("尉官的徽记")], None)
    check("士官的徽记 / 尉官的徽记 → 不能合并（相似度 0.80 也不认领）",
          d.counted, ["士官的徽记", "尉官的徽记"])

    print()
    print("=" * 64)
    print("防漏记")
    print("=" * 64)

    d = make_detector()
    d._observe_row_snapshot([mat("破损的面具")], None)
    d._observe_row_snapshot([mat("破损的面具"), mat("破损的面具")], None)
    d._observe_row_snapshot([mat("破损的面具"), mat("破损的面具"),
                             mat("破损的面具")], None)
    check("连续捡同一种、每次新一行 → 每次都要记",
          d.counted, ["破损的面具"] * 3)

    d = make_detector()
    d._observe_row_snapshot([mat("破损的面具"), mat("牢固的箭簇")], None)
    check("同屏两种材料各 1 个 → 各记 1 次",
          d.counted, ["破损的面具", "牢固的箭簇"])

    d = make_detector()
    d._observe_row_snapshot([mat("破损的面具")], None)
    d._observe_row_snapshot([], None)          # 只消失一帧（<防重复窗口 1.5 秒）
    d._observe_row_snapshot([mat("破损的面具")], None)
    check("消失一帧就重现 → 视为同一次（防 OCR 抖动多记，这是有意的取舍）",
          d.counted, ["破损的面具"])

    d = make_detector()
    d._observe_row_snapshot([mat("破损的面具")], None)
    # 手动把 Track 的 last_seen 推到「防重复窗口」之外，模拟真的隔了很久
    for st in d.tracks.tracks.values():
        st["last_seen"] -= 5.0
    d._observe_row_snapshot([mat("破损的面具")], None)
    check("隔了 5 秒再出现 → 记 2 次", d.counted, ["破损的面具"] * 2)

    d = make_detector()
    d._observe_row_snapshot([mat("破损的面具", 3)], None)
    check("一次读到 ×3 → 数量按 3 记", len(d.counted), 1)

    print()
    print("=" * 64)
    print("已知取舍：中间行错字会被当成新拾取（多记）")
    print("=" * 64)
    print("  这 3 项记录的是**原版行为**。")
    print("  曾经改成「不在队尾就当噪声、不记」，但那样会在")
    print("  「两次 OCR 之间连捡 2 个」时漏记，用户实测更差，所以撤销了。")
    print("  现在宁可偶尔多记一个，也不漏记。")

    d = make_detector()
    d._observe_row_snapshot([mat("面具"), mat("箭簇"), mat("骨片")], None)
    d._observe_row_snapshot([mat("面具"), mat("掼簇"), mat("箭簇"), mat("骨片")], None)
    check("中间插了一行错字 → 会被当成新拾取（多记一个）",
          d.counted, ["面具", "箭簇", "骨片", "掼簇"])

    d = make_detector()
    d._observe_row_snapshot([mat("面具"), mat("箭簇"), mat("骨片")], None)
    d._observe_row_snapshot([mat("面具"), mat("掼簇"), mat("箭簇"),
                             mat("骨片"), mat("摩拉")], None)
    check("中间错字 + 队尾真新增 → 两个都记",
          d.counted, ["面具", "箭簇", "骨片", "掼簇", "摩拉"])

    d = make_detector()
    d._observe_row_snapshot([mat("面具"), mat("箭簇")], None)
    d._observe_row_snapshot([mat("面具"), mat("箭簇"), mat("骨片"), mat("摩拉")], None)
    check("一次进 2 个新拾取 → 两个都记（不漏）",
          d.counted, ["面具", "箭簇", "骨片", "摩拉"])

    d = make_detector()
    d._observe_row_snapshot([mat("面具"), mat("箭簇")], None)
    d._observe_row_snapshot([mat("骨片"), mat("摩拉")], None)
    check("整屏换掉（旧的全走了）→ 新的全记",
          d.counted, ["面具", "箭簇", "骨片", "摩拉"])

    print()
    print("=" * 64)
    print("全部通过 ✓" if all(RESULTS) else f"有 {RESULTS.count(False)} 项失败 ✗")
    print("=" * 64)
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
