# -*- coding: utf-8 -*-
"""core/detect_log.py 全量测试（照搬旧版的 7 组断言）：

    ① 每次 session_start 开一个新文件
    ② log_event 写进当前文件、格式对
    ③ 文件夹超过 20MB → 从最老的删
    ④ 正在写的那个文件永远不删
    ⑤ 单个文件自己超过 20MB → 原地瘦身
    ⑥ log_detections=False 一个字都不写
    ⑦ session_end 写关闭行
"""
import os
import sys
import time

import _env
from _env import check, summary


def main():
    rs = []
    tmp = _env.setup()
    detect_log = _env.fresh("detect_log")[0]
    LOG_DIR = tmp / "data" / "日志" / "识别"

    def files():
        return sorted(LOG_DIR.glob("*.log"), key=lambda p: p.name)

    def reset():
        detect_log.LOG_DIR = LOG_DIR
        detect_log.reset_session()
        if LOG_DIR.exists():
            for f in LOG_DIR.glob("*.log"):
                f.unlink()
        LOG_DIR.mkdir(parents=True, exist_ok=True)

    def make_fake(name, mb, age=0.0):
        p = LOG_DIR / name
        p.write_bytes(b"x" * int(mb * 1024 * 1024))
        if age:
            t = time.time() - age
            os.utime(p, (t, t))
        return p

    # ---------- ① 每次启动开新文件 ----------
    reset()
    p1 = detect_log.session_start({"log_detections": True})
    check(rs, "启动后有当前文件", p1 is not None and p1.exists(), True)
    check(rs, "文件名带时间", p1.name.startswith("识别日志_") and p1.suffix == ".log", True)
    t1 = p1.read_text(encoding="utf-8")
    check(rs, "抬头写了启动", "启动 StatGI" in t1, True)
    check(rs, "抬头写了识别名单", "识别名单：" in t1, True)

    detect_log.session_end({"log_detections": True})
    check(rs, "关闭行落在同一个文件", "关闭 StatGI" in p1.read_text(encoding="utf-8"), True)

    detect_log.reset_session()
    p2 = detect_log.session_start({"log_detections": True})
    check(rs, "第二次启动 → 新文件", p2 != p1, True)
    check(rs, "一共两个文件", len(files()), 2)

    # ---------- ② log_event 格式 ----------
    reset()
    p = detect_log.session_start({"log_detections": True})
    detect_log.log_event("材料", "破损的面具", 3, 0, "破损的面具×3", "行队列")
    detect_log.log_event("摩拉", "", 1, 7050, "摩拉+7050", "行队列")
    detect_log.log_event("未登记", "阿巴阿巴", 5, 0, "阿巴阿巴×5", "不在名单里")
    txt = p.read_text(encoding="utf-8")
    check(rs, "材料行在", "材料  破损的面具 ×3" in txt, True)
    check(rs, "摩拉行在", "摩拉  摩拉 +7050" in txt, True)
    check(rs, "未登记行在", "未登记  阿巴阿巴 ×5" in txt, True)
    check(rs, "原始 OCR 原文记了", '"破损的面具×3"' in txt, True)
    check(rs, "来源列记了", "行队列" in txt, True)
    check(rs, "没写到别的文件", len(files()), 1)

    # ---------- ⑥ 开关关了不写 ----------
    n0 = len(p.read_text(encoding="utf-8").splitlines())
    detect_log.log_event("材料", "X", 1, 0, "X", "行队列", {"log_detections": False})
    check(rs, "关掉后行数不变", len(p.read_text(encoding="utf-8").splitlines()), n0)

    # ---------- ③ 文件夹超 20MB → 删最老的 ----------
    reset()
    cur = detect_log.session_start({"log_detections": True})
    make_fake("识别日志_20260101_000000.log", 6, age=300)
    make_fake("识别日志_20260102_000000.log", 6, age=200)
    make_fake("识别日志_20260103_000000.log", 6, age=100)
    make_fake("识别日志_20260104_000000.log", 6, age=50)
    before = len(files())
    removed = detect_log.prune()
    after = files()
    check(rs, "确实删了东西", removed > 0, True)
    check(rs, "总数变少了", len(after) < before, True)
    check(rs, "最老的被删了", (LOG_DIR / "识别日志_20260101_000000.log").exists(), False)
    total_mb = sum(x.stat().st_size for x in after) / 1024 / 1024
    check(rs, "删到 16MB 以下", total_mb <= 16.5, True, note=f"现在 {total_mb:.1f} MB")

    # ---------- ④ 当前文件永远不删 ----------
    check(rs, "当前文件还在", cur.exists(), True)
    reset()
    cur2 = detect_log.session_start({"log_detections": True})
    with open(cur2, "a", encoding="utf-8") as f:
        f.write("y" * (21 * 1024 * 1024))
    check(rs, "不删当前文件", detect_log.prune(), 0)
    check(rs, "当前文件还在（极端情况）", cur2.exists(), True)

    # ---------- ⑤ 单文件超 20MB 原地瘦身 ----------
    reset()
    cur3 = detect_log.session_start({"log_detections": True})
    line = ('2026-09-29 04:00:00  材料  某种材料 ×1\t← "某种材料×1"\t行队列\n')
    with open(cur3, "a", encoding="utf-8") as f:
        f.write(line * 350000)
    size_before = cur3.stat().st_size
    detect_log._write("再写一行，触发瘦身检查")
    size_after = cur3.stat().st_size
    check(rs, "文件变小了", size_after < size_before, True,
          note=f"{size_before/1024/1024:.1f}MB → {size_after/1024/1024:.1f}MB")
    check(rs, "降到 16MB 以内", size_after <= 16.5 * 1024 * 1024, True)
    check(rs, "留得下来（> 8MB）", size_after > 8 * 1024 * 1024, True)
    check(rs, "有「已自动清理」说明",
          "更早的日志已自动清理" in cur3.read_text(encoding="utf-8", errors="replace"), True)

    # ---------- enabled() ----------
    check(rs, "enabled 默认开", detect_log.enabled({}), True)
    check(rs, "enabled 关掉", detect_log.enabled({"log_detections": False}), False)

    _env.cleanup()
    return summary("test_detect_log", rs)


if __name__ == "__main__":
    sys.exit(main())
