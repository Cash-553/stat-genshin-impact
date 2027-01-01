# -*- coding: utf-8 -*-
"""更新器客户端（界面层）—— 只负责**调** updater/ 那个独立小程序。

主程序不下载、不解压、不替换（那是 updater/main.py 的事）。
这里把旧 qt_update / qt_updater 给界面用的函数，改成"调子进程 + 读 JSON 行"。
"""
import json
import os
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UPDATER_MAIN = ROOT / "updater" / "main.py"

CHANNELS = [("自动", "auto"), ("Gitee（国内快）", "gitee"), ("GitHub", "github")]
CHANNEL_NAMES = {"auto": "自动", "gitee": "Gitee", "github": "GitHub"}

GH_REPO = "Cash-553/stat-genshin-impact"
GITEE_REPO = "Cash553/stat-genshin-impact"
VERSION_REL = "发布版/公告/version.json"
_VERSION_PATH = urllib.parse.quote(VERSION_REL)


def _gitee_urls():
    return [
        f"https://gitee.com/{GITEE_REPO}/raw/main/{_VERSION_PATH}",
        f"https://raw.giteeusercontent.com/{GITEE_REPO}/raw/main/{_VERSION_PATH}",
    ]


def _github_urls():
    return [f"https://raw.githubusercontent.com/{GH_REPO}/main/{_VERSION_PATH}"]


def sources_for(channel):
    """按渠道返回要试的地址列表 [(渠道, 地址), ...]（跟更新器里一致）"""
    ch = str(channel or "auto").lower()
    if ch == "github":
        return [("github", u) for u in _github_urls()]
    if ch == "gitee":
        return [("gitee", u) for u in _gitee_urls()]
    return ([("gitee", u) for u in _gitee_urls()]
            + [("github", u) for u in _github_urls()])


def _updater_cmd(argv):
    """打包版优先用 StatGI_Updater.exe；源码版用 python 跑 updater/main.py"""
    try:
        import paths
        exe = paths.app_dir() / "StatGI_Updater.exe"
        if exe.exists():
            return [str(exe)] + list(argv)
    except Exception:
        pass
    return [sys.executable, str(UPDATER_MAIN)] + list(argv)


def current_version():
    try:
        from app_info import VERSION
        return str(VERSION)
    except Exception:
        return "0"


def _run_json_lines(argv):
    p = subprocess.run(_updater_cmd(argv), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=600)
    out = []
    for line in (p.stdout or "").splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out, p.returncode, (p.stderr or "")


def check(channel="auto", bust_cache=True):
    """检测更新 → (info, used, reason)，跟旧 qt_update.check 同签名"""
    try:
        lines, rc, err = _run_json_lines(
            ["check", "--channel", str(channel or "auto"),
             "--current", current_version()])
        r = lines[-1] if lines else {}
        if not r.get("ok"):
            return None, "", str(r.get("reason") or "network")
        info = {"version": r.get("version", ""), "notes": r.get("notes", ""),
                "url": r.get("url", ""), "is_newer": bool(r.get("is_newer")),
                "channel": r.get("channel", ""), "update": r.get("update")}
        return info, info["channel"], ""
    except Exception:
        return None, "", "network"


def reason_text(reason):
    return {"rate": "被限流了（同一个网络短时间查太多次），过一会儿再试",
            "network": "连不上（检查一下网络 / 代理）",
            "notfound": "渠道里没找到版本文件（可能还没推上去）"}.get(
                reason, "未知原因")


def update_info_from(ver_json):
    if not isinstance(ver_json, dict):
        return None
    u = ver_json.get("update")
    if not isinstance(u, dict):
        return None
    srcs = u.get("sources")
    if not isinstance(srcs, list) or not srcs:
        return None
    good = [s for s in srcs if isinstance(s, dict)
            and isinstance(s.get("parts"), list) and s["parts"]]
    if not good:
        return None
    return {"size": int(u.get("size") or 0),
            "sha256": str(u.get("sha256") or "").strip().lower(),
            "sources": good}


def work_dir():
    import paths
    return paths.app_dir() / "data" / "_update"


def prepare(update, on_log=None, on_progress=None):
    """下载+校验+解压交给更新器；返回新版本目录（失败抛异常）"""
    wd = work_dir()
    wd.mkdir(parents=True, exist_ok=True)
    uf = wd / "update.json"
    uf.write_text(json.dumps(update, ensure_ascii=False), encoding="utf-8")
    p = subprocess.Popen(
        _updater_cmd(["prepare", "--update", str(uf), "--work-dir", str(wd)]),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace")
    new_dir = None
    err = None
    for line in p.stdout:
        line = line.strip()
        if not line.startswith("{"):
            if on_log and line:
                on_log(line)
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        t = obj.get("t")
        if t == "log":
            if on_log:
                on_log(obj.get("msg", ""))
        elif t == "progress":
            if on_progress:
                on_progress(int(obj.get("done", 0)), int(obj.get("total", 0)))
        elif t == "done":
            new_dir = obj.get("dir")
        elif t == "error":
            err = obj.get("msg", "更新失败")
    p.wait()
    if err or not new_dir:
        raise Exception(err or "更新器提前退出")
    return Path(new_dir)


def launch_install(staging_dir, exe_name="StatGI.exe"):
    """启动更新器去替换（等本进程退出后动手、完事重新打开程序）"""
    CREATE_NEW_CONSOLE = 0x00000010
    CREATE_NEW_PROCESS_GROUP = 0x00000200
    import paths
    argv = ["install", "--app-dir", str(paths.app_dir()),
            "--staging", str(staging_dir), "--exe", exe_name,
            "--wait-pid", str(os.getpid())]
    try:
        subprocess.Popen(
            _updater_cmd(argv), cwd=str(paths.app_dir()),
            creationflags=CREATE_NEW_CONSOLE | CREATE_NEW_PROCESS_GROUP,
            close_fds=True)
        return True
    except Exception:
        return False


def write_updater(staging_dir):
    """旧接口名（现在不用 bat 了）：返回 staging 目录"""
    return staging_dir


def launch_updater(staging_dir, exe_name="StatGI.exe"):
    return launch_install(staging_dir, exe_name)


def force_quit_soon(seconds=3.0):
    def _die():
        time.sleep(seconds)
        os._exit(0)
    threading.Thread(target=_die, daemon=True).start()


def cleanup():
    try:
        import paths
        _run_json_lines(["cleanup", "--app-dir", str(paths.app_dir())])
    except Exception:
        pass
