# -*- coding: utf-8 -*-
"""精确模式（外部数据源模块）接收侧测试。

要钉住的（用户 2026-10-04 定的口径）：

    ① 契约校验：版本不认 / 名字空 / 数量离谱 → 丢掉并计数，不能污染统计
    ② 尾随读取：读一次就够（不重复记账）；半行等下一轮；文件被截断从头来
    ③ 心跳：新鲜=在线；过期=掉线；**没心跳但事件在来也算在线**
       （不然 OCR 会和模块同时记账 → 一笔记两遍）
    ④ 规则复用：模块事件走**和 OCR 同一条**名单/纠错/黑白名单链路；
       摩拉**不套"单次读数上限"**（那是防 OCR 误读的）；不在名单里的只记日志
    ⑤ 暂停：模块在线 → `det.tick()` 一次都不调（OCR 真停了）+ 事件被喂进去；
       掉线 → 自动恢复 OCR
    ⑥ 安装：路径穿越条目要挡住；契约版本不符要拒绝；卸载要删干净

跑法：python _morph\\test_module_ingest.py
"""
import io
import json
import os
import queue
import shutil
import sys
from pathlib import Path as _P
_ROOT = _P(__file__).resolve().parent.parent
for _d in ("core", "services", "ui", "tests"):
    _p = str(_ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import tempfile
import threading
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import smoke_env                                   # noqa: E402  ★ 必须第一个
smoke_env.setup()

ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "ui"))

import precise_module                                  # noqa: E402
import runner                                 # noqa: E402
import detector                                    # noqa: E402
import detect_accounting                           # noqa: E402
import config_manager                              # noqa: E402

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


class FakeStats:
    def __init__(self):
        self.calls = []

    def add_mora(self, amount):
        self.calls.append(("mora", amount))

    def add_material(self, name, count, category):
        self.calls.append(("material", name, count))

    def add_artifact(self):
        self.calls.append(("artifact",))

    def total(self, kind=None):
        if kind is None:
            return len(self.calls)
        return sum(1 for c in self.calls if c[0] == kind)


class FakeLog:
    def __init__(self):
        self.calls = []

    def log_event(self, *a):
        self.calls.append(a)


def fake_detect_log():
    import types
    mod = types.ModuleType("detect_log")
    fake = FakeLog()
    mod.log_event = fake.log_event
    sys.modules["detect_log"] = mod
    return fake


def make_det(settings=None):
    """造一个"够 apply_external 用"的真 Detector（不跑 __init__：那会加载模型）"""
    s = dict(config_manager.DEFAULT_SETTINGS)
    s.update(settings or {})
    d = detector.Detector.__new__(detector.Detector)
    d.settings = s
    d.stats = FakeStats()
    d.ledger = detect_accounting.Accounting(d.stats, None, s)
    d.last_event = None
    d._dbg = lambda *a, **k: False
    d._log = lambda *a, **k: None
    try:
        d.known_names = set()
    except Exception:
        pass
    return d


def tmp_base():
    return Path(tempfile.mkdtemp(prefix="statgi_mod_"))


# ================================================================ ① 契约
def t_contract():
    print("\n---- ① 契约校验 ----")
    ev, why = precise_module.parse_event({"v": 1, "name": "霓裳花", "count": 2})
    check("① 正常材料事件", (ev["name"], ev["count"], ev["kind"]), ("霓裳花", 2, "material"))
    check("① 缺 t 也能收（时间兜底）", ev["t"], None)

    ev, why = precise_module.parse_event({"v": 1, "t": 1759570000123, "name": "摩拉",
                                      "count": 400, "kind": "mora"})
    check("① 摩拉事件", (ev["kind"], ev["count"]), ("mora", 400))
    check("① 毫秒时间戳转成秒", ev["t"] is not None and ev["t"] < 1e11, True,
          note=str(ev["t"]))
    check("① 摩拉没名字也给个名字", ev["name"], "摩拉")

    ev, why = precise_module.parse_event({"v": 99, "name": "霓裳花", "count": 1})
    check("① 契约版本不认 → 拒绝", ev, None, note=why)
    ev, why = precise_module.parse_event({"v": 1, "name": "", "count": 1})
    check("① 名字空 → 拒绝", ev, None, note=why)
    ev, why = precise_module.parse_event({"v": 1, "name": "霓裳花", "count": 0})
    check("① 数量 0 → 拒绝", ev, None, note=why)
    ev, why = precise_module.parse_event({"v": 1, "name": "霓裳花", "count": 999999})
    check("① 数量离谱 → 拒绝", ev, None, note=why)
    ev, why = precise_module.parse_event({"v": 1, "name": "霓裳花", "count": "abc"})
    check("① 数量不是数字 → 拒绝", ev, None, note=why)
    ev, why = precise_module.parse_event("我不是对象")
    check("① 不是对象 → 拒绝", ev, None, note=why)


