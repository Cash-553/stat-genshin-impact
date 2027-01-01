# -*- coding: utf-8 -*-
"""StatGI 独立更新器 —— 一个独立小程序的全部代码（只用标准库）。

为什么单独做：以前更新逻辑跟主程序混在一起 → 改别的东西时更新器会被碰坏
（发版前也没法单独测）。现在主程序只管**调它**（subprocess），自己不下载、
不解压、不替换、不写 bat。主程序怎么改都不影响这里。

命令（输出一律是 JSON 行，主程序照着读）：

    python updater/main.py check   --channel auto --current 0.9.8
    python updater/main.py prepare --update <update.json> --work-dir <dir>
    python updater/main.py install --app-dir <dir> --staging <dir> --exe StatGI.exe
    python updater/main.py cleanup --app-dir <dir>

check   → 最后一行 {"ok": true, "version": ..., "is_newer": ...,
                     "update": {...} 或 null, "url": ..., "channel": ...}
prepare → {"t":"log","msg":...} / {"t":"progress","done":..,"total":..}
          / 最后 {"t":"done","ok":true,"dir":...} 或 {"t":"error","ok":false,"msg":...}
install → {"t":"log",...} / 最后 {"t":"done","ok":true} 或 {"t":"error",...}

安全措施（跟旧版一致 + 两处加强）：
  · 下载完校验整包 SHA256，对不上就删掉、原样不动
  · 解压跳过 zip 可疑路径（zip slip）
  · 替换跳过 config\\ data\\ icons\\（用户数据 + 自己导入的图标不能动）
  · 替换前备份到 _backup\\，失败自动还原（连新加的额外文件也清掉）
  · 解压出来"多套了一层文件夹"时自动展平（0.9.8 那次的套娃事故）
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

# ------------------------------------------------------------ 仓库 / 清单
GH_REPO = "Cash-553/stat-genshin-impact"
GITEE_REPO = "Cash553/stat-genshin-impact"
VERSION_REL = "发布版/公告/version.json"
_VERSION_PATH = urllib.parse.quote(VERSION_REL)

TIMEOUT = 8
DOWNLOAD_TIMEOUT = 30
UA = {"User-Agent": "StatGI"}

CHANNELS = [("自动", "auto"), ("Gitee（国内快）", "gitee"), ("GitHub", "github")]

# 替换时跳过的顶层目录
KEEP_TOP = ("config", "data", "icons", "_backup")


# ------------------------------------------------------------ 小工具
def emit(obj):
    """一行 JSON 输出（立刻 flush —— 主程序是按行读的）"""
    try:
        print(json.dumps(obj, ensure_ascii=False), flush=True)
    except Exception:
        pass


def log(msg):
    emit({"t": "log", "msg": str(msg)})


def progress(done, total):
    emit({"t": "progress", "done": int(done), "total": int(total)})


def version_tuple(s):
    import re
    head = str(s or "").split("-")[0].split("+")[0]
    nums = re.findall(r"\d+", head)
    return tuple(int(x) for x in nums) if nums else ()


def is_newer_version(latest, current):
    a, b = version_tuple(latest), version_tuple(current)
    if not a or not b:
        return str(latest) != str(current)
    n = max(len(a), len(b))
    a = a + (0,) * (n - len(a))
    b = b + (0,) * (n - len(b))
    return a > b


# ------------------------------------------------------------ 渠道 / 拉清单
def _gitee_urls():
    return [
        f"https://gitee.com/{GITEE_REPO}/raw/main/{_VERSION_PATH}",
        f"https://raw.giteeusercontent.com/{GITEE_REPO}/raw/main/{_VERSION_PATH}",
    ]


def _github_urls():
    return [f"https://raw.githubusercontent.com/{GH_REPO}/main/{_VERSION_PATH}"]


def sources_for(channel):
    ch = str(channel or "auto").lower()
    if ch == "github":
        return [("github", u) for u in _github_urls()]
    if ch == "gitee":
        return [("gitee", u) for u in _gitee_urls()]
    return ([("gitee", u) for u in _gitee_urls()]
            + [("github", u) for u in _github_urls()])


def _fetch_one(url, bust_cache=False):
    u = url
    if bust_cache and u.startswith(("http://", "https://")):
        u += ("&" if "?" in url else "?") + "t=%d" % int(time.time())
    req = urllib.request.Request(u, headers=UA)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    d = json.loads(raw)
    if not isinstance(d, dict) or not str(d.get("version", "")).strip():
        return None
    return d


def check(channel="auto", current="0", bust_cache=True, sources=None):
    """检测更新。返回结果 dict（ok=False 时带 reason / message）"""
    reason = "network"
    srcs = sources if sources is not None else sources_for(channel)
    for ch, url in srcs:
        try:
            d = _fetch_one(url, bust_cache)
            if not d:
                reason = "notfound"
                continue
            ver = str(d.get("version", "")).strip()
            url_key = "url_gitee" if ch == "gitee" else "url_github"
            page = str(d.get(url_key) or d.get("url_github") or "").strip()
            return {
                "ok": True, "version": ver,
                "notes": str(d.get("notes", "") or ""),
                "url": page,
                "is_newer": is_newer_version(ver, current),
                "channel": ch,
                "update": update_info_from(d),
                "reason": "",
            }
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                reason = "rate"
            elif e.code == 404:
                reason = "notfound"
            else:
                reason = "network"
            continue
        except Exception:
            reason = "network"
            continue
    return {"ok": False, "reason": reason, "message": reason_text(reason)}


def reason_text(reason):
    return {
        "rate": "被限流了（同一个网络短时间查太多次），过一会儿再试",
        "network": "连不上（检查一下网络 / 代理）",
        "notfound": "渠道里没找到版本文件（可能还没推上去）",
    }.get(reason, "未知原因")


def update_info_from(ver_json):
    """从清单里取出自动更新信息（分卷地址 + 校验值）；没有就返回 None"""
    if not isinstance(ver_json, dict):
        return None
    u = ver_json.get("update")
    if not isinstance(u, dict):
        return None
    srcs = u.get("sources")
    if not isinstance(srcs, list) or not srcs:
        return None
    good = [s for s in srcs
            if isinstance(s, dict) and isinstance(s.get("parts"), list)
            and s["parts"]]
    if not good:
        return None
    return {"size": int(u.get("size") or 0),
            "sha256": str(u.get("sha256") or "").strip().lower(),
            "sources": good}


# ------------------------------------------------------------ 下载 / 校验 / 解压
def _download(url, dest, done_bytes=0, total_bytes=0, on_progress=None):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT) as r:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        with open(dest, "wb") as f:
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                if on_progress:
                    on_progress(done_bytes + got,
                                total_bytes or (done_bytes + total))
    return dest


def _sha256(path, done=0, total=0, on_progress=None):
    h = hashlib.sha256()
    read = 0
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        while True:
            b = f.read(1024 * 1024)
            if not b:
                break
            h.update(b)
            read += len(b)
            if on_progress and size:
                on_progress(done + read, total or size)
    return h.hexdigest()


def _extract(zip_path, dest):
    """解压 + 安全检查 + 套娃自动展平；返回展平后的根目录"""
    dest = Path(dest)
    with zipfile.ZipFile(str(zip_path)) as z:
        names = z.namelist()
        for n in names:
            p = os.path.normpath(n)
            if p.startswith("..") or os.path.isabs(p):
                raise Exception(f"压缩包里有个可疑路径：{n}")
        z.extractall(str(dest))
    # 套娃：解压后只有一个顶层文件夹、且里面没有 exe → 往里走
    entries = [p for p in dest.iterdir() if not p.name.startswith(".")]
    if len(entries) == 1 and entries[0].is_dir():
        inner = entries[0]
        inner_entries = list(inner.iterdir())
        if inner_entries and not any(p.is_file() for p in entries):
            # 把内层的东西挪到 dest 顶层
            for p in list(inner.iterdir()):
                shutil.move(str(p), str(dest / p.name))
            inner.rmdir()
            return dest
    return dest


def prepare(update, work_dir, on_log=None, on_progress=None, timeout=DOWNLOAD_TIMEOUT):
    """下载分卷 → 合并 → 校验 → 解压；返回解压出的新版本目录，失败抛异常"""
    def _log(s):
        (on_log or log)(s)

    def _prog(d, t):
        (on_progress or progress)(d, t)

    wd = os.path.abspath(str(work_dir))
    shutil.rmtree(wd, ignore_errors=True)
    os.makedirs(os.path.join(wd, "parts"), exist_ok=True)
    os.makedirs(os.path.join(wd, "new"), exist_ok=True)
    total = int(update.get("size") or 0)

    last_err = None
    for src in update.get("sources") or []:
        label = str(src.get("label") or "下载源")
        parts = [str(x) for x in (src.get("parts") or []) if str(x).strip()]
        if not parts:
            continue
        merged = os.path.join(wd, "package.zip")
        try:
            _log(f"正在从 {label} 下载（共 {len(parts)} 个文件）…")
            per = int(total / len(parts)) if (total and len(parts)) else 0
            with open(merged, "wb") as out:
                for i, url in enumerate(parts, 1):
                    fn = os.path.join(wd, "parts", f"part{i}")
                    _log(f"   第 {i}/{len(parts)} 个…")
                    _download(url, fn, done_bytes=(i - 1) * per,
                              total_bytes=total, on_progress=_prog)
                    if per:
                        _prog(min(total, i * per), total)
                    with open(fn, "rb") as f:
                        shutil.copyfileobj(f, out, 1024 * 1024)
                    try:
                        os.unlink(fn)
                    except Exception:
                        pass
            if update.get("sha256"):
                got = _sha256(merged, total=total or os.path.getsize(merged),
                              on_progress=_prog)
                if got.lower() != str(update["sha256"]).lower():
                    try:
                        os.unlink(merged)
                    except Exception:
                        pass
                    last_err = "文件校验不通过"
                    _log("   ✗ 校验不通过")
                    continue
                _log("   ✓ 校验通过")
            _log("正在解压…")
            new_dir = _extract(merged, os.path.join(wd, "new"))
            try:
                os.unlink(merged)
            except Exception:
                pass
            _log("解压完成")
            return new_dir
        except Exception as e:
            last_err = f"{label} 失败：{type(e).__name__}: {e}"
            _log(f"   ✗ {last_err}，换下一个源…")
            continue
    raise Exception(last_err or "所有下载源都失败了")


# ------------------------------------------------------------ 等主程序退出
def wait_for_exit(pid, timeout=30.0):
    """等进程退出；返回 True=已退出，False=超时还在。

    用 Windows 的 OpenProcess + WaitForSingleObject（标准库 ctypes，不额外依赖）。
    非 Windows 或 pid 无效时直接当已退出处理。
    """
    try:
        pid = int(pid)
    except Exception:
        return True
    if pid <= 0:
        return True
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            SYNCHRONIZE = 0x00100000
            k32 = ctypes.windll.kernel32
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL,
                                         wintypes.DWORD]
            h = k32.OpenProcess(SYNCHRONIZE, False, pid)
            if not h:
                return True            # 进程已经没了
            try:
                r = k32.WaitForSingleObject(h, int(timeout * 1000))
                return r == 0          # 0 = WAIT_OBJECT_0（等到了）
            finally:
                k32.CloseHandle(h)
        except Exception:
            pass
    # 兜底：轮询
    end = time.time() + timeout
    while time.time() < end:
        try:
            os.kill(pid, 0)
        except Exception:
            return True
        time.sleep(0.3)
    return False


# ------------------------------------------------------------ 备份 / 替换 / 还原
def _rel_files(root, skip_top=()):
    """列出 root 下所有文件的相对路径（跳过顶层某几个目录）"""
    out = []
    root = os.path.abspath(str(root))
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        if rel_dir == ".":
            dirnames[:] = [d for d in dirnames if d not in skip_top]
        for fn in filenames:
            out.append(os.path.join(rel_dir, fn) if rel_dir != "." else fn)
    return out


def _copy_tree(src, dst, skip_top=(), copied_list=None):
    """把 src 里的文件复制进 dst（跳过 skip_top 的顶层目录）；返回复制的相对路径列表"""
    done = []
    for rel in _rel_files(src, skip_top=skip_top):
        s = os.path.join(str(src), rel)
        d = os.path.join(str(dst), rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        for attempt in range(3):
            try:
                shutil.copy2(s, d)
                break
            except PermissionError:
                if attempt == 2:
                    raise
                time.sleep(0.5)
        relposix = rel.replace("\\", "/")
        done.append(relposix)
        if copied_list is not None:
            copied_list.append(relposix)
    return done


def install(app_dir, staging, exe="StatGI.exe", wait_pid=None,
            run_exe=True, on_log=None):
    """等主程序退出 → 备份 → 覆盖（跳过 config/data/icons）→ 清理 → 重新打开。

    失败会还原旧版本并抛异常。成功返回 True。
    """
    def _log(s):
        (on_log or log)(s)

    app_dir = os.path.abspath(str(app_dir))
    staging = os.path.abspath(str(staging))
    if not os.path.isdir(app_dir):
        raise Exception(f"程序目录不存在：{app_dir}")
    if not os.path.isdir(staging):
        raise Exception(f"新版本目录不存在：{staging}")

    if wait_pid:
        _log("等待主程序退出…")
        if not wait_for_exit(int(wait_pid), timeout=30.0):
            raise Exception("主程序 30 秒内没有退出，放弃替换")

    backup = os.path.join(app_dir, "_backup")
    shutil.rmtree(backup, ignore_errors=True)
    _log("正在备份旧版本…")
    old_files = set(_copy_tree(app_dir, backup, skip_top=KEEP_TOP))

    copied = []
    try:
        _log("正在替换文件…")
        _copy_tree(staging, app_dir, skip_top=KEEP_TOP, copied_list=copied)
    except Exception as e:
        added = [r for r in copied if r not in old_files]
        _log(f"✗ 替换失败（{type(e).__name__}: {e}），正在还原旧版本…")
        try:
            for r in added:
                p = os.path.join(app_dir, r)
                if os.path.exists(p):
                    os.unlink(p)
            _copy_tree(backup, app_dir, skip_top=KEEP_TOP)
        except Exception:
            pass
        raise

    # 清理
    try:
        shutil.rmtree(os.path.join(app_dir, "data", "_update"), ignore_errors=True)
        shutil.rmtree(backup, ignore_errors=True)
    except Exception:
        pass
    _log("替换完成")

    if run_exe and exe:
        exe_path = os.path.join(app_dir, exe)
        if os.path.exists(exe_path):
            try:
                subprocess.Popen([exe_path], cwd=app_dir, close_fds=True)
                _log("正在重新打开 StatGI…")
            except Exception:
                pass
    return True


def cleanup(app_dir):
    """清掉上次更新留下的临时文件（主程序启动时可以调，也可以不调）"""
    app_dir = os.path.abspath(str(app_dir))
    for p in (os.path.join(app_dir, "data", "_update"),
              os.path.join(app_dir, "_backup")):
        shutil.rmtree(p, ignore_errors=True)
    return True


# ------------------------------------------------------------ 命令行
def _cmd_check(a):
    r = check(channel=a.channel, current=a.current)
    emit(r)
    return 0 if r.get("ok") else 1


def _cmd_prepare(a):
    try:
        with open(a.update, "r", encoding="utf-8") as f:
            upd = json.load(f)
        new_dir = prepare(upd, a.work_dir)
        emit({"t": "done", "ok": True, "dir": str(new_dir)})
        return 0
    except Exception as e:
        emit({"t": "error", "ok": False, "msg": f"{type(e).__name__}: {e}"})
        return 1


def _cmd_install(a):
    try:
        install(a.app_dir, a.staging, exe=a.exe, wait_pid=a.wait_pid,
                run_exe=not a.no_run)
        emit({"t": "done", "ok": True})
        return 0
    except Exception as e:
        emit({"t": "error", "ok": False, "msg": f"{type(e).__name__}: {e}"})
        return 1


def _cmd_cleanup(a):
    cleanup(a.app_dir)
    emit({"t": "done", "ok": True})
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="StatGI-Updater")
    sub = p.add_subparsers(dest="cmd")
    c = sub.add_parser("check")
    c.add_argument("--channel", default="auto")
    c.add_argument("--current", default="0")
    c.set_defaults(func=_cmd_check)
    pp = sub.add_parser("prepare")
    pp.add_argument("--update", required=True)
    pp.add_argument("--work-dir", required=True)
    pp.set_defaults(func=_cmd_prepare)
    ins = sub.add_parser("install")
    ins.add_argument("--app-dir", required=True)
    ins.add_argument("--staging", required=True)
    ins.add_argument("--exe", default="StatGI.exe")
    ins.add_argument("--wait-pid", type=int, default=None)
    ins.add_argument("--no-run", action="store_true")
    ins.set_defaults(func=_cmd_install)
    cl = sub.add_parser("cleanup")
    cl.add_argument("--app-dir", required=True)
    cl.set_defaults(func=_cmd_cleanup)
    return p


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    p = build_parser()
    a = p.parse_args(argv if argv is not None else sys.argv[1:])
    if not getattr(a, "func", None):
        p.print_help()
        return 2
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
