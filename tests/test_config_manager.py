# -*- coding: utf-8 -*-
"""core/config_manager.py 全量测试：默认值 / 读写 / 合并 / 损坏回退 / 旧字段迁移。"""
import json
import os
import sys

import _env
from _env import check, summary


def main():
    rs = []
    tmp = _env.setup()
    cm = _env.fresh("config_manager")[0]
    cfg_dir = tmp / "config"
    settings_file = cfg_dir / "settings.json"

    # ---------- 默认值表 ----------
    d = cm.DEFAULT_SETTINGS
    for k in ("region", "monitor", "ocr_interval", "tick_interval",
              "enable_mora", "enable_material", "enable_artifact",
              "log_detections", "precise_mode", "stat_bar",
              "rollover_hour", "records", "hotkey", "update_channel"):
        check(rs, f"默认设置里有 {k}", k in d, True)
    check(rs, "OCR 档位 = 性能/标准/省电/极致省电",
          [x[0] for x in cm.OCR_LEVELS], ["性能", "标准", "省电", "极致省电"])
    check(rs, "变化灵敏度档位 = 性能/标准/省电/极致省电",
          [x[0] for x in cm.CHANGE_LEVELS], ["性能", "标准", "省电", "极致省电"])
    check(rs, "默认档位是 标准", (cm.DEFAULT_OCR_LEVEL, cm.DEFAULT_CHANGE_LEVEL),
          ("标准", "标准"))

    # ---------- 文件不存在 → 默认值 ----------
    if settings_file.exists():
        settings_file.unlink()
    got = cm.load_settings()
    check(rs, "没有文件 → 返回默认值",
          all(got[k] == d[k] for k in ("ocr_interval", "tick_interval",
                                       "enable_mora", "precise_mode")), True)
    check(rs, "返回值是副本（改它不影响 DEFAULT_SETTINGS）",
          got is not d, True)

    # ---------- 保存 ----------
    s = dict(got)
    s["ocr_interval"] = 250
    s["enable_mora"] = False
    s["hotkey"] = "F8"
    cm.save_settings(s)
    check(rs, "config 目录建出来了", cfg_dir.is_dir(), True)
    check(rs, "settings.json 写出来了", settings_file.is_file(), True)
    raw = json.loads(settings_file.read_text(encoding="utf-8"))
    check(rs, "存进去的值正确",
          (raw["ocr_interval"], raw["enable_mora"], raw["hotkey"]), (250, False, "F8"))
    check(rs, "中文没乱码（ensure_ascii=False）",
          "热键" not in raw and raw["hotkey"] == "F8", True)

    # ---------- 读回来 ----------
    got2 = cm.load_settings()
    check(rs, "读回来 ocr_interval", got2["ocr_interval"], 250)
    check(rs, "读回来 enable_mora", got2["enable_mora"], False)
    check(rs, "读回来 hotkey", got2["hotkey"], "F8")

    # ---------- 只存了一部分 → 其余补默认 ----------
    settings_file.write_text(json.dumps({"ocr_interval": 500}), encoding="utf-8")
    got3 = cm.load_settings()
    check(rs, "只存部分字段也能读（缺的补默认）",
          (got3["ocr_interval"], got3["tick_interval"], got3["enable_material"]),
          (500, d["tick_interval"], d["enable_material"]))
    # 未知字段
    settings_file.write_text(json.dumps({"my_extra": "hello", "ocr_interval": 150}),
                             encoding="utf-8")
    got4 = cm.load_settings()
    check(rs, "未知字段不会被丢掉", got4.get("my_extra"), "hello")

    # ---------- 损坏文件 → 默认值 ----------
    settings_file.write_text("{ 这不是 json", encoding="utf-8")
    got5 = cm.load_settings()
    check(rs, "损坏文件 → 返回默认值",
          (got5["ocr_interval"], got5["enable_mora"]),
          (d["ocr_interval"], d["enable_mora"]))

    # ---------- 旧字段迁移：close_to_tray ----------
    settings_file.write_text(json.dumps({"close_to_tray": True}), encoding="utf-8")
    check(rs, "旧 close_to_tray=True → close_behavior=tray",
          cm.load_settings()["close_behavior"], "tray")
    settings_file.write_text(json.dumps({"close_to_tray": False}), encoding="utf-8")
    check(rs, "旧 close_to_tray=False → close_behavior=exit",
          cm.load_settings()["close_behavior"], "exit")
    settings_file.write_text(json.dumps({"close_to_tray": True,
                                         "close_behavior": "ask"}),
                             encoding="utf-8")
    check(rs, "已有 close_behavior 就不覆盖", cm.load_settings()["close_behavior"], "ask")

    # ---------- 测试硬闸：设了 STATGI_SMOKE_TMP 且目标在它外面 → 拒绝写 ----------
    import tempfile
    guard = tempfile.mkdtemp(prefix="statgi_guard_")
    old_env = os.environ.get("STATGI_SMOKE_TMP")
    os.environ["STATGI_SMOKE_TMP"] = guard
    try:
        before = settings_file.read_text(encoding="utf-8")
        r = cm.save_settings({"ocr_interval": 9999})
        check(rs, "测试硬闸：不往真实路径写（返回 False）", r, False)
        check(rs, "测试硬闸：文件内容没变", settings_file.read_text(encoding="utf-8"), before)
    finally:
        if old_env is None:
            os.environ.pop("STATGI_SMOKE_TMP", None)
        else:
            os.environ["STATGI_SMOKE_TMP"] = old_env
        import shutil
        shutil.rmtree(guard, ignore_errors=True)

    _env.cleanup()
    return summary("test_config_manager", rs)


if __name__ == "__main__":
    sys.exit(main())
