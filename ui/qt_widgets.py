# -*- coding: utf-8 -*-
"""StatGI Qt 版 · 通用控件

就这几样：
  - Card        半透明卡片
  - SettingRow  一行设置：[图标] 标题+说明 …… [右边控件]
  - Switch      开关（自己画的：胶囊轨道 + 白色圆点）
  - Accordion   折叠区
  - Heading     页面大标题
"""
from PySide6.QtCore import Qt, Signal, QRectF, QSize, QEvent, QVariantAnimation
from PySide6.QtGui import QPainter, QColor
from PySide6.QtWidgets import (QComboBox, QFrame, QLabel, QPushButton,
                               QHBoxLayout, QVBoxLayout, QWidget, QSizePolicy)

from qt_theme import (RADIUS_CARD, RADIUS_BTN, card_qss, label_qss, title_qss,
                      btn_qss, combo_qss)
import qt_theme as T
from qt_icon import (IconWidget, HoverHelper, has_icon, attach_hover,
                     icon_qicon)


def _find_window(parent):
    """找一个**真正的、可见的顶层窗口**当参照。

    ⚠ 传进来的 parent 不一定还挂在窗口上：比如设置页调 rebuild_ui() 重建
      界面时会先把旧页面 setParent(None)，之后再弹提示 —— 那时
      parent.window() 返回的是它自己，根本不知道主窗口在哪，
      弹窗就只能落在系统默认位置（屏幕左上角）。
    """
    from PySide6.QtWidgets import QApplication

    if parent is not None:
        try:
            w = parent.window()
            if w is not None and w.isVisible():
                return w
        except RuntimeError:
            pass                      # C++ 对象已经没了
    try:
        w = QApplication.activeWindow()
        if w is not None and w.isVisible():
            return w
        for w in QApplication.topLevelWidgets():
            if w.isVisible() and w.isWindow():
                return w
    except Exception:
        pass
    return None


