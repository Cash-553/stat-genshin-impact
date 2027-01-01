# -*- coding: utf-8 -*-
"""「注入识别」第一次切换时的免责声明弹窗（不透明 + 警告元素）。"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton

from qt_dlg_card import CardDialog
from qt_theme import btn_qss, card_qss, label_qss, rgba
import qt_theme as T

DISCLAIMER_TEXT = (
    "「注入识别」使用程序自带的精确模式模块（GenshinTracker）：\n"
    "通过DLL注入直接读取游戏进程里的掉落事件来统计，数据精确，\n"
    "但属于第三方软件行为。\n\n"
    "· 本工具与米哈游 / HoYoverse 没有任何关联，也未获其授权。\n"
    "· 使用第三方软件 / 插件违反《米哈游游戏用户协议》，\n"
    "  存在被检测、警告、强制下线或封号的风险（封号不可申诉）。"
)


class InjectDisclaimerDialog(CardDialog):
    """免责声明（不透明）：勾选「我已了解上述风险，自愿承担」后才能点「同意并切换」。"""

    def __init__(self, parent=None, alpha=255):
        super().__init__(parent, 255, title="免责声明 · 注入识别", width=470)

        # 卡面完全不透明 + 警告色描边
        try:
            self.card.setStyleSheet(
                card_qss(255) + f" QFrame#card {{ border: 1px solid {rgba(T.DANGER, 190)}; }}")
        except Exception:
            pass

        # ⚠ 警告横幅
        warn = QLabel("⚠ 警告：使用「注入识别」可能导致账号被封禁，请务必阅读以下说明")
        warn.setWordWrap(True)
        warn.setStyleSheet(
            f"color:{T.DANGER}; font-size:13px; font-weight:700;"
            f" background:{rgba(T.DANGER, 38)};"
            f" border:1px solid {rgba(T.DANGER, 150)};"
            " border-radius:8px; padding:8px 10px;")
        self.add_widget(warn)

        info = QLabel(DISCLAIMER_TEXT)
        info.setWordWrap(True)
        info.setStyleSheet(label_qss(T.TEXT, 12))
        self.add_widget(info)

        self.ack = QCheckBox("我已了解上述风险，自愿承担")
        self.ack.setCursor(Qt.PointingHandCursor)
        self.add_widget(self.ack)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        self.b_cancel = QPushButton("取消")
        self.b_cancel.setFixedHeight(32)
        self.b_cancel.setCursor(Qt.PointingHandCursor)
        self.b_cancel.setStyleSheet(btn_qss("normal", 255))
        self.b_cancel.clicked.connect(self.reject)
        self.b_ok = QPushButton("同意并切换")
        self.b_ok.setFixedHeight(32)
        self.b_ok.setCursor(Qt.PointingHandCursor)
        self.b_ok.setStyleSheet(btn_qss("accent", 255))
        self.b_ok.setEnabled(False)
        self.b_ok.clicked.connect(self._on_ok)
        self.ack.toggled.connect(self.b_ok.setEnabled)
        row.addWidget(self.b_cancel)
        row.addWidget(self.b_ok)
        self.add_layout(row)
        self.agreed = False
        self.fit_to_subtitle(0.85)

    def _on_ok(self):
        if self.ack.isChecked():
            self.agreed = True
            self.accept()
