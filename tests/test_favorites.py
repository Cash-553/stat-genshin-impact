# -*- coding: utf-8 -*-
"""验证收藏夹：存副本、清空记录不影响收藏、删原记录收藏还在。"""

import json
import os
import pathlib
import shutil
import sys
import tempfile
from pathlib import Path as _P
_ROOT = _P(__file__).resolve().parent.parent
sys.path[:0] = [str(_ROOT / "core"), str(_ROOT / "tests")]
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import sessions  # noqa: E402

# 沙箱只允许写工作区内，所以临时目录放在 _morph 下面
TMP = pathlib.Path(tempfile.mkdtemp(prefix="statgi_fav_"))
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

sessions._file = lambda: TMP / "sessions.json"
sessions._fav_file = lambda: TMP / "favorites.json"

RESULTS = []


def check(title, got, want):
    ok = got == want
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {title}")
    if not ok:
        print(f"      实际 {got}")
        print(f"      期望 {want}")


def mk(start, mora=100, mats=None):
    r = sessions.make_record(start, start + 3600, 3600, mora, 2,
                            mats or {"破损的面具": 3})
    return r


print("=" * 62)
print("基础")
print("=" * 62)
r1 = mk(1758300000)
r2 = mk(1758310000, mora=500)
check("新记录有 id", bool(r1.get("id")), True)
check("两条记录 id 不同", r1["id"] == r2["id"], False)
check("老记录没有 id 也能算 key",
      sessions.record_key({"start": "2026-01-01 10:00:00",
                           "end": "2026-01-01 11:00:00"}),
      "2026-01-01 10:00:00|2026-01-01 11:00:00")

sessions.save_sessions([r1, r2])
check("存了 2 条", len(sessions.load_sessions()), 2)

print()
print("=" * 62)
print("收藏")
print("=" * 62)
sessions.add_favorite(r1)
check("收藏夹里有 1 条", len(sessions.load_favorites()), 1)
check("r1 已收藏", sessions.is_favorite(r1), True)
check("r2 未收藏", sessions.is_favorite(r2), False)

sessions.add_favorite(r1)
check("重复收藏不会存两份", len(sessions.load_favorites()), 1)

fav = sessions.load_favorites()[0]
check("收藏里是完整副本（摩拉一样）", fav["mora"], r1["mora"])
check("收藏里带了收藏时间", "favorited_at" in fav, True)

print()
print("=" * 62)
print("关键：外面删了，收藏夹还在")
print("=" * 62)
left = [r for r in sessions.load_sessions()
        if sessions.record_key(r) != sessions.record_key(r1)]
sessions.save_sessions(left)
check("收益记录只剩 1 条", len(sessions.load_sessions()), 1)
check("收藏夹里还有 1 条", len(sessions.load_favorites()), 1)
check("收藏那条的内容没丢", sessions.load_favorites()[0]["mora"], r1["mora"])

sessions.clear_sessions()
check("清空收益记录后，记录为 0", len(sessions.load_sessions()), 0)
check("清空收益记录后，收藏夹仍有 1 条", len(sessions.load_favorites()), 1)

print()
print("=" * 62)
print("移出收藏夹")
print("=" * 62)
sessions.remove_favorite(r1)
check("移出后收藏夹空", len(sessions.load_favorites()), 0)

print()
print("=" * 62)
print("批量操作")
print("=" * 62)
sessions.save_sessions([r1, r2])
sessions.clear_favorites()
for r in sessions.load_sessions():
    sessions.add_favorite(r)
check("批量收藏 2 条", len(sessions.load_favorites()), 2)
ids = sessions.favorite_ids()
check("favorite_ids 有 2 个", len(ids), 2)
check("批量判断命中", sessions.is_favorite(r1, ids), True)

shutil.rmtree(TMP, ignore_errors=True)

print()
print("=" * 62)
print("全部通过 ✓" if all(RESULTS) else f"有 {RESULTS.count(False)} 项失败 ✗")
print("=" * 62)
raise SystemExit(0 if all(RESULTS) else 1)
