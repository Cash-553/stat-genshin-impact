# -*- coding: utf-8 -*-
"""界面缩放（ui_scale）测试 —— Qt 这一半（2026-09-29 加的功能）。

设置里那个「界面缩放」只是**存一个数**，真正生效的是 `main.py` 在
建 QApplication **之前** 设的环境变量 `QT_SCALE_FACTOR`，
Qt 只在那一刻读一次（所以设置里写着"重启后生效"）。

这个脚本验两件事（都不起子进程）：
    ① 外观页的下拉框真能把值写进 settings
    ② `main.py` 确实在启动时设这个变量，而且**顺序对**（必须在建 App 之前）

⚠ 「QT_SCALE_FACTOR 到底有没有用」那半放在 `test_ui_scale_env.py`：
  它要起子进程对比，而父进程里已经有 Qt 对象时子进程容易僵住（踩过）。

跑法：python _morph\\test_ui_scale.py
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

RESULTS = []
CHILD = HERE / "_probe_scale_child.py"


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
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])

    print("=" * 70)
    print("界面缩放：设置项能写进去 + main.py 的顺序对不对")
    print("=" * 70)

    print("\n---- ① 设置项能写进去 ----")
    import config_manager
    check("默认值是 1.0",
          float(config_manager.DEFAULT_SETTINGS.get("ui_scale", 0)), 1.0)
    import qt_window
    win = qt_window.MainWindow()
    win.show()
    for _ in range(15):
        app.processEvents()
    ps = win.pages[3]
    ps._on_tab(0)                                  # 外观页
    tab = ps._tabs["外观"]
    check("下拉框有 100/110/125 三档",
          [tab.scale_dd.itemText(i) for i in range(tab.scale_dd.count())],
          ["100%（默认）", "110%", "125%"])
    check("当前显示 100%", tab.scale_dd.currentText(), "100%（默认）")
    smoke_env.INFO_CALLS.clear()
    tab.scale_dd.setCurrentText("125%")            # 触发 _on_ui_scale
    check("写进设置了", float(ps.cfg.raw.get("ui_scale", 0)), 1.25)
    check("弹了一次『要重启』的提示", len(smoke_env.INFO_CALLS), 1)
    if smoke_env.INFO_CALLS:
        check("提示里说清楚了要重启",
              "重启" in smoke_env.INFO_CALLS[0][1], True)
    tab.scale_dd.setCurrentText("100%（默认）")
    check("改回来也写进去了", float(ps.cfg.raw.get("ui_scale", 1)), 1.0)
    try:
        win._shutdown()
    except Exception:
        pass

    print("\n---- ② main.py 确实在启动时设这个变量、且顺序对 ----")
    src = (HERE.parent / "ui" / "main.py").read_text(encoding="utf-8")
    check("main.py 里设了 QT_SCALE_FACTOR", "QT_SCALE_FACTOR" in src, True)
    i_env = src.find("QT_SCALE_FACTOR")
    i_app = src.find("app = QApplication(sys.argv)")
    check("设在 QApplication 之前（顺序不能反）",
          -1 < i_env < i_app, True,
          note=f"环境变量在 {i_env} 字符处，建 App 在 {i_app} 字符处")
    check("读的是设置里的 ui_scale", 'get("ui_scale"' in src, True)
    check("=1.0 时不去设（不干扰默认）", "abs(_sc - 1.0) > 0.001" in src, True)

    check("另一半测试在（环境变量真的有用）", CHILD.exists(), True)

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
