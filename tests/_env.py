# -*- coding: utf-8 -*-
"""新版测试环境（公共小工具）。

    · 把 core / services / ui / updater 加进 sys.path
    · setup()   新建一个临时程序目录，并把 paths.app_dir() 打桩到它
                （这样所有 data/ config/ 都会写到临时目录，不碰真实文件）
    · fresh(*names) 重新 import 模块（模块在 import 时缓存了 app_dir）
    · check() / summary()  断言 + 汇总输出
"""
import importlib
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _sub in ("core", "services", "ui", "updater"):
    _p = str(ROOT / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

_TEMPS = []


def setup():
    """新建临时程序目录并把 paths.app_dir() 打桩到它；返回该目录"""
    import paths
    d = Path(tempfile.mkdtemp(prefix="statgi_new_"))
    _TEMPS.append(d)
    paths.app_dir = lambda: d
    return d


def fresh(*names):
    """重新 import 这些模块（重新读 app_dir）"""
    for n in names:
        sys.modules.pop(n, None)
    return [importlib.import_module(n) for n in names]


def cleanup():
    for d in _TEMPS:
        shutil.rmtree(d, ignore_errors=True)
    _TEMPS.clear()


def check(results, title, got, want, note=""):
    ok = (got == want)
    results.append(ok)
    print(f"  {'✓' if ok else '✗'} {title}")
    if not ok:
        print(f"      实际: {got!r}")
        print(f"      期望: {want!r}")
    if note:
        print(f"      备注: {note}")


def summary(name, results):
    ok = all(results)
    print()
    print("=" * 70)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: "
          f"{results.count(True)} / {len(results)} 条断言通过")
    print("=" * 70)
    return 0 if ok else 1
