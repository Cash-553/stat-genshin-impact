# -*- coding: utf-8 -*-
"""core/names_db.py 全量测试：读 / 写 / 回退默认 / 空名单 / 列表内容。"""
import json
import sys

import _env
from _env import check, summary


def main():
    rs = []
    tmp = _env.setup()
    gn, names_db = _env.fresh("generated_names", "names_db")
    f = tmp / "data" / "names.json"

    # ---------- 首次：没有文件 → 从内置生成 ----------
    check(rs, "一开始没有 names.json", f.exists(), False)
    d = names_db.load()
    check(rs, "load 后 names.json 生成了", f.is_file(), True)
    check(rs, "材料数量 = 内置默认数量", len(d["materials"]), len(gn.MATERIAL_NAMES))
    check(rs, "圣遗物数量 = 内置默认数量", len(d["artifacts"]), len(gn.ARTIFACT_NAMES))
    check(rs, "结构是 materials/artifacts",
          sorted(d.keys()), ["artifacts", "materials"])

    # ---------- 名单内容（锁住之前补过的名字） ----------
    mats, arts = set(d["materials"]), set(d["artifacts"])
    for n in ("史莱姆凝液", "牢固的箭镞", "牢固的箭簇", "浮游幽核", "妖精绿艾"):
        check(rs, f"材料名单含「{n}」", n in mats, True)
    for n in ("奇迹之沙", "奇迹之砂", "战狂的翎羽", "战狂的羽饰",
              "不动玄石之相", "不动玄岩之相"):
        check(rs, f"圣遗物名单含「{n}」", n in arts, True)

    # ---------- save：去空白 / 去空项 ----------
    s = names_db.save({"materials": ["  史莱姆凝液 ", "", "浆果", "  "],
                       "artifacts": [" 奇迹之沙", ""]})
    check(rs, "save 去空白/去空项",
          (s["materials"], s["artifacts"]), (["史莱姆凝液", "浆果"], ["奇迹之沙"]))
    check(rs, "写盘后 load 读得到", names_db.load(), s)

    # ---------- 空名单 → 回退默认（防误删导致全都识别不到） ----------
    f.write_text(json.dumps({"materials": [], "artifacts": []}), encoding="utf-8")
    d2 = names_db.load()
    check(rs, "空名单 → 回退内置默认",
          len(d2["materials"]) == len(gn.MATERIAL_NAMES), True)

    # ---------- 损坏文件 → 回退默认 ----------
    f.write_text("{ 坏掉了", encoding="utf-8")
    d3 = names_db.load()
    check(rs, "损坏文件 → 回退内置默认",
          len(d3["artifacts"]) == len(gn.ARTIFACT_NAMES), True)

    # ---------- 恢复默认 ----------
    names_db.save({"materials": ["x"], "artifacts": []})
    names_db.reset_to_default()
    check(rs, "reset_to_default 恢复内置名单",
          len(names_db.load()["materials"]), len(gn.MATERIAL_NAMES))

    # ---------- 便捷读取 ----------
    check(rs, "materials() 与 load() 一致",
          names_db.materials(), names_db.load()["materials"])
    check(rs, "artifacts() 与 load() 一致",
          names_db.artifacts(), names_db.load()["artifacts"])
    check(rs, "material_set() 是集合",
          isinstance(names_db.material_set(), set), True)
    check(rs, "artifact_set() 是集合",
          isinstance(names_db.artifact_set(), set), True)

    _env.cleanup()
    return summary("test_names_db", rs)


if __name__ == "__main__":
    sys.exit(main())