def _center_on_parent(box, win):
    """把 box 摆到 win 的正中间"""
    if box is None or win is None:
        return
    g = win.frameGeometry()
    box.move(g.center().x() - box.width() // 2,
             g.center().y() - box.height() // 2)


def msg_info(parent, title, text, icon=None):
    """弹提示框，**居中显示在主窗口上**。

    QMessageBox 自己会跑到屏幕中间/左上角，得手动摆。两个要点：
    1. 参照物必须是**主窗口**（见 _find_window）
    2. 位置要在 show() **之后**摆 —— Qt 显示对话框时会自己重新定位一次，
       exec() 之前摆好的会被覆盖
    """
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QMessageBox

    win = _find_window(parent)
    box = QMessageBox(win if win is not None else parent)
    box.setIcon(QMessageBox.Information if icon is None else icon)
    box.setWindowTitle(title)
    box.setText(text)
    box.setStandardButtons(QMessageBox.Ok)
    box.adjustSize()

    place = lambda: _center_on_parent(box, win)
    place()
    box.show()
    QApplication.processEvents()
    place()
    # 再排几次，兜住窗口管理器/系统可能做的二次定位
    for delay in (0, 20, 60, 150):
        QTimer.singleShot(delay, place)
    box.exec()
    return box


class RedDot(QLabel):
    """浮在宿主控件右上角的小红点。

    宿主尺寸变了会自己跟着挪（装了事件过滤器），所以窗口缩放也不跑偏。

    ⚠ 颜色别用 T.DANGER —— 那个是「背景色的浅色版」（深灰），不是红。
      侧栏公告那个红点用的就是 #E06C5A，这里保持一致。
    """

    DEFAULT_COLOR = "#E06C5A"

    def __init__(self, host, size=9, color=None):
        super().__init__("●", host)
        self._host = host
        c = color or self.DEFAULT_COLOR
        self.setStyleSheet(f"color:{c}; font-size:{size + 5}px; background:transparent;")
        self.setFixedSize(size + 7, size + 7)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        host.installEventFilter(self)
        self.hide()

    def eventFilter(self, obj, ev):
        if obj is self._host and ev.type() in (QEvent.Resize, QEvent.Show,
                                               QEvent.Move):
            self.reposition()
        return False

    def reposition(self):
        h = self._host
        self.move(max(0, h.width() - self.width() - 1), 1)

    def set_on(self, on):
        on = bool(on)
        self.setVisible(on)
        if on:
            self.reposition()
            self.raise_()


def set_btn_icon(button, icon, size=15, role="TEXT", color=None):
    """给按钮加矢量图标（替代以前写在按钮文字里的 emoji）"""
    if has_icon(icon):
        button.setIcon(icon_qicon(icon, size, role=role, color=color))
        button.setIconSize(QSize(size, size))
    return button


def bind_cb(fn, *args):
    """把回调包成"忽略 Qt 额外参数"的版本，并把参数**当场固定住**。

    ⚠ **为什么要有它（2026-10-04 真踩过）**：
      `QPushButton.clicked` 会给槽函数**塞一个 `checked`（False）参数**。
      所以下面这种写法是**错的**：

          small_button("狗粮", lambda k=key: self._pick(k))     # ← k 收到的是 False！

      Qt 会先看你的回调能不能收一个参数；能收就把 checked 传进去，
      把你的默认值顶掉。症状很迷惑：**点了有反应，再点别的就没反应了**
      （因为每次都传同一个 False，判断"值变了没"永远为假）。

      项目里的老写法是 `lambda _c=False, k=key: ...` —— 把 checked 放第一位
      收掉。能用，但太容易写漏（已经漏了两处）。新代码请用这个包一层：

          small_button("狗粮", bind_cb(self._pick, key))

      零参数的 `lambda: ...` 也是安全的（Qt 塞不进去）。
    """
    return lambda *a, **kw: fn(*args)


def small_button(text, callback=None, alpha=150, kind="normal", icon=None,
                 width=None, height=30):
    """小按钮（折叠区里的操作用）

    width 是**最小**宽度，不是固定宽度 —— 用 setFixedWidth 的话
    图标 + 四个汉字就会把最后一个字裁掉（"恢复默认" → "恢复默"）。

    ⚠ 回调会被 Qt 塞一个 `checked` 参数 —— 传带默认参数的 lambda 会被顶掉，
      详见 `bind_cb` 的说明。
    """
    b = QPushButton(text)
    b.setFixedHeight(height)
    if width:
        b.setMinimumWidth(width)
    b.setCursor(Qt.PointingHandCursor)
    b.setStyleSheet(btn_qss(kind, alpha))
    set_btn_icon(b, icon, 14)
    if callback is not None:
        b.clicked.connect(callback)
    return b


def make_combo(items, width=150):
    """通用下拉框。

    （原来只住在 `qt_pages.BasePage._dd` 上。第 9 批拆设置标签页时，
      新模块里的标签页也要它，而 qt_pages 反向依赖它们会成环 ——
      所以就搬到这儿，BasePage._dd 改成调它，行为和外观一个字没变。）
    """
    d = QComboBox()
    d.addItems([str(x) for x in items])
    d.setFixedWidth(width)
    d.setStyleSheet(combo_qss())
    return d


def right_wrap(*widgets):
    """把几个控件包成一个整体，好塞进 SettingRow 的右边。

    （原来住在 qt_pages.py。第 9 批拆设置页标签页时，
      新的 `qt_settings_tabs` 也要用它 —— 留在 qt_pages 会形成循环 import，
      而它本来就只是个通用小控件，所以搬到这里。）
    """
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(8)
    for x in widgets:
        lay.addWidget(x)
    return w


def heading(text, parent=None):
    lb = QLabel(text, parent)
    lb.setStyleSheet(title_qss())
    return lb


def level_name(levels, value, default_name):
    """数值 -> 档位名字。

    levels 形如 [("性能", 100), ("标准", 150), ...]。
    找不到完全相等的就取**最接近**的那一档（老设置里可能存着已经不在
    表里的值），实在不行用默认名字。
    """
    try:
        v = float(value)
    except Exception:
        return default_name
    best, best_d = None, None
    for name, val in levels:
        d = abs(float(val) - v)
        if best_d is None or d < best_d:
            best, best_d = name, d
    return best or default_name


def level_value(levels, name, default_value):
    """档位名字 -> 数值"""
    for n, v in levels:
        if n == name:
            return v
    return default_value


class Card(QFrame):
    """半透明卡片。alpha 是 0~255 的透明度。"""

    def __init__(self, parent=None, alpha=150, radius=RADIUS_CARD):
        super().__init__(parent)
        self.setObjectName("card")
        self.set_alpha(alpha, radius)
        self._alpha = alpha
        self._radius = radius

    def set_alpha(self, alpha, radius=None):
        self._alpha = alpha
        if radius is not None:
            self._radius = radius
        self.setStyleSheet(card_qss(self._alpha, self._radius))


class Switch(QWidget):
    """开关：胶囊轨道 + 一个白色圆点；开=强调色，关=灰色

    为什么不用 QCheckBox 穿皮肤？因为 QSS 只能改 indicator 的底色，
    **画不出那个圆点** —— 看起来就是一个色块，分不清开还是关。
    所以这里自己画（顺便加了个 120ms 的滑动动画）。
    """

    toggled = Signal(bool)

    def __init__(self, parent=None, checked=False, command=None):
        super().__init__(parent)
        self.setFixedSize(46, 24)
        self.setCursor(Qt.PointingHandCursor)
        self._on = bool(checked)
        self._t = 1.0 if self._on else 0.0        # 动画进度：0=关 1=开

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(120)
        self._anim.valueChanged.connect(self._on_anim)

        if command is not None:
            self.toggled.connect(command)

    # ---- 跟 QCheckBox 一样的接口，方便直接替换 ----
    def isChecked(self):
        return self._on

    def setChecked(self, v):
        v = bool(v)
        if v == self._on:
            return
        self._on = v
        self._anim.stop()
        self._anim.setStartValue(self._t)
        self._anim.setEndValue(1.0 if v else 0.0)
        self._anim.start()
        self.toggled.emit(v)

    def toggle(self):
        self.setChecked(not self._on)

    def _on_anim(self, val):
        self._t = float(val)
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.toggle()
            e.accept()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()

        # 轨道：灰 -> 强调色（颜色现取，所以换强调色立刻生效）
        off = QColor(T.SWITCH_OFF)
        on = QColor(T.ACCENT)
        r = int(off.red() + (on.red() - off.red()) * self._t)
        g = int(off.green() + (on.green() - off.green()) * self._t)
        b = int(off.blue() + (on.blue() - off.blue()) * self._t)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(r, g, b))
        p.drawRoundedRect(0, 0, w, h, h / 2, h / 2)

        # 白色圆点
        d = h - 6
        x = 3 + self._t * (w - d - 6)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(x, 3, d, d))
        p.end()


