# -*- coding: utf-8 -*-
"""维护功能测试：识别日志信息 / 清空 / 诊断打包 / 设置导入导出（2026-09-29）。

这些功能都会**真的动文件**，所以测试全程只在临时目录里操作：
    · smoke_env 已经把 data/ 指到临时目录
    · 导出的 zip 也写到临时目录

要钉住：
    ① log_stats() 数得对（几个文件 / 多少行 / 多大）
    ② clear_logs() 真删；keep_current=True 时留着本次那个
    ③ 诊断包：确实是个 zip，里面有环境概况/设置/日志尾巴
    ④ 导出 → 改坏设置 → 导入 → 设置回到导出时的样子
    ⑤ 导入前会自动备份旧文件
    ⑥ 导入一个不是备份的 zip → 报错而不是把设置搞坏

跑法：python _morph\\test_diag.py
"""
import sys
from pathlib import Path as _P
_ROOT = _P(__file__).resolve().parent.parent
for _d in ("core", "services", "ui", "tests"):
    _p = str(_ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import smoke_env                                   # noqa: E402
smoke_env.setup()

from PySide6.QtWidgets import QApplication         # noqa: E402

APP = QApplication.instance() or QApplication([])
RESULTS = []
TMP = Path(smoke_env.TMP)


def check(title, got, want, note=""):
    ok = (got == want)
    RESULTS.append(ok)
    print(f"  {'✓' if ok else '✗'} {title}")
    print(f"        实际 {got}")
    if not ok:
        print(f"        期望 {want}")
    if note:
        print(f"        备注 {note}")


def main():
    import diag
    import config_manager
    import detect_log

    print("=" * 70)
    print("维护功能：日志信息 / 清空 / 诊断打包 / 设置导入导出")
    print("=" * 70)

    print("\n---- ① 日志信息数得对 ----")
    detect_log.reset_session()
    detect_log.session_start({"log_detections": True})
    for i in range(5):
        detect_log.log_event("材料", f"测试材料{i}", 1, 0, "x", "行队列")
    detect_log.reset_session()
    detect_log.session_start({"log_detections": True})
    detect_log.log_event("摩拉", "", 1, 300, "摩拉+300", "行队列")
    st = diag.log_stats()
    check("数到了 2 个日志文件", st["files"] >= 2, True,
          note=f"实际 {st['files']}")
    check("本次那个文件有行数", st["lines"] > 0, True)
    check("总大小 > 0", st["bytes"] > 0, True)
    check("给出的是文件夹路径", Path(st["dir"]).is_dir(), True)
    check("能读成人话的大小", "B" in diag.human_size(0)
          or "KB" in diag.human_size(2048), True)

    print("\n---- ② 清空日志 ----")
    files_before = len(list(detect_log.LOG_DIR.glob("*.log")))
    kept, _ = diag.clear_logs(keep_current=True)
    files_after = len(list(detect_log.LOG_DIR.glob("*.log")))
    check("留着本次那个，其余都删了", files_after, 1,
          note=f"清前 {files_before} 个，删了 {kept} 个")
    check("本次那个还在", detect_log.current_file().exists(), True)
    # 再全清
    detect_log.log_event("材料", "又写一行", 1, 0, "x", "行队列")
    n2, freed2 = diag.clear_logs()
    check("全清模式下一个不剩",
          len(list(detect_log.LOG_DIR.glob("*.log"))), 0)
    check("返回删了几个", n2 > 0, True)
    check("返回省了多少字节", freed2 > 0, True)
    # 删完还能接着写（会自动重建）
    detect_log.log_event("材料", "重建", 1, 0, "x", "行队列")
    check("删完还能继续写（自动重建）",
          detect_log.current_file().exists(), True)

    print("\n---- ③ 诊断包 ----")
    (Path(smoke_env.TMP) / "data" / "error.log").write_text(
        "测试用报错\n第二行\n", encoding="utf-8")
    p = diag.collect_diagnose(dest_dir=TMP / "diag")
    check("生成了 zip", p is not None and Path(p).exists(), True)
    if p is not None:
        with zipfile.ZipFile(p) as z:
            names = z.namelist()
            info = z.read("环境概况.txt").decode("utf-8")
            err = (z.read("报错日志.txt").decode("utf-8")
                   if "报错日志.txt" in names else "")
        check("里面有环境概况", "环境概况.txt" in names, True)
        check("里面有设置", "设置.json" in names, True)
        check("里面有报错日志", "报错日志.txt" in names, True)
        check("里面有最近的识别日志", "识别日志_最近.txt" in names, True)
        check("概况里写了版本", "StatGI" in info, True)
        check("概况里写了关键设置", "mora_max_amount" in info, True)
        check("报错日志内容对", "测试用报错" in err, True)

    print("\n---- ④ 导出 → 改坏 → 导入 ----")
    cfg = config_manager
    cfg.save_settings(dict(cfg.load_settings(), mora_max_amount=7777,
                           close_behavior="tray"))
    out = TMP / "backup_test.zip"
    got = diag.export_settings(out)
    check("导出成功", got is not None and Path(got).exists(), True)
    with zipfile.ZipFile(got) as z:
        check("包里有设置", "config/settings.json" in z.namelist(), True)
        check("包里有识别名单", "data/names.json" in z.namelist(), True)
        check("包里有悬浮窗配置", "data/bar_items.json" in z.namelist(), True)
        check("包里有说明", "备份说明.txt" in z.namelist(), True)

    # 故意改坏
    cfg.save_settings(dict(cfg.load_settings(), mora_max_amount=1,
                           close_behavior="exit"))
    check("改坏了（导入前）", cfg.load_settings().get("mora_max_amount"), 1)

    done, backup = diag.import_settings(got)
    now = cfg.load_settings()
    check("导入回来了", now.get("mora_max_amount"), 7777)
    check("另一个键也回来了", now.get("close_behavior"), "tray")
    check("返回导入了哪些", "设置" in done, True)
    print("\n---- ⑤ 导入前自动备份 ----")
    check("备份目录建了", Path(backup).is_dir(), True)
    check("备份里有旧设置", (Path(backup) / "settings.json").exists(), True)
    if (Path(backup) / "settings.json").exists():
        import json
        old = json.loads((Path(backup) / "settings.json").read_text("utf-8"))
        check("备份的确实是导入前那份", old.get("mora_max_amount"), 1)

    print("\n---- ⑥ 导错文件不能把设置搞坏 ----")
    bad = TMP / "bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("随便.txt", "not a backup")
    err = ""
    try:
        diag.import_settings(bad)
    except Exception as e:
        err = str(e)
    check("报了错", bool(err), True)
    check("设置没被搞坏", cfg.load_settings().get("mora_max_amount"), 7777)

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