# ================================================================ ② 尾随
def t_tail():
    print("\n---- ② 尾随读取 ----")
    base = tmp_base()
    try:
        src = precise_module.EventSource(base, start_at_end=False)
        p = precise_module.events_path(base)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"v": 1, "name": "霓裳花", "count": 1}) + "\n"
                     + json.dumps({"v": 1, "name": "甜甜花", "count": 3}) + "\n",
                     encoding="utf-8")
        evs, _ = src.read_new()
        check("② 一次读到两笔", [e["name"] for e in evs], ["霓裳花", "甜甜花"])
        evs2, _ = src.read_new()
        check("② 再读一次不重复（偏移生效）", evs2, [])

        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps({"v": 1, "name": "落落莓", "count": 2}) + "\n")
        evs3, _ = src.read_new()
        check("② 追加的能读到", [e["name"] for e in evs3], ["落落莓"])

        # 半行：模块正写到一半
        with open(p, "a", encoding="utf-8") as f:
            f.write('{"v": 1, "name": "薄荷", "cou')
        evs4, _ = src.read_new()
        check("② 半行不当成一笔", evs4, [])
        with open(p, "a", encoding="utf-8") as f:
            f.write('nt": 5}\n')
        evs5, _ = src.read_new()
        check("② 半行补全后能读到", [e["name"] for e in evs5], ["薄荷"])

        # 坏行 + 超长行：跳过但计数，不炸
        with open(p, "a", encoding="utf-8") as f:
            f.write("这不是 json\n")
            f.write("x" * 5000 + "\n")
            f.write(json.dumps({"v": 1, "name": "禽肉", "count": 1}) + "\n")
        evs6, _ = src.read_new()
        check("② 坏行/超长行跳过，好行照收", [e["name"] for e in evs6], ["禽肉"])
        check("② 坏行计数", src.stats["bad"] >= 1, True, note=str(src.stats))
        check("② 超长行计数", src.stats["skip"] >= 1, True, note=str(src.stats))

        # 截断：文件被模块重建（变短）
        p.write_text(json.dumps({"v": 1, "name": "树莓", "count": 1}) + "\n",
                     encoding="utf-8")
        evs7, _ = src.read_new()
        check("② 文件被截断 → 从头读", [e["name"] for e in evs7], ["树莓"])

        # 启动时从末尾开始：老事件不补记
        src2 = precise_module.EventSource(base, start_at_end=True)
        evs8, _ = src2.read_new()
        check("② 开机不补记旧事件", evs8, [])
    finally:
        shutil.rmtree(base, ignore_errors=True)


# ================================================================ ③ 心跳
def t_heartbeat():
    print("\n---- ③ 心跳与在线判定 ----")
    base = tmp_base()
    old_timeout = precise_module.HEARTBEAT_TIMEOUT
    precise_module.HEARTBEAT_TIMEOUT = 1.0
    try:
        src = precise_module.EventSource(base, start_at_end=False)
        st = src.state()
        check("③ 没装模块 → off", st["state"], "off")

        # 装一个（直接写安装记录，跳过下载）
        d = precise_module.module_dir(base)
        d.mkdir(parents=True, exist_ok=True)
        precise_module.install_record_path(base).write_text(
            json.dumps({"version": "0.1.0", "contract": 1}), encoding="utf-8")
        check("③ 装了但没运行 → installed", src.state()["state"], "installed")

        precise_module.ensure_import_dir(base)
        precise_module.status_path(base).write_text(
            json.dumps({"v": 1, "mod": "harvest-0.1",
                        "alive_at": int(time.time() * 1000)}), encoding="utf-8")
        check("③ 心跳新鲜 → online", src.state()["state"], "online")
        check("③ online() = True", src.online(), True)

        # 心跳过期
        precise_module.status_path(base).write_text(
            json.dumps({"v": 1, "mod": "harvest-0.1",
                        "alive_at": int((time.time() - 5) * 1000)}),
            encoding="utf-8")
        check("③ 心跳过期 → stale", src.state()["state"], "stale")
        check("③ online() = False", src.online(), False)

        # 没心跳，但事件在来 → 也算在线（防双记）
        src.last_event_at = time.time()
        check("③ 只喂事件不写心跳 → 仍算在线", src.online(), True)

        # 关掉开关 → 一律 off
        src.enabled = False
        check("③ 设置里没开 → off", src.state()["state"], "off")
        check("③ 设置里没开 → online()=False", src.online(), False)
    finally:
        precise_module.HEARTBEAT_TIMEOUT = old_timeout
        shutil.rmtree(base, ignore_errors=True)


