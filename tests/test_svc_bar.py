# -*- coding: utf-8 -*-
"""第 7 批深检：`bar` 是不是同签名转发 + `fill_cfg` 跟原来那段内联代码等价。

四件事：

1. **身份检查**：`bar.load is bar_items.load` —— 同一个对象，
   行为由构造保证一致。
2. **`fill_cfg` 等价性**（最重要）：拿真实预设，
   把「原来 UI 里那段内联写法」和 `bar.fill_cfg()` 各算一遍，
   JSON 必须**逐字相同** —— 证明这次重构没改比较基准。
3. **预设增删改查往返**：存 / 列 / 改名 / 套用 / 删（写临时目录）。
4. **端到端**：造一个真的 `BarEditorDialog`，套用「经典」预设后
   `_detect_preset()` 必须认出「经典」——那段代码正是本批改过的
   （`_closest_preset` / `_cfg_matches`）。

⚠ 全程走 smoke_env 的临时目录，不碰真实 data\\。
"""
import json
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

from PySide6.QtWidgets import QApplication         # noqa: E402

APP = QApplication.instance() or QApplication([])

import bar_items                                   # noqa: E402
import bar                                     # noqa: E402

FAILS = []


def check(name, cond, extra=""):
    if cond:
        print(f"  [ok] {name}")
    else:
        print(f"  [!!] {name}  {extra}")
        FAILS.append(name)


def settle(n=8):
    for _ in range(n):
        APP.processEvents()


print("\n===== 1. 身份检查 =====")
forwarded = [n for n in dir(bar)
             if not n.startswith("_") and n != "fill_cfg"]
bad = [n for n in forwarded
       if not hasattr(bar_items, n) or getattr(bar, n) is not getattr(bar_items, n)]
check(f"转发的 {len(forwarded)} 个名字都是 bar_items 本身", not bad, bad)

check("**故意不**转发存储路径常量 ITEMS_FILE（存储细节不该露给 UI）",
      not hasattr(bar, "ITEMS_FILE"))
check("**故意不**转发私有 _fill_item",
      not hasattr(bar, "_fill_item"))
check("但提供了 fill_cfg 代替它", callable(bar.fill_cfg))

print("\n===== 2. fill_cfg 跟原来那段内联代码等价（关键）=====")


def old_way(p):
    """原来 UI 里写了两遍的那段（搬之前的样子）"""
    return {"window": dict(p.get("window") or bar_items.DEFAULT_WINDOW),
            "items": [bar_items._fill_item(x) for x in (p.get("items") or [])]}


def dump(o):
    return json.dumps(o, sort_keys=True, ensure_ascii=False)


same = []
for name in bar.preset_names():
    p = bar.all_presets().get(name)
    if not p:
        continue
    same.append(dump(old_way(p)) == dump(bar.fill_cfg(p)))
check(f"{len(same)} 套预设：新旧两种算法算出来**逐字相同**", all(same) and same)

# 残缺配置也得扛得住
check("fill_cfg({}) 不炸（window 补默认、items 空）",
      bar.fill_cfg({})["items"] == []
      and bar.fill_cfg({})["window"] == bar_items.DEFAULT_WINDOW)
check("fill_cfg(None) 不炸", bar.fill_cfg(None)["items"] == [])
check("fill_cfg 会真的补全字段（给一项缺字段的）",
      len(bar.fill_cfg({"items": [{"id": "x", "source": "mora"}]})["items"][0])
      > 2)

print("\n===== 3. 预设增删改查往返 =====")
NAMES = ("经典", "直播间")
check(f"内置预设认得出：{[n for n in NAMES if bar.is_builtin_preset(n)]}",
      all(bar.is_builtin_preset(n) for n in NAMES))

check("save_preset 存得下", bar.save_preset("自检预设", bar.load()) is True)
check("preset_names 里有了", "自检预设" in bar.preset_names())
check("不是内置预设", bar.is_builtin_preset("自检预设") is False)
check("user_presets 里也有了", "自检预设" in bar.user_presets())

check("rename_preset 改得动", bar.rename_preset("自检预设", "改过名了") is True)
check("旧名字没了", "自检预设" not in bar.preset_names())
check("新名字在", "改过名了" in bar.preset_names())

applied = bar.apply_preset("改过名了")
check("apply_preset 回了一份完整配置",
      isinstance(applied, dict) and "window" in applied and applied["items"])

check("delete_preset 删得掉", bar.delete_preset("改过名了") is True)
check("删完就没了", "改过名了" not in bar.preset_names())

print("\n===== 4. 端到端：编辑器认得出预设（本批改过的那段）=====")
import qt_bar_editor                               # noqa: E402

ed = qt_bar_editor.BarEditorDialog(None, 150)
settle()
check("构造时就会自己认一遍预设（__init__ 第 58 行）",
      isinstance(ed._preset, str))
ed._cfg = bar.apply_preset("经典")
detected = ed._detect_preset()
check(f"套用「经典」后 _detect_preset() 认出：{detected!r}", detected == "经典")
check("_cfg_matches('经典') 为真", ed._cfg_matches("经典") is True)

# ⚠ 直接测 _preset_drifted 的两个分支：
#   `__init__` 已经把它设成 _detect_preset() 的结果了，
#   所以"没设过 _preset"这个前提本来就不成立（第一版断言就是这么写错的）
ed._preset = ""
check("_preset 为空时 _preset_drifted() 为真（原语义）",
      ed._preset_drifted() is True)
ed._preset = "经典"
check("_preset='经典' 且配置匹配时 _preset_drifted() 为假",
      ed._preset_drifted() is False)

ed._cfg["items"][0]["width"] = int(ed._cfg["items"][0].get("width", 100)) + 7
check("改了宽度之后 _cfg_matches('经典') 变假", ed._cfg_matches("经典") is False)
check("_detect_preset() 也就不再认成「经典」", ed._detect_preset() != "经典")
check("这时 _preset_drifted() 为真（已经偏离了）",
      ed._preset_drifted() is True)
ed.hide()

print()
smoke_env.finish(not FAILS)
if FAILS:
    print(f"[FAIL] {len(FAILS)} 项不过：{FAILS}")
    sys.exit(1)
print("[PASS] bar 同签名转发、fill_cfg 等价、预设往返、编辑器认预设 全过 ✓")
sys.exit(0)
