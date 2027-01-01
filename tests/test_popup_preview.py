import sys
from pathlib import Path as _P
_ROOT = _P(__file__).resolve().parent.parent
for _d in ("core", "services", "ui", "tests"):
    _p = str(_ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)
# -*- coding: utf-8 -*-
"""【已作废】这个测试对应的功能已被用户要求删除（2026-09-29）。

原来测的是「开发者选项 → 弹窗预览」（能改标题/数字/材料并随时弹出来看）。
用户看过之后说不需要，那四行连同 `DevTab._preview_summary` / `_parse_popup_mats`
一起删掉了；同时「本次小结」弹窗里**材料只显示总数和种类数**，不再列具体物品
（挂机十几小时材料种类太多，列出来没意义）。

这个文件本身也可以删掉（沙箱当时没有工作区写权限，删不了，只能留个说明）。
"""


def main():
    print("这个测试对应的功能已经被用户要求删除了（2026-09-29）。")
    print("现在「本次小结」弹窗只显示：时长 / 摩拉 / 狗粮 / 材料总数（外加「共 N 种材料」）。")
    print("相关回归测试在 test_stop_summary.py。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
