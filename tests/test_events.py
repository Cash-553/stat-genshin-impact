# -*- coding: utf-8 -*-
"""core/events.py 全量测试：统一事件契约（normalize / build_key / 构造器 / 事件流视图）。"""
import sys

import _env
from _env import check, summary


def main():
    rs = []
    _env.setup()
    ev = _env.fresh("events")[0]

    # ---------- normalize：四种类型 ----------
    m = ev.normalize({"type": "mora", "amount": "400", "raw": "摩拉 +400"})
    check(rs, "mora：amount 转 int", m["amount"], 400)
    check(rs, "mora：key 固定 mora", m["key"], "mora")
    check(rs, "mora：count 恒 1", m["count"], 1)
    check(rs, "mora：没塞 name（样本采集要拿空名字）", "name" in m, False)

    mat = ev.normalize({"type": "material", "name": " 霜仙花 ", "count": 3,
                        "raw": "霜仙花×3"})
    check(rs, "material：name 去空白", mat["name"], "霜仙花")
    check(rs, "material：key = material:名字", mat["key"], "material:霜仙花")
    check(rs, "material：count 保留", mat["count"], 3)
    check(rs, "material：category 缺省 monster", mat["category"], "monster")

    art = ev.normalize({"type": "artifact", "count": 5, "raw": "x"})
    check(rs, "artifact：key 固定 artifact", art["key"], "artifact")
    check(rs, "artifact：count 恒 1", art["count"], 1)

    kill = ev.normalize({"type": "kill", "count": "2", "raw": "击杀×2"})
    check(rs, "kill：key 固定 kill", kill["key"], "kill")
    check(rs, "kill：count 转 int", kill["count"], 2)

    # ---------- normalize：不合法的 ----------
    check(rs, "不是 dict → None", ev.normalize("x"), None)
    check(rs, "未知 type → None", ev.normalize({"type": "bogus"}), None)
    check(rs, "没有 type → None", ev.normalize({}), None)
    check(rs, "material 没名字 → None",
          ev.normalize({"type": "material", "name": "   "}), None)
    check(rs, "mora 金额不是数 → None",
          ev.normalize({"type": "mora", "amount": "abc"}), None)
    check(rs, "material count 0 → 归 1",
          ev.normalize({"type": "material", "name": "x", "count": 0})["count"], 1)
    check(rs, "kill count 坏值 → 归 1",
          ev.normalize({"type": "kill", "count": "坏"})["count"], 1)

    # ---------- normalize 不修改传进来的那份 ----------
    src = {"type": "material", "name": "x"}
    _ = ev.normalize(src)
    check(rs, "normalize 不改原 dict", src == {"type": "material", "name": "x"}, True)

    # ---------- build_key ----------
    check(rs, "build_key：mora", ev.build_key({"type": "mora"}), "mora")
    check(rs, "build_key：artifact", ev.build_key({"type": "artifact"}), "artifact")
    check(rs, "build_key：kill", ev.build_key({"type": "kill"}), "kill")
    check(rs, "build_key：material",
          ev.build_key({"type": "material", "name": "霜仙花"}), "material:霜仙花")
    check(rs, "build_key：material 没名字 → 空", ev.build_key({"type": "material"}), "")

    # ---------- 构造器 ----------
    check(rs, "make_mora", ev.make_mora(50, raw="r"),
          {"type": "mora", "key": "mora", "amount": 50, "count": 1, "raw": "r"})
    check(rs, "make_material",
          ev.make_material("霜仙花", 2, raw="t"),
          {"type": "material", "key": "material:霜仙花", "name": "霜仙花",
           "count": 2, "category": "monster", "raw": "t"})
    check(rs, "make_artifact",
          ev.make_artifact(raw="a"),
          {"type": "artifact", "key": "artifact", "count": 1, "raw": "a"})
    check(rs, "make_kill",
          ev.make_kill(3, raw="k"),
          {"type": "kill", "key": "kill", "name": "", "count": 3,
           "elite": False, "raw": "k"})
    for e in (ev.make_mora(1), ev.make_material("x"), ev.make_artifact(),
              ev.make_kill()):
        check(rs, f"构造器产物过关（{e['type']}）", ev.normalize(e) is not None, True)

    # ---------- public_view（事件流 / 界面用） ----------
    pv = ev.public_view((123.5, "霜仙花 ×2"), ev.normalize(
        {"type": "material", "name": "霜仙花", "count": 2}))
    check(rs, "public_view 带时间戳/描述", (pv["t"], pv["desc"]), (123.5, "霜仙花 ×2"))
    check(rs, "public_view 带结构化字段",
          (pv["type"], pv["key"], pv["name"], pv["count"]),
          ("material", "material:霜仙花", "霜仙花", 2))
    pv2 = ev.public_view((1, "摩拉 +5"), ev.normalize({"type": "mora", "amount": 5}))
    check(rs, "public_view：摩拉带 amount", pv2["amount"], 5)
    check(rs, "public_view：空事件不炸", ev.public_view(None, {})["type"], "")

    _env.cleanup()
    return summary("test_events", rs)


if __name__ == "__main__":
    sys.exit(main())
