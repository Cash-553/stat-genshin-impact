# -*- coding: utf-8 -*-
"""第 5 批深检：svc_* 到底是不是"同一个函数对象"，写路径能不能真的跑通。

为什么光有 `check_no_direct_imports.py` 还不够：
    那个脚本只查"名字存在"。名字存在不等于行为一样 ——
    万一转发时写错了一个参数默认值，名字照样存在。

这里做两件事：

1. **身份检查**：`records.load_sessions is sessions.load_sessions`。
   是**同一个对象**就等于行为**由构造保证**一致，不用再逐个人肉比对。

2. **往返测试**：真的加一条记录 → 读回来 → 收藏 → 取消 → 清空。
   冒烟测试只渲染页面，**写路径根本点不到**。

全程走 smoke_env 的临时目录，不碰真实 data\\。
"""
import sys
from pathlib import Path as _P
_ROOT = _P(__file__).resolve().parent.parent
for _d in ("core", "services", "ui", "tests"):
    _p = str(_ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import smoke_env                                   # noqa: E402
smoke_env.setup()

import filters_db                                  # noqa: E402
import names_db                                    # noqa: E402
import sessions                                    # noqa: E402
import names                                   # noqa: E402
import records                                 # noqa: E402

FAILS = []


def check(name, cond, extra=""):
    if cond:
        print(f"  [ok] {name}")
    else:
        print(f"  [!!] {name}  {extra}")
        FAILS.append(name)


print("\n===== 1. 身份检查（同一个对象 = 行为由构造保证一致）=====")

NAMES_FROM_DB = ["load", "save", "reset_to_default", "materials", "artifacts",
                 "material_set", "artifact_set"]
bad = [n for n in NAMES_FROM_DB if getattr(names, n) is not getattr(names_db, n)]
check(f"names 的 {len(NAMES_FROM_DB)} 个名单函数都是 names_db 本身", not bad, bad)

FILTERS_FROM_DB = ["LISTS", "KEY_LABEL", "KEY_KIND", "defaults", "normalize",
                   "get", "names_of", "is_enabled", "allows",
                   "empty_enabled_whitelists", "empty_enabled_blacklists"]
bad = [n for n in FILTERS_FROM_DB
       if getattr(names, n) is not getattr(filters_db, n)]
check(f"names 的 {len(FILTERS_FROM_DB)} 个过滤函数都是 filters_db 本身", not bad, bad)

FROM_SESSIONS = ["load_sessions", "save_sessions", "add_session", "clear_sessions",
                 "new_id", "record_key", "make_record", "default_name",
                 "display_name", "display_notes", "update_record",
                 "format_duration", "load_favorites", "save_favorites",
                 "favorite_ids", "is_favorite", "add_favorite",
                 "remove_favorite", "clear_favorites"]
bad = [n for n in FROM_SESSIONS if getattr(records, n) is not getattr(sessions, n)]
check(f"records 的 {len(FROM_SESSIONS)} 个函数都是 sessions 本身", not bad, bad)

print("\n===== 2. 名单 / 过滤往返 =====")
d = names.load()
check("names.load() 读得到名单", isinstance(d, dict) and "materials" in d)
b = names.builtin_names()
check(f"names.builtin_names() 有 {len(b)} 个内置名字", len(b) > 100)
check("names.material_set() 非空", len(names.material_set()) > 0)

f = names.get({})
check("names.get({}) 给得出默认过滤配置", isinstance(f, dict) and len(f) > 0)
check("names.defaults() 非空", len(names.defaults()) > 0)
check("names.KEY_LABEL 非空", len(names.KEY_LABEL) > 0)

k = list(names.KEY_LABEL)[0]
check(f"names.is_enabled({{}}, {k!r}) 返回布尔",
      isinstance(names.is_enabled({}, k), bool))
check(f"names.names_of({{}}, {k!r}) 返回列表",
      isinstance(names.names_of({}, k), list))

w = names.empty_enabled_whitelists({})
bl = names.empty_enabled_blacklists({})
check("names.empty_enabled_* 返回列表", isinstance(w, list) and isinstance(bl, list))

print("\n===== 3. 记录写路径往返（冒烟测试点不到的那部分）=====")
records.clear_sessions()
records.clear_favorites()
check("clear_sessions() 之后是空的", records.load_sessions() == [])

rec = records.make_record(1700000000, 1700003600, 3600, 1234, 5, {"摩拉": 3})
records.add_session(rec)
rows = records.load_sessions()
check("add_session() 之后读得到 1 条", len(rows) == 1, f"实际 {len(rows)}")
key = records.record_key(rows[0])
check("record_key() 非空", bool(key))
check(f"display_name() 给出名字：{records.display_name(rows[0])!r}",
      bool(records.display_name(rows[0])))

check("一开始不是收藏", records.is_favorite(rows[0]) is False)
records.add_favorite(rows[0])
check("add_favorite() 之后是收藏",
      records.is_favorite(records.load_sessions()[0]) is True)
check("load_favorites() 有 1 条", len(records.load_favorites()) == 1)

records.update_record(rows[0], name="测试名字", notes="测试备注")
again = records.load_sessions()[0]
check("update_record() 改名生效", records.display_name(again) == "测试名字")
check("update_record() 改备注生效", records.display_notes(again) == "测试备注")

records.remove_favorite(key)
check("remove_favorite() 之后不是收藏",
      records.is_favorite(records.load_sessions()[0]) is False)

records.clear_sessions()
records.clear_favorites()
check("清空后记录和收藏都空",
      records.load_sessions() == [] and records.load_favorites() == [])

print()
if FAILS:
    print(f"[FAIL] {len(FAILS)} 项不过：{FAILS}")
    smoke_env.finish(False)
    sys.exit(1)
print("[PASS] svc_* 是同一个函数对象，写路径往返全部正常 ✓")
smoke_env.finish(True)
sys.exit(0)
