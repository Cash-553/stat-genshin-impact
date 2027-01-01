# -*- coding: utf-8 -*-
"""core/pickup_parser.py 全量测试：解析层已从 Detector 拆出来、可独立使用。"""
import sys

import _env
from _env import check, summary


def main():
    rs = []
    _env.setup()
    pp_mod, detector = _env.fresh("pickup_parser", "detector")
    PickupParser = pp_mod.PickupParser
    mats = set(detector.MATERIAL_NAME_SET)
    arts = set(detector.ARTIFACT_NAME_SET)
    idx_m = detector._build_len_index(mats)
    idx_a = detector._build_len_index(arts)
    rejected = []
    dropped = []

    def settings(**kw):
        s = {"enable_mora": True, "enable_material": True,
             "enable_artifact": True, "mora_max_amount": 3000}
        s.update(kw)
        return s

    def mk(**kw):
        s = settings(**kw)
        if "filters" in kw:
            s["records"] = {"filters": kw.pop("filters")}
        return PickupParser(s, artifacts=arts, materials=mats,
                            art_index=idx_a, mat_index=idx_m,
                            on_rejected=lambda *a: rejected.append(a),
                            on_mora_dropped=lambda *a: dropped.append(a))

    # ---------- 不建 Detector 也能解析 ----------
    p = mk()
    ev = p.parse_pickup_text("破损的面具×3")
    check(rs, "材料：名字+数量",
          (ev["type"], ev["name"], ev["count"]), ("material", "破损的面具", 3))
    check(rs, "材料：带 raw", ev.get("raw"), "破损的面具×3")
    ev = p.parse_text_event("摩拉 +400")
    check(rs, "摩拉：解析金额", (ev["type"], ev["amount"]), ("mora", 400))
    ev = p.parse_text_event("战狂的羽饰")
    check(rs, "圣遗物：解析出来", ev["type"], "artifact")
    ev = p.parse_text_event("教官的茶壶")
    check(rs, "圣遗物：关键词兜底", ev["type"], "artifact")

    # ---------- 名单纠错 ----------
    ev = p.parse_text_event("破损的面俱×2")
    check(rs, "名单纠错 → 最近的真名",
          (ev["name"], ev["count"]), ("破损的面具", 2))

    # ---------- 开关 / 上限 ----------
    check(rs, "enable_mora 关掉 → 不认",
          mk(enable_mora=False).parse_text_event("摩拉 +400"), None)
    p3 = mk(mora_max_amount=300)
    ev = p3.parse_text_event("摩拉 +400")
    check(rs, "摩拉超上限 → 丢掉", ev, None)
    check(rs, "超上限写了「未统计」回调", len(dropped) > 0, True)
    check(rs, "上限 0 = 不限制",
          mk(mora_max_amount=0).parse_text_event("摩拉 +20000")["amount"], 20000)

    # ---------- 黑白名单 ----------
    s = settings()
    s["records"] = {"filters": {"material_black": {"enabled": True,
                                                    "names": ["破损的面具"]}}}
    pb = PickupParser(s, artifacts=arts, materials=mats,
                      art_index=idx_a, mat_index=idx_m)
    check(rs, "黑名单挡住", pb.parse_text_event("破损的面具"), None)

    # ---------- 未登记 / 经验书 ----------
    ev = mk().parse_text_event("阿巴阿巴")
    check(rs, "未登记 → None", ev, None)
    check(rs, "未登记写了日志回调",
          bool(rejected) and rejected[-1][0] == "阿巴阿巴", True)
    check(rs, "经验书丢弃", mk().parse_text_event("大英雄的经验"), None)

    # ---------- 圣遗物判定 ----------
    check(rs, "is_artifact_name：套装名", p.is_artifact_name("战狂的羽饰"), True)
    check(rs, "is_artifact_name：材料不是", p.is_artifact_name("破损的面具"), False)

    # ---------- Detector 上的同名委托照旧 ----------
    d = detector.Detector.__new__(detector.Detector)
    d.settings = settings()
    d._dbg = lambda *a: False
    ev = d._parse_text_event("摩拉 +400")
    check(rs, "Detector._parse_text_event 委托照旧", ev["amount"], 400)
    check(rs, "Detector 用的是 PickupParser",
          type(d._get_parser()).__name__, "PickupParser")
    check(rs, "Detector._is_artifact_name 委托照旧",
          d._is_artifact_name("战狂的羽饰"), True)
    check(rs, "Detector._parse_pickup_text 委托照旧",
          d._parse_pickup_text("破损的面具×2")["count"], 2)

    _env.cleanup()
    return summary("test_pickup_parser", rs)


if __name__ == "__main__":
    sys.exit(main())
