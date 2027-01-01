# -*- coding: utf-8 -*-
"""把 Qt 的消息/警告也记进 errlog（界面层专属）。

原来这段写在 core/errlog.py 里 —— core 层不该 import PySide6，
所以拆到这里；errlog.install_hooks() 只装 Python 层的钩子。
启动时先 import errlog 并 install_hooks()，再调这里的 install_qt_hook()。
"""
import time


def install_qt_hook():
    """把 Qt 的 warning / critical / fatal 也写进 errlog（无害警告过滤掉）"""
    try:
        import errlog
        from PySide6.QtCore import qInstallMessageHandler, QtMsgType
    except Exception:
        return
    _BENIGN = ("QFont::setPointSize",)

    def _qt_hook(mode, ctx, msg):
        try:
            if any(b in str(msg) for b in _BENIGN):
                return
            if mode in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg,
                        QtMsgType.QtFatalMsg):
                where = ""
                try:
                    if ctx is not None and ctx.file:
                        where = f"（{ctx.file}:{ctx.line}）"
                except Exception:
                    pass
                errlog.log_text("[%s] Qt 消息%s\n%s" % (
                    time.strftime("%Y-%m-%d %H:%M:%S"), where, msg))
        except Exception:
            pass
    try:
        qInstallMessageHandler(_qt_hook)
    except Exception:
        pass
