# -*- coding: utf-8 -*-
"""每日收益柱状图 —— 用 pyqtgraph 画（开源库，替代原来手搓的 QPainter 绘制）。

公开 API 跟旧版一致（界面和测试不用改）：
    ch = DailyBarChart(unit="", min_height=210)
    ch.set_rows(rows, key)      rows 来自 services.daily.daily_totals()
    ch.set_empty_text("...")
    ch.rows()                   → [{"date", "label", "value"}]
"""
import math

import pyqtgraph as pg
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

import qt_theme as T
from qt_theme import rgba

ELITE_COLOR = "#E06C5A"      # 精英怪柱子（红橙）


def compact(v, force_wan=False):
    """数字一律写全 + 千分位（用户 2026-10-04 要求，不简写成「万」）"""
    try:
        n = int(round(float(v)))
    except Exception:
        return "0"
    return f"{n:,}"


def nice_max(v):
    """把纵轴上限取成好看的整数（1 / 2 / 2.5 / 5 / 10 × 10^n）"""
    try:
        v = float(v)
    except Exception:
        return 1
    if v <= 0:
        return 1
    exp = math.floor(math.log10(v))
    base = 10 ** exp
    for m in (1, 2, 2.5, 5, 10):
        if v <= m * base + 1e-9:
            return m * base
    return 10 * base


def axis_label(v, vmax=None):
    return compact(v)


