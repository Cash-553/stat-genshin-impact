# -*- coding: utf-8 -*-
"""识别管线服务 —— UI 只跟这里打交道，不直接 import capture / detector / ocr_engine。

第 4 步（service 层）4.4。**这是整个第 4 步风险最高的一步** ——
识别线程和 UI 线程在这里交界。

⚠ 所以分工是刻意划开的：

    **留在 `qt_core.AppState`**：线程、队列、停止事件、QTimer、生命周期
    **搬到本模块**：怎么跟识别管线说话（找窗口 / 预热 / 造 Detector /
                   跑那一轮循环 / 把设置推给正在跑的 Detector / 问一个名字是不是圣遗物）

    线程那一套一个字没动 —— 搬过来的只是「管线知识」。

背后挡着四样（原来 UI 各自 import）：

    capture             截图 / 找游戏窗口
    detector            识别器（tick / last_event / close / reload_names）
    ocr_engine          OCR（预热、识别一行）
    dataset_collector    开发页的样本采集

⚠ 契约见根目录 `第4步-service契约.md`。

⚠ 为什么这里的 import 都写在**函数体里**（懒加载）：
   跟原来的写法一致 —— `detector` 会拖进 onnxruntime，启动时不该付这个代价。
"""
import time

import paths

ICONS_DIR = paths.icons_dir()

# 「卡死」判定：识别连续出错持续这么多秒，就认为卡住了，交给上层重启
STUCK_SECONDS = 3.0

# 卡死之后最多自动重启几次；用完还不行才真停下并提示用户
MAX_RESTARTS = 3

# 每次重启前等多久（秒）
RESTART_WAIT = 5.0


# ============================================================ 屏幕 / 窗口
def find_game_window():
    """自动找原神游戏窗口。找不到返回 None（调用方要处理这个情况）。"""
    from capture import find_game_window as _find
    return _find()


def grab(region):
    """截一帧，返回 numpy 数组（RGB）。

    `region` 是 {"x","y","w","h"}。自己开关 ScreenCapture ——
    原来 UI 各处都要写一遍 `c = ScreenCapture(); ...; c.close()`，
    漏掉 close 就会漏句柄。
    """
    from capture import ScreenCapture
    cap = ScreenCapture()
    try:
        return cap.grab(region)
    finally:
        cap.close()


# ============================================================ OCR
def prewarm_ocr():
    """预热 OCR 模型（**主线程**调，避免后台线程首次加载 onnxruntime 出问题）。

    空跑一次推理，把内存池和图形优化都建好 —— 不然用户点「开始监测」之后
    第一次识别会明显卡一下。失败就算了，识别时会自己再加载一遍。
    """
    try:
        import numpy as np
        from ocr_engine import OcrEngine
        ocr = OcrEngine()
        ocr._ensure()
        ocr.recognize_line(np.zeros((40, 400, 3), dtype=np.uint8))
    except Exception:
        pass


def recognize(frame):
    """识别一帧里的所有文字行，返回 [(文本, 置信度), …]。"""
    from ocr_engine import OcrEngine
    return OcrEngine().recognize(frame)


# ============================================================ 识别器
def make_detector(region, settings, stats):
    """造一个 Detector（**必须在要跑它的那个线程里造**）。

    原样搬自 AppState._detect_loop。构造可能抛异常（模型加载失败之类），
    调用方负责 catch 并上报 —— 这里不吞异常。
    """
    from detector import Detector
    return Detector(region, ICONS_DIR, settings, stats=stats)


def make_engine(region, settings, stats):
    """造一个「识别引擎」（Engine 接口）—— Detector 的适配器。新代码用这个。"""
    from engine import DetectorEngine
    return DetectorEngine(make_detector(region, settings, stats))


def tick_interval(settings):
    """两轮识别之间睡多久（秒）。下限 20ms。

    读不到设置就按 100ms 兜底 —— 跟 `config_manager.DEFAULT_SETTINGS`
    里的 `tick_interval` 保持一致（2026-09-30 由 50 改成 100，
    见那个键旁边的说明：截图是整条识别路上最贵的一步）。
    """
    try:
        if hasattr(settings, "get_int"):
            return max(0.02, settings.get_int("tick_interval", 100) / 1000.0)
        return max(0.02, int(settings.get("tick_interval", 100)) / 1000.0)
    except Exception:
        return 0.1


