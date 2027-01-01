# -*- coding: utf-8 -*-
"""core/errlog.py 全量测试：写文件 / 去重 / 瘦身 / 钩子 / log_text。"""
import sys
import threading
import time

import _env
from _env import check, summary


def _err_file(tmp):
    return tmp / "data" / "日志" / "报错" / ("报错_%s.log" % time.strftime("%Y%m%d"))


def main():
    rs = []
    tmp = _env.setup()
    errlog = _env.fresh("errlog")[0]

    # ---------- 目录 ----------
    check(rs, "log_root = data/日志", errlog.log_root(), tmp / "data" / "日志")

    # ---------- log_exc 写异常 ----------
    try:
        raise ValueError("模拟的异常-测试")
    except Exception:
        errlog.log_exc("识别循环")
    f = _err_file(tmp)
    check(rs, "报错文件写出来了", f.is_file(), True)
    txt = f.read_text(encoding="utf-8")
    check(rs, "文件里有位置名", "识别循环" in txt, True)
    check(rs, "文件里有异常内容", "模拟的异常-测试" in txt and "ValueError" in txt, True)

    # ---------- 同位置 30 秒去重 ----------
    try:
        raise ValueError("第二次-不该写进去")
    except Exception:
        errlog.log_exc("识别循环")
    txt2 = f.read_text(encoding="utf-8")
    check(rs, "同位置 30 秒内不重复写", "第二次-不该写进去" in txt2, False)
    try:
        raise ValueError("别的位置-应该写")
    except Exception:
        errlog.log_exc("另一个位置")
    check(rs, "不同位置照常写", "别的位置-应该写" in f.read_text(encoding="utf-8"), True)

    # ---------- log_msg ----------
    errlog.log_msg("识别循环", "普通消息-第一次")
    check(rs, "log_msg 写进去了", "普通消息-第一次" in f.read_text(encoding="utf-8"), True)
    errlog.log_msg("识别循环", "普通消息-五秒内不该写")
    check(rs, "log_msg 5 秒内去重", "普通消息-五秒内不该写" in f.read_text(encoding="utf-8"), False)
    errlog.log_msg("另一个位置", "普通消息-另一个位置")
    check(rs, "log_msg 不同位置照常写", "普通消息-另一个位置" in f.read_text(encoding="utf-8"), True)

    # ---------- log_text ----------
    errlog.log_text("直接写一段 Qt 消息")
    check(rs, "log_text 能写", "直接写一段 Qt 消息" in f.read_text(encoding="utf-8"), True)

    # ---------- 超过上限自动瘦身 ----------
    f.write_text("X" * (2 * 1024 * 1024), encoding="utf-8")      # 2 MB
    errlog._seen.clear()
    errlog.log_msg("瘦身测试", "触发瘦身")
    size = f.stat().st_size
    check(rs, "瘦身后文件 <= 512KB+", size <= 600 * 1024, True, note=f"实际 {size} 字节")
    check(rs, "写进了瘦身说明", "更早的报错已自动清理" in f.read_text(encoding="utf-8"), True)

    # ---------- 钩子 ----------
    old_sys = sys.excepthook
    old_th = getattr(threading, "excepthook", None)
    try:
        errlog.install_hooks()
        check(rs, "threading.excepthook 装上了", threading.excepthook is not None, True)
        check(rs, "sys.excepthook 换掉了", sys.excepthook is not old_sys, True)

        def _boom():
            raise RuntimeError("后台线程-测试异常")
        t = threading.Thread(target=_boom, name="测试线程")
        t.start()
        t.join()
        check(rs, "后台线程异常记进文件",
              "后台线程-测试异常" in f.read_text(encoding="utf-8"), True)

        try:
            raise KeyError("主线程-测试异常")
        except Exception:
            sys.excepthook(*sys.exc_info())
        check(rs, "未捕获异常记进文件",
              "主线程-测试异常" in f.read_text(encoding="utf-8"), True)
    finally:
        sys.excepthook = old_sys
        if old_th is not None:
            threading.excepthook = old_th

    _env.cleanup()
    return summary("test_errlog", rs)


if __name__ == "__main__":
    sys.exit(main())
