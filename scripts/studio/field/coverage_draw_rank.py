"""Bilingual, label-free prioritization of private leads. Never infer facts or sentiment."""

import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache

from .passage_index import Hit

# A signal can occur in several roles. The scorer requires separate words near one another.
# Terms and conjugations are shared across games. Discovery genre never enters ranking.
_ACTION, _RESULT, _REACTION, _CONDITION, _LIMIT, _SELF, _LINK = range(7)
_SIGNALS = (
    (
        """choose chose chosen decide pick select switch swap change combine pair mix use spend spent save
        invest trade sell sold buy bought pay paid earn hire fire assign queue place build built
        collect gather craft produce upgrade improve unlock automate grind farm manage feed grow
        expand wait return leave reset prestige repeat pause try tried retry restart undo rewind
        recover plan experiment learn learnt practice notice find found figure understand
        understood remember guess solve test explore discover follow read watch reveal move turn
        rotate drag draw drew drawn deal dealt shuffle discard add remove take took reroll roll
        drop put push pull slide tap press hold held release click aim steer dodge dash jump throw
        hit miss run ran walk fly ride land attack block defend fight fought heal avoid beat kill
        defeat chain trigger stack match clear finish complete reach skip risk fail lose lost win
        won balance prioritize route react respond adapt control train equip open split merge fit
        connect shoot shot bounce break broke catch caught fall fell die died dying fill navigate
        flip set sort position target carry carried pass""",
        """按 拖 拿 买 卖 换 选 跳 躲 抽 移 拼 猜 点 按下 拖动 点击 操作 解谜 提示 尝试 按键 跳跃 移动 闪避 使用 选择 决定 切换 更换 组合 搭配 放置 消除 旋转 移除 连接
        建造 建设 管理 分配 安排 招募 生产 收集 获取 购买 出售 刷 赚 攒 消耗 升级 解锁 自动 挂机 离线 等待 重置 重来 重试 重新 复活 撤销 回退 回溯 规划 记住
        学习 学会 熟悉 上手 理解 发现 找到 思考 推理 观察 探索 研究 解开 完成 通关 通过 挑战 战斗 攻击 防御 格挡 抽牌 出牌 弃牌 过牌 触发 叠加 打出 打开 打到
        打完 打败 击败 踩 跑 跳过 反应 调整 培养 合成 收获 失败 种植 埋伏 反复 练习 躲避 计算""",
    ),
    (
        """gain earn spend lose lost win won cost require unlock increase decrease reduce double multiply
        reward punish recover restore die died dying fail beat kill break broke waste drain
        consume reveal reset restart end slow speed save stuck miss fall fell push give gave
        receive provide prevent limit remove improve damage clear finish delay block easier harder
        faster slower higher lower impossible possible survive avoid dead lead led enable change
        return keep kept trap teach taught learn understand understood solve solved figure grow
        grew affect force progress pay paid repeat""",
        """获得 得到 奖励 提升 增加 降低 减少 变得 变成 翻倍 加快 减慢 消耗 失去 损失 浪费 扣血 扣分 重置 重来 失败 输 赢 死亡 死 卡住 卡关 解锁 触发 解决 发现 学会 理解 掌握
        通关 通过 结束 惩罚 影响 打断 代价 提高 加成 变难 变慢 改变 更快 更慢 容易 简单 轻松 困难 顺利 错过 获胜 胜利 直接 反而""",
    ),
    (
        """satisfying satisfaction rewarding frustrate frustrating frustration annoying annoy tedious
        tediousness boring repetitive addictive struggle confusing confuse enjoy love hate dislike
        appreciate stressful stress tense relieved relief exciting excitement surprise surprising
        delight prefer preferred wish felt feel encourage discourage unfair fair punishing forced
        regret challenging disappointed disappointing pleasant overwhelmed overwhelming irritating
        intuitive awkward clunky responsive unresponsive relaxing tired grateful pressure painful""",
        """感觉 觉得 喜欢 讨厌 满意 满足 爽 累 烦 难受 无聊 枯燥 紧张 惊喜 开心 有趣 折磨 繁琐 沉迷 上头 挫败 有成 成就 乐趣 希望 过瘾 难度 烦躁 舒服 难以 愿意 耐心 反感 想要
        疲劳 轻松 不爽 难玩 煎熬 懵 劝退 烦人 直观 顺手 手感 难用 痛苦 压力 上瘾 治愈 焦虑 心态 懊恼""",
    ),
    (
        """when whenever if once while until unless after before during without instead every otherwise each
        again between either rather depending later early sometimes often always never finally
        eventually initially usually especially still immediately accidentally quickly gradually""",
        """如果 只要 一旦 直到 每次 每个 每当 时候 之后 以前 之前 后面 以后 开始 前期 后期 中期 期间 才能 同时 随着 每局 经常 有时 不然 否则 反复 还是 再次 容易 终于 每天 就会
        当 又 再 就 才 后 时""",
    ),
    (
        """cannot couldn't can't must forced require need necessary unable impossible only barely enough
        limited difficult struggle lack stuck frustrating tedious grind mistake wrong failure
        punish penalty repeat prevent restrict worse harder slower tricky tough confusing
        unpredictable wait risk harsh expensive prohibit unforgiving""",
        """只能 不得 没法 无法 不能 必须 需要 不够 被迫 没有 很难 太难 不会 限制 不行 不敢 太慢 重复 漫长 繁琐 再来 失败 困难 容易 惩罚 卡关 卡住 一直 浪费 不到 不了 等待 反复
        太多 不清 不懂 难以""",
    ),
    (
        "i i'm i'd i've i'll my me myself we our us we'd we've",
        "我 咱 自己 本人",
    ),
    (
        """because so since result cause make made mean meant lead led force allow let enable encourage
        prevent therefore otherwise consequently instead thus thanks whenever unless which affect
        help""",
        """因为 所以 导致 造成 使得 结果 于是 因此 这样 以致 以至 从而 就能 才能 只能 反而 使 让 变成 变得 只好 不然 否则 要不 随着 以为 发现 帮助 影响""",
    ),
)
# Coarse families encourage variation. They are never written to the candidate or publication.
_FAMILIES = (
    (
        "input control key keyboard mouse button press click drag tap aim joystick controller movement steer camera jump dodge dash",
        "操作 按键 键盘 鼠标 点击 拖动 手柄 移动 视角 输入 跳跃 闪避 操控 按下 手感 镜头",
    ),
    (
        "beat speed timing pace delay rhythm precision accuracy hitbox collision second minute timer deadline countdown pause miss",
        "节奏 速度 节拍 音符 判定 精准 延迟 时间 限时 计时 秒 分钟 时机 暂停",
    ),
    (
        "undo reset rewind restart checkpoint death respawn retry retrying save reload replay mistake attempt progress penalty failure",
        "撤销 回退 回溯 重置 重新 重来 重试 复活 存档 读档 失败 惩罚 失误 死亡 进度",
    ),
    (
        "hint clue puzzle solve solution answer logic deduce pattern guess maze deduction rule switch connect riddle",
        "提示 线索 谜题 解谜 答案 解法 逻辑 推理 规律 机关 拼图 解开 思考",
    ),
    (
        "card deck draw hand combo discard draft shuffle turn energy synergy relic suit mana stack",
        "卡牌 手牌 牌组 卡组 抽牌 弃牌 出牌 过牌 构筑 组合 联动 回合 能量 遗物 费用 牌库 叠加",
    ),
    (
        "coin money currency gold income spend earn cost shop resource price profit cash sell trade purchase reward buy gem expensive",
        "金币 金钱 钱 货币 资源 收益 消耗 价格 利润 购买 经济 商店 卖出 奖励 钻石 收入 花费 赚钱 赚取",
    ),
    (
        "customer order queue staff employee worker hire build product production produce factory machine shop stock item supply demand storage manage food inventory",
        "顾客 客人 订单 排队 员工 招募 生产 产出 建造 库存 管理 产品 供应 需求 工厂 搬运 道具 物品",
    ),
    (
        "upgrade unlock skill ability level grind farm tree difficulty boost challenge progress prestige equipment",
        "升级 等级 解锁 技能 难度 挑战 关卡 成长 培养 进度 装备 刷 养成 经验 加成",
    ),
    (
        "idle offline automate automatic automation passive wait return multiplier autoclicker clicker production",
        "挂机 放置 离线 自动 等待 倍率 生产 收益",
    ),
    (
        "learn tutorial teach explain understand tooltip screen text feedback menu interface instruction information read experiment practice strategy plan",
        "学习 上手 教程 教学 说明 理解 规则 界面 信息 解释 引导 文字 练习 反馈 策略 规划 思路",
    ),
    (
        "tile move board piece block grid line row path route direction place position room space map area rotate square match ball wall",
        "方块 消除 格子 棋子 路线 位置 方向 放置 移动 旋转 地图 房间 路径 空间 棋盘 匹配",
    ),
    (
        "enemy boss health attack damage fight combat weapon shot shoot bullet hit shield heal block kill death survive dodge defend",
        "敌人 怪物 怪 血量 伤害 战斗 防御 攻击 武器 子弹 护盾 格挡 击败 死亡 生存 闪避",
    ),
    (
        "random luck chance dice die roll rng choice choose option risk decision pick switch reroll",
        "随机 运气 概率 骰子 选择 决定 选项 风险 切换 刷新",
    ),
    (
        "friend team opponent partner teammate coop multiplayer match competitive ai bot pvp",
        "朋友 好友 玩家 对手 队友 联机 多人 合作 匹配 人机 电脑",
    ),
    (
        "score point round objective goal target mission stage level reward challenge win lose combo run bonus wave rank star",
        "分数 得分 目标 任务 关卡 奖励 回合 通关 成就 过关 关底 连击 挑战 胜利",
    ),
)


