# -*- coding: utf-8 -*-
"""统一事件契约 —— 识别（OCR / 外部模块）→ 记账 之间传的就是这种 dict。

以前「OCR 走 detector._apply_event、外部模块走 detector.apply_external」两条路
各自造事件、各自调 ledger；现在两边都先过这里的 `normalize()`，再走**同一个**
`Detector._apply_event()`（`use_tracker` 决定要不要过时间窗去重）。

事件形状（最少要有 type；其余缺的由 normalize 补）：

    {
      "type":   "mora" | "material" | "artifact" | "kill",
      "key":    去重用的稳定标识
                mora→"mora" / artifact→"artifact" / kill→"kill"
                material→"material:<名字>"
      "name":   名字（摩拉 / 狗粮 / 击杀可以没有）
      "count":  数量（mora / artifact 恒 1；material ≥1；kill = 击杀数）
      "amount": 仅 mora：金额
      "category": 仅 material：类别（"monster" / "normal"，缺省 "monster"）
      "raw":    原始文本（识别日志里记）
    }
"""

EVENT_TYPES = ("mora", "material", "artifact", "kill")


def build_key(ev):
    """按事件类型给出稳定的去重 key（缺 key 时用）。"""
    if not isinstance(ev, dict):
        return ""
    t = ev.get("type")
    if t == "mora":
        return "mora"
    if t == "artifact":
        return "artifact"
    if t == "kill":
        return "kill"
    if t == "material":
        name = str(ev.get("name") or "").strip()
        return ("material:" + name) if name else ""
    return str(ev.get("key") or "")


def normalize(ev):
    """把事件补全成契约形状（**不修改传进来的那份**，返回新 dict）。不合法 → None。"""
    if not isinstance(ev, dict):
        return None
    t = str(ev.get("type") or "").strip().lower()
    if t not in EVENT_TYPES:
        return None
    out = dict(ev)
    out["type"] = t
    if t == "mora":
        try:
            out["amount"] = int(out.get("amount", 0) or 0)
        except Exception:
            return None
        out["count"] = 1
        out["key"] = "mora"
    elif t == "material":
        out["name"] = str(out.get("name") or "").strip()
        if not out["name"]:
            return None
        try:
            out["count"] = max(1, int(out.get("count", 1) or 1))
        except Exception:
            out["count"] = 1
        if not out.get("category"):
            out["category"] = "monster"
        out["key"] = "material:" + out["name"]
    elif t == "artifact":
        out["count"] = 1
        out["key"] = "artifact"
    elif t == "kill":
        try:
            out["count"] = max(1, int(out.get("count", 1) or 1))
        except Exception:
            out["count"] = 1
        out["key"] = "kill"
        out["elite"] = bool(out.get("elite", False))   # 精英怪？
        out["elite"] = bool(out.get("elite", False))   # 精英怪？
    if "raw" not in out:
        out["raw"] = ""
    return out


# ------------------------------------------------------------ 构造器
def make_mora(amount, raw=""):
    return {"type": "mora", "key": "mora", "amount": int(amount),
            "count": 1, "raw": str(raw or "")}


def make_material(name, count=1, category="monster", raw=""):
    name = str(name or "").strip()
    return {"type": "material", "key": "material:" + name, "name": name,
            "count": int(count), "category": str(category or "monster"),
            "raw": str(raw or "")}


def make_artifact(cnt=1, raw=""):
    return {"type": "artifact", "key": "artifact", "count": 1,
            "raw": str(raw or "")}


def make_kill(count=1, raw="", elite=False):
    return {"type": "kill", "key": "kill", "name": "",
            "count": int(count), "elite": bool(elite),
            "raw": str(raw or "")}


# ------------------------------------------------------------ 给事件流用
def public_view(event_tuple, ev):
    """(时间戳, 描述) + 规范化后的事件 → 事件流 / 界面要的结构化记录。"""
    ts, desc = (None, "")
    try:
        if event_tuple:
            ts, desc = event_tuple[0], str(event_tuple[1] or "")
    except Exception:
        pass
    d = {"t": ts, "desc": desc,
         "type": ev.get("type", ""),
         "key": ev.get("key", ""),
         "name": ev.get("name", ""),
         "count": int(ev.get("count", 1) or 1)}
    if ev.get("type") == "mora":
        d["amount"] = int(ev.get("amount", 0) or 0)
    if ev.get("type") == "kill":
        d["elite"] = bool(ev.get("elite", False))
    if ev.get("type") == "kill":
        d["elite"] = bool(ev.get("elite", False))
    if ev.get("category"):
        d["category"] = ev["category"]
    return d
