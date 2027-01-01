# -*- coding: utf-8 -*-
"""跑一遍 tests/ 下所有 test_*.py（+ 边界检查），汇总 PASS/FAIL。

跑法：
    python tests\\run_all.py
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TESTS = HERE


def main():
    files = sorted(TESTS.glob("test_*.py"))
    extra = [TESTS / "check_boundaries.py"]
    results = []
    for f in files + extra:
        print("\n" + "=" * 70)
        print("▶", f.name)
        print("=" * 70)
        r = subprocess.run([sys.executable, "-u", str(f)],
                           cwd=str(TESTS), capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        out = (r.stdout or "") + (r.stderr or "")
        print(out)
        ok = (r.returncode == 0)
        results.append((f.name, ok))
    print("\n" + "=" * 70)
    print("总结：")
    for name, ok in results:
        print(f"  {'✓ PASS' if ok else '✗ FAIL'}  {name}")
    bad = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(bad)} / {len(results)} 个测试文件通过")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
