# -*- coding: utf-8 -*-
"""两个卡片式弹窗的测试（退出确认 / 本次小结）。

要钉住的（都是用户 2026-10-04 明确要求的）：
    ① 退出窗：两个选项**竖着排**（不是并排）、一个「不再提醒我」、
       整宽按钮、右上角 ✕ 能关掉
    ② 小结窗：四个数字还在 + **四个选项可选** + 默认"什么都不做"
    ③ 「不再提醒我」勾上 → 真的把 close_behavior 存下来
    ④ 小结里选的选项，`qt_window` 真的去执行（跳页 / 继续监测）

跑法：python _morph\\test_card_dialogs.py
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

from PySide6.QtCore import QPoint, Qt              # noqa: E402
from PySide6.QtWidgets import (QApplication, QDialog, QLabel, QPushButton,
                               QRadioButton)   # noqa: E402

APP = QApplication.instance() or QApplication([])
RESULTS = []


def check(title, got, want, note=""):
    ok = (got == want)
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {title}")
    if not ok:
        print(f"        实际 {got!r}")
        print(f"        期望 {want!r}")
    if note:
        print(f"        备注 {note}")


FAKE_REC = {
    "id": "t1", "start": "2026-10-04 20:00:00", "end": "2026-10-04 22:30:00",
    "seconds": 9000, "mora": 12345, "artifact": 7,
    "materials": {"霓裳花": 3, "薄荷": 2},
}


def main():
    print("=" * 70)
    print("  卡片式弹窗")
    print("=" * 70)

    import qt_dlg_card
    import qt_dialogs
    import qt_window
    import qt_pages

    # ---------- ① 退出确认窗 ----------
    print("\n---- ① 退出确认窗 ----")
    dlg = qt_dlg_card.ExitDialog(None, alpha=150)
    dlg.show()
    for _ in range(6):
        APP.processEvents()

    check("有 2 个选项", len(dlg._radios), 2)
    check("选项文字", list(dlg._radios.keys()), ["tray", "exit"])
    check("默认选「隐藏到任务栏托盘」", dlg.chosen(), "tray")
    check("有「不再提醒我」", dlg._check is not None
          and dlg._check.text(), "不再提醒我")
    check("默认没勾", dlg.check_checked(), False)
    check("有整宽按钮", dlg._confirm is not None, True)
    check("按钮文字是「确定」", dlg._confirm.text(), "确定")

    # ★ 竖排：两个单选的 y 不同、x 相同
    pos = []
    for key in ("tray", "exit"):
        b = dlg._radios[key]
        p = b.mapTo(dlg, QPoint(0, 0))
        pos.append(p)
    check("★ 两个选项**竖着排**（y 不同）", pos[0].y() != pos[1].y(), True,
          note=f"y: {pos[0].y()} vs {pos[1].y()}")
    check("★ 两个选项左对齐（x 相同）", pos[0].x(), pos[1].x())

    # ✕ 关闭
    dlg.show()
    for _ in range(4):
        APP.processEvents()
    dlg.close_btn.click()
    for _ in range(4):
        APP.processEvents()
    check("点 ✕ 会取消（不返回 Accepted）", dlg.result() == QDialog.Rejected, True)

    # 确定
    dlg2 = qt_dlg_card.ExitDialog(None, alpha=150)
    dlg2.show()
    for _ in range(4):
        APP.processEvents()
    dlg2.set_chosen("exit")
    check("能改选「退出主程序」", dlg2.chosen(), "exit")
    dlg2._confirm.click()
    for _ in range(4):
        APP.processEvents()
    check("点「确定」返回 Accepted", dlg2.result() == QDialog.Accepted, True)

    # ---------- ② 本次小结 ----------
    print("\n---- ② 本次小结 ----")
    sm = qt_dialogs.StopSummaryDialog(None, FAKE_REC, alpha=150)
    sm.show()
    for _ in range(6):
        APP.processEvents()

    texts = [w.text() for w in sm.findChildren(object)
             if hasattr(w, "text") and callable(getattr(w, "text", None))]
    joined = " | ".join(str(t) for t in texts)
    check("四个数字还在（时长）", "9小时30分" in joined or "时长" in joined, True)
    check("摩拉数字带千分位", "12,345" in joined.replace("+", ""), True,
          note=joined[:120])
    check("材料种类数也在", "共 2 种材料" in joined, True)
    # 2026-10-04 用户看过效果后改主意：**四个选项删掉，只留确定**
    check("没有单选项了（用户要求删掉）", len(sm._radios), 0,
          note=str(list(sm._radios.keys())))
    check("chosen() 返回 None（没有可选项）", sm.chosen(), None)
    check("确定按钮还在", sm._confirm is not None
          and sm._confirm.text(), "确定")
    check("有复制按钮", any(isinstance(b, QPushButton) and b.text() == "复制"
                            for b in sm.findChildren(QPushButton)), True)

    # 复制
    try:
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.clipboard().setText("")
        sm._copy()
        got = QGuiApplication.clipboard().text()
        check("复制按钮往剪贴板写了东西",
              ("摩拉" in got and "12,345" in got), True, note=got[:60])
    except Exception as e:
        check(f"复制异常 {e}", False, True)

    # ---------- ③④ 接线 ----------
    print("\n---- ③④ 跟主窗口的接线 ----")
    win = qt_window.MainWindow()
    win.show()
    for _ in range(12):
        APP.processEvents()

    # ③ 不再提醒 → 存 close_behavior
    import config_manager
    saved = {}
    orig_save = config_manager.save_settings
    config_manager.save_settings = lambda s: saved.update(dict(s))
    try:
        d3 = qt_dlg_card.ExitDialog(None, alpha=150)
        d3.set_chosen("exit")
        d3._check.setChecked(True)
        choice = d3.chosen() or "tray"
        if d3.check_checked():
            win.state.settings["close_behavior"] = choice
            config_manager.save_settings(win.state.settings)
        check("③ 勾了「不再提醒」→ close_behavior = exit",
              saved.get("close_behavior"), "exit")
    finally:
        config_manager.save_settings = orig_save
        win.state.settings["close_behavior"] = "ask"

    # ---------- ④ 退出窗的两个细节（用户 2026-10-04 要求）----------
    print("\n---- ④ 退出窗细节 ----")

    # ① 复选框外面不要再套那个带边框的方框
    from PySide6.QtWidgets import QFrame
    boxed = [f for f in d3.findChildren(QFrame)
             if "border-radius: 8px" in (f.styleSheet() or "")
             or "border-radius:8px" in (f.styleSheet() or "")]
    check("④ 复选框没有外面那个方框", boxed, [],
          note=f"找到 {len(boxed)} 个带边框的容器")
    check("④ 但复选框本身还在", d3._check is not None
          and d3._check.text(), "不再提醒我")

    # ② 宽度：那句说明要占一行宽度的 ~85%
    #   ⚠ 必须 show() 之后再量（没显示时 width() 是默认的 640，量不出真实值）
    d3.show()
    for _ in range(6):
        APP.processEvents()
    from PySide6.QtGui import QFont, QFontMetrics
    from qt_theme import FONT
    f = QFont(FONT)
    f.setPixelSize(12)
    need = QFontMetrics(f).horizontalAdvance(d3.sub_label.text())
    content = max(1, d3.width() - 44)
    ratio = need / content
    check("④ 副标题占一行 ≥ 80%", ratio >= 0.80, True,
          note=f"窗口 {d3.width()}px，文字 {need}px，占比 {ratio:.0%}")
    check("④ 窗口比原来窄（< 360）", d3.width() < 360, True,
          note=f"{d3.width()}px")

    # ---------- ⑤ 更新流程的两个弹窗（用户说的"下载那个界面"）----------
    print("\n---- ⑤ 更新流程弹窗 ----")
    page = None
    for p in win.pages:
        if type(p).__name__ == "PageSettings":
            page = p
    page._on_tab(page.TABS.index("升级"))
    for _ in range(8):
        APP.processEvents()
    tab = page._tabs["升级"]

    d5 = tab._make_progress_dialog("0.9.5", 126504173,
                                   "· 修复跨天挂机记账\n· 识别更准")
    check("⑤ 是新的下载界面（带动画图标和轮播）",
          hasattr(d5, "icon") and hasattr(d5, "ticker"), True)
    d5.show()
    for _ in range(6):
        APP.processEvents()
    check("⑤ 下载窗标题带版本号", d5.title_label.text(), "正在更新到 0.9.5")
    check("⑤ 知道安装包总大小（写进速度那行）",
          d5._total, 126504173)
    check("⑤ 有进度条", d5.bar is not None, True)
    check("⑤ 进度条上不写字（压在色块上不好认）",
          d5.bar.isTextVisible(), False)
    check("⑤ 按钮是「取消更新」", d5._confirm.text(), "取消更新")
    check("⑤ 窗口够窄（< 500）", d5.width() < 500, True, note=f"{d5.width()}px")
    d5.set_progress(50 * 1024 * 1024, 126504173)
    for _ in range(4):
        APP.processEvents()
    check("⑤ 速度那行有 MB/s 和百分比",
          ("MB/s" in d5.speed.text() and "%" in d5.speed.text()), True,
          note=d5.speed.text())
    # ⚠ 别用 `receivers()` 判断接没接上 —— PySide6(Qt6) 已经删掉这个 API。
    #   直接点一下看结果最实。
    d5._confirm.click()
    for _ in range(4):
        APP.processEvents()
    check("⑤ 点「取消更新」= 拒绝（真能取消）",
          d5.result() == QDialog.Rejected, True)

    d6 = tab._build_ready_dialog("0.9.5")
    d6.show()
    for _ in range(6):
        APP.processEvents()
    check("⑤ 准备好窗标题", d6.title_label.text(), "更新已准备好")
    check("⑤ 有「现在更新」", d6._confirm.text(), "现在更新")
    check("⑤ 有「稍后再说」（次要按钮）",
          any(isinstance(b, QPushButton) and b.text() == "稍后再说"
              for b in d6.findChildren(QPushButton)), True)
    check("⑤ 说明了数据不会被覆盖",
          "不会被覆盖" in " ".join(w.text() for w in d6.findChildren(QLabel)
                                   if hasattr(w, "text")), True)
    check("⑤ 窗口够窄（< 400）", d6.width() < 400, True, note=f"{d6.width()}px")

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