def _lexicons():
    en = defaultdict(int)
    zh = defaultdict(int)
    for bit, (words, chars) in enumerate((*_SIGNALS, *_FAMILIES)):
        for word in words.split():
            en[word] |= 1 << bit
        for term in chars.split():
            zh[term] |= 1 << bit
    return dict(en), dict(zh)


_EN, _ZH = _lexicons()
_WORDS = re.compile(r"[a-z]+(?:'[a-z]+)?|[0-9]+")
_TECH = re.compile(
    r"\b(?:crashes|crash(?:ed|ing)?|bugs?|buggy|freez(?:es?|ing)|glitch\w*|resolution|refund\w*|"
    r"fps|driver|linux|gpu|cpu|server|disconnect\w*|install\w*|windows|desktop|launch\w*|password|"
    r"uninstall\w*|loading screen|support team|error|corrupt\w*)\b|"
    r"闪退|崩溃|卡死|掉帧|报错|无法启动|打不开|退款|黑屏|白屏|服务器|进不去|补丁|掉线|网络|验证|死机"
)
_PROMO = re.compile(
    r"\b(?:sponsor\w*|review copy|free key|worth (?:your|the|every)|buy this game|on sale|"
    r"highly recommend|curator|follow me|store page|early access|future updates?|developer\w*|"
    r"steam deck|graphics|art style|music|soundtrack|voice acting|localization|translation)\b|"
    r"推荐购买|打折|折扣|白嫖|发售|作者|开发者|制作组|画风|画面|音乐|汉化|翻译|优化|测评|鉴赏家"
)
_TOKENS = re.compile(r"[a-z0-9]+|[\u3400-\u9fff]")


