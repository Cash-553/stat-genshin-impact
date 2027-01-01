# -*- coding: utf-8 -*-
"""新版测试兼容层（对应旧 `_morph/smoke_env.py` 的核心 API）。

    setup(guard=True) → 建临时目录、打桩 paths.app_dir()/config_manager
    TMP              → 临时程序目录
    INFO_CALLS       → 记下弹窗调用（界面测试用）
    finish(ok=True)  → 收尾（清临时目录）
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _p in (str(ROOT / "core"), str(ROOT / "services"), str(ROOT / "ui"),
           str(ROOT / "updater"), str(ROOT / "tests")):
    if _p in sys.path:
        sys.path.remove(_p)
    sys.path.insert(0, _p)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

TMP = Path(tempfile.mkdtemp(prefix="statgi_smoke_"))
INFO_CALLS = []
SHOTS = ROOT / "tests" / "_shots"
_ready = False


def setup(guard=True):
    global _ready
    if _ready:
        return TMP
    (TMP / "data").mkdir(parents=True, exist_ok=True)
    (TMP / "config").mkdir(parents=True, exist_ok=True)
    import paths
    paths.app_dir = lambda: TMP
    os.environ["STATGI_SMOKE_TMP"] = str(TMP)
    try:
        import config_manager
        config_manager.BASE_DIR = TMP
        config_manager.CONFIG_DIR = TMP / "config"
        config_manager.SETTINGS_FILE = TMP / "config" / "settings.json"
        config_manager.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    try:
        import json
        import config_manager
        sf = TMP / "config" / "settings.json"
        if not sf.exists():
            sf.write_text(json.dumps(config_manager.DEFAULT_SETTINGS,
                                     ensure_ascii=False, indent=2),
                          encoding="utf-8")
    except Exception:
        pass
    try:
        import bar_items
        bar_items.save(bar_items.default_config())
    except Exception:
        pass
    try:
        import names_db
        names_db.load()
    except Exception:
        pass
    try:
        stub_dialogs()
    except Exception:
        pass
    try:
        stub_network()
    except Exception:
        pass
    _ready = True
    return TMP


def stub_dialogs():
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import (QColorDialog, QFileDialog, QInputDialog,
                                   QMessageBox)

    def _yes(*a, **k):
        return QMessageBox.Yes

    def _ok(*a, **k):
        return QMessageBox.Ok

    QMessageBox.question = staticmethod(_yes)
    QMessageBox.information = staticmethod(_ok)
    QMessageBox.warning = staticmethod(_ok)
    QMessageBox.critical = staticmethod(_ok)
    QMessageBox.about = staticmethod(lambda *a, **k: None)
    QInputDialog.getText = staticmethod(lambda *a, **k: ("", True))
    QInputDialog.getItem = staticmethod(lambda *a, **k: ("", True))
    QInputDialog.getInt = staticmethod(lambda *a, **k: (0, True))
    QInputDialog.getDouble = staticmethod(lambda *a, **k: (0.0, True))
    QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: ("", ""))
    QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: ("", ""))
    QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: "")
    QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: ([], ""))
    QColorDialog.getColor = staticmethod(lambda *a, **k: QColor())
    try:
        import qt_widgets
        INFO_CALLS.clear()

        def _msg_info(parent, title, text, icon=None):
            INFO_CALLS.append((title, text))
            return None
        qt_widgets.msg_info = _msg_info
    except Exception:
        pass


def stub_network():
    try:
        from PySide6.QtCore import QObject, Signal
        import qt_notice

        class _DummyFetcher(QObject):
            done = Signal(object)

            def start(self):
                pass
        qt_notice.NoticeFetcher = _DummyFetcher
    except Exception:
        pass


def finish(ok=True):
    shutil.rmtree(TMP, ignore_errors=True)
    return ok


def error_log():
    for name in ("data/error.log", "data/startup.log"):
        p = TMP / name
        if p.exists() and p.stat().st_size:
            return name, p.read_text(encoding="utf-8", errors="replace")
    return None, ""
