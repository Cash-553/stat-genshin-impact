# -*- coding: utf-8 -*-
"""第 9 批验收：设置页的 7 个标签页**真的**都拆成独立类了。

为什么不能只看「冒烟 56 步全过」：
    拆标签页拆到一半就跑冒烟，界面照样能起、照样能点 ——
    因为没拆的那些仍然由 `_build_*` 建，看起来一模一样。
    所以要**按结构断言**：`TAB_FACTORIES` 齐不齐、`PageSettings` 上还有没有
    那些搬走的处理器、它们有没有真的出现在新类里。

跑法：
    python _morph\\test_settings_tabs.py

退出码：0 = 全过；1 = 有断言挂了。
"""
import ast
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

QT = Path(__file__).resolve().parent.parent / "ui"
FAILS = []
CHECKS = [0]


def ok(cond, what):
    CHECKS[0] += 1
    if cond:
        print(f"  [ok] {what}")
    else:
        print(f"  [!!] {what}")
        FAILS.append(what)


def src(name):
    return (QT / name).read_text(encoding="utf-8")


def cls_methods(text, cls):
    """某个类里定义的方法名集合（只看那一层，不看嵌套函数）"""
    tree = ast.parse(text)
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == cls:
            return {n.name for n in node.body
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    return set()


def top_names(text):
    tree = ast.parse(text)
    return {n.name for n in tree.body
            if isinstance(n, (ast.ClassDef, ast.FunctionDef))}


def main():
    import qt_pages
    import qt_settings_tabs as t

    print("\n===== 1. 工厂表跟标签栏对得上 =====")
    ok(set(qt_pages.TAB_FACTORIES) == set(qt_pages.PageSettings.TABS),
       f"TAB_FACTORIES 跟 TABS 完全一致（{len(qt_pages.PageSettings.TABS)} 个）")
    # ⚠ 别再写死个数：2026-10-04 加了「定时启动」之后这条就挂了。
    #   规矩改成"两边一样多 + 至少是原来那 7 个"，以后加标签页不用回来改测试。
    ok(len(qt_pages.TAB_FACTORIES) == len(qt_pages.PageSettings.TABS)
       and len(qt_pages.TAB_FACTORIES) >= 7,
       f"工厂表数量跟标签栏一致且不少于 7 个（现在 "
       f"{len(qt_pages.TAB_FACTORIES)} 个）")

    print("\n===== 2. 每个标签页类都在 qt_settings_tabs 里 =====")
    # ⚠ 「定时启动」2026-10-12 从设置里搬去侧栏了（`qt_pages.PageAutostart`），
    #   所以它**不该**再出现在标签页清单里 —— 但那个类本身还留着（页面在用它）。
    expect = {"外观": "AppearanceTab", "识别": "RecognizeTab",
              "行为": "BehaviorTab", "统计": "StatsTab", "直播": "LiveTab",
              "升级": "UpgradeTab", "开发": "DevTab"}
    for tab, clsname in expect.items():
        cls = getattr(t, clsname, None)
        ok(cls is not None and issubclass(cls, t.SettingsTab),
           f"{tab} -> qt_settings_tabs.{clsname}（SettingsTab 的子类）")

    print("\n===== 3. PageSettings 里**不该**再有的东西 =====")
    ps = cls_methods(src("qt_pages.py"), "PageSettings")
    gone = [x for x in ps if x.startswith("_build_")
            and x not in ("_build_filter_group",)] + \
           ["_on_alpha", "_on_dim", "_set_bg_name", "_choose_bg", "_clear_bg",
            "_on_sidebar_glass", "_on_bg_color", "_on_accent_color",
            "_apply_colors", "_pick_custom_color", "_set_combo_silently",
            "_combo_show_color", "_sync_kind_desc", "_on_kinds_changed",
            "_on_change_level", "_on_event_window", "_on_ocr_interval",
            "_on_tick", "_start_hotkey_capture", "_on_close_behavior",
            "_on_rollover", "_on_rollover_enabled", "_make_mat_items",
            "_reset_names", "_refresh_mat_count", "_open_material_editor",
            "_reset_materials", "_open_filter", "_on_filter_toggled",
            "_warn_empty_filters", "_center_on_app", "_build_stats",
            "_make_dev_items", "_set_dev_path", "_on_sim_update",
            "_on_developer_mode", "_refresh_dev_stats",
            "_on_choose_dataset_path", "_on_open_dataset",
            "_on_clear_dataset", "_build_upgrade", "_on_check_update",
            "_update_result", "_ask_update", "_do_auto_update",
            "_on_update_channel", "_row"]
    leftover = sorted(set(gone) & ps)
    ok(not leftover, f"搬走的处理器一个都没留在 PageSettings 上（残留 {leftover}）")
    # ⚠ 不能用 `in src(...)` 判断 —— 转发说明的**注释**里也写着这个名字，
    #   那样永远是"还在"。要逐行看、跳过注释行。
    body = []
    text = src("qt_pages.py")
    inside = False
    for ln in text.splitlines():
        if ln.startswith("class PageSettings"):
            inside = True
            continue
        if inside and ln.startswith("class "):
            break
        if inside:
            body.append(ln)
    ok(not [ln for ln in body
            if "update_checked" in ln and not ln.strip().startswith("#")],
       "update_checked 信号也跟着搬走了（代码里没有，注释不算）")

    print("\n===== 4. 搬走的东西**真的**在新类里 =====")
    want = {
        "AppearanceTab": ["_on_alpha", "_on_dim", "_set_bg_name", "_choose_bg",
                          "_clear_bg", "_on_sidebar_glass", "_apply_colors",
                          "_pick_custom_color", "_set_combo_silently",
                          "_combo_show_color", "_on_bg_color",
                          "_on_accent_color"],
        "RecognizeTab": ["_sync_kind_desc", "_on_kinds_changed",
                         "_on_change_level", "_on_event_window",
                         "_on_ocr_interval", "_on_tick"],
        "BehaviorTab": ["_start_hotkey_capture", "_on_close_behavior", "on_key"],
        "StatsTab": ["_build_filter_group", "_filter_cfg_desc",
                     "_on_filter_toggled", "_open_filter",
                     "_make_mat_items", "_reset_names", "_refresh_mat_count",
                     "_open_material_editor", "_reset_materials",
                     "_on_rollover", "_on_rollover_enabled",
                     "warn_empty_filters", "_center_on_app"],
        "LiveTab": ["_bar_url", "_on_api_port", "_on_obs", "_copy_obs"],
        "UpgradeTab": ["_on_check_update", "_update_result", "_ask_update",
                       "_do_auto_update", "_on_update_channel"],
        "DevTab": ["_make_dev_items", "_set_dev_path", "_on_sim_update",
                   "_on_developer_mode", "_refresh_dev_stats",
                   "_on_choose_dataset_path", "_on_open_dataset",
                   "_on_clear_dataset"],
    }
    for clsname, methods in want.items():
        have = cls_methods(src("qt_settings_tabs.py"), clsname)
        miss = [m for m in methods if m not in have]
        ok(not miss, f"{clsname} 里 {len(methods)} 个方法都在（缺 {miss}）")

    print("\n===== 5. 转发那几处还在（键盘 / on_hide / 红点 / 滚到那一行） =====")
    ok("def _on_key_press" in src("qt_pages.py")
       and "tab.on_key(e)" in src("qt_pages.py"),
       "键盘事件：PageSettings._on_key_press 转给 BehaviorTab.on_key")
    ok("beh.focus_host = self" in src("qt_pages.py"),
       "热键录制时焦点还给设置页（focus_host）")
    ok("tab.warn_empty_filters()" in src("qt_pages.py"),
       "离开设置页：on_hide 转给 StatsTab.warn_empty_filters")
    ok("on_hide" in cls_methods(src("qt_pages.py"), "PageSettings"),
       "PageSettings.on_hide 还在（主窗口调的是它）")
    ok('self._tab_attr("升级", "update_dot")' in src("qt_pages.py"),
       "set_update_badge 通过 _tab_attr 找 UpgradeTab.update_dot")
    ok('self._tab_attr("升级", "update_row")' in src("qt_pages.py"),
       "goto_update 通过 _tab_attr 找 UpgradeTab.update_row")
    ok('self._tab_attr("开发", "sim_update")' in src("qt_pages.py"),
       "离开「开发」时能关掉模拟更新开关")

    print("\n===== 6. 真的造一次窗口：7 个标签页都是新类 =====")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    import qt_window
    win = qt_window.MainWindow()
    win.show()
    for _ in range(20):
        app.processEvents()
    ps_obj = win.pages[3]
    got = {name: type(obj).__name__ for name, obj in ps_obj._tabs.items()}
    ok(set(got) == set(qt_pages.PageSettings.TABS),
       f"设置页里 7 个标签页都在：{sorted(got)}")
    for tab, clsname in expect.items():
        ok(got.get(tab) == clsname, f"{tab} 实际用的是 {got.get(tab)}")
    # 「定时启动」搬出去之后，那个类还在、而且**真的**被新页面用上了
    ok(hasattr(t, "AutostartTab"), "qt_settings_tabs 里还留着 AutostartTab")
    try:
        _pg = win.pages[qt_pages.AUTOSTART_PAGE_INDEX]
        ok(type(getattr(_pg, "tab", None)).__name__ == "AutostartTab",
           "「定时启动」独立页面用的是 AutostartTab")
    except Exception as e:
        ok(False, f"AutostartTab 页面检查失败：{e}")
    # 老属性不该还在页面上
    ok(not hasattr(ps_obj, "_inner") and not hasattr(ps_obj, "_lay"),
       "PageSettings 上已经没有 _inner / _lay 了")
    ok(getattr(ps_obj, "update_checked", None) is None
       or not hasattr(ps_obj, "update_checked"),
       "PageSettings 上没有 update_checked 了")

    print("\n===== 7. 每一行设置都有悬停说明（tooltip）=====")
    # 2026-09-29 用户要求：设置页所有选项，鼠标放上去都要有更具体的介绍。
    # 这条断言把它钉住 —— 以后新加一行忘了写 tooltip，这里就会红。
    from qt_widgets import SettingRow, SubRow
    no_tip = []
    for name, obj in ps_obj._tabs.items():
        for cls in (SettingRow, SubRow):
            for w in obj.findChildren(cls):
                if not (w.toolTip() or "").strip():
                    title = getattr(getattr(w, "title_label", None), "text",
                                    lambda: "?")()
                    no_tip.append(f"{name} / {title}")
    ok(not no_tip,
       f"设置页 {len(ps_obj._tabs)} 个标签页里每一行都有悬停说明（缺 {len(no_tip)} 处）")
    if no_tip:
        for x in no_tip[:12]:
            print(f"        ⚠ 没有说明：{x}")

    # 再验一次"鼠标停在**子控件**上也能看到" —— 用户悬停时多半停在标题/说明文字上，
    # 而不是卡片的空白处。给标题标签发一个 ToolTip 事件，看 Qt 会不会往上找卡片的说明。
    from PySide6.QtCore import QEvent, QPoint
    from PySide6.QtGui import QHelpEvent
    from PySide6.QtWidgets import QToolTip
    demo = None
    for w in ps_obj._tabs["识别"].findChildren(SettingRow):
        if "摩拉" in w.title_label.text():
            demo = w
            break
    ok(demo is not None, "能找到「摩拉单次计数上限」那一行做样例")
    if demo is not None:
        ev = QHelpEvent(QEvent.ToolTip, QPoint(4, 4),
                        demo.mapToGlobal(QPoint(4, 4)))
        QApplication.sendEvent(demo.title_label, ev)
        ok(bool(QToolTip.text()),
           "鼠标停在这一行的**文字**上也会弹出说明（Qt 会往上找卡片）")

    try:
        win._shutdown()
    except Exception:
        pass

    print()
    print("=" * 62)
    if FAILS:
        print(f"[FAIL] {len(FAILS)} / {CHECKS[0]} 条断言没过")
        return 1
    print(f"[PASS] {CHECKS[0]} 条断言全过 ✓")
    return 0


if __name__ == "__main__":
    code = main()
    smoke_env.finish(code == 0)
    sys.exit(code)
