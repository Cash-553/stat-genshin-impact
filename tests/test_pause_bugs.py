# -*- coding: utf-8 -*-
"""实测暂停引出的 3 个连带 bug 是否修好。

A. 暂停中按热键/托盘「开始监测」→ 应该【继续】，不能重开一段
B. 托盘菜单：暂停中「开始监测」要灰掉
C. 暂停中关程序 → 【必须写收益记录】，不能丢
"""
import json
import os
import pathlib
import shutil
import sys
from pathlib import Path as _P
_ROOT = _P(__file__).resolve().parent.parent
for _d in ("core", "services", "ui", "tests"):
    _p = str(_ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import tempfile
import time

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QPA_FONTDIR"] = r"C:\Windows\Fonts"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, r"E:\收益识别(新)\core")
sys.path.insert(0, r"E:\收益识别(新)\ui")

import smoke_env
smoke_env.setup()
TMP = pathlib.Path(smoke_env.TMP)

import config_manager as cm
s = dict(cm.DEFAULT_SETTINGS)
s["bg_color"] = "经典深黑"
s["region"] = {"x": 0, "y": 0, "w": 100, "h": 100}
s["stop_summary"] = False          # ← 不弹「本次小结」（模态框会卡住测试）
s["obs_api_enabled"] = False
(TMP / "config").mkdir(parents=True, exist_ok=True)
(TMP / "data").mkdir(parents=True, exist_ok=True)
json.dump(s, open(TMP / "config" / "settings.json", "w", encoding="utf-8"),
          ensure_ascii=False)
import bar_items, detect_log, materials_db, names_db, records  # noqa: E402

from PySide6.QtWidgets import QApplication        # noqa: E402
app = QApplication([])

import runner, qt_window                      # noqa: E402


class FakeDet:
    last_event = None

    def tick(self):
        time.sleep(0.01)

    def close(self):
        pass


runner.find_game_window = lambda: 12345
runner.make_detector = lambda region, settings, stats: FakeDet()
runner.prewarm_ocr = lambda: None
runner.apply_live_settings = lambda det, settings: None

w = qt_window.MainWindow()
w.show()
for _ in range(6):
    app.processEvents()
st = w.state


def nrec():
    try:
        r = records.load_sessions()
        return len(r) if hasattr(r, "__len__") else -1
    except Exception:
        return -1


print("  ---------- A. 暂停中按热键 = 继续，不重开一段 ----------")
st.start()
for _ in range(4):
    app.processEvents()
time.sleep(0.3)
sess0 = st._sess_start_ts
snap0 = st._sess_snapshot
st.pause()
for _ in range(4):
    app.processEvents()
st.toggle()                       # ← 相当于按 F9
for _ in range(4):
    app.processEvents()
print("      toggle 后 monitoring=%s paused=%s" % (st.monitoring, st.paused))
print("      会话未被重置 = %s   （期望 True）"
      % (st._sess_start_ts == sess0 and st._sess_snapshot == snap0))
print("      ↑ 旧代码这里会是 False（start() 重开了新的一段）")

print()
print("  ---------- B. 托盘菜单在暂停中的状态 ----------")
st.pause()
for _ in range(4):
    app.processEvents()
tr = getattr(w, "tray", None)
if tr is None:
    print("      （没拿到托盘对象，跳过）")
else:
    print("      暂停中  act_start 可点 = %s （期望 False）"
          % tr.act_start.isEnabled())
    print("      暂停中  act_stop  可点 = %s （期望 True）"
          % tr.act_stop.isEnabled())

print()
print("  ---------- C. 暂停中停止 → 必须写收益记录 ----------")
before = nrec()
# 把「本段已持续」改成 10 秒前 —— 否则会被 _record_session 的
# 「不足 5 秒且什么都没识别到就不记」保护挡掉（那是正确行为）
st._sess_start_ts = time.time() - 10
st.stats.mora += 1234        # 假装这次识别到了摩拉
st.stop()                          # ← 相当于关程序前的收尾
for _ in range(4):
    app.processEvents()
after = nrec()
print("      收益记录条数 %s → %s" % (before, after))
print("      写进去了 = %s （期望 True）" % (after > before))
print("      ↑ 旧代码 stop() 在暂停态直接 return，这条记录不会写")

shutil.rmtree(TMP, ignore_errors=True)
print("\n  ✅ 跑完，没有崩溃")
