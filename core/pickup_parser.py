# -*- coding: utf-8 -*-
"""掉落文字的解析层 —— 从 detector.py 拆出来的（纯解析：不抓屏、不识别、不记账）。

原来这些方法长在 Detector（大管家）身上：解析「获得 材料×N」/「摩拉 +N」、
名单纠错（_fuzzy_match）、黑白名单（_filter_allows）、摩拉单次上限、未登记日志。
现在搬到本模块；Detector 保留**同名委托方法**（旧调用点与测试不用改）。

名字集合 & 索引仍然在 detector 里（`detector.reload_names()` 原地更新）——
构造时把**同一个对象**传进来，所以名单一改这里立刻跟着变。
"""
import re

from generated_names import ARTIFACT_NAMES, MATERIAL_NAMES

# 圣遗物套装关键词（用于把拾取物分为"狗粮"，来源：B站Wiki圣遗物套装清单）
ARTIFACT_KEYWORDS = (
    # 基础套
    "幸运儿", "冒险家", "战狂", "勇士之心", "守护之心", "武人", "流放者", "学士", "教官", "赌徒",
    "行者之心", "游医", "奇迹", "天之美赐", "长夜之誓",
    # 45套主词条流(常用)
    "被怜爱的少女", "冰风迷途的勇士", "冰之川与雪之砂", "苍白之火", "沉沦之心", "辰砂往生录",
    "炽烈的炎之魔女", "翠绿之影", "渡过烈火的贤人", "风起之日", "海染砗磲", "黑曜秘典",
    "华馆梦醒形骸记", "花海甘露之光", "黄金剧团", "回声之林夜话", "祭冰之人", "祭火之人",
    "祭雷之人", "祭水之人", "角斗士的终幕礼", "烬城勇者绘卷", "绝缘之旗印", "来歆余响",
    "乐园遗落之花", "流浪大地的乐团", "炉火融炼之心", "逆飞的流星", "平息鸣雷的尊者",
    "千岩牢固", "穹境示现之夜", "染血的骑士道", "如雷的盛怒", "沙上楼阁史话", "深廊终曲",
    "深林的记忆", "饰金之梦", "水仙之梦", "未竟的遐思", "昔日宗室之仪", "昔时之歌",
    "谐律异想断章", "影中沉凝的幻灭", "悠古的磐岩", "征服寒冬的勇士", "逐影猎人",
    "追忆之注连", "晨星与月的晓歌", "纺月的夜歌", "血中之证",
    # 别名/简写（识别时也匹配）
    "魔女", "乐团", "宗室", "染血", "苍白", "千岩", "绝缘", "追忆", "华馆", "海染",
    "辰砂", "来歆", "深林", "饰金", "楼阁", "乐园", "水仙", "甘露", "剧团", "昔时",
    "夜话", "遐思", "烬城", "断章",
    "磐岩", "翠绿", "逆飞", "角斗士", "冒险家", "战狂",
)
# 圣遗物部位后缀
ARTIFACT_SUFFIX = (
    "生之花", "死之羽", "时之沙", "空之杯", "理之冠",
    "银冠", "铜冠", "铁冠", "金冠", "玉冠",
)
# 不算任何收益的拾取物（经验书等）
IGNORE_NAMES = ("角色经验", "冒险家的经验", "流浪者的经验")
# 材料库上限（自动注册新材料时防止无限膨胀）
MAX_MATERIALS = 150


