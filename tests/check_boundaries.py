# -*- coding: utf-8 -*-
"""边界检查（解耦的守门员）。

规则：
  · core/      不许 import PySide6 / PyQt / qfluentwidgets / pyqtgraph（纯逻辑，无界面）
  · updater/   不许 import PySide6 / PyQt（独立小程序，只能依赖标准库 + 自己）
  · ui/        不许 import core 里的实现（只调 services）—— 允许 import services.*
  · services/  不许 import ui 里的东西

跑法：python tests/check_boundaries.py
有违规时返回 1（方便放进“发布前体检”）。
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

QT_NAMES = ("PySide6", "PyQt5", "PyQt6", "qfluentwidgets", "pyqtgraph",
            "qframelesswindow")


def _imports(p):
    try:
        t = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return []
    out = []
    for node in ast.walk(t):
        if isinstance(node, ast.Import):
            for a in node.names:
                out.append(a.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.append(node.module)
    return out


def _py_files(sub):
    d = ROOT / sub
    if not d.is_dir():
        return []
    return [p for p in d.rglob("*.py") if "__pycache__" not in p.parts]


def check(sub, bad_fn, why):
    hits = []
    for p in _py_files(sub):
        for mod in _imports(p):
            top = mod.split(".")[0]
            if bad_fn(top):
                hits.append((p.relative_to(ROOT), mod))
    if hits:
        print(f"✗ {sub}/ 违规：{why}")
        for p, m in hits[:20]:
            print(f"    {p}  →  {m}")
    else:
        print(f"✓ {sub}/ 符合规矩（{why}）")
    return not hits


def main():
    ok = True
    ok &= check("core", lambda t: t in QT_NAMES,
                "不许 import Qt / 界面库（纯逻辑）")
    ok &= check("updater", lambda t: t in QT_NAMES,
                "不许 import Qt / 界面库（独立小程序）")
    # 纯数据模型（DailyStats / bar_items / app_info / quotes）界面层可以用；
    # 识别管线（detector / ocr / capture …）不许直接碰，要经 services
    ok &= check("ui", lambda t: t in ("detector", "ocr_engine",
                                      "capture", "printwindow_capture",
                                      "sessions", "names_db",
                                      "filters_db", "detect_accounting",
                                      "track_manager"),
                "只调 services，不直接 import core 识别实现")
    ok &= check("services", lambda t: t.startswith("qt_") or t == "PySide6",
                "不许 import 界面")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
