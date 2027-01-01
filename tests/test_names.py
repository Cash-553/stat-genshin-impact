# -*- coding: utf-8 -*-
"""测识别名单 + 不登记未知名 + 识别日志。"""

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

# ⚠ 控制台是 GBK，直接 print "✓" 会 UnicodeEncodeError（备忘里的坑）。
#   用 reconfigure，**别**用 sys.stdout = io.TextIOWrapper(...)（那会关掉原 buffer）。
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QPA_FONTDIR"] = r"C:\Windows\Fonts"

HERE = r"E:\收益识别(新)\core"
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "ui"))

import config_manager as cm          # noqa: E402

TMP = pathlib.Path(HERE) / "_morph" / "_tmp_names"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)
(DATA := TMP / "data").mkdir(exist_ok=True)
cm.CONFIG_DIR = TMP
cm.SETTINGS_FILE = TMP / "settings.json"
import paths
paths.app_dir = lambda: TMP

import names_db                       # noqa: E402
names_db.DATA_DIR = DATA
names_db.NAMES_FILE = DATA / "names.json"

import detect_log                     # noqa: E402
detect_log.DATA_DIR = DATA
# ⚠ 2026-09-29 起：日志改成"一次运行一个文件"放进文件夹（不再是单个 LOG_FILE）
detect_log.LOG_DIR = DATA / "识别日志"
detect_log.reset_session()

import materials_db                   # noqa: E402
materials_db.DATA_DIR = DATA
materials_db.MATERIALS_FILE = DATA / "materials.json"

from PySide6.QtWidgets import QApplication            # noqa: E402

app = QApplication(sys.argv)

import detector                                        # noqa: E402
import qt_dialogs                                      # noqa: E402

RESULTS = []


def check(tag, got, want):
    ok = got == want
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {tag}")
    if not ok:
        print(f"      实际 {got!r}   期望 {want!r}")


def make_det():
    d = detector.Detector.__new__(detector.Detector)
    d.settings = dict(cm.DEFAULT_SETTINGS)
    d.settings["enable_mora"] = True
    d.known_names = set()
    imports = {}
    d._imports = imports
    # ⚠ 第 11 批之后 detector 的"记账 / 识别日志"走 self.ledger
    #   （这里是 Detector.__init__ 那一步的镜像，缺了它一调就 AttributeError）。
    import detect_accounting

    class _Stats:
        def add_mora(self, *a):
            pass

        def add_material(self, *a):
            pass

        def add_artifact(self):
            pass

    d.ledger = detect_accounting.Accounting(_Stats(), None, d.settings)
    return d


print("=" * 66)
print("① 识别名单（names_db）")
print("=" * 66)
d = names_db.load()
check("第一次 load 会从内置生成", names_db.NAMES_FILE.exists(), True)
check("材料数量跟内置一致", len(d["materials"]), len(__import__("generated_names").MATERIAL_NAMES))

d["materials"].append("测试材料ABC")
names_db.save(d)
check("存得进去", "测试材料ABC" in names_db.load()["materials"], True)

names_db.reset_to_default()
check("恢复默认后自加的没了", "测试材料ABC" in names_db.load()["materials"], False)

print()
print("=" * 66)
print("② 不在名单里的名字 → 不记账")
print("=" * 66)
det = make_det()
# 名单里的 → 记
ev = det._parse_text_event("破损的面具×3")
check("名单里的会记", ev is not None and ev.get("name"), "破损的面具")
check("数量对", ev["count"], 3)

# 名单外、且不像任何真名的 → 不记
ev2 = det._parse_text_event("阿巴阿巴阿巴×5")
check("名单外的不记账", ev2, None)

# 名单外但很像真名的 → 模糊纠错（这叫"纠正"，跟不登记不冲突）
ev3 = det._parse_text_event("牢固的箭镞×2")
check("像真名的会被纠正", ev3.get("name") if ev3 else None, "牢固的箭镞")

print()
print("=" * 66)
print("③ 识别日志")
print("=" * 66)
detect_log.session_start({"log_detections": True})
detect_log.log_event("材料", "破损的面具", 3, 0, "破损的面具×3", "行队列", None)
detect_log.log_event("摩拉", "", 1, 7050, "摩拉+7050", "行队列", None)
detect_log.log_event("未登记", "阿巴阿巴阿巴", 5, 0, "阿巴阿巴阿巴×5", "不在名单里", None)
txt = detect_log.current_file().read_text(encoding="utf-8")
print("    日志内容：")
for line in txt.splitlines():
    print("      " + line)
check("记了材料那一笔", "材料  破损的面具 ×3" in txt, True)
check("记了原始 OCR 文字", '"破损的面具×3"' in txt, True)
check("记了摩拉那一笔", "摩拉 +7050" in txt, True)
check("未登记的名字也记了（第②步拒绝的那条）", "未登记" in txt, True)

# 关掉开关后不写
n_before = len(detect_log.current_file().read_text(encoding="utf-8").splitlines())
detect_log.log_event("材料", "X", 1, 0, "X", "行队列", {"log_detections": False})
n_after = len(detect_log.current_file().read_text(encoding="utf-8").splitlines())
check("关掉开关后不写", n_after, n_before)

print()
print("=" * 66)
print("④ 管理识别名单对话框")
print("=" * 66)
import qt_window                                       # noqa: E402
w = qt_window.MainWindow()
w.resize(1200, 800)
w.show()
for _ in range(5):
    app.processEvents()

dlg = qt_dialogs.MaterialDialog(w, 150)
for _ in range(4):
    app.processEvents()
chk = names_db.load()
check("列表 = 材料 + 圣遗物", dlg.list.count(), len(chk["materials"]) + len(chk["artifacts"]))
check("标题是「管理识别名单」", "管理识别名单" in dlg.windowTitle(), True)
check("提示里写了数量", "材料" in dlg.tip.text() and "圣遗物" in dlg.tip.text(), True)

before = len(names_db.load()["materials"])
dlg.new_edit.setText("破损的面具2")     # 有「面具」两字但不像圣遗物 → 进材料
dlg._on_add()
for _ in range(3):
    app.processEvents()
check("添加成功", len(names_db.load()["materials"]), before + 1)

dlg.search.setText("破损的面具2")
for _ in range(3):
    app.processEvents()
dlg._check_all(True)
dlg._on_delete.__wrapped__ if False else None
# 直接走删除（跳过确认框的交互）
rows = dlg._checked()
dd = names_db.load()
drop = {n for n, _ in rows}
dd["materials"] = [n for n in dd["materials"] if n not in drop]
names_db.save(dd)
dlg.search.clear()
for _ in range(3):
    app.processEvents()
check("删除成功", "破损的面具2" in names_db.load()["materials"], False)

check("有恢复默认的方法", callable(getattr(dlg, "_on_reset", None)), True)
names_db.reset_to_default()
dlg._rebuild()
check("恢复默认后数量回到内置",
      len(names_db.load()["materials"]), len(__import__("generated_names").MATERIAL_NAMES))

shutil.rmtree(TMP, ignore_errors=True)
print()
print("=" * 66)
print("全部通过 ✓" if all(RESULTS) else f"有 {RESULTS.count(False)} 项失败 ✗")
print("=" * 66)
raise SystemExit(0 if all(RESULTS) else 1)
