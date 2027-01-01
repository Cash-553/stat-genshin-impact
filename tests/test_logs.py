# -*- coding: utf-8 -*-
"""验证新的日志布局：统一进 data/日志/，按类型分文件夹、按天分文件。"""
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

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, r"E:\收益识别(新)\core")

TMP = pathlib.Path(tempfile.mkdtemp())
import paths                      # noqa: E402
paths.app_dir = lambda: TMP       # 重定向到临时目录

import errlog                     # noqa: E402

# 1) 异常
try:
    raise ValueError("这是模拟的识别异常")
except Exception:
    errlog.log_exc("识别循环")

# 2) 普通消息
errlog.log_msg("识别循环", "连续出错 21 次，已停止监测（最后一次：ValueError: boom）")

print()
print("  产生的文件结构：")
for p in sorted(TMP.rglob("*")):
    if p.is_file():
        rel = str(p.relative_to(TMP)).replace("\\", " / ")
        print(f"    {rel}   ({p.stat().st_size} B)")

print()
for p in sorted(TMP.rglob("*.log")):
    print(f"  --- {p.name} ---")
    for line in p.read_text(encoding="utf-8").splitlines():
        print("   ", line)

shutil.rmtree(TMP, ignore_errors=True)
