# -*- coding: utf-8 -*-
"""精确模式（外部数据源模块）服务层 —— 接收侧 + 安装 + 进程控制。

设计见 `_morph\\外部数据源模块_设计.md`。三条铁律：

1. **主程序绝不碰游戏进程。** 这里只做两件事：读模块写出来的文件、拉起/停掉
   模块自己的进程。注入/hook 全在模块里，模块由用户自己下载、自己承担风险。
2. **模块在线时识别循环整条停掉**（在 `svc_capture.run_detector` 里做），
   掉线 30 秒自动回退 OCR。
3. **规则只有一份。** 模块事件**不自己写一套校验**，而是交给
   `detector.apply_external()` → 走和 OCR 完全相同的
   名单判定 / 错字纠正 / 黑白名单 / enable_* 开关 / 未登记日志。

模块 ↔ 主程序 的数据契约（契约版本 `CONTRACT_V`）：

    data/import/pickups.jsonl      每行一个事件（模块追加写，主程序尾随读）
    data/import/module_status.json 心跳（模块每 10 秒写一次）

事件格式见 `parse_event()` 的说明；心跳格式见 `status()`。
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import paths

# ---------------------------------------------------------------- 契约常量
CONTRACT_V = 1                 # 数据契约版本；模块不认/主程序不认都按"忽略"处理
HEARTBEAT_TIMEOUT = 30.0       # 心跳超过这么久没更新 → 视为掉线
GRACE_SECONDS = 30.0           # 掉线后不立刻切回 OCR，给模块重启留的宽限（防抖）
POLL_SECONDS = 0.5             # 精确模式下识别循环的轮询间隔（秒）
MAX_COUNT = 9999               # 单笔数量上限（明显不合理的直接丢，防止脏数据灌进统计）
MAX_LINE = 4096                # 单行超长直接跳过（防手滑写坏文件把内存撑爆）
MODULE_NAME = "精确模式"
MANIFEST_REL = "发布版/公告/module.json"       # 模块清单（放仓库里，跟公告同一套 raw 机制）
UA = {"User-Agent": "StatGI"}

_GITEE_REPO = "Cash553/stat-genshin-impact"
_GH_REPO = "Cash-553/stat-genshin-impact"
_MANIFEST_Q = urllib.parse.quote(MANIFEST_REL)

# 清单的 raw 地址（跟 qt_update / qt_notice 一样的顺序：Gitee 优先、GitHub 兜底）
MANIFEST_URLS = [
    ("gitee", f"https://gitee.com/{_GITEE_REPO}/raw/main/{_MANIFEST_Q}"),
    ("gitee-raw", f"https://raw.giteeusercontent.com/{_GITEE_REPO}/raw/main/{_MANIFEST_Q}"),
    ("github", f"https://raw.githubusercontent.com/{_GH_REPO}/main/{_MANIFEST_Q}"),
]


# ---------------------------------------------------------------- 路径
def base_dir():
    """程序根目录（打包后 = exe 旁边）"""
    return paths.app_dir()


def import_dir(base=None):
    return Path(base or base_dir()) / "data" / "import"


def events_path(base=None):
    return import_dir(base) / "pickups.jsonl"


def status_path(base=None):
    return import_dir(base) / "module_status.json"


def modules_dir(base=None):
    return Path(base or base_dir()) / "modules"


def module_dir(base=None):
    return modules_dir(base) / MODULE_NAME


# ---------------------------------------------------------------- 内置模块（GenshinTracker）
BUNDLED_LAUNCHER = "GenshinTrackerLauncher.exe"


def is_bundled(base=None):
    """是不是随程序内置的精确模式模块（GenshinTracker）"""
    try:
        return (module_dir(base) / BUNDLED_LAUNCHER).is_file()
    except Exception:
        return False


def captures_dir(base=None):
    return module_dir(base) / "captures"


def session_files(base=None):
    """GenshinTracker 的会话事件文件（injected-<时间>.ndjson，新的在后）"""
    try:
        d = captures_dir(base)
        if not d.is_dir():
            return []
        out = [x for x in d.glob("injected-*.ndjson")
               if not x.name.endswith(".commands.ndjson")]
        out.sort(key=lambda x: x.name)
        return out
    except Exception:
        return []


_ITEM_MAP_CACHE = {"key": None, "map": None}


def item_map(base=None):
    """item_id → {name, category, virtual, ...}（内置模块的对照表，带缓存）"""
    try:
        f = module_dir(base) / "data" / "item_id_map.json"
        if not f.is_file():
            return {}
        key = (str(f), f.stat().st_mtime)
        if _ITEM_MAP_CACHE["key"] == key and _ITEM_MAP_CACHE["map"] is not None:
            return _ITEM_MAP_CACHE["map"]
        d = json.loads(f.read_text(encoding="utf-8"))
        d = d if isinstance(d, dict) else {}
        _ITEM_MAP_CACHE["key"] = key
        _ITEM_MAP_CACHE["map"] = d
        return d
    except Exception:
        return {}


def install_record_path(base=None):
    """安装记录（主程序写的，不是模块写的）"""
    return module_dir(base) / ".statgi_module.json"


def ensure_import_dir(base=None):
    d = import_dir(base)
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    return d


# ---------------------------------------------------------------- 心跳 / 状态
def read_status_file(base=None):
    """读模块心跳文件；读不到/坏了返回 None（**不抛异常**）"""
    p = status_path(base)
    try:
        if not p.is_file():
            return None
        d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        return d if isinstance(d, dict) else None
    except Exception:
        return None


def status(base=None, now=None):
    """当前精确模式状态（给界面显示 + 给识别循环判断）。

    返回 dict：
        state   : "off"（没装/没开）| "installed"（装了但没运行）
                  | "online"（心跳新鲜）| "stale"（有心跳但过期）
        ack     : 用户有没有确认过风险（由调用方传 settings，这里只报文件层面）
        mod/version/contract : 模块自报的信息
        age     : 心跳距今多少秒（None = 没有心跳）
        unread  : 还没被读走的事件行数（估算，用于界面提示）
    """
    now = time.time() if now is None else now
    inst = installed(base)
    hb = read_status_file(base)
    out = {
        "state": "installed" if inst else "off",
        "mod": "", "version": (inst or {}).get("version", ""),
        "contract": (inst or {}).get("contract", CONTRACT_V),
        "note": "", "age": None,
        "dir": str(module_dir(base)) if inst else "",
    }
    if hb:
        alive = hb.get("alive_at")
        try:
            age = max(0.0, now - float(alive) / 1000.0)
        except Exception:
            age = None
        out["mod"] = str(hb.get("mod", "") or "")
        out["note"] = str(hb.get("note", "") or "")
        out["age"] = age
        if age is not None and age <= HEARTBEAT_TIMEOUT:
            out["state"] = "online"
        else:
            out["state"] = "stale"
    elif is_bundled(base):
        # 内置模块没有心跳文件：用"进程在跑 / 会话文件刚写过"判断在线
        age = None
        try:
            files = session_files(base)
            if files:
                age = max(0.0, now - files[-1].stat().st_mtime)
        except Exception:
            pass
        out["age"] = age
        out["mod"] = "GenshinTracker"
        if module_running(base) or (age is not None and age <= HEARTBEAT_TIMEOUT):
            out["state"] = "online"
        elif age is not None:
            out["state"] = "stale"
    return out


def online(base=None, now=None):
    """模块是否在线（心跳新鲜）"""
    return status(base, now)["state"] == "online"


# ---------------------------------------------------------------- 事件解析
def parse_event(obj):
    """契约 JSON 对象 → 规范化事件 dict；不合法返回 (None, 原因)。

    契约（字段名固定，多余的忽略）：

        {"v":1, "t":毫秒时间戳, "name":"霓裳花", "count":1,
         "kind":"material|artifact|mora|other", "src":"pickup|chest|...",
         "conf":1.0, "mod":"harvest-0.1"}

    `v` 不认识 / `name` 空 / `count` 不是 1~MAX_COUNT 的整数 → 丢掉并计数。
    `t` 缺失时用"读到它的时间"兜底（不能让整条丢，宁可时间不准）。
    """
    if not isinstance(obj, dict):
        return None, "不是对象"
    try:
        v = int(obj.get("v", CONTRACT_V))
    except Exception:
        return None, "v 不是整数"
    if v != CONTRACT_V:
        return None, f"契约版本不认识（{v}，本程序认 {CONTRACT_V}）"
    name = str(obj.get("name", "") or "").strip()
    kind = str(obj.get("kind", "") or "").strip().lower()
    if not name and kind not in ("mora", "kill"):
        return None, "name 为空"
    try:
        count = int(obj.get("count", 1))
    except Exception:
        return None, "count 不是整数"
    if count < 1 or count > MAX_COUNT:
        return None, f"count 不合理（{count}）"
    if len(name) > 32:
        return None, "name 太长"
    t = obj.get("t")
    try:
        t = float(t)
        t = t / 1000.0 if t > 1e11 else t      # 毫秒 → 秒（>1e11 才当毫秒）
    except Exception:
        t = None
    try:
        conf = float(obj.get("conf", 1.0))
    except Exception:
        conf = 1.0
    if kind == "mora":
        name = name or "摩拉"
    elif kind == "kill":
        pass
    elif kind in ("", "material", "other"):
        kind = "material"
    elif kind != "artifact":
        kind = "material"
    out = {
        "v": v, "t": t, "name": name, "count": count, "kind": kind,
        "src": str(obj.get("src", "") or ""), "conf": max(0.0, min(1.0, conf)),
        "mod": str(obj.get("mod", "") or ""),
    }
    if kind == "kill":
        # 精英怪标记（GenshinTracker 的 kill 事件带 is_elite）
        v_el = obj.get("elite", obj.get("is_elite", False))
        out["elite"] = (v_el is True
                        or str(v_el).strip().lower() in ("1", "true", "yes"))
    return out, ""


class EventSource:
    """尾随读取 `data/import/pickups.jsonl`。

    为什么要"尾随 + 偏移"而不是每次重读整个文件：模块可能挂机几小时、
    文件会涨到几万行，每次重读既慢又会重复记账。

    三个必须处理的坏情况：
        · 文件被**截断/轮转**（模块重启时可能重建）→ 长度变小就从头读
        · 最后一行只写了一半（模块正在写）→ 留到下次，不能当半条事件用
        · 行内容坏了 / 超长 → 跳过并计数，不能把整条链路带崩
    """

    def __init__(self, base=None, start_at_end=True, enabled=True):
        self.base = base
        self.enabled = bool(enabled)
        self._pos = 0
        self._partial = ""
        self._inode = None
        self.last_event_at = 0.0      # 最近一次真收到事件的时刻
        self.stats = {"ok": 0, "bad": 0, "skip": 0, "conn": 0}
        self.last_reason = ""
        self._mod_cur = None          # 内置模块：当前跟的会话文件
        self._mod_start_at_end = bool(start_at_end)
        if start_at_end:
            # 启动时**从文件末尾开始**：之前那些是上次运行的旧事件，
            # 不能开机就补记一遍（用户没在监测）
            try:
                p = events_path(base)
                if p.is_file():
                    self._pos = p.stat().st_size
                    self._inode = p.stat().st_ino
            except Exception:
                self._pos = 0
            if is_bundled(base):
                # 内置模块：从最新的会话文件末尾开始，不补记旧事件
                try:
                    files = session_files(base)
                    if files:
                        self._mod_cur = files[-1]
                        self._pos = files[-1].stat().st_size
                        self._inode = files[-1].stat().st_ino
                except Exception:
                    pass

    # ---------- 状态 ----------
    def state(self, now=None):
        st = status(self.base, now)
        if not self.enabled:
            st["state"] = "off"
        return st

    def online(self, now=None):
        """模块是不是"正在供数"。

        两个判据取或：
            ① 心跳新鲜（模块规规矩矩写了 module_status.json）
            ② **最近 30 秒真收到过事件** —— 万一模块忘了写心跳，
               也不能让 OCR 同时跑着，否则同一笔会被记两遍。
        """
        if not self.enabled:
            return False
        now = time.time() if now is None else now
        if self.state(now)["state"] == "online":
            return True
        return (now - self.last_event_at) <= HEARTBEAT_TIMEOUT

    # ---------- 读 ----------
    def read_new(self):
        """返回 (事件列表, 说明)。事件是 `parse_event` 规范化后的 dict。"""
        if is_bundled(self.base):
            try:
                return self._read_module_new()
            except Exception as e:
                return [], f"读模块事件失败：{type(e).__name__}: {e}"
        p = events_path(self.base)
        try:
            if not p.is_file():
                return [], ""
            st = p.stat()
            if self._inode is not None and st.st_ino != self._inode:
                self._pos, self._partial = 0, ""      # 换了文件（重建/轮转）
            if st.st_size < self._pos:
                self._pos, self._partial = 0, ""      # 被截断了
            self._inode = st.st_ino
            if st.st_size == self._pos:
                return [], ""
            with open(p, "rb") as f:
                f.seek(self._pos)
                raw = f.read()
                self._pos = f.tell()
        except FileNotFoundError:
            return [], ""
        except Exception as e:
            return [], f"读事件文件失败：{type(e).__name__}: {e}"

        text = self._partial + raw.decode("utf-8", errors="replace")
        lines = text.split("\n")
        self._partial = lines.pop() if lines else ""      # 最后一段可能没写完
        if len(self._partial) > MAX_LINE:
            self._partial = ""
            self.stats["skip"] += 1

        out, reasons = [], []
        for ln in lines:
            ln = ln.strip()
            if not ln:
                continue
            if len(ln) > MAX_LINE:
                self.stats["skip"] += 1
                continue
            try:
                obj = json.loads(ln)
            except Exception:
                self.stats["bad"] += 1
                continue
            ev, why = parse_event(obj)
            if ev is None:
                self.stats["bad"] += 1
                if why and why not in reasons:
                    reasons.append(why)
                continue
            ev["raw"] = ln[:200]          # 识别日志里存一行原文，方便事后查
            out.append(ev)
        self.stats["ok"] += len(out)
        if out:
            self.stats["conn"] += 1
            self.last_event_at = time.time()
        self.last_reason = "；".join(reasons[:2])
        return out, self.last_reason

    # ---------- 内置模块（GenshinTracker）的读法 ----------
    def _read_module_new(self):
        r"""尾随 GenshinTracker 的 captures\injected-*.ndjson，把 item 事件换成 StatGI 事件。"""
        files = session_files(self.base)
        if not files:
            return [], ""
        latest = files[-1]
        try:
            st = latest.stat()
        except Exception:
            return [], ""
        if self._mod_cur is None:
            self._mod_cur = latest
            self._pos, self._partial = ((st.st_size, "") if self._mod_start_at_end
                                        else (0, ""))
            self._inode = st.st_ino
        elif str(latest) != str(self._mod_cur):
            self._mod_cur = latest
            self._pos, self._partial = 0, ""
            self._inode = st.st_ino
        if st.st_size < self._pos:
            self._pos, self._partial = 0, ""
        if st.st_size == self._pos:
            return [], ""
        with open(latest, "rb") as f:
            f.seek(self._pos)
            raw = f.read()
            self._pos = f.tell()
        text = self._partial + raw.decode("utf-8", errors="replace")
        lines = text.split("\n")
        self._partial = lines.pop() if lines else ""
        if len(self._partial) > MAX_LINE:
            self._partial = ""
            self.stats["skip"] += 1
        out, reasons = [], []
        for ln in lines:
            ln = ln.strip()
            if not ln:
                continue
            if len(ln) > MAX_LINE:
                self.stats["skip"] += 1
                continue
            try:
                obj = json.loads(ln)
            except Exception:
                self.stats["bad"] += 1
                continue
            ev, why = self._conv_module_event(obj)
            if ev is None:
                if why:
                    self.stats["bad"] += 1
                    if why not in reasons:
                        reasons.append(why)
                continue
            ev["raw"] = ln[:200]
            out.append(ev)
        self.stats["ok"] += len(out)
        if out:
            self.stats["conn"] += 1
            self.last_event_at = time.time()
        self.last_reason = "；".join(reasons[:2])
        return out, self.last_reason

    def _conv_module_event(self, obj):
        """GenshinTracker 事件 → StatGI 规范事件（item_id 查表换中文名）"""
        if not isinstance(obj, dict):
            return None, "不是对象"
        kind = str(obj.get("kind") or "")
        t = None
        ts = obj.get("ts")
        if ts:
            try:
                import datetime
                s2 = str(ts).replace("Z", "+00:00")
                t = datetime.datetime.fromisoformat(s2).timestamp()
            except Exception:
                t = None
        if kind == "kill":
            # 击杀事件：只记数量
            try:
                cnt = int(obj.get("count", 1) or 1)
            except Exception:
                cnt = 1
            v_el = obj.get("is_elite", obj.get("elite", False))
            elite = (v_el is True
                     or str(v_el).strip().lower() in ("1", "true", "yes"))
            return parse_event({"v": CONTRACT_V, "t": t, "name": "",
                                "count": cnt, "kind": "kill",
                                "elite": elite,
                                "src": "kill", "conf": 1.0,
                                "mod": "GenshinTracker"})
        if kind != "item":
            return None, f"未知事件：{kind}"
        item_id = str(obj.get("item_id") or "")
        info = item_map(self.base).get(item_id) or {}
        name = str(info.get("name") or "").strip()
        if info.get("virtual") and name != "摩拉":
            return None, ""
        if not name:
            return None, f"未知物品 #{item_id}"
        cat = str(info.get("category") or "material")
        if name == "摩拉" or item_id == "202":
            ev_kind = "mora"
        elif cat == "reliquary":
            ev_kind = "artifact"
        else:
            ev_kind = "material"
        try:
            cnt = int(obj.get("count", 1))
        except Exception:
            cnt = 1
        obj2 = {"v": CONTRACT_V, "t": t, "name": name, "count": cnt,
                "kind": ev_kind, "src": "pickup", "conf": 1.0,
                "mod": "GenshinTracker"}
        return parse_event(obj2)
    def note(self):
        """给界面用的一句话（把坏行原因也算进去）"""
        s = self.stats
        bits = [f"已收 {s['ok']} 笔"]
        if s["bad"]:
            bits.append(f"格式不对 {s['bad']} 行")
        if s["skip"]:
            bits.append(f"过长跳过 {s['skip']} 行")
        if self.last_reason:
            bits.append(self.last_reason)
        return "　".join(bits)


# ---------------------------------------------------------------- 清单
def parse_manifest(text):
    """解析模块清单 `module.json`；不合法返回 (None, 原因)"""
    try:
        d = json.loads(text) if isinstance(text, str) else text
    except Exception as e:
        return None, f"清单不是 JSON：{e}"
    if not isinstance(d, dict):
        return None, "清单不是对象"
    try:
        v = int(d.get("v", CONTRACT_V))
    except Exception:
        return None, "v 不是整数"
    if v != CONTRACT_V:
        return None, f"清单契约版本不认识（{v}）"
    ver = str(d.get("version", "") or "").strip()
    if not ver:
        return None, "清单缺 version"
    srcs = []
    for s in (d.get("sources") or []):
        if not isinstance(s, dict):
            continue
        parts = [str(u) for u in (s.get("parts") or []) if str(u).strip()]
        if parts:
            srcs.append({"label": str(s.get("label", "") or "下载"),
                         "parts": parts})
    if not srcs:
        return None, "清单里没有任何下载地址"
    try:
        size = int(d.get("size", 0) or 0)
    except Exception:
        size = 0
    return {
        "version": ver,
        "name": str(d.get("name", "") or "StatGI 精确模式模块"),
        "notes": str(d.get("notes", "") or ""),
        "size": size,
        "sha256": str(d.get("sha256", "") or "").lower(),
        "sources": srcs,
    }, ""


def fetch_manifest(timeout=20):
    """按渠道顺序拉清单；返回 (清单, 渠道名, 错误说明)"""
    last = ""
    for ch, url in MANIFEST_URLS:
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8", errors="replace")
            man, why = parse_manifest(raw)
            if man:
                return man, ch, ""
            last = f"{ch}: {why}"
        except Exception as e:
            last = f"{ch}: {type(e).__name__}: {e}"
    return None, "", last or "拉不到模块清单"


# ---------------------------------------------------------------- 下载 / 安装
def human_size(n):
    try:
        n = float(n)
    except Exception:
        return "?"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return "?"


def sha256_file(path, on_progress=None):
    h = hashlib.sha256()
    total = os.path.getsize(path)
    done = 0
    with open(path, "rb") as f:
        while True:
            b = f.read(1024 * 1024)
            if not b:
                break
            h.update(b)
            done += len(b)
            if on_progress:
                on_progress(done, total)
    return h.hexdigest()


def download(url, dest, on_progress=None, timeout=60):
    """下载一个文件（模块 zip 很小，不做分卷；要分卷再说）"""
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            b = r.read(256 * 1024)
            if not b:
                break
            f.write(b)
            done += len(b)
            if on_progress:
                on_progress(done, total)
    return dest


def _safe_extract(zf, dest):
    """解压到 dest，**挡住路径穿越**（`..\\` / 绝对路径 / 符号链接）

    模块 zip 是外部下载来的，不能无脑 extractall —— 一个 `..\\..\\x` 条目
    就能往系统目录写文件。这里逐个条目检查，越界的一个都不写。
    """
    dest = Path(dest).resolve()
    n = 0
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        if name.startswith("/") or ".." in name.split("/"):
            continue
        target = (dest / name).resolve()
        try:
            target.relative_to(dest)
        except Exception:
            continue
        if info.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(info) as src, open(target, "wb") as out:
            shutil.copyfileobj(src, out)
        n += 1
    return n


def installed(base=None):
    """已安装的模块信息；没装返回 None"""
    rec = install_record_path(base)
    try:
        if not rec.is_file():
            if is_bundled(base):
                mj = module_dir(base) / "module.json"
                d = {}
                if mj.is_file():
                    try:
                        d = json.loads(mj.read_text(encoding="utf-8",
                                                   errors="replace"))
                    except Exception:
                        d = {}
                if not isinstance(d, dict):
                    d = {}
                d = dict(d)
                d.setdefault("version", "1.0")
                d.setdefault("contract", CONTRACT_V)
                d.setdefault("launch", BUNDLED_LAUNCHER)
                d.setdefault("name", MODULE_NAME)
                return d
            return None
        d = json.loads(rec.read_text(encoding="utf-8", errors="replace"))
        if not isinstance(d, dict) or not d.get("version"):
            return None
        return d
    except Exception:
        return None


def install_zip(data, base=None, sha256="", version="", source=""):
    """把模块 zip 装到 `modules/精确模式/`；返回 (安装记录, 错误说明)

    刻意做成"先解到临时目录、校验通过再搬过去"：
    半途失败时不会留下一个装了一半的模块目录。
    """
    base = base or base_dir()
    final = module_dir(base)
    tmp = module_dir(base).with_name(MODULE_NAME + "_tmp")
    try:
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True, exist_ok=True)
        import io
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            if zf.testzip() is not None:
                return None, "压缩包损坏"
            n = _safe_extract(zf, tmp)
        if n == 0:
            return None, "压缩包里没有文件"
        # 模块自己也要带一份 module.json（里面写 contract / version / launch）
        mj = None
        for cand in tmp.rglob("module.json"):
            try:
                mj = json.loads(cand.read_text(encoding="utf-8", errors="replace"))
                break
            except Exception:
                continue
        if not isinstance(mj, dict):
            return None, "模块包里没有可用的 module.json"
        try:
            cv = int(mj.get("contract", CONTRACT_V))
        except Exception:
            cv = CONTRACT_V
        if cv != CONTRACT_V:
            return None, f"模块契约版本 {cv} 与本程序（{CONTRACT_V}）不一致"
        ver = str(mj.get("version", "") or version or "").strip() or "未知"
        rec = {
            "version": ver,
            "contract": cv,
            "name": str(mj.get("name", "") or MODULE_NAME),
            "launch": str(mj.get("launch", "") or ""),
            "sha256": sha256,
            "source": source,
            "installed_at": time.time(),
        }
        if final.exists():
            shutil.rmtree(final, ignore_errors=True)
        tmp.rename(final)
        install_record_path(base).write_text(
            json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
        return rec, ""
    except Exception as e:
        shutil.rmtree(tmp, ignore_errors=True)
        return None, f"{type(e).__name__}: {e}"


def uninstall(base=None, stop_first=True):
    """卸载模块（先停进程，再删目录）"""
    base = base or base_dir()
    if stop_first:
        stop_module(base)
    ok = True
    for d in (module_dir(base), module_dir(base).with_name(MODULE_NAME + "_tmp")):
        try:
            if d.exists():
                shutil.rmtree(d, ignore_errors=True)
        except Exception:
            ok = False
    try:
        p = Path(base) / "modules"
        if p.is_dir() and not any(p.iterdir()):
            p.rmdir()
    except Exception:
        pass
    return ok


# ---------------------------------------------------------------- 进程控制
def launcher(base=None):
    """模块的启动目标（module.json 里的 `launch`；没有就找目录里唯一的 exe）"""
    base = base or base_dir()
    d = module_dir(base)
    rec = installed(base) or {}
    rel = str(rec.get("launch", "") or "").strip()
    if rel:
        p = (d / rel).resolve()
        try:
            p.relative_to(d.resolve())
        except Exception:
            return None
        if p.is_file():
            return p
    try:
        exes = [p for p in d.rglob("*.exe")]
    except Exception:
        exes = []
    if len(exes) == 1:
        return exes[0]
    for p in exes:
        if p.stem.lower() in ("start", "launch", "run", "statgi"):
            return p
    return exes[0] if exes else None


def _pid_file(base=None):
    return module_dir(base) / ".statgi_pid"


def module_pid(base=None):
    """我们启动的模块进程 pid（模块自己起的进程不算）"""
    try:
        d = json.loads(_pid_file(base).read_text(encoding="utf-8"))
        pid = int(d.get("pid", 0))
        return pid or None
    except Exception:
        return None


def _alive(pid):
    if not pid:
        return False
    try:
        if sys.platform == "win32":
            out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                                 capture_output=True, text=True, timeout=8)
            return str(pid) in (out.stdout or "")
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def module_running(base=None):
    pid = module_pid(base)
    return bool(pid and _alive(pid))


_HEADLESS_PS1 = r"""param([string]$Dll, [string]$Game, [string]$OutFile, [string]$ResultFile)
$ErrorActionPreference = "Stop"
$result = ""
try {
  $dir = Split-Path -Parent $Dll
  Set-Location -LiteralPath $dir
  try { [Environment]::CurrentDirectory = $dir } catch {}
  $env:GENSHTRACKER_OUT = $OutFile
  Remove-Item Env:GENSHTRACKER_SECONDS -ErrorAction SilentlyContinue
  $dllEsc = $Dll.Replace('\', '\\').Replace('"', '\"')
  $src = @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class StatGIHeadless {
    [DllImport("__DLL__", CharSet=CharSet.Unicode)]
    public static extern int LaunchGameAndInject(string gamePath, string dllPath, string commandLineArgs, StringBuilder errorMessage, int errorMessageSize);
}
"@
  $src = $src.Replace("__DLL__", $dllEsc)
  Add-Type -TypeDefinition $src
  $sb = New-Object System.Text.StringBuilder 1024
  $rc = [StatGIHeadless]::LaunchGameAndInject($Game, "", "", $sb, $sb.Capacity)
  $result = "$rc`n" + $sb.ToString()
} catch {
  $result = "ERR`n" + $_.Exception.Message
}
try { Set-Content -LiteralPath $ResultFile -Value $result -Encoding UTF8 } catch {}
"""


def _game_path(base=None):
    """找原神可执行文件：launcher-path.txt → 注册表 → 默认路径（同旧启动器）"""
    d = module_dir(base)
    cands = []
    try:
        t = (d / "launcher-path.txt").read_text(encoding="utf-8", errors="ignore").strip().strip('"')
        if t:
            cands.append(t)
    except Exception:
        pass
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\miHoYo\HYP\1_1\hk4e_cn") as k:
            v, _t = winreg.QueryValueEx(k, "GameInstallPath")
            if v:
                cands.append(str(Path(str(v)) / "YuanShen.exe"))
    except Exception:
        pass
    cands.append(r"D:\miHoYo Launcher\games\Genshin Impact Game\YuanShen.exe")
    for c in cands:
        try:
            pp = Path(c)
            if pp.is_file() and pp.name.lower() in ("yuanshen.exe", "genshinimpact.exe"):
                return pp
        except Exception:
            pass
    return None


def _game_pid():
    """返回正在运行的原神进程 pid（YuanShen.exe / GenshinImpact.exe），没有返回 0"""
    if sys.platform != "win32":
        return 0
    try:
        import csv
        import io
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        for img in ("YuanShen.exe", "GenshinImpact.exe"):
            try:
                out = subprocess.run(
                    ["tasklist", "/FI", f"IMAGENAME eq {img}", "/FO", "CSV", "/NH"],
                    capture_output=True, text=True, timeout=8,
                    creationflags=flags)
            except Exception:
                continue
            for row in csv.reader(io.StringIO(out.stdout or "")):
                if len(row) >= 2 and row[0].strip().lower() == img.lower():
                    try:
                        return int(row[1])
                    except Exception:
                        pass
    except Exception:
        pass
    return 0


def start_module(base=None):
    """「注入启动」：直接启动原神并注入（不弹旧启动器窗口）。

    做法：用管理员权限（UAC 提示一次）运行一个隐藏的 PowerShell 辅助脚本，
    由脚本调用模块自带的 Launcher.dll 的 LaunchGameAndInject —— 和旧启动器
    相同的启动/注入逻辑，只是不再显示启动器窗口。主程序本身不注入、不读内存。
    返回 (游戏进程 pid, 错误说明)。
    """
    base = base or base_dir()
    pid = module_pid(base)
    if pid and _alive(pid):
        return pid, ""
    d = module_dir(base)
    dll = d / "Launcher.dll"
    if not dll.is_file():
        return None, "模块目录里找不到 Launcher.dll（精确模式模块不完整）"
    game = _game_path(base)
    if game is None:
        return None, ("找不到原神程序（YuanShen.exe）；"
                      "请在模块目录 launcher-path.txt 里写明游戏路径")
    g = _game_pid()
    if g:
        return None, "原神已经在运行，请先完全退出游戏，再点「注入启动」"
    try:
        cap = captures_dir(base)
        cap.mkdir(parents=True, exist_ok=True)
        out = cap / ("injected-" + time.strftime("%Y%m%d-%H%M%S") + ".ndjson")
    except Exception as e:
        return None, f"准备输出目录失败：{e}"
    res = d / ".statgi_launch.json"
    ps1 = d / ".statgi_headless_launch.ps1"
    try:
        try:
            res.unlink()
        except Exception:
            pass
        ps1.write_text(_HEADLESS_PS1, encoding="utf-8")
    except Exception as e:
        return None, f"写辅助脚本失败：{e}"
    ps = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                      "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    args = (f'-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden '
            f'-File "{ps1}" -Dll "{dll}" -Game "{game}" '
            f'-OutFile "{out}" -ResultFile "{res}"')
    hpid = _shell_runas(ps, d, args)
    if not hpid:
        return None, "需要管理员权限，但 UAC 被取消了"
    gpid = 0
    deadline = time.time() + 25
    while time.time() < deadline:
        gpid = _game_pid()
        if gpid:
            break
        try:
            if res.is_file():
                txt = res.read_text(encoding="utf-8", errors="ignore").strip()
                if txt:
                    head = txt.splitlines()[0].strip()
                    if head == "ERR" or (head.lstrip("-").isdigit() and head != "0"):
                        body = txt.split("\n", 1)[1].strip() if "\n" in txt else ""
                        return None, f"启动失败（{head}）：{body or '未知原因'}"
        except Exception:
            pass
        time.sleep(0.4)
    if not gpid:
        return None, "已发出启动指令，但 25 秒内没看到游戏进程（可能被拦截或路径不对）"
    try:
        _pid_file(base).write_text(
            json.dumps({"pid": gpid, "kind": "game",
                        "out": str(out), "game": str(game)}),
            encoding="utf-8")
    except Exception:
        pass
    return gpid, ""


def _shell_runas(exe, cwd, params=""):
    """用管理员身份启动 exe（弹 UAC），返回 pid；失败 0"""
    try:
        import ctypes
        from ctypes import wintypes

        class SHELLEXECUTEINFOW(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD),
                        ("fMask", wintypes.ULONG),
                        ("hwnd", wintypes.HWND),
                        ("lpVerb", wintypes.LPCWSTR),
                        ("lpFile", wintypes.LPCWSTR),
                        ("lpParameters", wintypes.LPCWSTR),
                        ("lpDirectory", wintypes.LPCWSTR),
                        ("nShow", ctypes.c_int),
                        ("hInstApp", wintypes.HINSTANCE),
                        ("lpIDList", ctypes.c_void_p),
                        ("lpClass", wintypes.LPCWSTR),
                        ("hkeyClass", wintypes.HKEY),
                        ("dwHotKey", wintypes.DWORD),
                        ("hIcon", wintypes.HANDLE),
                        ("hProcess", wintypes.HANDLE)]

        sei = SHELLEXECUTEINFOW()
        sei.cbSize = ctypes.sizeof(SHELLEXECUTEINFOW)
        sei.fMask = 0x00000040          # SEE_MASK_NOCLOSEPROCESS
        sei.lpVerb = "runas"
        sei.lpFile = str(exe)
        sei.lpParameters = str(params or "")
        sei.lpDirectory = str(cwd)
        sei.nShow = 0                 # 隐藏窗口（辅助脚本不出窗）
        if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(sei)):
            return 0
        pid = 0
        if sei.hProcess:
            pid = int(ctypes.windll.kernel32.GetProcessId(sei.hProcess) or 0)
            ctypes.windll.kernel32.CloseHandle(sei.hProcess)
        return pid
    except Exception:
        return 0


def stop_module(base=None):
    """停掉我们启动的模块进程（若是「注入启动」起的游戏进程，只清记录、不关游戏）"""
    base = base or base_dir()
    pid = module_pid(base)
    if not pid:
        return True
    kind = ""
    try:
        rec = json.loads(_pid_file(base).read_text(encoding="utf-8"))
        kind = str(rec.get("kind", "") or "")
    except Exception:
        pass
    if kind != "game":
        try:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/PID", str(pid), "/F"],
                               capture_output=True, timeout=10)
            else:
                os.kill(pid, 15)
        except Exception:
            pass
    try:
        _pid_file(base).unlink()
    except Exception:
        pass
    return True
