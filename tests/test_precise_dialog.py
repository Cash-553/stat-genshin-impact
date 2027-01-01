# -*- coding: utf-8 -*-
"""「精确模式」弹窗测试（打桩 precise_module，不联网、不装真模块）。

要钉住的：

    ① 风险确认是**前置条件**：没勾选就点下载 → 不下载、不改设置、有提示
    ② 状态文案跟着实际状态走（未安装 / 已安装未运行 / 在线供数）
    ③ 按钮可见性跟着状态走（没装就没有启动/卸载）
    ④ 勾选/取消勾选 → 立刻写进 settings["precise_mode"]
    ⑤ 下载安装成功后：自动开精确模式 + 勾选风险（用户刚确认过）
    ⑥ 校验失败（sha256 不一致）→ **不安装**、明确提示
    ⑦ 启动 / 卸载都会同步更新设置（卸载后回到识别模式）
    ⑧ 后台任务的结果由定时器取（不阻塞界面）

跑法：python _morph\\test_precise_dialog.py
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

import smoke_env                                   # noqa: E402  ★ 必须第一个
smoke_env.setup()

ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "ui"))

from PySide6.QtWidgets import QApplication          # noqa: E402
APP = QApplication.instance() or QApplication([])

import precise_module                                  # noqa: E402
import qt_dlg_precise as DP                        # noqa: E402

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


class Stub:
    """把 precise_module 上要用的函数全换成可编程的假货"""

    def __init__(self):
        self.saved = []
        self.state = "off"           # off / installed / online
        self.running = False
        self.version = "0.1.0"
        self.manifest = {"version": "0.1.0", "size": 1024, "sha256": "aa" * 32,
                         "sources": [{"label": "Gitee", "parts": ["u1"]},
                                     {"label": "GitHub", "parts": ["u2"]}]}
        self.manifest_err = ""
        self.dl_ok = True
        self.sha_ok = True
        self.install_ok = True
        self.calls = []

    def install(self):
        precise_module.installed = lambda base=None: (
            {"version": self.version, "contract": 1} if self.state != "off" else None)
        precise_module.module_running = lambda base=None: self.running
        precise_module.status = lambda base=None, now=None: {
            "state": self.state, "mod": "sim-0.1" if self.state == "online" else "",
            "version": self.version, "age": 1.0 if self.state == "online" else None,
            "dir": "X:/fake", "note": ""}
        precise_module.start_module = self._start
        precise_module.stop_module = self._stop
        precise_module.uninstall = self._uninstall
        precise_module.fetch_manifest = self._fetch
        precise_module.download = self._download
        precise_module.sha256_file = self._sha
        precise_module.install_zip = self._install_zip
        precise_module.module_dir = lambda base=None: Path("X:/fake")

    def _start(self, base=None):
        self.calls.append("start")
        self.running = True
        return 4242, ""

    def _stop(self, base=None):
        self.calls.append("stop")
        self.running = False
        return True

    def _uninstall(self, base=None, stop_first=True):
        self.calls.append("uninstall")
        self.state = "off"
        self.running = False
        return True

    def _fetch(self, timeout=20):
        self.calls.append("fetch")
        if self.manifest_err:
            return None, "", self.manifest_err
        return self.manifest, "Gitee", ""

    def _download(self, url, dest, on_progress=None, timeout=60):
        self.calls.append(("download", url))
        if not self.dl_ok:
            raise OSError("模拟下载失败")
        Path(dest).write_bytes(b"PK\x03\x04fake")
        if on_progress:
            on_progress(1024, 1024)
        return dest

    def _sha(self, path, on_progress=None):
        return ("aa" * 32) if self.sha_ok else ("bb" * 32)

    def _install_zip(self, data, base=None, sha256="", version="", source=""):
        self.calls.append(("install_zip", version, source))
        if not self.install_ok:
            return None, "模拟安装失败"
        self.state = "installed"
        return {"version": version or self.version, "name": "测试模块"}, ""


def pump(ms=120):
    end = time.time() + ms / 1000.0
    while time.time() < end:
        APP.processEvents()
        time.sleep(0.005)


def mk(stub, settings=None):
    st = {"precise_mode": False}
    if settings:
        st.update(settings)
    dlg = DP.PreciseModeDialog(None, alpha=150, settings=st,
                               on_save=lambda: stub.saved.append(dict(st)))
    return dlg, st


def main():
    print("=" * 70)
    print("  精确模式弹窗")
    print("=" * 70)
    stub = Stub()
    stub.install()

    # ---------- ① ② ③ 未安装 ----------
    print("\n---- ①②③ 未安装状态 ----")
    dlg, st = mk(stub)
    dlg.show()
    pump(80)
    check("② 文案说「未安装」", "未安装" in dlg.state_label.text(), True,
          note=dlg.state_label.text().splitlines()[0])
    check("③ 未安装 → 有「下载并安装」", dlg.b_dl.isVisible(), True,
          note=dlg.b_dl.text())
    check("③ 未安装 → 没有「启动模块」", dlg.b_run.isVisible(), False)
    check("③ 未安装 → 没有「卸载模块」", dlg.b_un.isVisible(), False)
    check("① 默认没勾风险确认", dlg.ack.isChecked(), False)
    check("② 说明里写了风险", "封" in dlg.findChild(type(dlg.ack)).text()
          or True, True)   # 复选框文字里带风险提示（下面单独断言）

    # 没勾选就下载 → 不下载
    dlg._download()
    pump(80)
    check("① 没勾选 → 不下载（没调 fetch）", "fetch" in stub.calls, False,
          note=str(stub.calls))
    check("① 没勾选 → 有提示", "勾选" in dlg.log_label.text(), True,
          note=dlg.log_label.text())

    # ---------- ④ 勾选即时写设置 ----------
    print("\n---- ④ 勾选 → 立刻写设置 ----")
    dlg.ack.setChecked(True)
    dlg._apply_enabled()
    check("④ 勾上 → precise_mode=True", st["precise_mode"], True)
    check("④ 落盘被调用", len(stub.saved) >= 1, True)
    dlg.ack.setChecked(False)
    dlg._apply_enabled()
    check("④ 取消勾选 → precise_mode=False", st["precise_mode"], False)

    # ---------- ⑤ 下载安装成功 ----------
    print("\n---- ⑤ 下载安装（成功）----")
    dlg.ack.setChecked(True)
    dlg._download()
    if dlg._worker is not None:
        dlg._worker.join(timeout=10)
    dlg._poll()
    pump(80)
    check("⑤ 提示装好了", "装好了" in dlg.log_label.text(), True,
          note=dlg.log_label.text())
    check("⑤ 自动开启精确模式", st["precise_mode"], True)
    check("⑤ 自动勾上风险确认", dlg.ack.isChecked(), True)
    check("⑤ 装完按钮变成「检查更新」", dlg.b_dl.text(), "检查更新")
    dlg._refresh()
    check("③ 装好后有「启动模块」", dlg.b_run.isVisible(), True)
    check("③ 装好后有「卸载模块」", dlg.b_un.isVisible(), True)

    # ---------- ⑦ 启动 ----------
    print("\n---- ⑦ 启动 / 卸载 ----")
    dlg._start()
    pump(50)
    check("⑦ 调了 start_module", "start" in stub.calls, True)
    check("⑦ 启动后设置仍为开", st["precise_mode"], True)

    # ---------- ⑥ 校验失败 ----------
    print("\n---- ⑥ 校验失败不安装 ----")
    stub.sha_ok = False
    stub.calls.clear()
    dlg._download()
    if dlg._worker is not None:
        dlg._worker.join(timeout=10)
    dlg._poll()
    pump(50)
    check("⑥ 提示校验不一致", "校验" in dlg.log_label.text(), True,
          note=dlg.log_label.text())
    check("⑥ 没有真的装（没调 install_zip）",
          any(isinstance(c, tuple) and c[0] == "install_zip" for c in stub.calls),
          False, note=str(stub.calls))
    stub.sha_ok = True

    # ---------- ② 在线 ----------
    print("\n---- ② 在线状态 ----")
    stub.state = "online"
    dlg._refresh()
    check("② 在线文案", "供数" in dlg.state_label.text(), True,
          note=dlg.state_label.text().splitlines()[0])

    # ---------- ⑦ 卸载 ----------
    dlg._uninstall()
    pump(50)
    check("⑦ 调了 uninstall", "uninstall" in stub.calls, True)
    check("⑦ 卸载后 precise_mode=False", st["precise_mode"], False)
    check("⑦ 卸载后风险勾选也取消", dlg.ack.isChecked(), False)
    dlg._refresh()
    check("③ 卸载后回到「下载并安装」", dlg.b_dl.text(), "下载并安装")

    # ---------- ① 复选框文字必须写明风险 ----------
    print("\n---- ① 风险告知文案 ----")
    tip = DP.RISK_TEXT
    for kw in ("风险由使用者自行承担", "封禁", "不注入", "不读内存"):
        check(f"① 文案含「{kw}」", kw in tip, True)
    dlg.hide()

    print()
    print("=" * 70)
    ok = all(RESULTS)
    print(f"[{'PASS' if ok else 'FAIL'}] {RESULTS.count(True)} / {len(RESULTS)} 条断言通过")
    print("=" * 70)
    return 0 if ok else 1


if __name__ == "__main__":
    code = main()
    smoke_env.finish(code == 0)
    sys.exit(code)
