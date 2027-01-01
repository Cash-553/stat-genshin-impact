# -*- coding: utf-8 -*-
"""界面缩放（②部分）：`QT_SCALE_FACTOR` 真的会改变 Qt 的缩放吗？

⚠ 这个脚本**故意不 import Qt**：要起子进程对比"设/不设"两种情况，
  父进程里如果已经有 QApplication（或任何 Qt 对象），子进程那边容易僵住
  （踩过：父子都建 Qt → 子进程卡死，要手动 kill）。
  所以纯环境变量 + 子进程的活儿全放在这里，Qt 的东西放在 test_ui_scale.py。

跑法：python _morph\\test_ui_scale_env.py
"""
import json
import os
import sys
from pathlib import Path as _P
_ROOT = _P(__file__).resolve().parent.parent
for _d in ("core", "services", "ui", "tests"):
    _p = str(_ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from pathlib import Path

# 控制台是 GBK，直接 print "✓" 会 UnicodeEncodeError（备忘里的坑）
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import _noPipes                                    # noqa: E402

CHILD = HERE / "_probe_scale_child.py"
RESULTS = []


def check(title, got, want, note=""):
    ok = (got == want)
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {title}")
    print(f"        实际 {got}")
    if not ok:
        print(f"        期望 {want}")
    if note:
        print(f"        备注 {note}")


def child(scale=None):
    env = dict(os.environ)
    env.pop("QT_SCALE_FACTOR", None)
    if scale is not None:
        env["QT_SCALE_FACTOR"] = str(scale)
    rc, out = _noPipes.run_text_rc([sys.executable, str(CHILD)], env=env, timeout=120)
    for ln in (out or "").splitlines():
        if ln.strip().startswith("{"):
            try:
                return json.loads(ln.strip()), rc, out
            except Exception:
                pass
    return None, rc, out


def main():
    print("=" * 70)
    print("界面缩放：QT_SCALE_FACTOR 对 Qt 有没有用")
    print("=" * 70)

    a, rc1, out1 = child(None)
    check("子进程能跑（不设缩放）", a is not None, True,
          note=f"退出码 {rc1}　输出={out1!r}")
    b, rc2, out2 = child(1.25)
    check("子进程能跑（设 1.25）", b is not None, True,
          note=f"退出码 {rc2}　输出={out2!r}")

    if a and b:
        print(f"\n        （不设：DPR={a['dpr']}　设 1.25：DPR={b['dpr']}）")
        check("设了 1.25 之后 Qt 的缩放比例跟着变", b["dpr"] > a["dpr"], True)
        check("子进程读到了那个环境变量", b["env"], "1.25")
        check("不设的时候是 1.0", a["dpr"], 1.0)

    c, rc3, _o3 = child(1.1)
    if c:
        check("1.1 也一样生效", c["dpr"] > a["dpr"] if a else True, True,
              note=f"DPR={c['dpr']}")

    print()
    print("=" * 70)
    print(f"[{'PASS' if all(RESULTS) else 'FAIL'}] "
          f"{RESULTS.count(True)} / {len(RESULTS)} 条断言通过")
    print("=" * 70)
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