@lru_cache(maxsize=32768)
def _english(word: str) -> int:
    # Keep common irregular forms explicit. Try inflections only against known stems.
    if word in _EN:
        return _EN[word]
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix):
            stem = word[: -len(suffix)]
            variant = ""
            if stem.endswith("i"):
                variant = stem[:-1] + "y"
            elif len(stem) > 2 and stem[-1] == stem[-2]:
                variant = stem[:-1]
            for base in (stem, stem + "e", variant):
                if base in _EN:
                    return _EN[base]
    return 0


def _markers(text: str, chinese: bool):
    if chinese:
        for i, char in enumerate(text):
            bits = _ZH.get(char, 0) | _ZH.get(text[i : i + 2], 0)
            if bits:
                yield i, bits
    else:
        for i, word in enumerate(_WORDS.findall(text)):
            bits = _english(word)
            if bits:
                yield i, bits


@dataclass(frozen=True, slots=True)
class Signal:
    score: int
    families: int
    response: bool
    personal: bool
    linked: bool


def signal(text: str, chinese: bool) -> Signal | None:
    """Look for a local interaction and separate consequence, constraint or evaluation."""
    text = text.lower().replace("’", "'")
    # Reject obvious support requests, listings, boilerplate and broken lists early.
    if _TECH.search(text) or text.count("|") >= 3 or text.count(":") >= 4:
        return None
    events = list(_markers(text, chinese))
    actions = [i for i, bits in events if bits & (1 << _ACTION)]
    if not actions:
        return None
    objects = [(i, bits >> len(_SIGNALS)) for i, bits in events if bits >> len(_SIGNALS)]
    if not objects:
        return None
    local, reach = (14, 34) if chinese else (8, 19)
    best = 0
    result = None
    for action in actions:
        # Distinguish an action from a coincident noun or an unrelated sentence.
        nearby = [(abs(i - action), f) for i, f in objects if abs(i - action) <= local]
        if not nearby:
            continue
        families = 0
        for _, family in nearby:
            families |= family
        context = 0
        for i, bits in events:
            if 0 < abs(i - action) <= reach:
                context |= bits
        reacted = bool(context & (1 << _REACTION))
        outcome = bool(context & (1 << _RESULT))
        limited = bool(context & (1 << _LIMIT))
        condition = bool(context & (1 << _CONDITION))
        personal = bool(context & (1 << _SELF))
        linked = bool(context & (1 << _LINK))
        if not (reacted or outcome or limited or (linked and condition)):
            continue
        independent = any(d > 0 for d, _ in nearby)
        if not independent and not (personal and (linked or condition)):
            continue
        score = (
            6 * independent
            + 4 * min(3, len(nearby))
            + 2 * min(3, families.bit_count())
            + 8 * reacted
            + 8 * outcome
            + 6 * limited
            + 5 * condition
            + 6 * personal
            + 6 * linked
            + 3 * bool(context & (1 << _ACTION))
            + 4 * ((reacted or outcome) and (condition or linked or limited))
        )
        if score > best:
            best = score
            result = Signal(score, families, reacted or outcome, personal, linked or condition)
    if result is None:
        return None
    penalty = 9 * bool(_PROMO.search(text)) + max(0, len(text) - (156 if chinese else 375)) // (
        11 if chinese else 24
    )
    if best - penalty < 27:
        return None
    return Signal(best - penalty, result.families, result.response, result.personal, result.linked)