# ================================================================ ④ 规则复用
def t_rules():
    print("\n---- ④ 走和 OCR 同一条规则链 ----")
    mat = sorted(detector.MATERIAL_NAME_SET)[0]
    art = sorted(detector.ARTIFACT_NAME_SET)[0]
    print(f"      （用名单里的真名字：材料「{mat}」/ 圣遗物「{art}」）")

    log = fake_detect_log()

    d = make_det({"mora_max_amount": 100})
    ok = d.apply_external(mat, 3, "material")
    check("④ 名单里的材料 → 记账", (ok, d.stats.calls[-1]), (True, ("material", mat, 3)))

    # ⚠ 名字必须全中文：`_parse_text_event` 的正则只认汉字/「」，带字母的名字
    #   连"未登记"那一步都走不到（这条踩过一次）
    ghost = "根本不存在"
    ok = d.apply_external(ghost, 1, "material")
    check("④ 不在名单里 → 不记账", (ok, d.stats.total()), (False, 1))
    check("④ 不在名单里 → 进「未登记」表", ghost in d.ledger._rejected, True,
          note=str(list(d.ledger._rejected)))

    # 摩拉：模块给的是准数，**不该**被 OCR 的"单次读数上限"拦掉
    ok = d.apply_external("摩拉", 5000, "mora")
    check("④ 摩拉超过 OCR 上限仍然记账（准数不该被拦）",
          (ok, d.stats.calls[-1]), (True, ("mora", 5000)))

    # 关掉摩拉开关 → 不记
    d2 = make_det({"enable_mora": False})
    ok = d2.apply_external("摩拉", 100, "mora")
    check("④ enable_mora 关了 → 不记", (ok, d2.stats.total()), (False, 0))

    # 狗粮 ×3 → 记 3 笔（应用里一次 +1）
    d3 = make_det()
    ok = d3.apply_external(art, 3, "artifact")
    check("④ 狗粮数量 3 → 记 3 笔",
          (ok, d3.stats.total("artifact")), (True, 3))

    # 名单纠错照旧生效：把材料名改一个字，应该被纠正后记账
    if len(mat) >= 2:
        wrong = mat[:-1] + ("龙" if mat[-1] != "龙" else "花")
        d4 = make_det()
        ok = d4.apply_external(wrong, 1, "material")
        corrected = ok and d4.stats.calls and d4.stats.calls[-1][1] == mat
        check("④ 名字错一个字 → 按名单纠正后记账", corrected, True,
              note=f"{wrong} → {d4.stats.calls[-1] if d4.stats.calls else '没记'}")

    # 识别日志里的来源要写「精确模式」
    # ⚠ `log_event(kind, name, count, amount, raw, reason, settings)` ——
    #   来源在 **args[5]**，最后一个参数是 settings（断言取错下标过一次）
    check("④ 日志来源写「精确模式」",
          any("精确模式" in str(x)
              for c in log.calls for x in c[:6]), True,
          note=f"{len(log.calls)} 条日志")


# ================================================================ ⑤ 暂停/恢复
class FakeDet:
    """只当"识别循环"的靶子：记 tick 次数、收 apply_external 的调用。"""

    def __init__(self):
        self.ticks = 0
        self.applied = []
        self.last_event = None
        self._grab_miss = 0
        self.closed = False

    def tick(self):
        self.ticks += 1
        time.sleep(0.01)

    def apply_external(self, name, count=1, kind="", source="精确模式"):
        self.applied.append((name, count, kind, source))
        self.last_event = (time.time(), f"{name} ×{count}")
        return True

    def close(self):
        self.closed = True


