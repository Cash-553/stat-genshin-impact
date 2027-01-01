# -*- coding: utf-8 -*-
"""core/sessions.py 全量测试：记录存取 / 去重 / 名称备注 / 收藏夹副本 / 损坏文件。"""
import json
import sys
import tempfile

import _env
from _env import check, summary


def main():
    rs = []
    tmp = _env.setup()
    sessions = _env.fresh("sessions")[0]
    TMP = __import__("pathlib").Path(tempfile.mkdtemp(prefix="statgi_sess_"))
    sessions._file = lambda: TMP / "sessions.json"
    sessions._fav_file = lambda: TMP / "favorites.json"

    # ---------- make_record ----------
    r = sessions.make_record(1758300000, 1758303600, 3600, 100, 2,
                             {"破损的面具": 3, "空项": 0})
    check(rs, "新记录有 12 位 id", len(r["id"]), 12)
    check(rs, "时间是本地时间字符串",
          (len(r["start"]), len(r["end"])), (19, 19))
    check(rs, "时长/摩拉/狗粮是整数",
          (r["seconds"], r["mora"], r["artifact"]), (3600, 100, 2))
    check(rs, "材料里的 0 被过滤", r["materials"], {"破损的面具": 3})
    check(rs, "name/notes 初始为空", (r["name"], r["notes"]), ("", ""))
    check(rs, "负数归 0",
          sessions.make_record(1, 2, -5, -3, -1, {})["seconds"], 0)

    # ---------- record_key ----------
    check(rs, "record_key：有 id 用 id", sessions.record_key(r), r["id"])
    check(rs, "record_key：老记录用 开始|结束",
          sessions.record_key({"start": "2026-01-01 10:00:00",
                               "end": "2026-01-01 11:00:00"}),
          "2026-01-01 10:00:00|2026-01-01 11:00:00")
    check(rs, "record_key：非 dict 返回空串", sessions.record_key("x"), "")

    # ---------- add_session / load / save ----------
    r1 = sessions.make_record(1758300000, 1758303600, 3600, 100, 2,
                              {"破损的面具": 3})
    r2 = sessions.make_record(1758310000, 1758313600, 3600, 500, 1,
                              {"史莱姆凝液": 1})
    sessions.add_session(r1)
    sessions.add_session(r2)
    check(rs, "存了 2 条", len(sessions.load_sessions()), 2)
    check(rs, "顺序是追加的", sessions.load_sessions()[0]["id"], r1["id"])
    sessions.add_session(r1)
    check(rs, "同一条（id 相同）不会存两遍", len(sessions.load_sessions()), 2)

    # 老记录（没 id）去重
    legacy = {"start": "2026-01-01 10:00:00", "end": "2026-01-01 11:00:00",
              "seconds": 3600, "mora": 1, "artifact": 0, "materials": {}}
    sessions.add_session(legacy)
    sessions.add_session(dict(legacy))
    check(rs, "老记录靠 开始|结束 去重", len(sessions.load_sessions()), 3)

    # 文件损坏 → 空列表
    (TMP / "sessions.json").write_text("{坏掉了", encoding="utf-8")
    check(rs, "损坏文件 → 返回空列表", sessions.load_sessions(), [])
    (TMP / "sessions.json").write_text(json.dumps({"not": "list"}),
                                       encoding="utf-8")
    check(rs, "不是数组 → 返回空列表", sessions.load_sessions(), [])

    # ---------- 名称 / 备注 ----------
    nr = {"start": "2026-01-01 10:00:00", "end": "2026-01-01 11:05:00",
          "seconds": 3900, "name": "", "notes": ""}
    check(rs, "默认名：日期 + 时间 + 时长",
          sessions.default_name(nr),
          "2026-01-01　10:00:00 → 11:05:00　时长 1小时05分")
    nr["name"] = "我的记录"
    check(rs, "改过名 → 用他的", sessions.display_name(nr), "我的记录")
    nr["name"] = ""
    check(rs, "空名 → 默认名", sessions.display_name(nr), sessions.default_name(nr))
    nr["notes"] = "备注内容"
    check(rs, "备注能读出来", sessions.display_notes(nr), "备注内容")
    check(rs, "非 dict 防炸", sessions.display_name("x"), "")

    # ---------- 时长格式 ----------
    check(rs, "45 秒", sessions.format_duration(45), "45秒")
    check(rs, "23 分 05 秒", sessions.format_duration(23 * 60 + 5), "23分05秒")
    check(rs, "1 小时 23 分", sessions.format_duration(1 * 3600 + 23 * 60 + 5),
          "1小时23分")

    # ---------- 收藏夹：存副本 ----------
    sessions.save_sessions([r1, r2])
    sessions.clear_favorites()
    sessions.add_favorite(r1)
    check(rs, "收藏夹里有 1 条", len(sessions.load_favorites()), 1)
    check(rs, "r1 已收藏", sessions.is_favorite(r1), True)
    check(rs, "r2 未收藏", sessions.is_favorite(r2), False)
    sessions.add_favorite(r1)
    check(rs, "重复收藏不会存两份", len(sessions.load_favorites()), 1)
    fav = sessions.load_favorites()[0]
    check(rs, "收藏是完整副本（摩拉一样）", fav["mora"], r1["mora"])
    check(rs, "带了收藏时间", "favorited_at" in fav, True)
    r1["mora"] = 99999
    check(rs, "改原记录不影响收藏（深拷贝）",
          sessions.load_favorites()[0]["mora"], 100)

    # 删原记录 / 清空记录 → 收藏还在
    sessions.save_sessions([r2])
    check(rs, "收益记录只剩 1 条", len(sessions.load_sessions()), 1)
    check(rs, "收藏夹里还有 1 条", len(sessions.load_favorites()), 1)
    sessions.clear_sessions()
    check(rs, "清空收益记录后为 0", len(sessions.load_sessions()), 0)
    check(rs, "清空收益记录不动收藏夹", len(sessions.load_favorites()), 1)

    # 移出收藏夹（dict / key 都行）
    sessions.remove_favorite(r1)
    check(rs, "remove_favorite(dict) 后为空", len(sessions.load_favorites()), 0)
    sessions.add_favorite(r1)
    sessions.add_favorite(r2)
    sessions.remove_favorite(sessions.record_key(r1))
    check(rs, "remove_favorite(key) 只删那一条",
          [sessions.record_key(x) for x in sessions.load_favorites()],
          [sessions.record_key(r1) if False else sessions.record_key(r2)])
    ids = sessions.favorite_ids()
    check(rs, "favorite_ids 返回 key 集合", isinstance(ids, set) and len(ids) == 1,
          True)

    # ---------- update_record：记录 + 收藏副本 + 手上那份 三处同步 ----------
    sessions.save_sessions([r1, r2])
    sessions.clear_favorites()
    sessions.add_favorite(r1)
    ok = sessions.update_record(r1, name="改过的名", notes="备注A")
    check(rs, "update_record 返回 True", ok, True)
    by_id = {x["id"]: x for x in sessions.load_sessions()}
    check(rs, "收益记录里的改了", by_id[r1["id"]]["name"], "改过的名")
    check(rs, "收藏夹副本也改了", sessions.load_favorites()[0]["name"], "改过的名")
    check(rs, "手上的对象也同步了", r1["name"], "改过的名")
    check(rs, "别的记录没被动", by_id[r2["id"]]["name"], "")
    check(rs, "不存在的记录返回 False",
          sessions.update_record({"id": "nope"}, name="x"), False)
    check(rs, "非 dict 防炸", sessions.update_record("x", name="y"), False)

    # ---------- 批量 ----------
    sessions.save_sessions([r1, r2])
    sessions.clear_favorites()
    for rec in sessions.load_sessions():
        sessions.add_favorite(rec)
    check(rs, "批量收藏 2 条", len(sessions.load_favorites()), 2)
    sessions.clear_favorites()
    check(rs, "clear_favorites 清空", len(sessions.load_favorites()), 0)

    import shutil
    shutil.rmtree(TMP, ignore_errors=True)
    _env.cleanup()
    return summary("test_sessions", rs)


if __name__ == "__main__":
    sys.exit(main())
