# -*- coding: utf-8 -*-
"""
设置管理模块
负责读写 config/settings.json
（识别区域、各种选项都保存在这里）
"""
import json
from pathlib import Path
import paths
import os
from settings_model import Settings

# 项目根目录（打包成 EXE 后自动变成 EXE 所在文件夹）
BASE_DIR = paths.app_dir()
CONFIG_DIR = BASE_DIR / "config"
SETTINGS_FILE = CONFIG_DIR / "settings.json"

# ---- 档位表（界面下拉框用，两个版本共用这一份）----
# 名字统一成 4 档：性能 / 标准 / 省电 / 极致省电
#   文字识别频率：数值是毫秒，**越小越频繁**（越频繁越吃 CPU）
#   画面变化灵敏度：数值是变化阈值，**越小越灵敏**（越灵敏越吃 CPU）
# 两处名字一致，用户不用分别记两套叫法。
OCR_LEVELS = [("性能", 100), ("标准", 150), ("省电", 250), ("极致省电", 500)]
CHANGE_LEVELS = [("性能", 1.0), ("标准", 2.0), ("省电", 4.0), ("极致省电", 8.0)]

DEFAULT_OCR_LEVEL = "标准"          # = 150ms
DEFAULT_CHANGE_LEVEL = "标准"       # = 2.0

# 默认设置（第一次运行时使用）
DEFAULT_SETTINGS = {
    "region": None,      # 识别区域 {"x":.., "y":.., "w":.., "h":..}，屏幕绝对坐标
    "monitor": 1,        # 显示器编号（暂时固定用主显示器）
    "api_port": 8765,    # 直播数据接口端口（OBS 浏览器源用）
    "event_end_window": 1.5,   # 事件去重窗口（秒）：提示消失多久后算新事件
    "change_threshold": 2.0,   # 画面变化检测灵敏度（越小越敏感）=「标准」
    "safety_interval": 1.5,    # 无变化时的保底检测间隔（秒）
    # 检测间隔（毫秒）：**每多少毫秒去看一眼画面**（= 截图频率）。
    # 2026-09-30 由 50 改成 100（= 每秒 10 次，原来 20 次）。
    # 为什么改：看一眼画面 = 截一次游戏窗口的图，实测 1920×1080 要 27ms，
    # 20 次/秒就是半个多核心，而且每秒叫游戏配合截图 20 次会拖 low 帧。
    # 比对只花 0.17ms；文字识别另有 ocr_interval（150ms）管着，不受影响。
    # 代价只是"捡到东西晚 0.05 秒记账"，用户实测无感。
    "tick_interval": 100,
    "ocr_interval": 150,       # 文字识别节流（毫秒）=「标准」
    "change_level": "标准",    # 画面变化灵敏度（界面显示用；真正生效的是 change_threshold）
    # 识别开关（文字识别：想统计什么就开什么）
    "enable_mora": True,             # 识别摩拉
    # 摩拉单次计数上限：单次读数超过它就当"误读"丢掉（不统计）。
    # 为什么需要：战斗时角色伤害数字会跟摩拉读数重叠，OCR 可能一次读到
    # 「摩拉 12500」这种，把统计直接顶上天（几万甚至几十万）。
    # 0 = 不限制（老行为）。
    "mora_max_amount": 3000,
    "enable_material": True,         # 识别怪物素材
    "enable_artifact": True,         # 识别圣遗物（狗粮）
    "log_detections": True,          # 每统计一笔就写进 data/识别日志/（一次运行一个文件）
    "materials_lib_version": 0,      # 材料库版本：低于 materials_db.LIB_VERSION 就重置一次
    "only_foreground": True,       # 只在原神窗口在前台时识别（切到其他应用停止识别）
    # 开发者选项（默认隐藏，不采集，不影响普通用户）
    "developer_mode": False,       # 开发者模式（开启后显示开发者选项）
    "dataset_enabled": False,      # AI 样本采集开关
    "dataset_path": "",            # 样本保存目录（空=默认 %LOCALAPPDATA%/StatGI/dataset）
    "save_debug": False,           # 自动保存诊断截图（已停用：识别完不留文件；手动诊断仍可用）
    "close_behavior": "ask",       # 点 ✕ 时：ask=每次询问 / tray=最小化到托盘 / exit=直接退出
    # 外观设置（改后重启程序生效；预设名见 theme.py）
    "bg_color": "经典深黑",          # 背景色：预设名 或 #RRGGBB
    "accent_color": "经典蓝",        # 强调色：预设名 或 #RRGGBB
    "bg_image": "",                 # 自定义背景图片路径（空=纯色背景）
    "bg_dim": 0.0,                  # 背景图压暗程度（0~0.6，照片类背景图看不清字时用）
    "sidebar_glass": True,          # 左侧栏是否模糊（需要先设置背景图片）
    "panel_opacity": 0.5,           # 面板（卡片/侧边栏/按钮）透明度：0=全透明，1=不透明
    # 界面整体缩放：1.0 / 1.1 / 1.25（高分屏字太小时放大用）。
    # ⚠ 它是在**启动时**设 QT_SCALE_FACTOR 生效的 —— 改完要重启软件。
    "ui_scale": 1.0,
    # 停止监测时弹一个"本次小结"（时长 + 摩拉 / 材料 / 狗粮）
    "stop_summary": True,
    # ---- 精确模式（外部数据源模块）----
    # 开了之后：装了模块且模块心跳新鲜时，**OCR 整条停掉**，改喂模块事件；
    # 模块掉线 30 秒自动回退 OCR。默认关。
    # ⚠ 主程序**不注入、不读游戏内存** —— 模块是用户自己另外下载的独立进程，
    #   风险由使用者自担（见 _morph\外部数据源模块_设计.md）。
    "precise_mode": False,
    "inject_disclaimer_agreed": False,   # 已同意「注入识别」免责声明
    # 模块没覆盖到的类别用 OCR 兜底（默认关 = 完全按"模块在线就停 OCR"的口径）
    "precise_fallback_ocr": False,
    # 桌面悬浮窗（统计条）：图标 + 开关 + 位置。
    # 外观样式（大小/圆角/底色/描边/颜色…）在 data/bar_items.json，见 bar_items.py
    "stat_bar": {
        "slot1": "_bar_slot1.png",   # 摩拉（内置）
        "slot2": "_bar_slot2.png",   # 材料（内置）
        "slot3": "_bar_slot3.png",   # 狗粮（内置）
        "slot4": "",                 # 监测时间（默认没图标，只显示文字）
        "always_on_top": True,       # 是否置顶
        "opacity": 1.0,              # 整体透明度（0.2~1.0，1.0=不透明）
        "show_slot1": True,          # 是否显示「摩拉」格
        "show_slot2": True,          # 是否显示「材料」格
        "show_slot3": True,          # 是否显示「狗粮」格
        "show_slot4": False,         # 是否显示「监测时间」格（OBS 那条有，桌面默认不显示）
    },
    "rollover_hour": 0,              # 换日时间（0=自然日；4=凌晨4点换日）
    "rollover_enabled": True,        # 换日刷新数据总开关（关掉就一直累着，不换日）
    # 黑名单 / 白名单：决定「识别到了要不要记账」（跟 names_db 的识别名单是两件事）
    #   _white = 只记名单里的；_black = 名单里的一律不记；白名单优先
    #   enabled 开着但 names 为空 = 什么都不记，离开设置页时会弹窗提醒并自动关掉
    # 结构见 filters_db.LISTS
    "records": {
        "filters": {
            "material_white": {"enabled": False, "names": []},
            "material_black": {"enabled": False, "names": []},
            "artifact_white": {"enabled": False, "names": []},
            "artifact_black": {"enabled": False, "names": []},
        },
    },
    "obs_api_enabled": True,         # 直播数据接口总开关（OBS 那个，改了立刻生效）
    "hotkey": "关闭",                # 全局热键：开始/停止监测
    "hotkey_bar": "关闭",            # 全局热键：显示/隐藏统计条
    "update_channel": "auto",        # 检测更新走哪个渠道：auto / gitee / github
}


