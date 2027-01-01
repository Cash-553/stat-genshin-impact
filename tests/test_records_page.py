# -*- coding: utf-8 -*-
"""收益记录页的性能优化回归测试（2026-09-29）。

用户反馈：**只有 4 条记录，点开时也有轻微延迟和卡顿。**
查下来是两处：

    ① 建卡片时就把**所有材料行**都建出来（哪怕卡片是收起的）——
       一条记录几十上百种材料 = 几百个控件；切页重建全部卡片 → 卡
    ② 勾一条、全选、甚至只是切回本页，都走 `refresh()` **整页重建**

这个脚本把两条都钉住：
    · 收起状态下材料行**一个都没建**（`mats_box._filled == False`）
    · 点「查看明细」之后才建，而且数量对得上
    · 数据没变时 `on_show()` 不重建（卡片还是同一个对象）
    · 勾选不重建，但勾选框要真的变
    · 换视图（数据/视图变了）**要**重建

跑法：
    python _morph\\test_records_page.py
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

import smoke_env                                   # noqa: E402  ★ 必须第一个
smoke_env.setup()

from PySide6.QtWidgets import QApplication, QLabel   # noqa: E402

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


def settle(n=12):
    for _ in range(n):
        APP.processEvents()


def detail_button(card):
    """卡片头部那个「查看明细」按钮"""
    from qt_widgets import IconButton
    for b in card.findChildren(IconButton):
        if b.label is not None and b.label.text() in ("查看明细", "收起明细"):
            return b
    return None


def main():
    import qt_window
    import qt_widgets                                 # noqa: F401
    import records

    # 新骨架临时目录是空的 → 自己塞 2 条记录（旧版是从真实 data 拷的）
    if not records.load_sessions():
        import time as _t
        _now = _t.time()
        for _i in range(2):
            _r = records.make_record(_now - 7200 + _i * 600,
                                     _now - 3600 + _i * 600, 3600,
                                     100 + _i, 2, {"破损的面具": 3})
            records.add_session(_r)

    print("=" * 70)
    print("收益记录页：材料明细懒加载 + 不做无谓的整页重建")
    print("=" * 70)

    win = qt_window.MainWindow()
    win.show()
    settle(20)
    page = win.pages[2]                               # 第 2 页 = 收益记录
    page.refresh()
    settle(10)

    items = page._current_items()
    print(f"\n  （临时数据里有 {len(items)} 条记录）")
    if not items:
        check("有记录可以拿来测", False, True)
    else:
        item = items[0]
        key = records.record_key(item)
        card = page._cards[key]
        mats = item.get("materials") or {}

        print("\n---- ① 收起状态：材料行一个都不该建 ----")
        check("mats_box 标记还没填过", getattr(card.mats_box, "_filled", None), False)
        check("mats_box 里一个标签都没有",
              len(card.mats_box.findChildren(QLabel)), 0)
        # ⚠ 用 isHidden() 而不是 isVisible()：记录页这时不是当前页，
        #   祖先没显示 → isVisible() 恒为 False，断言会假通过/假失败
        check("明细整块被显式收起了", card.detail.isHidden(), True)

        print("\n---- ② 点「查看明细」：这时才建，数量要对 ----")
        btn = detail_button(card)
        check("找得到「查看明细」按钮", btn is not None, True)
        if btn is not None:
            btn.clicked.emit()
            settle(10)
            want = len(mats) * 2 if mats else 1
            check("这时才真的填上", card.mats_box._filled, True)
            check("材料行数 = 种数×2（名字 + 数量）",
                  len(card.mats_box.findChildren(QLabel)), want,
                  note=f"这条记录有 {len(mats)} 种材料")
            check("明细这时不再被收起", card.detail.isHidden(), False)

            print("\n---- ③ 再收起来、再展开：不该重复建 ----")
            n_before = len(card.mats_box.findChildren(QLabel))
            btn.clicked.emit()                        # 收起
            settle(6)
            btn.clicked.emit()                        # 再展开
            settle(6)
            check("没有重复创建材料行",
                  len(card.mats_box.findChildren(QLabel)), n_before)

        print("\n---- ④ 数据没变时切回本页：不重建 ----")
        first = page._cards[key]
        page.on_show()
        settle(6)
        check("卡片还是同一个对象（没重建）", page._cards[key] is first, True)

        print("\n---- ⑤ 勾选：不重建，但勾选框要真的变 ----")
        page._edit = True
        page.refresh()
        settle(6)
        card2 = page._cards[key]
        sel = getattr(card2, "sel_btn", None)
        check("编辑模式下有勾选框", sel is not None, True)
        if sel is not None:
            check("一开始没勾上", page._checked, set())
            page._toggle_check(key)
            settle(4)
            check("勾上了", key in page._checked, True)
            check("卡片没被重建", page._cards[key] is card2, True)
            check("勾选框高亮了", sel._active, True)
            page._toggle_all()
            settle(4)
            check("全选后卡片仍没被重建", page._cards[key] is card2, True)
            check("全选把这条也选上了", key in page._checked, True)

        print("\n---- ⑥ 换视图：这次**应该**重建 ----")
        page._edit = False
        page.refresh()
        settle(4)
        card3 = page._cards.get(key)
        page._toggle_view()                           # 切到收藏夹
        settle(6)
        check("换视图后列表确实重建了",
              page._cards.get(key) is not card3, True)
        page._toggle_view()                           # 切回来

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
