# -*- coding: utf-8 -*-
"""收益统计条（HTML 版）—— 加载 data/stat_bar.html，把六项数据推给页面。

规范文档：docs/收益统计条规范.md
六个数据接口（全部是整数，在页面里用 JS 读取）：
    mora          摩拉（今日）
    artifact      狗粮（今日）
    materials     材料总数（今日，各种材料数量之和）
    kills         怪物击杀总数（普通 + 精英）
    normal_kills  普通怪击杀数
    elite_kills   精英怪击杀数

页面拿数据的方式（三条任选）：
    1) window.STATGI                          当前这一份数据对象
    2) window.onStatgiData(data)              数据变化时回调（推荐）
    3) document.addEventListener('statgi-data', e => e.detail)

另外页面里可以调用 window.statgi.close() 关闭统计条。
窗口大小 = 页面内容大小（自动跟随）；按住空白拖动窗口（自动）。
"""
import json
import shutil
from pathlib import Path

from PySide6.QtCore import QFile, QIODevice, QObject, QTimer, QUrl, Qt, Slot
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

try:
    from PySide6.QtWebChannel import QWebChannel
    from PySide6.QtWebEngineCore import QWebEngineSettings
    from PySide6.QtWebEngineWidgets import QWebEngineView
except Exception:          # 没装 WebEngine 也能跑（退回纯文本显示）
    QWebChannel = None
    QWebEngineSettings = None
    QWebEngineView = None

DATA_KEYS = ("mora", "artifact", "materials", "kills",
             "normal_kills", "elite_kills")

DEFAULT_HTML = '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<style>
  html, body { margin:0; padding:0; background: transparent; }
  body { font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
         -webkit-user-select:none; user-select:none; cursor:move; }
  /* 原来的默认统计条（照旧目录 data/bar_items.json + 预览图）：
     三张 96×96 圆角卡片（#141418 / 59% 不透明），图标 46px 在上、
     数值 17px 粗体 #F0F0F0 在下；卡片间距 8、窗口留白 10、透明底 */
  .bar { display:flex; align-items:center; gap:8px; padding:10px;
         background: transparent; width:max-content; }
  .item { flex:0 0 96px; width:96px; min-width:96px; height:96px;
          box-sizing:border-box; border-radius:12px;
          background: rgba(20,20,24,0.588); padding:8px;
          display:flex; flex-direction:column; align-items:center;
          justify-content:center; gap:4px; }
  .item img { width:46px; height:46px; object-fit:contain; display:block; }
  .v { font-size:17px; font-weight:700; color:#F0F0F0; line-height:1;
       font-variant-numeric: tabular-nums; }
</style>
</head>
<body>
  <div class="bar">
    <div class="item"><img src="../icons/_bar_slot1.png" alt=""><div class="v" id="mora">0</div></div>
    <div class="item"><img src="../icons/_bar_slot2.png" alt=""><div class="v" id="materials">0</div></div>
    <div class="item"><img src="../icons/_bar_slot3.png" alt=""><div class="v" id="artifact">0</div></div>
  </div>
  <script>
    function fmt(n){ return (Number(n) || 0).toLocaleString('en-US'); }
    function render(d){
      if (!d) return;
      ['mora','materials','artifact'].forEach(function(k){
        var el = document.getElementById(k);
        if (el) el.textContent = fmt(d[k]);
      });
    }
    window.onStatgiData = render;
    document.addEventListener('statgi-data', function(e){ render(e.detail); });
    if (window.STATGI) render(window.STATGI);
  </script>
