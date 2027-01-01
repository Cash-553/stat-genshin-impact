# -*- coding: utf-8 -*-
"""设置页「搜索设置项」测试（2026-09-29 加的功能）。

用户要求：7 个标签、20 多行设置，找个设置项得挨个翻 —— 加个搜索框。

要钉住：
    ① 输入关键词能搜到（标题 / 说明 / 悬停说明里命中都算）
    ② 结果按标签页分组显示、能数对条数
    ③ 点一条结果 → 跳到对应标签页
    ④ 跳到"藏在折叠卡片里"的项时，那张卡片会被展开
    ⑤ 清空搜索框 → 回到原来那个标签页
    ⑥ 点标签栏也会退出搜索
    ⑦ 搜不到东西时有一句"没找到"

跑法：python _morph\\test_search.py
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


def settle(n=8):
    for _ in range(n):
        APP.processEvents()


def main():
    import qt_window
    import qt_pages

    print("=" * 70)
    print("设置页搜索")
    print("=" * 70)

    win = qt_window.MainWindow()
    win.show()
    settle(20)
    ps = win.pages[3]                      # 第 3 页 = 设置
    ps.on_show()
    settle(10)

    print("\n---- ① 搜关键词 ----")
    ps._on_search("摩拉")
    settle()
    hits = ps._search_results
    check("搜「摩拉」有结果", len(hits) > 0, True, note=f"命中 {len(hits)} 条")
    check("停在搜索结果页",
          ps.tabs.currentIndex() == ps._search_page_index, True)
    titles = [r.title_label.text() for r in hits]
    check("结果里有「摩拉单次计数上限」", "摩拉单次计数上限" in titles, True)
    check("结果行上写了它属于哪个标签页",
          "统计" in hits[0].desc_label.text() or any(
              "统计" in r.desc_label.text() for r in hits), True)

    print("\n---- ② 悬停说明里的词也能搜到 ----")
    ps._on_search("重启")
    settle()
    check("搜「重启」能搜到（说明里写的）", len(ps._search_results) > 0, True,
          note=f"命中 {len(ps._search_results)} 条")

    print("\n---- ③ 点结果 → 跳到那个标签页 ----")
    ps._on_search("缩放")
    settle()
    hit = ps._search_results[0]
    target_title = hit.title_label.text()
    ps._search_page_index  # noqa
    # 找一条结果，点它
    hit.mousePressEvent(None)
    settle()
    check(f"点了「{target_title}」后切到了外观页",
          ps.TABS[ps.tabs.currentIndex()], "外观",
          note=f"（界面缩放就在外观页）")
    check("搜索框被清空了", ps.search_entry.text(), "")

    print("\n---- ④ 折叠卡片里的项：跳过去要自动展开 ----")
    ps._on_search("开始 / 停止监测")
    settle()
    # 找到指向「开始 / 停止监测」那一条（它在「全局热键」折叠卡片里）
    target = None
    for r in ps._search_results:
        if r.title_label.text() == "开始 / 停止监测":
            target = r
            break
    check("搜到了折叠卡片里的「开始 / 停止监测」", target is not None, True)
    if target is not None:
        beh = ps._tabs["行为"]
        acc = beh.hotkey_acc
        acc._open = False                 # 先手动合上
        acc.body.setVisible(False)
        target.mousePressEvent(None)
        settle()
        check("跳过去后那张折叠卡片被展开了", acc._open, True)

    print("\n---- ⑤ 清空搜索 → 回到原来那个标签页 ----")
    ps._on_tab(3)                          # 先去「统计」
    settle()
    ps._on_search("摩拉")
    settle()
    check("搜索时不在标签页上", ps.tabs.currentIndex(), ps._search_page_index)
    ps._on_search("")
    settle()
    check("清空后回到「统计」", ps.TABS[ps.tabs.currentIndex()], "统计")
    check("搜索结果清掉了", ps._search_results, [])

    print("\n---- ⑥ 点标签栏也退出搜索 ----")
    ps._on_search("摩拉")
    settle()
    ps._on_tab(0)
    settle()
    check("点了标签就回到标签页", ps.TABS[ps.tabs.currentIndex()], "外观")
    check("搜索框空了", ps.search_entry.text(), "")

    print("\n---- ⑦ 搜不到 ----")
    ps._on_search("这个词肯定搜不到zzz")
    settle()
    check("没有结果", ps._search_results, [])
    check("给了提示", "没有找到" in ps._search_hit_label.text(), True)
    ps._on_search("")

    print("\n---- ⑧ 每个标签页都有可搜内容（不会漏页）----")
    allrows = ps._searchable()
    tabs_with_rows = {t for t, *_ in allrows}
    check("7 个标签页都能搜", len(tabs_with_rows), len(qt_pages.PageSettings.TABS))
    check("能搜的条目够多", len(allrows) > 20, True, note=f"共 {len(allrows)} 条")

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