class IconBox(QWidget):
    """卡片左边那个小图标方块。

    icon 传 Lucide 图标名（如 "trash"）就画矢量图标；传 emoji 就当文字画 ——
    两种都支持，而且鼠标悬停都由外层卡片驱动（见 attach_hover）。
    """

    def __init__(self, icon, parent=None, size=42, role="TEXT", icon_color=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._role = role
        self._bg = QColor(255, 255, 255, 20)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # 0.55 倍：矢量图标边长 ≈ 23px；emoji 字号 ≈ 18px（跟以前一致）
        self.icon_widget = IconWidget(self, name=icon,
                                      size=int(round(size * 0.55)),
                                      role=role, color=icon_color, stroke=2.0)
        lay.addWidget(self.icon_widget, 0, Qt.AlignCenter)

    def set_icon(self, icon):
        if self.icon_widget is not None:
            self.icon_widget.set_name(icon)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(self._bg)
        p.drawRoundedRect(0, 0, self.width(), self.height(), 12, 12)
        p.end()


class SettingRow(Card):
    """一行设置卡片：[图标] 标题 + 说明 …… [右边给的控件]

    这是整个程序里用得最多的一个控件 —— 设置页、启动页全是它。
    """

    def __init__(self, parent=None, icon="", title="", desc="", right=None,
                 alpha=150, height=70, icon_color=None, tip=""):
        super().__init__(parent, alpha=alpha)
        # ⚠ 2026-10-13：卡片被"文字长度"撑宽过三次。原因是 QLabel 的
        #   minimumSizeHint = 整段文字的宽度 → 说明一长，整行的最小宽度就跟着长，
        #   窗口/DIP 一放大就超出视口，页面出现横向滚动条。
        #   把说明和标题设成"水平方向忽略 sizeHint"（Ignored）→ 允许被压缩，
        #   窄的时候文字会被裁掉一点，但**卡片宽度永远由窗口决定**，这才是我们要的。
        from PySide6.QtWidgets import QSizePolicy as _SP
        if height:                       # height=None → 高度跟着内容走
            self.setFixedHeight(height)
        # 鼠标悬停显示更详细的说明。设在卡片上就够了 ——
        # Qt 里子控件自己没有 tooltip 时，会往上找到父控件的。
        if tip:
            self.setToolTip(tip)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(12)

        ic = IconBox(icon, role="TEXT" if icon_color is None else "TEXT",
                     icon_color=icon_color)
        self.icon_box = ic
        self.icon_widget = ic.icon_widget
        lay.addWidget(ic)

        mid = QVBoxLayout()
        mid.setSpacing(2)
        self.title_label = QLabel(title)
        try:
            self.title_label.setSizePolicy(_SP.Preferred, _SP.Preferred)
            self.title_label.setMinimumWidth(0)
        except Exception:
            pass
        self.title_label.setStyleSheet(label_qss(T.TEXT, 15, True))
        self.desc_label = QLabel(desc)
        try:
            self.desc_label.setSizePolicy(_SP.Ignored, _SP.Preferred)
            self.desc_label.setMinimumWidth(0)
        except Exception:
            pass
        self.desc_label.setStyleSheet(label_qss(T.DIM, 12))
        mid.addWidget(self.title_label)
        mid.addWidget(self.desc_label)
        lay.addLayout(mid, 1)

        self.right = right
        if right is not None:
            lay.addWidget(right, 0, Qt.AlignRight | Qt.AlignVCenter)

        # 鼠标放到整行上 → 图标弹一下
        attach_hover(self, self.icon_widget)

    def set_text(self, title=None, desc=None):
        """只改文字 —— 不会重建控件"""
        if title is not None:
            self.title_label.setText(title)
        if desc is not None:
            self.desc_label.setText(desc)


ACCORDION_INSET = 12      # 子卡片比主卡片窄多少（左右各缩进）


class SwitchAccordion(QWidget):
    """折叠区（带**头部开关**版）。

    跟 Accordion 的区别：
        · 头部右边多一个开关，开关一变就发 ``toggled(bool)``
        · 内容区直接放**你自己给的控件**，不会被自动包卡片
          （Accordion 的 body_widget 会被 _extract_body_items 逐项包卡片，
           想放一张卡片进去会被包成"卡片套卡片"）
        · 开关是关的时候，点标题**不展开**（没东西可配）

    用在：设置 → 统计 的黑名单 / 白名单。层级是
        主卡片(纯 Accordion) > 物品种类卡片(SwitchAccordion) > 配置名单(控件)
    """

    toggled = Signal(bool)

    def __init__(self, parent=None, icon="", title="", desc="", alpha=150,
                 checked=False, body=None, tip=""):
        super().__init__(parent)
        self._open = False
        self._alpha = alpha

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ---- 头部：图标 + 标题 + 说明 …… 开关 ----
        self.head = SubRow(self, icon=icon, title=title, desc=desc,
                           right=None, alpha=alpha, tip=tip)
        self.title_label = self.head.title_label
        self.desc_label = self.head.desc_label
        self.switch = Switch(self.head, bool(checked))
        self.switch.toggled.connect(self._on_switch)
        self.head.layout().addWidget(self.switch)

        # 点头部（开关以外的地方）展开 / 收起
        for w in (self.head, self.head.icon_box, self.title_label,
                  self.head.desc_label):
            w.setCursor(Qt.PointingHandCursor)
            w.mousePressEvent = self._toggle
        attach_hover(self.head, self.head.icon_widget)
        outer.addWidget(self.head)

        # ---- 内容区：放调用方给的控件 ----
        self.body = QWidget(self)
        bl = QVBoxLayout(self.body)
        bl.setContentsMargins(ACCORDION_INSET, 0, ACCORDION_INSET, 0)
        bl.setSpacing(0)
        self.body_layout = bl
        if body is not None:
            bl.addWidget(body)
        self.body.setVisible(False)          # 默认收起
        outer.addWidget(self.body)

        self.arrow = QLabel("▸")
        self.arrow.setStyleSheet(label_qss(T.DIM, 15))
        self.head.layout().insertWidget(self.head.layout().count() - 1,
                                        self.arrow)
        self.arrow.setCursor(Qt.PointingHandCursor)
        self.arrow.mousePressEvent = self._toggle

    def _on_switch(self, val):
        on = bool(val)
        self.body.setVisible(False if not on else self.body.isVisible())
        self._open = False
        self.arrow.setText("▸")
        self.toggled.emit(on)

    def _toggle(self, _e=None):
        if not self.switch.isChecked():
            return                            # 没开就没东西可配
        self._open = not self._open
        self.body.setVisible(self._open)
        self.arrow.setText("▾" if self._open else "▸")

    def is_on(self):
        return self.switch.isChecked()

    def set_on_silent(self, on):
        self.switch.blockSignals(True)
        self.switch.setChecked(bool(on))
        self.switch.blockSignals(False)
        if not on:
            self.body.setVisible(False)
            self._open = False
            self.arrow.setText("▸")


class SubRow(Card):
    """折叠区里的子卡片：[图标] 标题 + 说明 …… [右边控件]

    跟 SettingRow 是同一个版式，只是小一号（图标方块和行高都小些）。
    """

    def __init__(self, parent=None, icon="", title="", desc="", right=None,
                 alpha=150, height=58, box=32, icon_color=None, desc_color=None,
                 tip=""):
        super().__init__(parent, alpha=alpha)
        self.setFixedHeight(height)
        # 鼠标悬停显示更详细的说明（子控件自己没有 tooltip 时会往上找，
        # 所以设在卡片上就够了）
        if tip:
            self.setToolTip(tip)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(10)

        self.icon_box = IconBox(icon, size=box, icon_color=icon_color)
        self.icon_widget = self.icon_box.icon_widget
        lay.addWidget(self.icon_box)

        mid = QVBoxLayout()
        mid.setSpacing(1)
        self.title_label = QLabel(title)
        self.title_label.setStyleSheet(label_qss(T.TEXT, 14, True))
        self.desc_label = QLabel(desc)
        # desc_color 用来做红色警告（比如"全删了就识别不到东西了"）
        self.desc_label.setStyleSheet(
            label_qss(desc_color or T.DIM, 12, bool(desc_color)))
        # ⚠ 说明文字长了会把右边的控件**顶出卡片外面**（看着像叠在一起）。
        #   给它 Ignored 的横向策略：文字不再撑宽行，右边控件就待在卡片里。
        self.desc_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.desc_label.setMinimumWidth(0)
        mid.addWidget(self.title_label)
        mid.addWidget(self.desc_label)
        lay.addLayout(mid, 1)

        self.right = right
        if right is not None:
            lay.addWidget(right)

        attach_hover(self, self.icon_widget)


def _extract_body_items(body_widget):
    """把折叠区的内容拆成「一项一个控件」，好逐项包卡片。

    - 直接放进去的控件：原样取出
    - addLayout 放进去的布局：套一层控件取出来
    - addStretch / addSpacing：**丢掉** —— 子卡片之间不留空隙
    """
    if body_widget is None:
        return []
    lay = body_widget.layout()
    if lay is None:
        return [body_widget]

    items = []
    while lay.count():
        it = lay.takeAt(0)
        w = it.widget()
        if w is not None:
            items.append(w)
            continue
        sub = it.layout()
        if sub is not None:
            holder = QWidget()
            holder.setLayout(sub)
            items.append(holder)
    return items


class Accordion(QWidget):
    """折叠区：点标题原地展开。

    展开后**每一项都是一张子卡片** —— 跟主卡片长得一样，只是左右窄一点；
    子卡片之间、以及第一张子卡片跟主卡片之间都**不留空隙**。
    """

    def __init__(self, parent=None, icon="", title="", desc="", items=None,
                 body_widget=None, alpha=150, on_toggle=None, footer=None,
                 item_alpha=None, tip=""):
        super().__init__(parent)
        # 兼容旧写法：有人把「内容控件」当成第 5 个位置参数传进来
        # （以前 body_widget 就在那个位置）。自动认出来，
        # 否则会被当成 items 去遍历 → TypeError 崩溃。
        if isinstance(items, QWidget):
            if body_widget is None:
                body_widget = items
            items = None
        self._open = False
        self._on_toggle = on_toggle
        self._alpha = alpha
        ia = alpha if item_alpha is None else item_alpha

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ---- 主卡片：只有标题 ----
        self.header = Card(self, alpha=alpha)
        if tip:
            self.header.setToolTip(tip)
        self.v = QVBoxLayout(self.header)
        self.v.setContentsMargins(14, 12, 14, 12)
        self.v.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(12)
        self.ic = IconBox(icon, self.header)
        self.icon_widget = self.ic.icon_widget
        head.addWidget(self.ic)
        mid = QVBoxLayout()
        mid.setSpacing(2)
        self.title_label = QLabel(title)
        self.title_label.setStyleSheet(label_qss(T.TEXT, 15, True))
        self.desc_label = QLabel(desc)
        self.desc_label.setStyleSheet(label_qss(T.DIM, 12))
        mid.addWidget(self.title_label)
        mid.addWidget(self.desc_label)
        head.addLayout(mid, 1)
        self.arrow = QLabel("▸")
        self.arrow.setStyleSheet(label_qss(T.DIM, 15))
        head.addWidget(self.arrow)
        self.v.addLayout(head)
        outer.addWidget(self.header)

        # ---- 内容区：每一项一张子卡片 ----
        self.body = QWidget(self)
        bv = QVBoxLayout(self.body)
        bv.setContentsMargins(ACCORDION_INSET, 0, ACCORDION_INSET, 0)
        bv.setSpacing(0)                      # 子卡片之间不留空隙
        self.item_cards = []

        # 规范写法：items 里每项是 (图标, 标题, 说明, 右边控件)
        #   第 5 个元素 = 说明颜色（红色警告用，通常留 None）
        #   第 6 个元素 = 鼠标悬停的详细说明
        # ⚠ 顺序别搞混：把"悬停说明"放到第 5 位会被当成颜色塞进样式表，
        #   Qt 会刷 "Could not parse stylesheet of object QLabel"（踩过一次）。
        for it in (items or []):
            vals = list(it) + [None] * (6 - len(it))
            ic_name, ti, de, right, dcolor = vals[0], vals[1], vals[2], vals[3], vals[4]
            card = SubRow(self.body, icon=ic_name, title=ti, desc=de,
                          right=right, alpha=ia, desc_color=dcolor,
                          tip=vals[5] or "")
            bv.addWidget(card)
            self.item_cards.append(card)

        # 兼容旧写法：直接丢一个控件进来，自动拆成一项一张卡片
        for w in _extract_body_items(body_widget):
            card = Card(self.body, alpha=ia)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 10, 12, 10)
            cl.setSpacing(0)
            cl.addWidget(w)
            bv.addWidget(card)
            self.item_cards.append(card)

        # 页脚提示（不包卡片，直接贴在卡片下面）
        if footer is not None:
            fw = QWidget(self.body)
            fl = QVBoxLayout(fw)
            fl.setContentsMargins(4, 8, 4, 6)
            fl.addWidget(footer)
            bv.addWidget(fw)

        self.body.setVisible(False)
        outer.addWidget(self.body)

        # 点标题那一条就能展开/收起
        for w in (self.header, self.ic, self.title_label, self.desc_label,
                  self.arrow):
            w.setCursor(Qt.PointingHandCursor)
            w.mousePressEvent = self._toggle

        # 鼠标放到主卡片上 → 图标弹一下
        attach_hover(self.header, self.icon_widget)

    def set_alpha(self, alpha, radius=None):
        """（兼容老代码）整块一起改透明度"""
        self._alpha = alpha
        self.header.set_alpha(alpha, radius)
        for c in self.item_cards:
            c.set_alpha(alpha, radius)

    def _toggle(self, _e=None):
        self._open = not self._open
        self.body.setVisible(self._open)
        self.arrow.setText("▾" if self._open else "▸")
        if self._on_toggle:
            self._on_toggle(self._open)