def run_engine(engine, stop_ev, settings, out_queue, event_source=None):
    """跑任意「识别引擎」（core/engine.py 的 RecognitionEngine 接口），直到 stop_ev。

    循环语义跟原来 run_detector 一字不差：
      · 一轮 = `engine.poll()` —— 返回这一轮的新事件（结构化 dict，见 events.py）
      · poll 抛异常记一次；连续出错持续超过 STUCK_SECONDS 秒 → 判定卡死（返回 "failed"）
      · poll 抛异常也把这一轮已经产生的事件报出去（老语义）
      · 每轮末尾 `stop_ev.wait(间隔)`；无论如何最后 `engine.close()`
      · 连续抓不到画面（status()["grab_miss"] 累计到 %60==1）→ 报一条状态提示

    `out_queue` 里还是三种消息：
        ("event", (时间戳, 描述))   ("error", 说明)   ("status", 说明)

    **精确模式**：开了 settings["precise_mode"] 且外部模块心跳新鲜时，OCR 停掉，
    改喂模块事件（走 engine.apply_external → 统一事件契约）；掉线 30 秒自动回退。
    """
    last_ts = None
    err_streak = 0
    err_since = None          # 这一串错误是从什么时候开始的
    why = "stop"

    ext = event_source
    if ext is None:
        ext = _make_event_source(settings)
    paused = False            # 当前是不是"OCR 已停、模块在供数"

    def _report(events_list):
        """把这一轮的事件报给界面（同一时间戳只报一次）"""
        nonlocal last_ts
        for ev in events_list or []:
            try:
                t = ev.get("t")
                if t is None or t == last_ts:
                    continue
                last_ts = t
                _queue_put(out_queue, ("event", (t, ev.get("desc", ""))))
            except Exception:
                pass

    try:
        while stop_ev is not None and not stop_ev.is_set():
            # ============ 精确模式：模块在线 → OCR 停掉，只喂模块事件 ============
            try:
                if settings.get("precise_mode", False):
                    if ext is None:
                        ext = _make_event_source(settings)
                    elif not ext.enabled:
                        ext.enabled = True
                elif ext is not None and ext.enabled:
                    ext.enabled = False
                    if paused:
                        paused = False
                        _precise_log(settings, "精确模式已关闭，已恢复 OCR")
                        _queue_put(out_queue, ("status", "精确模式已关闭，已恢复识别"))
            except Exception:
                pass

            if ext is not None and ext.enabled:
                if ext.online():
                    if not paused:
                        paused = True
                        _precise_log(settings, "精确模式已接管，OCR 暂停")
                        _queue_put(out_queue, ("status", "精确模式（模块）正在供数"))
                    try:
                        _pump_external(ext, engine)
                    except Exception:
                        _precise_exc()
                    try:
                        _report(engine.drain_events())
                    except Exception:
                        pass
                    stop_ev.wait(_precise_poll_seconds())
                    continue
                if paused:
                    paused = False
                    _precise_log(settings, "精确模式掉线，已回退 OCR")
                    _queue_put(out_queue, ("status", "精确模式掉线，已回退识别"))
            elif paused:
                paused = False
                _precise_log(settings, "精确模式退出，已回退 OCR")
                _queue_put(out_queue, ("status", "精确模式退出，已回退识别"))

            new_events = []
            try:
                new_events = engine.poll()
                err_streak = 0
                err_since = None
            except Exception as _e:
                now = time.time()
                if err_since is None:
                    err_since = now
                err_streak += 1
                if err_streak <= 3:
                    try:
                        import errlog
                        errlog.log_exc("识别循环")
                    except Exception:
                        pass
                if now - err_since >= STUCK_SECONDS:
                    try:
                        import errlog
                        errlog.log_msg(
                            "识别循环",
                            f"连续出错 {err_streak} 次、持续 "
                            f"{now - err_since:.1f} 秒，判定卡死"
                            f"（最后一次：{type(_e).__name__}: {_e}）")
                    except Exception:
                        pass
                    why = "failed"
                    break
                try:
                    new_events = engine.drain_events()
                except Exception:
                    new_events = []

            _report(new_events)

            try:
                miss = int((engine.status() or {}).get("grab_miss", 0) or 0)
            except Exception:
                miss = 0
            if miss and miss % 60 == 1:
                _queue_put(out_queue, ("status", "找不到游戏窗口，已暂停识别"))

            stop_ev.wait(tick_interval(settings))
    finally:
        try:
            engine.close()
        except Exception:
            pass
    return why


def run_detector(det, stop_ev, settings, out_queue, event_source=None):
    """旧接口（收 Detector / 测试里的假 Detector）→ 包成 Engine 再跑。

    保留它是为了兼容已有调用方与测试；新代码用 make_engine() + run_engine()。
    """
    from engine import DetectorEngine
    return run_engine(DetectorEngine(det), stop_ev, settings, out_queue,
                      event_source=event_source)