class PickupParser:
    """把一行 OCR 文字解析成统一事件契约（events.py）里的事件 dict。

    参数：
        settings        设置（dict 或 Settings 对象 —— 只读 enable_* / mora_max_amount）
        artifacts       圣遗物名字集合（detector.ARTIFACT_NAME_SET 的同一个对象）
        materials       材料名字集合（detector.MATERIAL_NAME_SET 的同一个对象）
        art_index / mat_index  按长度分组的索引（同一个对象）
        on_rejected(name, count, raw)   未登记 → 交给记账层写识别日志
        on_mora_dropped(amount, raw, limit)  摩拉超上限 → 写「未统计」日志
    """

    def __init__(self, settings=None, *, artifacts=None, materials=None,
                 art_index=None, mat_index=None, on_rejected=None,
                 on_mora_dropped=None):
        self.settings = settings if settings is not None else {}
        self.artifacts = artifacts if artifacts is not None else set(ARTIFACT_NAMES)
        self.materials = materials if materials is not None else set(MATERIAL_NAMES)
        self.art_index = art_index if art_index is not None else {}
        self.mat_index = mat_index if mat_index is not None else {}
        self.on_rejected = on_rejected
        self.on_mora_dropped = on_mora_dropped

    # ---- 回调 ----
    def _log_rejected(self, name, count, raw):
        try:
            if self.on_rejected:
                self.on_rejected(name, count, raw)
        except Exception:
            pass

    def _log_dropped(self, amount, raw, limit):
        try:
            if self.on_mora_dropped:
                self.on_mora_dropped(amount, raw, limit)
        except Exception:
            pass

    # ---- 公开接口（Detector 的委托指向这些） ----
    def parse_pickup_text(self, text):
        return self._parse_pickup_text(text)

    def parse_text_event(self, text):
        return self._parse_text_event(text)

    def is_artifact_name(self, name):
        return self._is_artifact_name(name)

    def filter_allows(self, kind, name=""):
        return self._filter_allows(kind, name)

    def mora_over_limit(self, amount, raw=""):
        return self._mora_over_limit(amount, raw)

    def _filter_allows(self, kind, name=""):
        """黑名单 / 白名单：认出来了要不要记账。

        kind = "material" / "artifact"
        规则（白名单优先）：
            白名单开着且非空 -> 只记名单里的
            黑名单开着       -> 名单里的一律不记
        名单为空且白名单开着 = 什么都不记（设置页会在离开时提醒并关掉它）
        """
        try:
            import filters_db
            return filters_db.allows(self.settings, kind, name)
        except Exception:
            return True          # 读不到名单就别拦，宁可能记也别丢数据

    def _parse_pickup_text(self, text):
        """包一层：把**原始 OCR 文字**塞进结果里。

        为什么要：识别日志要记"这一笔是被哪段文字骗出来的"，
        但内部有十几个 return，逐个加字段容易漏。包一层最省事。
        """
        ev = self._parse_pickup_text_inner(text)
        if ev is not None:
            ev.setdefault("raw", (text or "").strip())
        return ev

    def _parse_pickup_text_inner(self, text):
        """
        解析一行拾取提示："名称 × 数量"（原神里 × 符号偏小，OCR 可能读丢或读错）。
        支持 "名称×2" / "名称 × 2" / "名称 2" / 纯"名称"（数量=1）。
        分类：摩拉 / 怪物掉落物 / 圣遗物(狗粮) / 普通材料（自动登记）。
        """
        if not text:
            return None
        t = text.strip()
        if not t or "获得" in t:
            return None  # "获得"是提示栏标题，不是拾取物
        # 摩拉："摩拉 ×200" / "摩拉×200" / "摩拉 200"
        # 也兼容 OCR 把"摩拉"读成近似错字（魔拉/磨拉/莫拉 等）
        if "摩" in t:
            m = re.search(r"[×xX]?\s*([\d,]{2,6})", t)
            if m:
                amount = int(m.group(1).replace(",", ""))
                if not self.settings.get("enable_mora", False):
                    return None  # 摩拉开关：默认关（用户要统计就打开）
                if self._mora_over_limit(amount, t):
                    return None  # 读数异常（多半是伤害数字叠上来），当误读丢掉
                return {"type": "mora", "name": "摩拉", "amount": amount, "count": 1}
            return None
        # 材料 / 圣遗物："名称" + 可选 [×] + 可选数量
        # 注意：游戏掉落提示会显示「」书名号，正则需允许这些字符
        m = re.match(r"^([\u4e00-\u9fff「」]{1,10})\s*[×xX]?\s*(\d{1,4})?$", t)
        if not m:
            return None
        name = m.group(1)
        count = int(m.group(2)) if m.group(2) else 1
        # 经验书等：不算收益。用宽松匹配（含"经验"即忽略，覆盖 OCR 错字如"鱼色经验"）
        if any(k in name for k in IGNORE_NAMES) or "经验" in name:
            return None  # 经验书等：不算收益
        # 1) 先精确匹配圣遗物名单（最准，防止误判为材料）
        if name in self.artifacts:
            if not self.settings.get("enable_artifact", True):
                return None
            if not self._filter_allows("artifact", name):
                return None
            return {"type": "artifact", "count": count}
        # 2) 材料库已知材料
        if name in self.materials:
            if not self.settings.get("enable_material", True):
                return None
            if not self._filter_allows("material", name):
                return None
            return {"type": "material", "name": name, "count": count, "category": "monster"}
        # 3) 圣遗物关键词兜底（防名单遗漏）
        if self._is_artifact_name(name):
            if not self.settings.get("enable_artifact", True):
                return None
            if not self._filter_allows("artifact", name):
                return None
            return {"type": "artifact", "count": count}
        # 3.5) 名单纠错（OCR 错字时，从名单找最相似的名字纠正）
        if self.settings.get("enable_artifact", True):
            corr = self._fuzzy_match(name, self.artifacts, self.art_index)
            if corr and self._filter_allows("artifact", corr):
                return {"type": "artifact", "count": count}
        if self.settings.get("enable_material", True):
            corr = self._fuzzy_match(name, self.materials, self.mat_index)
            if corr and self._filter_allows("material", corr):
                return {"type": "material", "name": corr, "count": count, "category": "monster"}
        # 3.5) 大数字兜底：名字不在任何名单，但数字较大（≥20）
        #      → 极可能是摩拉被 OCR 读丢"摩"字（摩拉 ×200 只读到部分）
        #      材料的数量几乎不会 ≥20，用此区分摩拉与材料
        if count >= 20:
            if self.settings.get("enable_mora", True):
                if self._mora_over_limit(count, t):
                    return None
                return {"type": "mora", "name": "摩拉", "amount": count, "count": 1}
        # 4) 不在任何名单里的 → **不登记**（只记日志）
        #
        #    以前这里是"带数量（≥2）就入账"，结果 OCR 认错的名字
        #    （编编花蜜 / 适 / 塑等化形 …）全都进了统计和材料库。
        #    现在一律不登记 —— 名单已经是完整的（574 材料 + 299 圣遗物），
        #    认不出来的基本就是读错了。
        self._log_rejected(name, count, t)
        return None

    def _mora_over_limit(self, amount, raw=""):
        """摩拉单次读数是否超过「计数上限」—— 超了就当误读丢掉。

        为什么要这道闸（用户提的需求）：
            战斗时角色的**伤害数字**会跟「获得」栏的摩拉读数叠在一块儿，
            OCR 可能一次读出「摩拉 12500」这种，一笔就把摩拉统计顶上天
            （几万、几十万都出现过）。加了上限之后，超过的读数直接丢掉、不统计。

        上限从设置读（`mora_max_amount`，默认 3000，设 0 = 不限制）；
        **每次都现读** `self.settings`，所以用户在设置里改完立刻生效，
        不需要「推给正在跑的识别器」那一步。

        返回 True = 超限、调用方应当丢弃这条读数（同时往识别日志里记一笔，
        日志的「来源」列会写「未统计（超过单次上限 N）」，方便事后核对）。
        """
        try:
            limit = int(float(self.settings.get("mora_max_amount", 3000) or 0))
        except Exception:
            limit = 3000
        if limit <= 0 or amount <= limit:
            return False
        self._log_dropped(amount, raw, limit)
        return True

    def _is_artifact_name(self, name):
        """判断一个拾取物名字是否是圣遗物"""
        if any(k in name for k in ARTIFACT_KEYWORDS):
            return True
        if any(name.endswith(s) for s in ARTIFACT_SUFFIX):
            return True
        return False

    def _fuzzy_match(self, name, name_set, index=None):
        """
        名单纠错：识别出的名字不在名单里时，从名单中找最相似的正确名字返回。

        优化：用"按长度分组"的索引，只遍历长度相近的候选，避免对整份名单
        （材料 574 + 圣遗物 299）逐个算相似度导致卡顿。
        相似度阈值 0.6（比一字差的 0.75 更宽松，让识别到的东西尽量归到名单内）。
        找不到返回 None。
        """
        if not name or not name_set:
            return None
        n = len(name)
        best = None
        best_score = 0.0
        if index is None:
            index = {}
            for cand in name_set:
                index.setdefault(len(cand), []).append(cand)
        # 只遍历长度差 ≤ 2 的候选
        for ln in range(n - 2, n + 3):
            for cand in index.get(ln, []):
                score = self._sim(name, cand)
                if score > best_score:
                    best_score = score
                    best = cand
        if best is not None and best_score >= 0.6:
            return best
        return None

    @staticmethod
    def _sim(a, b):
        """简易相似度：最长公共子序列占比"""
        m, n = len(a), len(b)
        dp = [[0] * (n + 1) for _ in range(m + 1)]
        for i in range(1, m + 1):
            for j in range(1, n + 1):
                if a[i - 1] == b[j - 1]:
                    dp[i][j] = dp[i - 1][j - 1] + 1
                else:
                    dp[i][j] = max(dp[i - 1][j], dp[i][j - 1])
        lcs = dp[m][n]
        return lcs / max(m, n)

    def _parse_text_event(self, text):
        """包一层：同样把原始 OCR 文字塞进结果里（给识别日志用）"""
        ev = self._parse_text_event_inner(text)
        if ev is not None:
            ev.setdefault("raw", (text or "").strip())
        return ev

    def _parse_text_event_inner(self, text):
        """
        从一行文字里解析掉落事件。
        返回 {"type": "mora"|"material"|"artifact", ...} 或 None
        """
        if not text:
            return None
        text = text.strip()
        # 摩拉："摩拉×400" / "摩拉 +7050"
        if "摩拉" in text:
            if not self.settings.get("enable_mora", True):
                return None
            m = re.search(r"[×xX+]\s*([\d,]{2,})", text)
            if m:
                amt = int(m.group(1).replace(",", ""))
                if self._mora_over_limit(amt, text):
                    return None
                return {"type": "mora", "key": "mora", "amount": amt}
            m = re.search(r"(\d{2,7})", text)
            if m:
                amt = int(m.group(1).replace(",", ""))
                if self._mora_over_limit(amt, text):
                    return None
                return {"type": "mora", "key": "mora", "amount": amt}
            return None
        # 材料/圣遗物："名字" 或 "名字×N"（整行必须是这种形式，防止把说明文字当掉落）
        # 注意：OCR 偶尔会读丢数量（如"破损的面具×2"读成"破损的面具×"），
        # 这时按 1 个算，不能整行丢弃导致漏记。
        m = re.match(r"^([\u4e00-\u9fff「」]{1,8})\s*(?:[×xX]\s*(\d{1,3}))?\s*[×xX]?$", text)
        if m:
            name = m.group(1)
            count = int(m.group(2)) if m.group(2) else 1
            # 1. 经验书等：不算收益
            if any(k in name for k in IGNORE_NAMES) or "经验" in name:
                return None
            # 2. 名单里已知的材料
            #    self.materials = 识别名单（generated_names.py，574 个）
            #    self.known_names   = 材料库（data/materials.json）
            #    两个都查 —— 只查材料库的话，名单里有但库里的会漏认
            if name in self.materials:
                if not self.settings.get("enable_material", True):
                    return None
                if not self._filter_allows("material", name):
                    return None
                return {"type": "material", "key": "material:" + name, "name": name, "count": count}
            # 3. 圣遗物（按关键词/部位后缀判断）
            if self._is_artifact_name(name):
                if not self.settings.get("enable_artifact", True):
                    return None
                if not self._filter_allows("artifact", name):
                    return None
                return {"type": "artifact", "key": "artifact", "count": 1}
            # 3.5 名单纠错：OCR 读错字时，从名单里找最像的纠正
            if self.settings.get("enable_material", True):
                corr = self._fuzzy_match(name, self.materials, self.mat_index)
                if corr and self._filter_allows("material", corr):
                    return {"type": "material", "key": "material:" + corr,
                            "name": corr, "count": count}
                corr = self._fuzzy_match(name, self.artifacts, self.art_index)
                if corr and self._filter_allows("artifact", corr):
                    return {"type": "artifact", "key": "artifact", "count": 1}
            # 4. 不在任何名单里的 → **不登记**
            #
            #    以前这里是"未知名字就自动登记进材料库"，结果 OCR 认错的
            #    也全被记进去（编编花蜜 / 适 / 塑等化形 …）。现在只记进
            #    识别日志，方便你事后看"漏掉了什么"，但不进统计、不入库。
            self._log_rejected(name, count, text)
            return None
        return None