class DailyBarChart(QWidget):
    """一根柱子 = 一天；用 pyqtgraph 的 PlotWidget + BarGraphItem。"""

    def __init__(self, parent=None, unit="", min_height=210):
        super().__init__(parent)
        self.unit = unit
        self._rows = []
        self._empty_text = "这段时间还没有收益"
        self.setMinimumHeight(min_height)

        self._plot = pg.PlotWidget(self)
        self._plot.setBackground(None)            # 透明（跟着卡片底色）
        self._plot.setMenuEnabled(False)
        self._plot.setMouseEnabled(x=False, y=False)
        self._plot.hideButtons()
        try:
            self._plot.setStyleSheet("background: transparent;")
        except Exception:
            pass
        for _name in ("left", "bottom"):
            ax = self._plot.getAxis(_name)
            ax.setPen(pg.mkPen(T.BORDER))
            ax.setTextPen(pg.mkPen(T.DIM))
        try:
            self._plot.hideAxis("top")
            self._plot.hideAxis("right")
        except Exception:
            pass
        self._bars = pg.BarGraphItem(x=[], height=[], width=0.55,
                                     brush=pg.mkBrush(T.ACCENT), pen=None)
        self._plot.addItem(self._bars)
        # 精英怪（叠在普通怪上面）
        self._bars2 = pg.BarGraphItem(x=[], height=[], width=0.55,
                                      brush=pg.mkBrush(ELITE_COLOR), pen=None)
        self._plot.addItem(self._bars2)
        self._empty = pg.TextItem(text="", color=T.DIM, anchor=(0.5, 0.5))
        self._plot.addItem(self._empty)
        self._hover = []
        self._heights = []             # 每根柱子的高度（悬停判定用，只在柱子里显示）
        self._kind = "single"
        self._metric_key = None
        # 悬停提示（鼠标放柱子上显示详细数据）
        self._tip = QLabel(self._plot)
        self._tip.setStyleSheet(
            f"QLabel {{ background:{rgba(T.CARD, 245)}; color:{T.TEXT};"
            f" border:1px solid {rgba(T.TEXT, 70)}; border-radius:8px;"
            " padding:6px 10px; font-size:12px; }")
        self._tip.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._tip.hide()
        try:
            self._plot.scene().sigMouseMoved.connect(self._on_mouse)
        except Exception:
            pass
        try:
            self._plot.installEventFilter(self)
            self._plot.viewport().installEventFilter(self)
        except Exception:
            pass
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._plot)

    def set_rows(self, rows, key):
        out = []
        for r in (rows or []):
            try:
                v = int(r.get(key) or 0)
            except Exception:
                continue
            if not math.isfinite(v):
                v = 0
            out.append({"date": str(r.get("date", "")),
                        "label": str(r.get("label", "")),
                        "value": max(0, v)})
        self._rows = out
        try:
            self._tip.hide()
        except Exception:
            pass
        self._kind = "single"
        self._metric_key = None
        self._hover = [f"{r['date']}\n{self.unit or '数值'}：{r['value']:,}"
                       for r in out]
        self._redraw()

    def set_kill_rows(self, rows, key="kills"):
        """击杀柱状图：rows 来自 daily.daily_kills()；悬停显示普通 / 精英 / 合计明细"""
        out = []
        for r in (rows or []):
            try:
                nn = max(0, int(r.get("normal_kills", 0) or 0))
                ee = max(0, int(r.get("elite_kills", 0) or 0))
                kk = max(0, int(r.get("kills", 0) or 0))
            except Exception:
                continue
            out.append({"date": str(r.get("date", "")),
                        "label": str(r.get("label", "")),
                        "normal": nn, "elite": ee, "kills": kk,
                        "normal_kills": nn, "elite_kills": ee})
        self._rows = out
        try:
            self._tip.hide()
        except Exception:
            pass
        self._kind = "kill"
        self._metric_key = str(key or "kills")
        self._hover = [
            f"{r['date']}\n普通怪：{r['normal']:,}\n精英怪：{r['elite']:,}"
            f"\n合计：{r['kills']:,}" for r in out]
        self._redraw()

    def eventFilter(self, obj, ev):
        try:
            if ev.type() == QEvent.Leave:
                self._tip.hide()
        except Exception:
            pass
        return super().eventFilter(obj, ev)

    def _on_mouse(self, pos):
        """鼠标在柱子上 → 显示这块的详细数据"""
        try:
            if not self._plot.sceneBoundingRect().contains(pos):
                self._tip.hide()
                return
            n = len(self._rows)
            if n <= 0 or not self._hover:
                self._tip.hide()
                return
            pt = self._plot.getViewBox().mapSceneToView(pos)
            i = int(round(float(pt.x())))
            if i < 0 or i >= n or abs(float(pt.x()) - i) > 0.36:
                self._tip.hide()
                return
            h = self._heights[i] if i < len(self._heights) else 0.0
            if pt.y() < 0 or pt.y() > h:
                self._tip.hide()          # 柱子正上方空白处不显示
                return
            txt = self._hover[i] if i < len(self._hover) else ""
            if not txt:
                self._tip.hide()
                return
            self._tip.setText(txt)
            self._tip.adjustSize()
            wpos = self._plot.mapFromScene(pos)
            x = wpos.x() + 14
            y = wpos.y() - self._tip.height() - 10
            if x + self._tip.width() > self._plot.width() - 4:
                x = self._plot.width() - self._tip.width() - 4
            if y < 2:
                y = wpos.y() + 16
            if x < 2:
                x = 2
            self._tip.move(int(x), int(y))
            self._tip.show()
            self._tip.raise_()
        except Exception:
            pass

    def set_empty_text(self, text):
        self._empty_text = str(text)
        self._redraw()

    def rows(self):
        return list(self._rows)

    def _redraw(self):
        n = len(self._rows)
        if not n:
            try:
                self._bars.setOpts(x=[], height=[], y0=[])
                self._bars2.setOpts(x=[], height=[], y0=[])
            except Exception:
                pass
            self._heights = []
            self._empty.setText(self._empty_text)
            self._plot.setXRange(-1, 1, padding=0)
            self._plot.setYRange(0, 1, padding=0)
            try:
                self._plot.getAxis("bottom").setTicks([])
                self._plot.showGrid(y=False)
            except Exception:
                pass
            return
        self._empty.setText("")
        xs = list(range(n))
        if self._kind == "kill":
            if self._metric_key == "kills":
                norms = [r["normal"] for r in self._rows]
                elites = [r["elite"] for r in self._rows]
                vals = [a + b for a, b in zip(norms, elites)]
                self._bars.setOpts(x=xs, height=norms, y0=[0] * n, width=0.55,
                                   brush=pg.mkBrush(T.ACCENT))
                self._bars2.setOpts(x=xs, height=elites, y0=norms, width=0.55,
                                    brush=pg.mkBrush(ELITE_COLOR))
            else:
                key = self._metric_key
                vals = [max(0, int(r.get(key, 0) or 0)) for r in self._rows]
                brush = pg.mkBrush(T.ACCENT if key == "normal_kills"
                                   else ELITE_COLOR)
                self._bars.setOpts(x=xs, height=vals, y0=[0] * n, width=0.55,
                                   brush=brush)
                self._bars2.setOpts(x=[], height=[], y0=[])
        else:
            vals = [r["value"] for r in self._rows]
            self._bars.setOpts(x=xs, height=vals, y0=[0] * n, width=0.55,
                               brush=pg.mkBrush(T.ACCENT))
            self._bars2.setOpts(x=[], height=[], y0=[])
        self._heights = [float(v) for v in vals]
        self._plot.showGrid(y=True, alpha=0.12)
        step = max(1, n // 8)
        ticks = [(i, self._rows[i]["label"] or self._rows[i]["date"][5:])
                 for i in range(0, n, step)]
        try:
            self._plot.getAxis("bottom").setTicks([ticks])
        except Exception:
            pass
        top = max(vals) if vals else 0
        self._plot.setYRange(0, nice_max(top) if top > 0 else 1, padding=0.02)
        self._plot.setXRange(-0.6, n - 0.4, padding=0)
