# -*- coding: utf-8 -*-
"""下载界面（动画图标 + 公告/名言轮播 + 底部进度条）的测试。

要钉住的（用户 2026-10-04 的版式要求）：
    ① 下载动画在跑；看不见了要停（别白白重画）；下完变对勾
    ② 轮播在"更新公告"和"名言"之间交替，**每条各自有显示时长**
       （公告 5 秒、名言 5 秒）
    ③ 渐显渐淡：透明度 0 → 1 → 0
    ④ 公告太长要截断（否则会压到底部进度条 —— 真踩过）
    ⑤ **名言不显示"名言"这个标题**
    ⑥ **署名右对齐**、自动带「—— 」，而且在正文下面（空一行）
    ⑦ **进度条在底部**（在轮播下面），**速度信息在进度条右下**
    ⑧ 图标占弹窗宽度的 1/4 左右，窗口变大跟着变大
    ⑨ 「取消更新」点了要真取消

跑法：python _morph\\test_update_progress.py
"""
import sys
from pathlib import Path as _P
_ROOT = _P(__file__).resolve().parent.parent
for _d in ("core", "services", "ui", "tests"):
    _p = str(_ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import smoke_env                                   # noqa: E402
smoke_env.setup()

from PySide6.QtCore import QPoint, Qt              # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog   # noqa: E402
APP = QApplication.instance() or QApplication([])
RESULTS = []


def check(title, got, want, note=""):
    ok = (got == want)
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {title}")
    if not ok:
        print(f"        实际 {got!r}")
        print(f"        期望 {want!r}")
    if note:
        print(f"        备注 {note}")


def pump(ms=120):
    end = time.time() + ms / 1000.0
    while time.time() < end:
        APP.processEvents()
        time.sleep(0.005)


NOTES = ("· 修复跨天挂机记账\n· 识别更准（不再把「霓」认成「冕」）\n"
         "· 新增「每日收益」柱状图\n· 关闭窗口改成卡片式弹窗")


def main():
    print("=" * 70)
    print("  下载界面")
    print("=" * 70)

    import qt_update_progress as UP
    from qt_icon_data import ICONS
    ICONS_NAMES = set(ICONS)

    # ---------- ① 更新动画图标（自带图标在转）----------
    print("\n---- ① 更新动画 ----")
    ic = UP.SpinIcon(None, icon="rotate-ccw", size=96)
    ic.show()
    pump(80)
    a0 = ic.angle()
    pump(260)
    check("① 图标在转（角度变了）", ic.angle() != a0, True,
          note=f"{a0:.0f}° → {ic.angle():.0f}°")
    check("① 用的是**自带**图标", ic.icon_name() in ICONS_NAMES, True,
          note=ic.icon_name())
    check("① 定时器在跑", ic._timer.isActive(), True)
    ic.hide()
    pump(60)
    check("① 隐藏后停转（别白白重画）", ic._timer.isActive(), False)

    ic.set_done(True)
    check("① 下完变对勾", ic.is_done(), True)
    ic.show()
    pump(400)
    check("① 对勾的弹出动画走完了", ic._pop >= 1.0, True, note=f"{ic._pop:.2f}")
    ic.hide()

    # ---------- ④ 公告截断 ----------
    print("\n---- ④ 正文截断 ----")
    clipped = UP.FadeTicker.clip_text("第一行\n第二行\n第三行\n第四行\n第五行")
    check("④ 5 行截成 3 行 + 省略号", clipped.count("\n"), 2, note=repr(clipped))
    check("④ 结尾有省略号", clipped.rstrip().endswith("…"), True)

    # ---------- ②③⑤⑥ 轮播 ----------
    print("\n---- ②③⑤⑥ 轮播 / 无标题 / 署名 ----")
    tk = UP.FadeTicker(None)
    tk.HOLD_MS = 80
    tk.FADE_MS = 60
    tk.GAP_MS = 40
    tk.set_items([
        {"head": "更新公告", "body": "· 修复跨天记账\n· 识别更准", "hold": 80},
        {"head": "", "body": "欲速则不达。", "by": "《论语》", "hold": 80},
        {"head": "", "body": "瓜熟蒂落，水到渠成。", "by": "《增广贤文》",
         "hold": 80},
    ])
    tk.show()
    pump(80)
    check("② 有 3 条", tk.count(), 3)
    check("② 第一条是更新公告", tk.current()["head"], "更新公告")
    check("⑤ 公告有标题 → 显示", tk.head.isVisible(), True)

    pump(400)
    check("③ 渐显（透明度涨到 1）", tk.opacity() > 0.9, True,
          note=f"{tk.opacity():.2f}")

    seen = [tk.current()["head"] or "(名言)"]
    end = time.time() + 6.0
    while time.time() < end and len(seen) < 2:
        pump(120)
        tag = tk.current()["head"] or "(名言)"
        if tag != seen[-1]:
            seen.append(tag)
    check("② 会自动交替（公告 → 名言）", len(seen) >= 2, True, note=str(seen))

    # 找到名言那条来验证 ⑤⑥
    tk.stop()
    tk.set_items([{"head": "", "body": "欲速则不达。", "by": "《论语》",
                   "hold": 5000}], start=False)
    tk._idx = 0
    tk.next_item()
    tk.show()
    pump(60)
    check("⑤ 名言没有标题", tk.head.isVisible(), False,
          note=repr(tk.head.text()))
    check("⑥ 署名自动带「—— 」", tk.by.text(), "—— 《论语》")
    check("⑥ 署名右对齐",
          bool(tk.by.alignment() & Qt.AlignRight), True)
    # 署名在正文下面
    y_body = tk.body.mapTo(tk, QPoint(0, 0)).y()
    y_by = tk.by.mapTo(tk, QPoint(0, 0)).y()
    check("⑥ 署名在正文下方（空一行）", y_by > y_body + 20, True,
          note=f"正文 y={y_body} / 署名 y={y_by}")

    # 每条自带显示时长（机制测试：故意用不一样的数，证明是"每条各自的值"）
    tk.stop()
    tk.set_items([{"head": "更新公告", "body": "公告内容", "hold": 7000},
                  {"head": "", "body": "欲速则不达。", "by": "《论语》",
                   "hold": 3000}])
    check("★ 每条自带时长（公告 7 秒）", tk.current()["hold"], 7000)
    tk.next_item()
    check("★ 每条自带时长（名言 3 秒）", tk.current()["hold"], 3000)

    tk._fade_out()
    end = time.time() + 2.0
    while time.time() < end and tk.opacity() > 0.1:
        pump(60)
    check("③ 渐淡（透明度掉回 0 附近）", tk.opacity() < 0.15, True,
          note=f"{tk.opacity():.2f}")
    tk.stop()
    tk.hide()

    # ---------- ⑦⑧⑨ 整个弹窗 ----------
    print("\n---- ⑦⑧⑨ 弹窗版式 ----")
    dlg = UP.UpdateProgressDialog(None, alpha=150, ver="0.9.5",
                                  size=126504173, notes=NOTES)
    dlg.show()
    pump(120)
    check("⑦ 标题带版本号", dlg.title_label.text(), "正在更新到 0.9.5")
    check("⑦ 有更新动画图标", isinstance(dlg.icon, UP.SpinIcon), True)

    y_ticker = dlg.ticker.mapTo(dlg, QPoint(0, 0)).y()
    y_bar = dlg.bar.mapTo(dlg, QPoint(0, 0)).y()
    y_speed = dlg.speed.mapTo(dlg, QPoint(0, 0)).y()
    y_icon = dlg.icon.mapTo(dlg, QPoint(0, 0)).y()
    check("⑦ 进度条在轮播**下面**（底部）", y_bar > y_ticker, True,
          note=f"轮播 y={y_ticker} / 进度条 y={y_bar}")
    check("⑦ 速度在进度条**下面**", y_speed > y_bar, True,
          note=f"进度条 y={y_bar} / 速度 y={y_speed}")
    check("⑦ 速度右对齐",
          bool(dlg.speed.alignment() & Qt.AlignRight), True)
    check("⑦ 图标在文字左边", dlg.icon.mapTo(dlg, QPoint(0, 0)).x()
          < dlg.ticker.mapTo(dlg, QPoint(0, 0)).x(), True,
          note=f"图标 x={dlg.icon.mapTo(dlg, QPoint(0, 0)).x()} / "
               f"文字 x={dlg.ticker.mapTo(dlg, QPoint(0, 0)).x()}")
    check("⑦ 图标和文字在同一行（顶部区域）", abs(y_icon - y_ticker) < 40, True,
          note=f"图标 y={y_icon} / 文字 y={y_ticker}")

    # ⑧ 图标占宽度 1/4 左右，且随窗口变
    ratio = dlg.icon.width() / max(1, dlg.width())
    check("⑧ 图标约占弹窗宽度的 1/4（0.19~0.31）", 0.19 <= ratio <= 0.31, True,
          note=f"{dlg.icon.width()}px / {dlg.width()}px = {ratio:.0%}")
    before = dlg.icon.width()
    dlg.resize(560, dlg.height())
    pump(60)
    check("⑧ 窗口变宽后图标跟着变大", dlg.icon.width() > before, True,
          note=f"{before}px → {dlg.icon.width()}px")

    # 公告被截断
    check("④ 公告被截断（不会压到底部）",
          dlg.ticker.current()["body"].count("\n") <= 2, True,
          note=repr(dlg.ticker.current()["body"]))

    # ★ 弹窗里两类的显示时长（用户 2026-10-04 改的口径：公告、名言各 5 秒）
    check("★ 弹窗里公告 = 5 秒", dlg.ticker.current()["hold"], 5000)
    holds = {it["hold"] for it in dlg.ticker._items}
    check("★ 弹窗里名言也都是 5 秒", holds, {5000}, note=str(holds))

    # ⑦ 进度与速度
    for i in range(1, 9):
        dlg.set_progress(i * 5 * 1024 * 1024, 126504173)
        pump(40)
    txt = dlg.speed.text()
    check("⑦ 进度条动了", dlg.bar.value() > 0, True, note=f"{dlg.bar.value()}%")
    check("⑦ 速度那行有 MB/s / 百分比 / MB",
          ("MB/s" in txt and "%" in txt and "MB" in txt), True, note=txt)
    dlg.set_status("正在校验安装包…")
    check("⑦ 状态文字能覆盖速度行", dlg.speed.text(), "正在校验安装包…")

    # ⑨ 取消
    dlg._confirm.click()
    pump(80)
    check("⑨ 点「取消更新」= 拒绝（真取消）",
          dlg.result() == QDialog.Rejected, True)
    check("⑨ 取消后轮播停了", dlg.ticker._hold.isActive(), False)

    print()
    print("=" * 70)
    print(f"[{'PASS' if all(RESULTS) else 'FAIL'}] "
          f"{RESULTS.count(True)} / {len(RESULTS)} 条断言通过")
    print("=" * 70)
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    code = main()
    smoke_env.finish(code == 0)
    sys.exit(code)