def t_pause_resume():
    print("\n---- ⑤ 模块在线 → OCR 停；掉线 → 自动恢复 ----")
    base = tmp_base()
    old_hb, old_poll = precise_module.HEARTBEAT_TIMEOUT, precise_module.POLL_SECONDS
    precise_module.HEARTBEAT_TIMEOUT = 1.0
    precise_module.POLL_SECONDS = 0.05
    try:
        precise_module.ensure_import_dir(base)
        # 心跳 + 一笔事件
        precise_module.status_path(base).write_text(
            json.dumps({"v": 1, "mod": "sim", "alive_at": int(time.time() * 1000)}),
            encoding="utf-8")
        with open(precise_module.events_path(base), "a", encoding="utf-8") as f:
            f.write(json.dumps({"v": 1, "name": "霓裳花", "count": 2}) + "\n")

        src = precise_module.EventSource(base, start_at_end=False, enabled=True)
        det = FakeDet()
        out = queue.Queue()
        stop_ev = threading.Event()

        th = threading.Thread(
            target=runner.run_detector,
            args=(det, stop_ev, {"tick_interval": 30, "precise_mode": True}, out),
            kwargs={"event_source": src}, daemon=True)
        th.start()

        # 阶段一：模块在线 —— OCR 应该一次都不 tick，事件被喂进去
        time.sleep(0.6)
        ticks_online = det.ticks
        check("⑤ 模块在线时 tick() 没被调用（OCR 真停了）", ticks_online, 0,
              note=f"tick={ticks_online}")
        check("⑤ 模块事件被喂进去", [a[0] for a in det.applied], ["霓裳花"])
        check("⑤ 事件来源标记为「精确模式」",
              det.applied[0][3] if det.applied else "", "精确模式")

        # 阶段二：心跳过期（把 alive_at 改老）→ 应该恢复 OCR
        precise_module.status_path(base).write_text(
            json.dumps({"v": 1, "mod": "sim",
                        "alive_at": int((time.time() - 60) * 1000)}),
            encoding="utf-8")
        # 事件时间也拉老，走"心跳+事件"两条判据都过期
        src.last_event_at = time.time() - 60
        time.sleep(0.8)
        check("⑤ 掉线后自动恢复 OCR（tick 又跑了）", det.ticks > 0, True,
              note=f"tick={det.ticks}")

        # 队列里应该有状态提示
        msgs = []
        while not out.empty():
            msgs.append(out.get())
        kinds = [m[0] for m in msgs]
        check("⑤ 上报了事件", "event" in kinds, True, note=str(kinds[:6]))
        check("⑤ 接管/回退都往界面报了状态",
              sum(1 for m in msgs if m[0] == "status") >= 2, True,
              note=str([m[1] for m in msgs if m[0] == "status"]))

        stop_ev.set()
        th.join(timeout=5)
        check("⑤ 停了之后 close() 被调用", det.closed, True)
    finally:
        precise_module.HEARTBEAT_TIMEOUT, precise_module.POLL_SECONDS = old_hb, old_poll
        shutil.rmtree(base, ignore_errors=True)


# ================================================================ ⑥ 安装/卸载
def t_install():
    print("\n---- ⑥ 安装 / 卸载 ----")
    base = tmp_base()
    try:
        def mkzip(entries):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                for name, data in entries.items():
                    z.writestr(name, data)
            return buf.getvalue()

        mj = json.dumps({"v": 1, "contract": 1, "version": "0.1.0",
                         "name": "测试模块", "launch": "run.exe"})

        # 正常包
        data = mkzip({"module.json": mj, "run.exe": b"MZ", "inner/readme.txt": "hi"})
        rec, why = precise_module.install_zip(data, base=base, sha256="abc", source="test")
        check("⑥ 正常包安装成功", bool(rec), True, note=why)
        check("⑥ 版本读到了", (rec or {}).get("version"), "0.1.0")
        check("⑥ 装到 modules/精确模式", precise_module.module_dir(base).is_dir(), True)
        check("⑥ 安装记录能读回", (precise_module.installed(base) or {}).get("version"),
              "0.1.0")
        check("⑥ 启动目标 = run.exe",
              str(precise_module.launcher(base) or "").endswith("run.exe"), True)

        # 路径穿越：不能让它往上一级写
        evil = mkzip({"module.json": mj, "../evil.txt": "boom"})
        rec2, why2 = precise_module.install_zip(evil, base=base)
        check("⑥ 路径穿越条目被挡住（上级目录没被写）",
              (base.parent / "evil.txt").exists(), False,
              note=f"install 返回 {bool(rec2)} / {why2}")

        # 契约版本不符
        bad = mkzip({"module.json": json.dumps({"v": 1, "contract": 99,
                                                "version": "9"})})
        rec3, why3 = precise_module.install_zip(bad, base=base)
        check("⑥ 契约版本不符 → 拒绝", (rec3, why3 != ""), (None, True), note=why3)

        # 没有 module.json
        nomj = mkzip({"run.exe": b"MZ"})
        rec4, why4 = precise_module.install_zip(nomj, base=base)
        check("⑥ 没有 module.json → 拒绝", rec4, None, note=why4)

        # 坏包
        rec5, why5 = precise_module.install_zip(b"not a zip", base=base)
        check("⑥ 坏包 → 拒绝而不是抛异常", rec5, None, note=why5)

        # 卸载
        check("⑥ 卸载成功", precise_module.uninstall(base), True)
        check("⑥ 卸载后目录没了", precise_module.module_dir(base).exists(), False)
        check("⑥ 卸载后 installed() = None", precise_module.installed(base), None)
    finally:
        shutil.rmtree(base, ignore_errors=True)


def main():
    print("=" * 70)
    print("  精确模式（外部数据源模块）接收侧")
    print("=" * 70)
    t_contract()
    t_tail()
    t_heartbeat()
    t_rules()
    t_pause_resume()
    t_install()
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