# ============================================================ 精确模式
def _make_event_source(settings):
    """按设置造一个事件源；没开精确模式返回 None（调用方照旧跑 OCR）。

    ⚠ 失败一律返回 None —— 这个功能坏了不能让识别整个起不来。
    """
    try:
        if not settings.get("precise_mode", False):
            return None
        import precise_module
        return precise_module.EventSource(enabled=True)
    except Exception:
        return None


def _precise_poll_seconds():
    try:
        import precise_module
        value = precise_module.POLL_SECONDS
        return value
    except Exception:
        return 0.5


def _queue_put(out_queue, msg):
    try:
        out_queue.put(msg)
    except Exception:
        pass


def _precise_log(settings, text):
    """把"暂停/恢复"写进识别日志 + 错误日志（事后能查某段数据是谁记的）"""
    try:
        import detect_log
        detect_log.log_event("系统", "", 1, 0, "", text, settings)
    except Exception:
        pass
    try:
        import errlog
        errlog.log_msg("精确模式", text)
    except Exception:
        pass


def _precise_exc():
    try:
        import errlog
        errlog.log_exc("精确模式喂数据")
    except Exception:
        pass


def _pump_external(ext, engine):
    """把模块事件喂给引擎（**必须在本线程调用**）。

    事件**不在这里做名单校验** —— 交给 `engine.apply_external()`，
    它走统一事件契约 + 和 OCR 相同的规则链（名单 / 纠错 / 黑白名单 / 未登记日志）。
    返回真正记进去的笔数。
    """
    feedback, _reason = ext.read_new()
    n = 0
    for e in feedback:
        try:
            try:
                ok = engine.apply_external(e.get("name", ""), e.get("count", 1),
                                           e.get("kind", ""), source="精确模式",
                                           elite=bool(e.get("elite")))
            except TypeError:
                ok = engine.apply_external(e.get("name", ""), e.get("count", 1),
                                           e.get("kind", ""), source="精确模式")
            if ok:
                n += 1
        except Exception:
            _precise_exc()
    return n


def apply_live_settings(det, settings):
    """把改了设置立刻推给**正在运行**的 Detector。

    识别线程是用 settings 这个 dict 构造 Detector 的，而 Detector 在构造时
    把一部分值**复制**成自己的属性 —— 所以光改 settings 它不会变。

    哪些要推（看 detector.py 实际怎么用）：
      · change_threshold  -> 构造时复制成属性，**要推**
      · ocr_interval      -> 构造时复制（还除了 1000），**要推**
      · event_end_window  -> 构造时读进 TrackManager.absence_seconds，**要推**
                             （第 12 批之前是 Detector._absence_seconds，
                               那一整套状态机搬进 track_manager 了）
      · enable_mora / enable_material / enable_artifact /
        only_foreground / log_detections
                          -> 每次 tick 都现读 self.settings，**不用推**
    """
    if det is None:
        return
    det = getattr(det, "det", det)      # DetectorEngine → 拿到里面的 Detector
    try:
        det.change_threshold = float(settings.get("change_threshold", 2.0))
    except Exception:
        pass
    try:
        det.ocr_interval = float(settings.get("ocr_interval", 150)) / 1000.0
    except Exception:
        pass
    try:
        det.tracks.absence_seconds = float(settings.get("event_end_window", 1.5))
    except Exception:
        pass


def reload_names():
    """名单改了之后让识别器重新读一遍（detector 里的集合是原地更新的）。"""
    from detector import reload_names as _reload
    return _reload()


def is_artifact_name(name):
    """这个名字该进圣遗物名单还是材料名单。

    ⚠ 用的是 Detector 上的判定方法，但**不建实例** ——
      构造 Detector 会去加载 OCR 模型，为了判一个名字不值当。
      所以是 `Detector.__new__(Detector)` 这种写法（原代码就是这么干的）。
    出错当材料处理（跟原来一致）。
    """
    try:
        from pickup_parser import PickupParser
        return bool(PickupParser(None).is_artifact_name(name))
    except Exception:
        return False


# ============================================================ 样本采集（开发页）
def dataset_default_path():
    """样本采集的默认目录（设置里没写就用它）。"""
    from dataset_collector import DEFAULT_PATH
    return DEFAULT_PATH


def dataset_stats(settings):
    """样本采集的统计（采了多少张 / 占多大）。"""
    from dataset_collector import DatasetCollector
    return DatasetCollector(settings).stats()


def dataset_clear(settings):
    """清空采集到的样本。"""
    from dataset_collector import DatasetCollector
    return DatasetCollector(settings).clear_all()
