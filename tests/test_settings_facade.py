# -*- coding: utf-8 -*-
"""第 8 批深检：设置页的窄入口。

三层：

1. **转发等价**：用假 state 验证 `Settings.get/set/apply_live/raw`
   原样转给 `state.get_setting / set_setting / apply_live_settings / settings`
   —— 参数都不带改的。
2. **结构断言**（AST）：`PageSettings` 类里
   · 不能再出现 `self.state`（它压根不该拿到 AppState）
   · `_build_*` 不能再收 `s` 参数
   · 不能再有独立的 `s` 变量
   · 必须用上了 `self.cfg`
3. **端到端**：造真的 MainWindow，通过 `page.cfg` 写一个值，
   得落到 `state.settings` 和临时目录的 settings.json 里。

⚠ 全程走 smoke_env 的临时目录，不碰真实 data\\ / config\\。
"""
import ast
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

import config_manager                              # noqa: E402
import settings                                # noqa: E402
import qt_window                                   # noqa: E402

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


# ============================================================ 1. 转发等价
print("\n===== 1. 转发等价（参数一个字都不改）=====")


class FakeState:
    def __init__(self):
        self.settings = {"a": 1, "nested": {"b": 2}}
        self.calls = []

    def get_setting(self, path, default=None):
        self.calls.append(("get", path, default))
        return ("got", path)

    def set_setting(self, path, value):
        self.calls.append(("set", path, value))

    def apply_live_settings(self):
        self.calls.append(("live",))


fs = FakeState()
cfg = settings.Settings(fs)
check("raw 就是 state.settings 本身（同一个对象，不是拷贝）",
      cfg.raw is fs.settings)
check("get 原样转给 state.get_setting",
      cfg.get("x.y", 9) == ("got", "x.y")
      and fs.calls[-1] == ("get", "x.y", 9))
check("get 不传默认值时 default 就是 None",
      cfg.get("z") is not None and fs.calls[-1] == ("get", "z", None))
cfg.set("p.q", 5)
check("set 原样转给 state.set_setting", fs.calls[-1] == ("set", "p.q", 5))
cfg.apply_live()
check("apply_live 原样转给 state.apply_live_settings", fs.calls[-1] == ("live",))

# ============================================================ 2. 结构断言
print("\n===== 2. 结构断言（AST 看 PageSettings）=====")
src = (Path(r"E:\收益识别(新)\ui") / "qt_pages.py").read_text(encoding="utf-8")
tree = ast.parse(src)
cls = next(n for n in tree.body
           if isinstance(n, ast.ClassDef) and n.name == "PageSettings")

state_hits = [n.lineno for n in ast.walk(cls)
              if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
              and n.value.id == "self" and n.attr == "state"]
check("PageSettings 里**没有** self.state（拿不到 AppState 了）",
      not state_hits, f"还有这些行：{state_hits}")

# ⚠ 不能只看"参数多于一个" —— `_build_filter_group(self, kind, kind_label, ...)`
#   也是 _build_ 开头、也多参数，但那些是正当的形参。
#   要**指名道姓**查有没有叫 `s` 的参数。
build_s = [n.name for n in cls.body
           if isinstance(n, ast.FunctionDef) and n.name.startswith("_build_")
           and any(a.arg == "s" for a in n.args.args)]
check("_build_* 都不再收名叫 s 的参数", not build_s, build_s)

bare_s = [n.lineno for n in ast.walk(cls)
          if isinstance(n, ast.Name) and n.id == "s"
          and isinstance(n.ctx, ast.Store)]
check("PageSettings 里不再把 s 当变量（赋值目标）",
      not bare_s, f"还有这些行：{bare_s}")

cfg_used = [n for n in ast.walk(cls)
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
            and n.value.id == "self" and n.attr == "cfg"]
# ⚠ 原来这里是 `> 20`：那是第 9 批**拆标签页之前**的口径 —— 当时 7 个标签页的
#   构建代码全在 PageSettings 里。拆到 `qt_settings_tabs` 之后这里只剩 2 处，
#   这条断言就一直挂着（跟具体功能无关，2026-10-12 顺手修正）。
#   要守住的本意是："PageSettings 走的是设置代理，不是 AppState"。
check(f"PageSettings 确实用上了 self.cfg（{len(cfg_used)} 处）",
      len(cfg_used) >= 1, f"实际 {len(cfg_used)} 处")

# 别的页面**不该**被顺手改掉
for name in ("PageLaunch", "PageBar", "PageRecords", "PageNotice"):
    other = next(n for n in tree.body
                 if isinstance(n, ast.ClassDef) and n.name == name)
    used = [x for x in ast.walk(other)
            if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name)
            and x.value.id == "self" and x.attr == "state"]
    check(f"{name} 照旧用 self.state（{len(used)} 处，没被误伤）", len(used) > 0)

# ============================================================ 3. 端到端
print("\n===== 3. 端到端：真的写一个设置 =====")
win = qt_window.MainWindow()
win.show()
settle()

ps = win.pages[3]
check("设置页有 cfg，且是 settings.Settings",
      isinstance(getattr(ps, "cfg", None), settings.Settings))
check("设置页**没有** state 属性", not hasattr(ps, "state"))
check("cfg.raw 就是主窗口 state 的那个字典",
      getattr(ps, "cfg", None) is not None
      and ps.cfg.raw is win.state.settings)

ps.cfg.set("panel_opacity", 0.83)
check("写进去之后 state.settings 里就是新值",
      abs(float(win.state.settings.get("panel_opacity", 0)) - 0.83) < 1e-9)
check("读回来也是新值", abs(float(ps.cfg.get("panel_opacity", 0)) - 0.83) < 1e-9)

disk = json.loads(Path(config_manager.SETTINGS_FILE).read_text(encoding="utf-8"))
check("已经立即落到 settings.json 了（没有保存按钮）",
      abs(float(disk.get("panel_opacity", 0)) - 0.83) < 1e-9)

# 7 个标签页还都能切
bad_tabs = []
for i, tn in enumerate(ps.TABS):
    try:
        ps._on_tab(i)
        settle(4)
    except Exception as e:
        bad_tabs.append(f"{tn}: {type(e).__name__}: {e}")
check(f"{len(ps.TABS)} 个标签页都还能切", not bad_tabs, bad_tabs)
win.hide()

print()
smoke_env.finish(not FAILS)
if FAILS:
    print(f"[FAIL] {len(FAILS)} 项不过：{FAILS}")
    sys.exit(1)
print("[PASS] 窄入口转发等价、结构干净、端到端写入正常 ✓")
sys.exit(0)