class IconButton(QFrame):
    """带矢量图标的小按钮 —— 鼠标悬停时**图标会弹一下**。

    为什么不用 QPushButton.setIcon：那是一张静态图片，做不了悬停动画。
    这里的底色自己画（跟 btn_qss 的配色一致）。
    """

    clicked = Signal()

    def __init__(self, parent=None, icon="", text="", alpha=150, kind="normal",
                 height=32, icon_size=15, active=False):
        super().__init__(parent)
        self.setFixedHeight(height)
        self.setCursor(Qt.PointingHandCursor)
        self._kind = kind
        self._alpha = alpha
        self._hover = False
        self._active = bool(active)
        self._enabled = True

        layout_margin = (12, 0, 14, 0) if text else (0, 0, 0, 0)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(*layout_margin)
        lay.setSpacing(7)
        self.icon_widget = IconWidget(self, name=icon, size=icon_size,
                                      role=self._icon_role())
        lay.addWidget(self.icon_widget)
        self.label = None
        if text:
            self.label = QLabel(text)
            self.label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            self.label.setStyleSheet(label_qss(self._fg(), 13))
            lay.addWidget(self.label)
        else:
            # 纯图标按钮：做成方的，省横向空间
            self.setFixedSize(height + 6, height)

        self._hh = HoverHelper(self, self._on_hover)

    # ---- 配色（跟 btn_qss 一致，但这里要拿 QColor 自己画）----

    def _fg(self):
        if not self._enabled:
            return T.DIM
        if self._active:
            return T.ACCENT
        if self._kind == "accent":
            return "#08222E"
        return T.TEXT

    def _icon_role(self):
        return "ACCENT" if self._active else "TEXT"

    def _colors(self):
        a = 150 if self._alpha is None else self._alpha

        def al(color, alpha):
            """QColor.setAlpha 只接受 0~255，超了会报警并刷爆 error.log"""
            c = QColor(color)
            c.setAlpha(max(0, min(255, int(alpha))))
            return c

        if not self._enabled:
            return al(T.BTN, 70), al(T.BTN, 70)
        if self._active:
            return al(T.ACCENT, 55), al(T.ACCENT, 85)
        if self._kind == "accent":
            return al(T.ACCENT, max(160, a + 50)), al(T.ACCENT, 255)
        if self._kind == "danger":
            return al(T.DANGER, max(140, a + 40)), al(T.DANGER_HOVER, 230)
        return al(T.BTN, a + 60), al(T.BTN_HOVER, a + 90)

    # ---- 对外 ----

    def set_text(self, text):
        if self.label is not None:
            self.label.setText(text)

    def set_icon(self, icon):
        self.icon_widget.set_name(icon)

    def set_active(self, on):
        self._active = bool(on)
        self.icon_widget.set_color(role=self._icon_role())
        if self.label is not None:
            self.label.setStyleSheet(label_qss(self._fg(), 13))
        self.update()

    def set_enabled(self, on):
        self._enabled = bool(on)
        self.setCursor(Qt.PointingHandCursor if on else Qt.ArrowCursor)
        self.update()

    def _on_hover(self, on):
        self._hover = on
        if self._enabled:
            self.icon_widget.set_hover(on)
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self._enabled:
            self.clicked.emit()
            e.accept()

    def paintEvent(self, e):
        bg, hv = self._colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(hv if (self._hover and self._enabled) else bg)
        p.drawRoundedRect(self.rect(), RADIUS_BTN, RADIUS_BTN)
        p.end()


class ButtonRow(QWidget):
    """一排按钮，用来塞进 Accordion 里

    items 每项是 (文字, 回调) 或 (文字, 回调, 图标名)。
    """

    def __init__(self, parent=None, items=(), alpha=150):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.buttons = {}
        for item in items:
            text, cb = item[0], item[1]
            icon = item[2] if len(item) > 2 else None
            b = QPushButton(text)
            b.setFixedHeight(34)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(btn_qss("normal", alpha))
            set_btn_icon(b, icon, 15)
            if cb is not None:
                b.clicked.connect(cb)
            lay.addWidget(b)
            self.buttons[text] = b
        lay.addStretch(1)
