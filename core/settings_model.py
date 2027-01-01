# -*- coding: utf-8 -*-
"""统一配置对象 Settings —— 把原来到处传的裸 dict 收成一个类。

旧代码大量写法是 `settings.get("tick_interval", 100)`、`settings["enable_mora"]`，
一次性全改会动 40 多个文件。所以 **Settings 是 dict 的子类**：
旧的 `.get()` / `[]` / `update()` 全部照旧可用 ✓，新代码可以用：

    s = config_manager.load_settings()
    s.tick_interval            # 属性访问；缺省回落到 DEFAULT_SETTINGS 里的默认值
    s.only_foreground          # 同上
    s.get_int("tick_interval", 100)    # 带类型读取；坏值自动回落默认
    s.get_bool("enable_mora")
    s.set("enable_mora", False)
    s.to_dict()                # 纯 dict（存盘 / 传给旧代码）

键的默认值在构造时传进来（config_manager.DEFAULT_SETTINGS），
所以“默认值只有一份”，不会到处抄。
"""


class Settings(dict):
    """配置对象。dict 子类 + 属性访问 + 类型化读取 + 防写错键名。"""

    def __init__(self, data=None, defaults=None):
        super().__init__()
        object.__setattr__(self, "_defaults",
                           dict(defaults) if defaults is not None else {})
        if data:
            self.update(data)

    # ---------- 基本信息 ----------
    @property
    def defaults(self):
        """键的默认值表（只读用）。"""
        return dict(self._defaults)

    @property
    def raw(self):
        """底下那份 dict（跟旧代码共用同一个对象）。"""
        return self

    def to_dict(self):
        """纯 dict（存盘 / 交给只认 dict 的旧代码）。"""
        return dict(self)

    # ---------- 属性访问 ----------
    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        if name in self:
            return self[name]
        if name in self._defaults:
            return self._defaults[name]
        raise AttributeError(f"没有这个设置项：{name}")

    def __setattr__(self, name, value):
        if name.startswith("_"):
            object.__setattr__(self, name, value)
            return
        if name in self._defaults or name in self:
            self[name] = value
            return
        raise AttributeError(f"未知设置项：{name}（拼错了？）")

    # ---------- 写 ----------
    def set(self, key, value):
        """改一个设置项。"""
        self[key] = value
        return value

    # ---------- 类型化读取（坏值回落默认值） ----------
    def _dflt(self, key, default):
        if default is not None:
            return default
        return self._defaults.get(key)

    def get_int(self, key, default=None):
        d = self._dflt(key, default)
        try:
            return int(self.get(key, d))
        except Exception:
            try:
                return int(d)
            except Exception:
                return 0

    def get_float(self, key, default=None):
        d = self._dflt(key, default)
        try:
            return float(self.get(key, d))
        except Exception:
            try:
                return float(d)
            except Exception:
                return 0.0

    def get_bool(self, key, default=None):
        v = self.get(key, self._dflt(key, default))
        if isinstance(v, str):
            return v.strip().lower() in ("1", "true", "yes", "on")
        return bool(v)

    def get_str(self, key, default=None):
        v = self.get(key, self._dflt(key, default))
        return "" if v is None else str(v)
