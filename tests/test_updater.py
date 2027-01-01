# -*- coding: utf-8 -*-
"""updater（独立更新器）全量测试：版本比较 / 清单 / 下载校验解压 / 替换还原 / CLI。"""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import _env
from _env import check, summary

ROOT = _env.ROOT
MAIN = ROOT / "updater" / "main.py"


def load_updater():
    spec = importlib.util.spec_from_file_location("statgi_updater_main", str(MAIN))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_zip(path, files):
    with zipfile.ZipFile(str(path), "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


def split_parts(data, n):
    size = max(1, len(data) // n)
    out = []
    for i in range(n):
        seg = data[i * size:(i + 1) * size] if i < n - 1 else data[i * size:]
        out.append(seg)
    return out


def main():
    rs = []
    u = load_updater()
    tmp = Path(tempfile.mkdtemp(prefix="statgi_upd_"))

    # ---------- 1. 版本比较 ----------
    check(rs, "0.9.9 > 0.9.8", u.is_newer_version("0.9.9", "0.9.8"), True)
    check(rs, "0.10 > 0.9（数字比，不是字符串比）", u.is_newer_version("0.10", "0.9"), True)
    check(rs, "0.8 不算比 0.9 新", u.is_newer_version("0.8", "0.9"), False)
    check(rs, "同版本不算新", u.is_newer_version("0.9.8", "0.9.8"), False)
    check(rs, "带后缀也能比", u.is_newer_version("0.9.9-beta", "0.9.8"), True)

    # ---------- 2. update_info_from ----------
    good = {"update": {"size": 10, "sha256": "AB" * 32, "sources": [
        {"label": "Gitee", "parts": ["u1", "u2"]}]}}
    info = u.update_info_from(good)
    check(rs, "解析更新信息", (info["size"], info["sha256"], len(info["sources"])),
          (10, "ab" * 32, 1))
    check(rs, "没有 update 段 → None", u.update_info_from({}), None)
    check(rs, "sources 空 → None",
          u.update_info_from({"update": {"sources": []}}), None)
    check(rs, "parts 空的源被丢掉",
          u.update_info_from({"update": {"sources": [{"label": "x", "parts": []}]}}),
          None)

    # ---------- 3. check()：file:// 当清单源 ----------
    manifest = {
        "version": "0.9.9", "notes": "测试版",
        "url_gitee": "https://gitee.com/x/y", "url_github": "https://github.com/x/y",
        "update": {"size": 3, "sha256": "00" * 32,
                   "sources": [{"label": "本地", "parts": ["p1"]}]},
    }
    mf = tmp / "version.json"
    mf.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    r = u.check(channel="auto", current="0.9.8",
                sources=[("gitee", mf.as_uri())])
    check(rs, "check 成功", r.get("ok"), True)
    check(rs, "check 版本", r.get("version"), "0.9.9")
    check(rs, "check 判定有新版本", r.get("is_newer"), True)
    check(rs, "check 渠道", r.get("channel"), "gitee")
    check(rs, "check 带下载页地址", r.get("url"), "https://gitee.com/x/y")
    check(rs, "check 带 update 信息", isinstance(r.get("update"), dict), True)
    check(rs, "check 说明", r.get("notes"), "测试版")

    r2 = u.check(channel="auto", current="0.9.9",
                 sources=[("gitee", mf.as_uri())])
    check(rs, "同版本 is_newer=False", r2.get("is_newer"), False)

    missing = (tmp / "nope.json").as_uri()
    r3 = u.check(channel="auto", current="0.9.8",
                 sources=[("gitee", missing)])
    check(rs, "清单读不到 → ok=False", r3.get("ok"), False)
    check(rs, "失败原因有文字", bool(r3.get("message")), True)

    # ---------- 4. prepare：下载 + 合并 + 校验 + 解压 ----------
    zpath = tmp / "pkg.zip"
    files = {"StatGI.exe": b"NEWEXE", "_internal/lib.dll": b"NEWLIB",
             "modules/m.json": b"{}"}
    make_zip(zpath, files)
    raw = zpath.read_bytes()
    parts_dir = tmp / "parts_tmp"
    parts_dir.mkdir()
    parts = split_parts(raw, 2)
    part_urls = []
    for i, seg in enumerate(parts):
        pf = parts_dir / f"p{i}.part"
        pf.write_bytes(seg)
        part_urls.append(pf.as_uri())
    upd = {"size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
           "sources": [{"label": "本地", "parts": part_urls}]}
    logs, progs = [], []
    new_dir = u.prepare(upd, tmp / "work1", on_log=logs.append,
                        on_progress=lambda d, t: progs.append((d, t)))
    check(rs, "解压出 StatGI.exe", (new_dir / "StatGI.exe").read_bytes(), b"NEWEXE")
    check(rs, "解压出子目录文件", (new_dir / "_internal" / "lib.dll").read_bytes(),
          b"NEWLIB")
    check(rs, "下载日志有「校验通过」", any("校验通过" in x for x in logs), True)
    check(rs, "进度回调有数据", len(progs) > 0, True)
    check(rs, "进度最后到 total", progs and progs[-1][1] == len(raw), True)

    # 校验不对 → 失败；多源时换下一个源
    bad = dict(upd, sha256="ff" * 32)
    z2 = tmp / "pkg2.zip"
    make_zip(z2, {"StatGI.exe": b"OK2"})
    raw2 = z2.read_bytes()
    pf2 = tmp / "ok.part"
    pf2.write_bytes(raw2)
    good2 = {"size": len(raw2), "sha256": hashlib.sha256(raw2).hexdigest(),
             "sources": [{"label": "坏源", "parts": part_urls},
                         {"label": "好源", "parts": [pf2.as_uri()]}]}
    # 坏源：分卷拼出来 sha 对不上（把坏源的分卷内容改一下）
    logs2 = []
    nd2 = u.prepare(good2, tmp / "work2", on_log=logs2.append)
    check(rs, "坏源失败后换好源成功", (nd2 / "StatGI.exe").read_bytes(), b"OK2")

    # 全都失败 → 抛异常
    try:
        u.prepare(bad, tmp / "work3", on_log=lambda s: None)
        raised = False
    except Exception:
        raised = True
    check(rs, "校验不过且没别的源 → 抛异常", raised, True)

    # zip-slip 防护
    zs = tmp / "slip.zip"
    with zipfile.ZipFile(str(zs), "w") as z:
        z.writestr("../evil.txt", "x")
    rw = zs.read_bytes()
    ps = tmp / "slip.part"
    ps.write_bytes(rw)
    try:
        u._extract(str(zs), str(tmp / "slipout"))
        raised = False
    except Exception:
        raised = True
    check(rs, "zip 可疑路径被拒绝", raised, True)
    check(rs, "没有往外写 evil.txt", not (tmp / "evil.txt").exists(), True)

    # 套娃（zip 里多套一层文件夹）→ 自动展平
    zw = tmp / "wrap.zip"
    zw.write_bytes(b"")
    with zipfile.ZipFile(str(zw), "w") as z:
        z.writestr("StatGI_v0.9.9/StatGI.exe", b"W")
        z.writestr("StatGI_v0.9.9/_internal/x.dll", b"X")
    wrap_dir = u._extract(str(zw), str(tmp / "wrapout"))
    check(rs, "套娃 → 展平到顶层", (wrap_dir / "StatGI.exe").read_bytes(), b"W")
    check(rs, "套娃 → 子目录也在", (wrap_dir / "_internal" / "x.dll").read_bytes(),
          b"X")

    # ---------- 5. install：替换 + 保留用户数据 ----------
    app = tmp / "app"
    (app / "_internal").mkdir(parents=True)
    (app / "config").mkdir()
    (app / "data").mkdir()
    (app / "icons").mkdir()
    (app / "old_only.txt").write_text("old", encoding="utf-8")
    (app / "StatGI.exe").write_bytes(b"OLDEXE")
    (app / "_internal" / "lib.dll").write_bytes(b"OLDLIB")
    (app / "config" / "settings.json").write_text('{"user":1}', encoding="utf-8")
    (app / "data" / "today.json").write_text('{"mora":5}', encoding="utf-8")
    (app / "icons" / "mine.png").write_bytes(b"PNG")

    staging = tmp / "staging"
    (staging / "_internal").mkdir(parents=True)
    (staging / "config").mkdir()
    (staging / "data").mkdir()
    (staging / "icons").mkdir()
    (staging / "StatGI.exe").write_bytes(b"NEWEXE")
    (staging / "_internal" / "lib.dll").write_bytes(b"NEWLIB")
    (staging / "_internal" / "new.dll").write_bytes(b"NEWDLL")
    (staging / "extra").mkdir()
    (staging / "extra" / "new.txt").write_text("new", encoding="utf-8")
    (staging / "config" / "settings.json").write_text('{"new":1}', encoding="utf-8")
    (staging / "data" / "today.json").write_text('{"mora":999}', encoding="utf-8")
    (staging / "icons" / "bundled.png").write_bytes(b"B")

    u.install(str(app), str(staging), exe="StatGI.exe", run_exe=False,
              on_log=lambda s: None)
    check(rs, "主程序被替换", (app / "StatGI.exe").read_bytes(), b"NEWEXE")
    check(rs, "内部文件被替换", (app / "_internal" / "lib.dll").read_bytes(), b"NEWLIB")
    check(rs, "新文件也进来了", (app / "_internal" / "new.dll").read_bytes(), b"NEWDLL")
    check(rs, "新目录也进来了", (app / "extra" / "new.txt").read_text(encoding="utf-8"), "new")
    check(rs, "config 没被动", (app / "config" / "settings.json").read_text(encoding="utf-8"), '{"user":1}')
    check(rs, "data 没被动", (app / "data" / "today.json").read_text(encoding="utf-8"), '{"mora":5}')
    check(rs, "icons 没被动（用户自己导入的还在）",
          (app / "icons" / "mine.png").read_bytes(), b"PNG")
    check(rs, "新版本自带 icons 没覆盖进来",
          (app / "icons" / "bundled.png").exists(), False)
    check(rs, "旧的多余文件还在（覆盖式，不删）",
          (app / "old_only.txt").exists(), True)
    check(rs, "更新完 _backup 被清掉", (app / "_backup").exists(), False)

    # ---------- 6. install 失败 → 自动还原 ----------
    app2 = tmp / "app2"
    (app2 / "conflict").mkdir(parents=True)
    (app2 / "conflict" / "keep.txt").write_text("keep", encoding="utf-8")
    (app2 / "StatGI.exe").write_bytes(b"OLD2")
    st2 = tmp / "staging2"
    st2.mkdir()
    (st2 / "StatGI.exe").write_bytes(b"NEW2")
    (st2 / "zzzblock").mkdir()        # 目标目录里 zzzblock 是个文件 → 建子目录失败
    (st2 / "zzzblock" / "x.txt").write_text("x", encoding="utf-8")
    (app2 / "zzzblock").write_text("i am a file", encoding="utf-8")
    (app2 / "added_preview.txt").write_text("x", encoding="utf-8")
    failed = False
    try:
        u.install(str(app2), str(st2), exe="StatGI.exe", run_exe=False,
                  on_log=lambda s: None)
    except Exception:
        failed = True
    check(rs, "替换冲突 → 抛异常", failed, True)
    check(rs, "失败后旧 exe 还原了", (app2 / "StatGI.exe").read_bytes(), b"OLD2")
    check(rs, "失败后用户文件没丢",
          (app2 / "conflict" / "keep.txt").read_text(encoding="utf-8"), "keep")
    check(rs, "失败后冲突文件还在", (app2 / "zzzblock").is_file(), True)
    check(rs, "失败后没留下半截的新文件",
          (app2 / "added_preview.txt").read_text(encoding="utf-8"), "x")

    # ---------- 7. wait_for_exit ----------
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.8)"])
    t0 = time.time()
    got = u.wait_for_exit(child.pid, timeout=10)
    dt = time.time() - t0
    child.wait()
    check(rs, "等子进程退出 → True", got, True)
    check(rs, "确实等到了（>= 0.5s）", dt >= 0.5, True)
    check(rs, "等自己 → 超时返回 False", u.wait_for_exit(os.getpid(), timeout=0.3), False)
    check(rs, "不存在的 pid → True", u.wait_for_exit(999999, timeout=0.2), True)

    # ---------- 8. 命令行：JSON 行协议 ----------
    updfile = tmp / "update.json"
    updfile.write_text(json.dumps(upd), encoding="utf-8")
    work = tmp / "cli_work"
    p = subprocess.run([sys.executable, str(MAIN), "prepare",
                        "--update", str(updfile), "--work-dir", str(work)],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=60)
    lines = [json.loads(x) for x in p.stdout.splitlines() if x.strip().startswith("{")]
    final = lines[-1] if lines else {}
    check(rs, "CLI prepare 退出码 0", p.returncode, 0)
    check(rs, "CLI prepare 最后一行 done", final.get("t"), "done")
    check(rs, "CLI prepare 给了目录", Path(str(final.get("dir"))).is_dir(), True)
    check(rs, "有 progress 行", any(x.get("t") == "progress" for x in lines), True)

    app3 = tmp / "app3"
    app3.mkdir()
    (app3 / "StatGI.exe").write_bytes(b"OLD3")
    p2 = subprocess.run([sys.executable, str(MAIN), "install",
                         "--app-dir", str(app3), "--staging", str(final.get("dir")),
                         "--no-run"],
                        capture_output=True, text=True, encoding="utf-8",
                        errors="replace", timeout=60)
    check(rs, "CLI install 退出码 0", p2.returncode, 0)
    check(rs, "CLI install 替换了 exe", (app3 / "StatGI.exe").read_bytes(), b"NEWEXE")

    p3 = subprocess.run([sys.executable, str(MAIN), "cleanup",
                         "--app-dir", str(app3)],
                        capture_output=True, text=True, encoding="utf-8",
                        errors="replace", timeout=60)
    check(rs, "CLI cleanup 退出码 0", p3.returncode, 0)

    # ---------- 9. 独立性：更新器不依赖主程序任何代码 ----------
    import ast
    tree = ast.parse(MAIN.read_text(encoding="utf-8"))
    imports = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                imports.add(a.name.split(".")[0])
        elif isinstance(n, ast.ImportFrom) and n.module:
            imports.add(n.module.split(".")[0])
    bad = imports & {"PySide6", "PyQt5", "PyQt6", "core", "services", "ui",
                     "detector", "paths", "config_manager", "stats"}
    check(rs, "更新器只用标准库（不 import 主程序 / Qt）", sorted(bad), [])

    shutil.rmtree(tmp, ignore_errors=True)
    return summary("test_updater", rs)


if __name__ == "__main__":
    sys.exit(main())
