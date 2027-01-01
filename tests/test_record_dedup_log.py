# -*- coding: utf-8 -*-
"""两件小事的行为测试（2026-09-30）。

**① 同一条收益记录不会存两遍**
    起因：`app_state._record_session()` 判断"写进去没有"的办法是**回读数条数**，
    没涨就留着现场、下次再试。万一"其实写了、但回读没读到"（文件被占用 /
    杀毒软件拦一下 / 慢盘），就会重试 → 同一条挂机记录出现两遍。
    `sessions.add_session()` 现在按 `record_key` 认一下，已经在就不追加。

**② 报错日志长了就收，不再等 10 分钟**
    以前只有"每 600 秒检查一次、超过 4000 行才收"，实测连写 1200 条时
    文件已经 6000 行了还没被收。真出个每秒都触发的错，10 分钟能堆到
    上百 MB，用户点「一键收集问题信息」时读它就是等着卡。
    现在写完顺手看大小，超 1 MB 就砍到 512 KB（跟 detect_log 一个思路）。

跑法：python _morph\\test_record_dedup_log.py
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

RESULTS = []


def check(title, got, want, note=""):
    ok = (got == want)
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {title}")
    print(f"        实际 {got!r}")
    if not ok:
        print(f"        期望 {want!r}")
    if note:
        print(f"        备注 {note}")


import errlog                                       # noqa: E402
import sessions                                     # noqa: E402


def log_path():
    p = errlog._log_path()
    return p


def write_many(n, pad=0, clear_seen=True):
    """写 n 条报错（`errlog` 对同一位置有 30 秒去重，测试要自己绕开）

    `pad` 给每条加长一点，好把文件顶到上限以上（省得写几万条太慢）。
    """
    tail = "填充" * (pad // 2)
    for i in range(n):
        if clear_seen:
            errlog._seen.clear()
        try:
            raise ValueError("假装第 %d 个错误%s" % (i, tail))
        except Exception:
            errlog.log_exc("压力位置%d" % i)


def main():
    print("=" * 70)
    print("① 收益记录去重")
    print("=" * 70)

    sessions.save_sessions([])
    now = time.time()
    rec = sessions.make_record(now - 3600, now, 3600, 12000, 3, {"霜仙花": 4})

    print("\n---- 正常：新记录照旧能存 ----")
    sessions.add_session(rec)
    check("存进去了", len(sessions.load_sessions()), 1)

    print("\n---- 关键：同一条再存一次 → 不该变两条 ----")
    sessions.add_session(rec)                       # 就是"重试"那一下
    items = sessions.load_sessions()
    check("文件里还是 1 条", len(items), 1,
          note="修之前这里会是 2 条、数字一模一样")
    check("id 没变", items[0].get("id"), rec["id"])

    print("\n---- 不同的记录仍然各存各的（别把好的挡掉）----")
    rec2 = sessions.make_record(now - 60, now, 60, 500, 0, {})
    sessions.add_session(rec2)
    check("第二条进去了", len(sessions.load_sessions()), 2)
    rec3 = sessions.make_record(now - 30, now, 30, 700, 1, {"a": 1})
    sessions.add_session(rec3)
    check("第三条也进去了", len(sessions.load_sessions()), 3)

    print("\n---- 老记录（没有 id）也不该被重复追加 ----")
    sessions.save_sessions([])
    old = {"start": "2026-01-01 08:00:00", "end": "2026-01-01 20:00:00",
           "seconds": 43200, "mora": 999, "artifact": 0, "materials": {}}
    sessions.add_session(dict(old))
    sessions.add_session(dict(old))
    check("没有 id 的老记录也认得出是同一条",
          len(sessions.load_sessions()), 1)

    print()
    print("=" * 70)
    print("② 报错日志长了就收")
    print("=" * 70)

    p = log_path()
    try:
        if p and p.exists():
            p.unlink()
    except Exception:
        pass

    # ---- (a) 用"缩小版上限"跑，确认收的动作真的会发生 ----
    print("\n---- (a) 把上限临时缩小，确认收的动作真的会跑 ----")
    real_max, real_keep = errlog._MAX_BYTES, errlog._KEEP_BYTES
    errlog._MAX_BYTES, errlog._KEEP_BYTES = 100 * 1024, 50 * 1024
    try:
        write_many(600, pad=400)
        size = p.stat().st_size if p and p.exists() else 0
        print(f"  写了 600 条，文件 {size / 1024:.0f} KB（上限 100 KB）")
        check("文件被收到上限以内（不是放着不管）",
              size < 100 * 1024 * 1.5, True, note=f"size={size}")
        txt = p.read_text(encoding="utf-8", errors="replace") if p else ""
        check("收了之后**最近**的还在（不是把文件清空）",
              "压力位置599" in txt, True)
        check("留了一句说明，用户知道日志被收过",
              "更早的报错已自动清理" in txt, True)
        check("最老的确实被丢掉了", "压力位置0 " not in txt.split("自动清理")[-1],
              True, note="只看保留段")
    finally:
        errlog._MAX_BYTES, errlog._KEEP_BYTES = real_max, real_keep

    # ---- (b) 真实上限下，长时间刷错也不会失控（以前 6000 行还没被收）----
    print("\n---- (b) 真实上限（1 MB）下猛写一遍，看会不会失控 ----")
    try:
        if p.exists():
            p.unlink()
    except Exception:
        pass
    t0 = time.time()
    write_many(3000, pad=200)
    dt = time.time() - t0
    size = p.stat().st_size if p and p.exists() else 0
    print(f"  写了 3000 条，耗时 {dt:.1f}s，文件 {size / 1024:.0f} KB"
          f"（上限 {real_max / 1024:.0f} KB）")
    check("没超过上限", size <= real_max * 1.5, True, note=f"size={size}")
    check("写的时候没被日志拖慢（每条 < 5ms，收的动作不是每次写都干）",
          dt / 3000 < 0.005, True, note=f"平均 {dt / 3000 * 1000:.2f} ms/条")

    print("\n---- 收完还能继续正常写 ----")
    errlog._seen.clear()
    try:
        raise ValueError("收完之后新来的一条")
    except Exception:
        errlog.log_exc("收完之后")
    txt2 = p.read_text(encoding="utf-8", errors="replace") if p else ""
    check("新的一条写进去了", "收完之后" in txt2, True)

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
