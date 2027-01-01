# -*- coding: utf-8 -*-
"""「重新框选 → 恢复默认」的行为测试（2026-09-29 加）。

用户要求：手动框完之后如果不满意，得能**退回默认**（自动检测游戏窗口）。

要钉住：
    ① 那一行会显示"当前是哪种方式"（默认 / 手动 W×H）
    ② 点「恢复默认」把 settings 里的 region 清成 None
    ③ 没框过的时候点它 → 只是提示"已经是默认"，不会乱改设置
    ④ 恢复默认之后那一行又变回"自动检测游戏窗口"
    ⑤ 框选保存之后那一行会变成手动 + 尺寸
    ⑥ 顺带：PageLaunch.on_show 只能有一个（以前定义了两次）

跑法：python _morph\\test_region_reset.py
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

from PySide6.QtWidgets import QApplication         # noqa: E402

APP = QApplication.instance() or QApplication([])
RESULTS = []


def check(title, got, want, note=""):
    ok = (got == want)
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {title}")
    print(f"        实际 {got}")
    if not ok:
        print(f"        期望 {want}")
    if note:
        print(f"        备注 {note}")


def main():
    import qt_window

    print("=" * 70)
    print("重新框选 → 恢复默认")
    print("=" * 70)

    win = qt_window.MainWindow()
    win.show()
    for _ in range(15):
        APP.processEvents()
    page = win.pages[0]                    # 第 0 页 = 启动
    page.on_show()
    APP.processEvents()

    print("\n---- ① 先把状态设成「默认」，说明要跟着写对 ----")
    # ⚠ 临时设置是从用户真实 settings.json 拷来的 —— 里面**可能本来就有**
    #   手动框选的区域（实测就有 188×118）。所以这里先显式设成默认再验。
    win.state.set_setting("region", None)
    page._sync_region_desc()
    check("有那一张子卡片", page.region_card is not None, True)
    check("说明写着默认方式",
          "自动检测" in page.region_card.desc_label.text(), True,
          note=page.region_card.desc_label.text())

    print("\n---- ② 已经是默认时点「恢复默认」：只提示，不改设置 ----")
    smoke_env.INFO_CALLS.clear()
    page._on_reset_region()
    check("弹了一次提示", len(smoke_env.INFO_CALLS), 1)
    if smoke_env.INFO_CALLS:
        check("提示说已经是默认",
              "已经是默认" in smoke_env.INFO_CALLS[0][0], True)
    check("region 还是 None", win.state.settings.get("region"), None)

    print("\n---- ③ 手动设一个区域 → 那一行要跟着变 ----")
    win.state.set_setting("region", {"x": 100, "y": 200, "w": 480, "h": 120})
    page._sync_region_desc()
    txt = page.region_card.desc_label.text()
    check("说明里写了尺寸", "480" in txt and "120" in txt, True, note=txt)
    check("说明里写了「手动」", "手动" in txt, True)

    print("\n---- ④ 点「恢复默认」→ region 清空 + 说明回到自动 ----")
    page._on_reset_region()                # 弹窗有桩：question 返回 Yes
    check("region 被清成 None", win.state.settings.get("region"), None)
    check("说明回到自动检测",
          "自动检测" in page.region_card.desc_label.text(), True,
          note=page.region_card.desc_label.text())

    print("\n---- ⑤ 恢复之后还能再框（不会把入口弄坏） ----")
    win.state.set_setting("region", {"x": 1, "y": 2, "w": 300, "h": 80})
    page._sync_region_desc()
    check("又能显示手动区域", "手动" in page.region_card.desc_label.text(), True)
    page._on_reset_region()
    check("再恢复一次也没问题", win.state.settings.get("region"), None)

    print("\n---- ⑥ on_show 只该有一个定义（以前被第二个 pass 覆盖） ----")
    import inspect
    src = inspect.getsource(type(page))
    n = src.count("def on_show(")
    check("PageLaunch 里只有一个 on_show", n, 1)

    try:
        win._shutdown()
    except Exception:
        pass

    print()
    print("=" * 70)
    print(f"[{'PASS' if all(RESULTS) else 'FAIL'}] "
          f"{RESULTS.count(True)} / {len(RESULTS)} 条断言通过")
    print("=" * 70)
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    code = main()
    smoke_env.finish(code == 0)
    sys.exit(code)