</body>
</html>'''



# 注入到页面里的桥接脚本：拖动窗口 + 报告内容尺寸
BRIDGE_JS = r'''
(function(){
  if (window.__statgiHooked) return;
  window.__statgiHooked = true;
  var dragging = false, lx = 0, ly = 0, bridge = null;
  function connect(){
    try {
      if (typeof QWebChannel === 'undefined') { setTimeout(connect, 60); return; }
      new QWebChannel(qt.webChannelTransport, function(ch){
        bridge = ch.objects.statgi;
        window.statgi = bridge;
      });
    } catch (e) { setTimeout(connect, 80); }
  }
  connect();
  document.addEventListener('mousedown', function(e){
    if (e.button !== 0) return;
    var t = e.target;
    if (t && t.closest && t.closest('input,textarea,select,a,button,[data-nodrag]')) return;
    dragging = true; lx = e.screenX; ly = e.screenY;
  }, true);
  document.addEventListener('mousemove', function(e){
    if (!dragging || !bridge) return;
    var dx = e.screenX - lx, dy = e.screenY - ly;
    if (dx || dy) {
      lx = e.screenX; ly = e.screenY;
      try { bridge.drag_by(dx, dy); } catch (err) {}
    }
  }, true);
  document.addEventListener('mouseup', function(){ dragging = false; }, true);
  function reportSize(){
    try {
      if (!bridge) return;
      var w = Math.ceil(Math.max(document.documentElement.scrollWidth,
                                 document.body ? document.body.scrollWidth : 0));
      var h = Math.ceil(Math.max(document.documentElement.scrollHeight,
                                 document.body ? document.body.scrollHeight : 0));
      if (w > 0 && h > 0) bridge.resize_to(w, h);
    } catch (e) {}
  }
  window.addEventListener('load', function(){ setTimeout(reportSize, 30); });
  window.addEventListener('resize', function(){ setTimeout(reportSize, 30); });
  document.addEventListener('statgi-data', function(){ setTimeout(reportSize, 10); });
})();
'''


def bar_html_path():
    """统计条 HTML 文件位置：<程序目录>/data/stat_bar.html"""
    try:
        import paths
        return paths.app_dir() / "data" / "stat_bar.html"
    except Exception:
        return None


def spec_doc_path():
    """规范文档位置：<程序目录>/收益条主题/收益统计条规范.md"""
    try:
        import paths
        return paths.app_dir() / "收益条主题" / "收益统计条规范.md"
    except Exception:
        return None


def import_theme(src):
    """把用户选中的 HTML 主题导入为 data/stat_bar.html（旧主题备份为 previous）"""
    try:
        srcp = Path(str(src))
    except Exception:
        return False, "路径不对"
    if not srcp.is_file():
        return False, "找不到这个文件"
    if srcp.suffix.lower() not in (".html", ".htm"):
        return False, "主题必须是 .html / .htm 文件"
    try:
        data = srcp.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return False, f"读不了文件：{type(e).__name__}: {e}"
    if not data.strip():
        return False, "文件是空的"
    low = data.lower()
    if ("<html" not in low and "<body" not in low
            and "<div" not in low and "<script" not in low):
        return False, "这看起来不是 HTML 文件"
    dst = bar_html_path()
    if dst is None:
        return False, "找不到 data 目录"
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            if dst.is_file():
                shutil.copy2(dst, dst.with_name("stat_bar.previous.html"))
        except Exception:
            pass
        dst.write_text(data, encoding="utf-8")
    except Exception as e:
        return False, f"写入失败：{type(e).__name__}: {e}"
    return True, "主题已导入（data/stat_bar.html）；统计条开着的话会自动刷新显示新主题。"


def ensure_bar_html():
    """没有 stat_bar.html 就写一份内置默认模板（不覆盖用户已有的）"""
    p = bar_html_path()
    if p is None:
        return None
    try:
        if not p.is_file():
            p.parent.mkdir(parents=True, exist_ok=True)
            html = ""
            try:
                theme = p.parent.parent / "收益条主题" / "默认主题.html"
                if theme.is_file():
                    html = theme.read_text(encoding="utf-8", errors="replace")
            except Exception:
                html = ""
            p.write_text(html.strip() and html or DEFAULT_HTML, encoding="utf-8")
    except Exception:
        pass
    return p


class _Bridge(QObject):
    """页面 → 程序：拖窗口 / 改尺寸 / 关闭"""

    def __init__(self, win):
        super().__init__()
        self._win = win

    @Slot(int, int)
    def drag_by(self, dx, dy):
        try:
            p = self._win.pos()
            self._win.move(p.x() + int(dx), p.y() + int(dy))
        except Exception:
            pass

    @Slot(int, int)
    def resize_to(self, w, h):
        try:
            self._win._apply_content_size(int(w), int(h))
        except Exception:
            pass

    @Slot()
    def close(self):
        try:
            self._win.close()
        except Exception:
            pass


class StatBarWindow(QWidget):
    """桌面悬浮的收益统计条（内容来自 data/stat_bar.html）。"""

    def __init__(self, state, on_closed=None):
        super().__init__(None)
        self.state = state
        self._on_closed = on_closed
        self._last = {}
        self._fixed_wh = None
        self.setWindowTitle("StatGI 收益统计条")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                            | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMinimumSize(60, 24)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self._view = None
        self._lbl = None
        if QWebEngineView is not None:
            self._view = QWebEngineView(self)
            try:
                self._view.page().setBackgroundColor(Qt.transparent)
            except Exception:
                pass
            try:
                st = self._view.settings()
                st.setAttribute(
                    QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls,
                    True)
                st.setAttribute(
                    QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls,
                    False)
                st.setAttribute(
                    QWebEngineSettings.WebAttribute.ShowScrollBars, False)
            except Exception:
                pass
            try:
                self._view.setContextMenuPolicy(Qt.NoContextMenu)
            except Exception:
                pass
            if QWebChannel is not None:
                self._channel = QWebChannel(self)
                self._bridge = _Bridge(self)
                self._channel.registerObject("statgi", self._bridge)
                self._view.page().setWebChannel(self._channel)
            self._view.loadFinished.connect(self._on_loaded)
            lay.addWidget(self._view)
        else:
            self._lbl = QLabel("")
            self._lbl.setAlignment(Qt.AlignCenter)
            self._lbl.setStyleSheet(
                "color:#F5F5FA; background:rgba(18,22,28,210);"
                " padding:10px 16px; border-radius:12px; font-size:13px;")
            lay.addWidget(self._lbl)

        try:
            state.stats_changed.connect(self.refresh)
        except Exception:
            pass
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        self._load()
        self.resize(460, 170)

    # ---------------- 数据 ----------------
    def _payload(self):
        try:
            snap = self.state.snapshot()
        except Exception:
            snap = {}
        mats = snap.get("materials") or {}
        try:
            mat_total = sum(int(v) for v in mats.values())
        except Exception:
            mat_total = 0
        try:
            kills = int(snap.get("kills", 0) or 0)
        except Exception:
            kills = 0
        try:
            elite = int(snap.get("elite_kills", 0) or 0)
        except Exception:
            elite = 0
        elite = max(0, min(elite, kills))
        return {"mora": int(snap.get("mora", 0) or 0),
                "artifact": int(snap.get("artifact", 0) or 0),
                "materials": int(mat_total),
                "kills": kills,
                "normal_kills": kills - elite,
                "elite_kills": elite}

    def _push(self):
        d = self._payload()
        self._last = d
        if self._view is None:
            if self._lbl is not None:
                try:
                    self._lbl.setText(
                        f"摩拉 {d['mora']:,}　狗粮 {d['artifact']:,}　"
                        f"材料 {d['materials']:,}\n"
                        f"击杀 {d['kills']:,}（普通 {d['normal_kills']:,} · "
                        f"精英 {d['elite_kills']:,}）")
                except Exception:
                    pass
            return
        try:
            js = ("window.STATGI = %s;"
                  "try{ if (typeof window.onStatgiData === 'function')"
                  " window.onStatgiData(window.STATGI); }catch(e){}"
                  "try{ document.dispatchEvent(new CustomEvent("
                  "'statgi-data', {detail: window.STATGI})); }catch(e){}"
                  % json.dumps(d, ensure_ascii=False))
            self._view.page().runJavaScript(js)
        except Exception:
            pass

    def refresh(self):
        self._push()

    # ---------------- 文件加载 ----------------
    def _load(self):
        p = ensure_bar_html()
        html = ""
        base = QUrl("about:blank")
        try:
            if p is not None and p.is_file():
                html = p.read_text(encoding="utf-8", errors="replace")
                base = QUrl.fromLocalFile(str(p))
        except Exception:
            html = ""
        if not html.strip():
            html = DEFAULT_HTML
        if self._view is not None:
            try:
                self._view.setHtml(html, base)
            except Exception:
                try:
                    self._view.setHtml(DEFAULT_HTML)
                except Exception:
                    pass
        else:
            self._push()

    def _inject_bridge(self):
        if self._view is None:
            return
        try:
            qwc = ""
            f = QFile(":/qtwebchannel/qwebchannel.js")
            if f.open(QIODevice.ReadOnly):
                qwc = bytes(f.readAll()).decode("utf-8", errors="replace")
                f.close()
            page = self._view.page()
            if qwc:
                page.runJavaScript(qwc)
            page.runJavaScript(BRIDGE_JS)
        except Exception:
            pass

    def _on_loaded(self, ok=True):
        self._inject_bridge()
        self._push()

    def _apply_content_size(self, w, h):
        try:
            w = max(60, min(int(w), 2400))
            h = max(24, min(int(h), 1400))
            if self._fixed_wh != (w, h):
                self._fixed_wh = (w, h)
                self.resize(w, h)
        except Exception:
            pass

    # ---------------- 对外接口（跟旧统计条一致） ----------------
    def apply_appearance(self):
        """应用透明度并显示（与旧 StatBarWindow 同名接口）"""
        try:
            op = float((self.state.settings.get("stat_bar") or {})
                       .get("opacity", 1.0) or 1.0)
        except Exception:
            op = 1.0
        try:
            self.setWindowOpacity(max(0.15, min(1.0, op)))
        except Exception:
            pass
        self.show()
        self.raise_()
        self._push()

    def reload(self):
        """重新读一遍 data/stat_bar.html + 透明度（改文件后不用重开程序）"""
        try:
            op = float((self.state.settings.get("stat_bar") or {})
                       .get("opacity", 1.0) or 1.0)
            self.setWindowOpacity(max(0.15, min(1.0, op)))
        except Exception:
            pass
        self._fixed_wh = None
        self._load()
        self._push()

    def set_edit_mode(self, on):
        """旧接口：新统计条没有编辑模式，占位"""
        return False

    def editable(self):
        return False

    def closeEvent(self, e):
        try:
            self._timer.stop()
        except Exception:
            pass
        cb = getattr(self, "_on_closed", None)
        if cb is not None:
            try:
                cb()
            except Exception:
                pass
        try:
            super().closeEvent(e)
        except Exception:
            e.accept()