def load_settings():
    """读取设置；文件不存在或损坏时返回默认设置。返回 Settings 对象（dict 子类）"""
    if SETTINGS_FILE.exists():
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            merged = dict(DEFAULT_SETTINGS)
            merged.update(data)
            # 迁移旧版设置：close_to_tray(布尔) → close_behavior(三态)
            if "close_to_tray" in data and "close_behavior" not in data:
                merged["close_behavior"] = "tray" if data["close_to_tray"] else "exit"
            return Settings(merged, defaults=DEFAULT_SETTINGS)
        except Exception:
            return Settings(dict(DEFAULT_SETTINGS), defaults=DEFAULT_SETTINGS)
    return Settings(dict(DEFAULT_SETTINGS), defaults=DEFAULT_SETTINGS)


def save_settings(settings):
    """保存设置到 config/settings.json

    ★ 2026-10-13 加的**测试硬闸**：`smoke_env` 会设环境变量
      `STATGI_SMOKE_TMP`；只要这个变量在，就往死里拦 —— 发现要写真实路径
      直接拒绝并报出来。

    为什么加：这天连着两次发现**调试/测试脚本把 autostart 状态写进了
    用户的真配置**（都是我自己的渲染脚本干的）。路径打桩 + 退出兜底还不够，
    这里再加一道"物理拦截"，让这种事**不可能**发生。
    """
    guard = os.environ.get("STATGI_SMOKE_TMP")
    if guard:
        try:
            target = str(Path(SETTINGS_FILE).resolve()).lower()
            root = str(Path(guard).resolve()).lower()
        except Exception:
            target = root = ""
        if target and root and not target.startswith(root):
            print(f"⚠ [测试硬闸] 拒绝把设置写进真实路径：{target}", flush=True)
            return False
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(
        json.dumps(settings, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
