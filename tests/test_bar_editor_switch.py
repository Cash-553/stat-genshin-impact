# -*- coding: utf-8 -*-
"""备忘 #17 那个 bug 的回归测试：右键「隐藏这一项」开关要跟着变。

bug 是什么：
    `qt_bar_editor._set_visible()` 只写数据 + `_save()`，**自己不重画开关**。
    而右键菜单（`_tab_menu`）是**直接调它**的 —— 于是改完数据，
    标签前面那个开关还显示旧状态，要等下一次 `_rebuild_tabs()`
    （重开编辑器、增删项目）才同步。用户看着就是"点了没反应"。

怎么发现的：`smoke_ui.py` 里「关掉第 0 项」跟上一张截图**哈希完全相同**
    —— 说明那一步啥也没改变。当时靠脚本里手动补一刀 `_rebuild_tabs()` 绕过。
    修复之后那一刀撤掉了，所以冒烟里那句 `differ_from` 现在真的在验它。

为什么还要单独一个脚本：冒烟那一步只有"绿"的一面。
    这里**连"红"的一面也验**：把 `_sync_switch` 打桩成空函数
    （= 修复前的行为），画面就必须**不变**。

用法：
    python _morph\\test_bar_editor_switch.py

退出码：0 = 全过；1 = 有断言挂了。
"""
import hashlib
import sys
from pathlib import Path as _P
_ROOT = _P(__file__).resolve().parent.parent
for _d in ("core", "services", "ui", "tests"):
    _p = str(_ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import smoke_env                                   # noqa: E402  ★ 必须第一个
smoke_env.setup()

from PySide6.QtWidgets import QApplication         # noqa: E402

APP = QApplication.instance() or QApplication([])
RESULTS = []


def wait(ms=260):
    """真的等一段墙上时间 —— `Switch` 有 120ms 滑动动画，光 processEvents 会
    停在动画起点（这个坑文档里记过）。"""
    end = time.monotonic() + ms / 1000.0
    while time.monotonic() < end:
        APP.processEvents()
        time.sleep(0.01)


def shot(w):
    """截一张图 -> 哈希（先等动画跑完、布局激活）。

    ⚠ 一定要**先存成局部变量**再取 bits() —— 写成
      `bytes(w.grab().toImage().bits())` 那种一行流会**访问违例**
      （QPixmap/QImage 是临时对象，`bits()` 给的内存view 指向已经释放的内存，
       PySide6 上这是经典坑：Windows 上直接 "access violation" 崩掉）。
    """
    try:
        w.layout().activate()
    except Exception:
        pass
    wait()
    pm = w.grab()
    img = pm.toImage()
    raw = bytes(img.bits())
    return hashlib.sha256(raw).hexdigest()[:16]


def strip_hash(ed):
    """抓**标签栏那一条**的哈希。

    ⚠ 不能抓整个对话框：编辑器的标签栏住在 `项目页` 那个 QStackedWidget 页里，
       `_nav(1)` 之前它是隐藏的 —— 抓整框的话开关变化**根本不在图里**
       （第一版就是这么假通过的：开关都关了，整框哈希却一模一样）。
    """
    return shot(ed.tab_bar)


def check(title, got, want, note=""):
    ok = (got == want)
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {title}")
    print(f"        实际 {got}")
    if not ok:
        print(f"        期望 {want}")
    if note:
        print(f"        备注 {note}")


def make_editor(win):
    import qt_bar_editor
    ed = qt_bar_editor.BarEditorDialog(win, 150)
    ed.show()
    wait(150)
    ed._nav(1)          # 切到「项目页」—— 标签栏就在那一页里
    wait(150)
    return ed


def main():
    import qt_window

    print("=" * 70)
    print("备忘 #17：悬浮窗编辑器右键「隐藏这一项」—— 开关要跟着变")
    print("=" * 70)

    win = qt_window.MainWindow()
    win.show()
    wait(120)

    print("\n---- 绿：正常路径 ----")
    ed = make_editor(win)
    before = strip_hash(ed)
    ed._set_visible(0, False)
    after = strip_hash(ed)
    check("`_set_visible` 之后标签栏必须变（开关跟着重画）",
          before != after, True, note="修复前这里是「完全相同」")
    check("数据也写对了", bool(ed._cfg["items"][0].get("visible", True)), False)
    check("开关状态跟数据一致", ed.tab_btns[0][1].isChecked(), False)
    ed.hide()

    print("\n---- 红：把 _sync_switch 打桩掉（= 修复前的行为）----")
    ed2 = make_editor(win)
    ed2._sync_switch = lambda idx: None        # ← 这就是修复前
    before2 = strip_hash(ed2)
    ed2._set_visible(0, False)
    after2 = strip_hash(ed2)
    check("打桩之后标签栏**不该**变（这正是原来那个 bug）",
          before2 != after2, False,
          note="这一条要是变成「变了」，说明测试没打在点子上")
    ed2.hide()

    print("\n---- 从开关自己点进去那条路 ----")
    ed3 = make_editor(win)
    _box, sw = ed3.tab_btns[0]
    fired = []
    sw.toggled.connect(lambda v: fired.append(v))
    sw.setChecked(False)                # 走 toggled 真实路径
    wait()
    check("点开关 → 数据里 visible=False",
          bool(ed3._cfg["items"][0].get("visible", True)), False)
    check("点开关 → toggled 只响一次", len(fired), 1)
    ed3.hide()

    print("\n---- _sync_switch 不能触发 toggled（否则会绕回 _set_visible）----")
    ed4 = make_editor(win)
    fired4 = []
    ed4.tab_btns[0][1].toggled.connect(lambda v: fired4.append(v))
    ed4._set_visible(0, False)          # 由"右键菜单"那条路调
    wait()
    check("_sync_switch 用 blockSignals 挡住了 toggled", fired4, [])
    check("画面还是变了", ed4.tab_btns[0][1].isChecked(), False)
    ed4.hide()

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