@dataclass(slots=True, frozen=True)
class Choice:
    hit: Hit
    sample: str
    signal: Signal
    shingles: frozenset = field(repr=False)


def shingles(text: str, chinese: bool) -> frozenset:
    units = _TOKENS.findall(unicodedata.normalize("NFKC", text).casefold())
    width = 4 if chinese else 3
    return frozenset(tuple(units[i : i + width]) for i in range(len(units) - width + 1))


def diverse(choices: list[Choice], limit: int = 20) -> list[Choice]:
    """Greedily reward new contexts and penalize the closest earlier wording in this game."""
    chosen = []
    cells = Counter()
    similarity = Counter()
    seen = 0
    while choices and len(chosen) < limit:

        def order(c, seen=seen):
            lang, vote = c.sample.split("-")
            gain = (
                6 / (1 + cells[lang])
                + 5 / (1 + cells[vote])
                + 3 / (1 + cells[c.sample])
                + 4 * min(2, (c.signal.families & ~seen).bit_count())
            )
            return -(c.signal.score + gain - similarity[c.hit.sha256]), c.hit.sha256, c.hit.start

        lead = min(choices, key=order)
        chosen.append(lead)
        seen |= lead.signal.families
        cells.update([lead.sample, *lead.sample.split("-")])
        remaining = []
        for other in choices:
            if other.hit.sha256 == lead.hit.sha256 or other.hit.span == lead.hit.span:
                continue
            size = min(len(other.shingles), len(lead.shingles))
            overlap = len(other.shingles & lead.shingles) / max(1, size)
            if overlap < 0.72:
                sha = other.hit.sha256
                similarity[sha] = max(similarity[sha], round(36 * overlap))
                remaining.append(other)
        choices = remaining
    return chosen
