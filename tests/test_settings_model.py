# -*- coding: utf-8 -*-
"""core/settings_model.py 全量测试：统一配置对象（dict 兼容 + 属性 + 类型化 + 防错键）。"""
import json
import sys

import _env
from _env import check, summary


def main():
    rs = []
    tmp = _env.setup()
    cm = _env.fresh("settings_model", "config_manager")[1]
    Settings = cm.Settings

    # ---------- 默认值表还是那一份 ----------
    s = Settings(dict(cm.DEFAULT_SETTINGS), defaults=cm.DEFAULT_SETTINGS)
    check(rs, "是 dict 的子类（旧代码 .get/[] 照旧可用）", isinstance(s, dict), True)
    check(rs, "dict 相等比较照旧", s == cm.DEFAULT_SETTINGS, True)
    check(rs, "len / keys 照旧", len(s), len(cm.DEFAULT_SETTINGS))

    # ---------- 属性访问 ----------
    check(rs, "属性读：tick_interval", s.tick_interval, 100)
    check(rs, "属性读：only_foreground", s.only_foreground,
          cm.DEFAULT_SETTINGS["only_foreground"])
    check(rs, "属性读：hotkey", s.hotkey, "关闭")
    try:
        _ = s.no_such_key_xyz
        raised = False
    except AttributeError:
        raised = True
    check(rs, "未知属性抛 AttributeError", raised, True)

    # ---------- 属性写 ----------
    s.tick_interval = 150
    check(rs, "属性写 → 落到 dict 里", s["tick_interval"], 150)
    s.set("enable_mora", True)
    check(rs, "set() 写进去", s.enable_mora, True)
    try:
        s.no_such_setting_abc = 1
        raised = False
    except AttributeError:
        raised = True
    check(rs, "写未知设置项 → AttributeError（防打错字）", raised, True)
    check(rs, "写未知设置项没进 dict", "no_such_setting_abc" in s, False)

    # ---------- 默认值回落 ----------
    s2 = Settings({"tick_interval": 200}, defaults=cm.DEFAULT_SETTINGS)
    check(rs, "没给的键 → 属性回落到默认值", s2.ocr_interval,
          cm.DEFAULT_SETTINGS["ocr_interval"])
    check(rs, "给了的键 → 用给的值", s2.tick_interval, 200)
    check(rs, "defaults 属性给出默认值表（副本）",
          s2.defaults["tick_interval"], 100)
    s2.defaults["tick_interval"] = 999
    check(rs, "defaults 改副本不影响对象", s2._defaults["tick_interval"], 100)

    # ---------- 类型化读取 ----------
    s3 = Settings({"tick_interval": "150", "ocr_interval": "坏值",
                   "change_threshold": "2.5", "enable_mora": "false",
                   "only_foreground": "true", "hotkey": 123,
                   "dataset_path": None},
                  defaults=cm.DEFAULT_SETTINGS)
    check(rs, "get_int：字符串数字", s3.get_int("tick_interval"), 150)
    check(rs, "get_int：坏值 → 回落默认值",
          s3.get_int("ocr_interval"), cm.DEFAULT_SETTINGS["ocr_interval"])
    check(rs, "get_float：字符串转 float", s3.get_float("change_threshold"), 2.5)
    check(rs, "get_bool：'false' 是假", s3.get_bool("enable_mora"), False)
    check(rs, "get_bool：'true' 是真", s3.get_bool("only_foreground"), True)
    check(rs, "get_str：数字转字符串", s3.get_str("hotkey"), "123")
    check(rs, "get_str：None → 空串", s3.get_str("dataset_path"), "")
    check(rs, "get_int 显式默认值优先", s3.get_int("没有这个键", 42), 42)

    # ---------- 旧 dict 的用法照旧 ----------
    check(rs, ".get 旧写法", s3.get("tick_interval"), "150")
    check(rs, "[] 旧写法", s3["tick_interval"], "150")
    s3.update({"tick_interval": 300})
    check(rs, ".update 旧写法", s3.tick_interval, 300)
    check(rs, "to_dict 是纯 dict", type(s3.to_dict()) is dict, True)
    check(rs, "raw 就是它自己（旧的设置门面用）", s3.raw is s3, True)
    check(rs, "json.dumps 能直接序列化",
          json.loads(json.dumps(s3))["tick_interval"], 300)

    # ---------- config_manager 读回来的就是 Settings ----------
    s4 = cm.load_settings()
    check(rs, "load_settings 返回 Settings", isinstance(s4, Settings), True)
    check(rs, "load_settings 的默认值表带着",
          s4.defaults.get("tick_interval"), 100)

    # ---------- 写盘再读回：对象不丢 ----------
    s4.tick_interval = 250
    s4.enable_mora = True
    cm.save_settings(s4)
    s5 = cm.load_settings()
    check(rs, "存盘/读回还是 Settings", isinstance(s5, Settings), True)
    check(rs, "值还在", (s5.tick_interval, s5.enable_mora), (250, True))
    check(rs, "读回后默认值表也在",
          s5.defaults.get("tick_interval"), 100)

    _env.cleanup()
    return summary("test_settings_model", rs)


if __name__ == "__main__":
    sys.exit(main())
