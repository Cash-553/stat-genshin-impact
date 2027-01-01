# -*- coding: utf-8 -*-
"""Qt 环境信息（界面层）—— 给 services.diag.diagnose_text 的诊断文本补两行。

原来这两段在 svc_diag.py 里（service 层不该 import PySide6），按边界拆到界面层。
"""


def info_lines():
    out = []
    try:
        from PySide6 import QtCore
        out.append(f"Qt：{QtCore.qVersion()}")
    except Exception:
        pass
    try:
        from PySide6.QtGui import QGuiApplication
        scr = QGuiApplication.primaryScreen()
        if scr is not None:
            g = scr.geometry()
            out.append(f"屏幕：{g.width()}×{g.height()}　"
                       f"缩放 {round(scr.devicePixelRatio(), 2)}　"
                       f"逻辑 DPI {round(scr.logicalDotsPerInch(), 1)}")
    except Exception:
        pass
    return out
