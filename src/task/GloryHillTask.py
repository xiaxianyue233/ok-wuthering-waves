from dataclasses import dataclass, replace
import ctypes
import re
from time import monotonic

import cv2
import win32gui

from ok import BaseTask
from ok.device.interaction_methods.post_message import PostMessageInteraction
from ok.device.interaction_methods.pynput import PynputInteraction

from src.task.glory_hill import (
    APE, BEAR, Board, CARD_NAMES, CHIME, CONSTRUCT, COUNT_RE, Card, ENERGY_RE, FUSION_CARDS, HAND_Y, HEIGHT,
    HERON, HUNTER, LIZARD, MACHINE, NOBLE, PUFFER, PUPPET, SCORPION, VANGUARD, WARRIOR,
    FRONT_FIRST, MORPH, PIG, RECYCLE, RIPPER, RIPPER_BACK, RIPPER_CARDS, RIPPER_FRONT, SLOT_Y, SLOTS,
    SPEED_RE, TURTLE, WIDTH, board_image, choose_fusion_move, choose_move, choose_ripper_move,
    cost_image, damage_pips, hand_headers, hand_is_empty, occupied_slots, unsupported_cards,
    BRANT_PLAN, FUSION_PLAN, RIPPER_PLAN, CLASSIC_RULES, RULES_BY_EVENT, card_fingerprint, challenge_plans,
    detect_duel_event, same_card_art,
)
from src.task.rekindled_cards import (REKINDLED_CARD_NAMES, REKINDLED_CARD_STATS,
                                      rekindled_damage_of, rekindled_fill_stats,
                                      rekindled_identify)
from src.task.rekindled_playbook import (REKINDLED_BASES, REKINDLED_RECYCLE_TOPS,
                                         REKINDLED_TOPS, rekindled_deck_identify,
                                         rekindled_deck_names)
from src.task.task_icons import task_icon


START = re.compile(r"^开始战斗$")
RESULT = re.compile(r"^(?:(?:决斗|对决|挑战)(?:胜利|失败)|挑战成功)$")
RESULT_CONFIRM = (.41, .81, .59, .90)
RESULT_RANK = (.35, .50, .65, .62)
RESULT_RANK_TITLE = re.compile(r'^巅峰[决決]斗家$')
DUEL_PROMPT = (.68, .48, .81, .56)
ROUND_REGION = (.735, .030, .865, .086)
COUNT_REGION = (.466, .449, .534, .536)
ENERGY_REGION = (.900, .474, .951, .525)
START_REGION = (0, .45, .163, .535)
SPEED_REGION = (.830, .037, .880, .077)
TIMER_REGION = (.452, .112, .552, .164)
TIMER = re.compile(r"\d{2}[:：]\d{2}[:：]\d{2}")
MAX_SPEED = 2.0
KNOWN_CORE = re.compile(r"^(?:燎照之骑|异构武装|飞廉之猩)$")
MULLIGAN = re.compile(r"^选择要替换的声骸$")
CONFIRM = re.compile(r"^确认$")
START_PROMPT = re.compile(r"本回合尚有可操作空间.*确认开始战斗")
START_PROMPT_REGION = (.31, .448, .69, .511)
START_CONFIRM_REGION = (.595, .600, .75, .656)
CARD_LABELS = re.compile(r"^(?:伤害|力量|耐久)$")
# The detail page prints "伤害 N 力量 N 耐久 N" in one strip; OCR is only reliable
# when the whole strip is read together and the labels are matched loosely.
CARD_STAT_BAND = (.10, .09, .40, .19)
CARD_STAT_LABELS = ('伤害', '力量', '耐久')
CARD_DETAIL_REGION = (.128, .095, .357, .162)
BOARD_NEUTRAL = (610, 448)
SKILL_TITLE_REGION = (.035, .027, .17, .079)
SKILL_TARGET_REGION = (.408, .835, .603, .883)
SKILL_TITLE = re.compile(r'^致命弱点$')
SURVIVAL_TITLE = re.compile(r'^适者生存$')
DECK_CONFIG = '卡组策略'
TASK_MODE = '任务模式'
BATTLE_MODE = '自动对战'
BUILD_MODE = '自动构筑卡组'
CAMPAIGN_MODE = '自动推进赛程'
CLASSIC_CAMPAIGN_MODE = '旧版挑战并结算'
OPPONENT_CONFIG = '激斗重燃对手'
AUTO_OPPONENT = '自动选择未通关对手'
PRESET_CONFIG = '构筑预设'
AUTO_PRESET = '自动选择齐卡预设'
CROCODILE_PRESET = '战锋重铸·解锁并换入角鳄'
DECK_PRESETS = ('战锋重铸', '秘藏奇物', '以巧制胜', '同化群列', '无尽重构', '野性本能', '充盈爆裂')
DECK_EDIT_BUTTON = (.62, .88, .80, .97)
QUICK_BUILD_BUTTON = (.72, .915, .855, .978)
QUICK_BUILD_TITLE = (.062, .09, .165, .142)
PRESET_CONFIRM = (.74, .80, .89, .865)
BUILD_DIALOG_TEXT = (.24, .45, .75, .515)
BUILD_DIALOG_CANCEL = (.27, .59, .40, .66)
BUILD_DIALOG_CONFIRM = (.59, .59, .72, .66)
PRESET_INVENTORY = re.compile(r'^(\d+)\s*[/／]\s*(\d+)$')
REKINDLED_CURRENCY_REGION = (.83, .025, .925, .092)
REKINDLED_CURRENCY = re.compile(r'^([0-9]+)$')
DECK_SAVE_BUTTON = (.852, .915, .984, .978)
DECK_EDITOR_NAME = (.752, .135, .960, .201)
DECK_NAME_DIALOG = (.222, .302, .375, .361)
DECK_NAME_INPUT = (.246, .442, .748, .503)
DECK_NAME_CONFIRM = (.594, .587, .750, .659)
DECK_COUNTERS = (
    ((.934, .194, .982, .237), 1),
    ((.934, .380, .982, .423), 1),
    ((.929, .528, .982, .575), 20),
)
DECK_SLOT_POSITIONS = ((0, 0), (.439, 0), (0, .24), (.439, .24))
DECK_FIFTH_TITLE = (.073, .778, .233, .820)
DECK_EXPANDED_SLOTS = ((0, -.036), (.439, -.036), (0, .204), (.439, .204), (0, .444), (.439, .444))
# The classic 卡组构筑 list is a 2x3 grid of tiles without a 领域 counter. Row labels sit
# at y = .297 / .538 / .779, so tiles step by .241 and columns by .439.
CLASSIC_DECK_SLOTS = ((0, 0), (.439, 0), (0, .241), (.439, .241), (0, .482), (.439, .482))
CLASSIC_SLOT_CENTER = (.3125, .215)
CLASSIC_SLOT_LINE = (.073, .292, .503, .338)
DECK_SLOT_BORDER = (.18, .165, .23, .174)
DECK_SLOT_COUNTERS = ((.326, .366, 1), (.384, .418, 1), (.434, .492, 20))
# Classic tiles show 核心声骸 and 其他卡牌 only, at a different offset than the 22-card tiles.
CLASSIC_SLOT_COUNTERS = ((.333, .418, 1), (.418, .503, 20))
CLASSIC_SLOT_COUNTER_TOP = .292
CLASSIC_EDITOR_CLOSE = (1508, 46)
CLASSIC_TUTORIAL_TITLE = (.068, .285, .180, .350)
CLASSIC_TUTORIAL_TEXT = re.compile(r'^卡组的构成$')
CLASSIC_TUTORIAL_CLOSE = (1528, 189)
DECK_SLOT_CENTER = (.3125, .285)
CLASSIC_DECK_CORE = (.713, .189, .862, .251)
CLASSIC_DECK_ORDINARY = (.71, .351, .866, .418)
CLASSIC_DECK_COUNTERS = (
    ((.929, .188, .991, .244), 1),
    ((.915, .335, .997, .398), 20),
)
CLASSIC_CATALOG_PAGE = (.343, .897, .428, .940)
CLASSIC_CATALOG_FILTER = (.512, .138, .677, .203)
CLASSIC_CATALOG_NEXT = (.657, .917)
CLASSIC_CATALOG_PREVIOUS = (.11, .917)
CLASSIC_CATALOG_COLUMNS = (.128, .264, .400, .535)
CLASSIC_CATALOG_ROWS = (.501, .849)
CLASSIC_CATALOG_ADD = (.74, .842, .95, .968)
CLASSIC_CATALOG_DETAILS = (.297, .222, .595, .287)
CLASSIC_DETAIL_TITLE = (.107, .128, .195, .193)
CLASSIC_DETAIL_CLOSE = (1502, 39)
CLASSIC_SAVED_COUNTS = re.compile(r'1\s*[/／]\s*1\s*20\s*[/／]\s*20')
CLASSIC_DECK_RECIPES = {
    RIPPER_PLAN.deck: (APE, tuple(name for name in RIPPER_CARDS if name != APE)),
    FUSION_PLAN.deck: (CONSTRUCT, tuple(name for name in FUSION_CARDS if name != CONSTRUCT)),
}
RIPPER_PROFILE = RIPPER_PLAN.profile
FUSION_PROFILE = FUSION_PLAN.profile
BRANT_PROFILE = BRANT_PLAN.profile
DEFAULT_PROFILE = '燎照之骑'
DECK_PROFILES = {RIPPER_PROFILE: RIPPER_CARDS, BRANT_PROFILE: RIPPER_CARDS,
                 FUSION_PROFILE: FUSION_CARDS, DEFAULT_PROFILE: CARD_NAMES}
CHALLENGE_HEADER = (.055, .036, .146, .102)
CHALLENGE_BUTTON = (.805, .89, .985, .966)
OPPONENT_REGION = (.72, .105, .996, .163)
REKINDLED_OPPONENT_REGION = (.65, .106, .83, .166)
REKINDLED_TRAIT_LABEL = (.648, .447, .80, .499)
REKINDLED_TRAIT_TITLE = re.compile(r'^[决決]斗家特性$')
REKINDLED_TRAIT_DESCRIPTION = (.648, .496, .987, .661)
REKINDLED_OPPONENT_DECK = (.649, .397, .967, .444)
REKINDLED_PLAYER_DECK_COUNTS = (.175, .474, .332, .533)
REKINDLED_CORE_PROGRESS = (.78, .819, .87, .882)
REKINDLED_CORE_CONDITION = (.255, .765, .749, .836)
REKINDLED_CORE_NAME = (.441, .739, .56, .800)
# The core-challenge card is dismissed by clicking the dimmed board behind it. Clicking
# the card face itself (800, 477) does nothing, which left the panel up and the whole
# round spinning on `_read_rekindled_turn` until the task aborted.
REKINDLED_CORE_DISMISS = ((150, 180), (1450, 180), (800, 620))
REKINDLED_DECK_COUNTS = re.compile(r'1\s*[/／]\s*1\s*1\s*[/／]\s*1\s*20\s*[/／]\s*20')
# Both duelists show "cur/max" life; the opponent sits top-left, we sit bottom-right.
REKINDLED_OPPONENT_HP = (.055, .010, .125, .055)
REKINDLED_PLAYER_HP = (.875, .938, .945, .992)
HP_RE = re.compile(r'^(\d{1,3})\s*[/／]\s*(\d{1,3})$')
REKINDLED_DISCOVER_HEADER = (.395, .145, .61, .229)
REKINDLED_DISCOVER_CONFIRM = (.415, .775, .585, .86)
REKINDLED_DISCOVER_COUNT = re.compile(r'^选择\s*([01])\s*[/／]\s*1\s*个卡牌$')
REKINDLED_SUMMON_LABEL = (.461, .505, .539, .54)
REKINDLED_ROUND_END = (.821, .037, .871, .082)
REKINDLED_SUMMON_ORDER = (1, 2, 0, 4, 5, 6)
# Hand cards can only be summoned into the front row. Slot 3 holds the centre readout
# and 4/5/6 are the back row, which only 倒转之塔's special summon fills.
REKINDLED_HAND_SLOTS = (1, 2, 0)
REKINDLED_DOMAIN_METER = (.054, .863, .103, .903)
REKINDLED_GOD_KING_METER = re.compile(r'^\s*[0-2]\s*[/／]\s*2$')
REKINDLED_DOMAIN_COST = re.compile(r'^[^\d]*([0-9]{1,2})\s*[/／]\s*4$')
REKINDLED_DOMAIN_PICKER = (.375, .045, .63, .114)
REKINDLED_REFORGE_PICKER = '选择要重构的卡牌'
REKINDLED_RETURN_PICKER = '请选择要放回卡组的手牌'
REKINDLED_RETURN_PICKER_TITLE = (.31, .045, .69, .114)
REKINDLED_DOMAIN_PICK_COUNT = (.470, .105, .530, .145)
REKINDLED_DOMAIN_PICK_CONFIRM = (.39, .852, .606, .954)
REKINDLED_DOMAIN_USE = (.085, .793, .248, .858)
REKINDLED_DOMAIN_TOOLTIP = (.104, .359, .232, .417)
REKINDLED_YUNO_TOOLTIP = (.661, .497, .789, .55)
# 尤诺的主动技能按钮在右下角技能栈的第一格；实测发光环占该框约 8%。
REKINDLED_YUNO_BUTTON = (1400, 580, 1490, 700)
REKINDLED_YUNO_HOVER = (1445, 621)
REKINDLED_YUNO_GLOW = .05
# 尤诺主动技能的快捷键；每按一次消耗 1 能量。
REKINDLED_TACTIC_KEY = ('e', .14)
REKINDLED_STAT_TACTICS = {'尤诺': ('时刻将至', 1), '赞妮': ('强制加班', 2)}
# A summon slot's card body spans roughly y 460..545 on the 900-tall board.
REKINDLED_SLOT_TOP = 465
REKINDLED_SLOT_BOTTOM = 542
REKINDLED_SLOT_DARK = .22
OPENING_CARDS = (.28, .427, .573, .72)
OPENING_DETAIL = (.024, .033, .253, .105)
REKINDLED_PICKER_CARD_NAME = (.024, .033, .370, .105)
REKINDLED_SPECIAL_DETAIL = (.126, .052, .27, .094)
REKINDLED_ENERGY_REFUNDS = {'探隧重机': 1, '矿岩机麋': 1}
# 攻略实测：这两张 3 费牌在换卡流里是废牌，变幻收益低于尤诺主动技能，只用于凑卡组。
# 赦罪节使 was listed here too, but the codex prints it as 伤害 1 — it is the deck's only
# 力量 3 one-cost body, and a 1 费 is the only card that can open a tune chain. Recycling
# it refunded one energy and handed back a 3 费 that cannot be summoned at all, which is
# how a hand of tunable cards ended up with an empty front row.
REKINDLED_JUNK = frozenset({'幻昼骑士', '荣光节使'})
REKINDLED_TOWER_FUEL = REKINDLED_JUNK | {'赦罪节使', '裂变幼岩', '路标刻像', '欺诈奇藏'}

# 奇藏 look like 1 费 cards in hand and do land in the summon area, but they are not 声骸:
# nothing can be tuned onto them and they can never be used as tune material. Leaving them
# in the 1 费 body list made the tune loop drag them onto a body every round (the client
# always refuses) while their summons took one of the three front slots a unit needs.
# This table lives here rather than in rekindled_playbook because the running client caches
# that module in sys.modules, so a reload of the task alone never picks up a new symbol
# from it (ImportError: cannot import name 'rekindled_is_treasure').
REKINDLED_TREASURES = frozenset({'路标刻像', '转运机XE-01'})

# The 1 费 bodies this play summons and tunes with, minus the 奇藏 above.
REKINDLED_BODY_BASES = (frozenset(REKINDLED_BASES) - REKINDLED_TREASURES) | {'裂变幼岩'}
# 攻略A 的起手保留名单：机械造物负责换卡引擎，布偶过牌，野猪攒能量。
REKINDLED_CROCODILE = '角鳄'
REKINDLED_FIREPOWER = '库洛洛·极致火力'
REKINDLED_IRON_WALL = '库洛洛·不破铁壁'
REKINDLED_SUMMON_DECK = '热熔召集'
REKINDLED_TUNING_DECK = '热熔调律'
REKINDLED_WANBIAN_DECK = '万变'
REKINDLED_WANBIAN_CORE = '无归的谬误'
REKINDLED_WANBIAN_BASE = '审判战士'
REKINDLED_WANBIAN_DRAW = ('先锋幼岩', '晶螯蝎')
REKINDLED_WANBIAN_TUNE = ('云海妖精', '鸣咔咔', *REKINDLED_WANBIAN_DRAW, '暗夜骑士')
REKINDLED_WANBIAN_KEEP = frozenset({
    REKINDLED_WANBIAN_BASE, '云海妖精', *REKINDLED_WANBIAN_DRAW, '裂变幼岩', PIG, PUPPET,
})
REKINDLED_GOD_KING_DECK = '无冠奇藏'
REKINDLED_BURST_DECK = '充盈爆裂'
REKINDLED_BURST_TRIAL_DECK = '充盈爆裂·试验'
REKINDLED_BIPOLAR_DECK = '双极同化'
REKINDLED_BIPOLAR_REFORGE = '双极·渊陨重锋'
REKINDLED_BIPOLAR_GUN = '双极·星升辉铳'
REKINDLED_BIPOLAR_ECHOES = (REKINDLED_BIPOLAR_REFORGE, REKINDLED_BIPOLAR_GUN)
REKINDLED_CARD_OCR_ALIASES = {
    '广岩机麋': '矿岩机麋',
    '又极·星升辉铳': REKINDLED_BIPOLAR_GUN,
    '又极·渊陨重锋': REKINDLED_BIPOLAR_REFORGE,
    '星升辉銃': REKINDLED_BIPOLAR_GUN,
    '不破铁壁': REKINDLED_IRON_WALL,
    '稚变幼岩': '釉变幼岩',
}
# 海维夏 gains Assimilation when summoned, so it counts in a filled row.
REKINDLED_ASSIMILATION = (*REKINDLED_ENERGY_REFUNDS, *REKINDLED_BIPOLAR_ECHOES,
                         REKINDLED_FIREPOWER, REKINDLED_IRON_WALL, '海维夏')
REKINDLED_GOD_KING_CORE = '伪作的神王'
REKINDLED_GOD_KING_DOMAIN = '无冠之心'
REKINDLED_BURST_CORE = '罗蕾莱'
REKINDLED_BURST_PRISM = '釉变幼岩'
REKINDLED_BURST_SEARCHER = '矿岩熊蜂'
REKINDLED_TUNING_TABLE = '弥音调律台'
REKINDLED_ICE_COCOON = '寒冰之茧'
REKINDLED_BURST_BODIES = (REKINDLED_BURST_SEARCHER, REKINDLED_BURST_PRISM, '霜鳞蜃甲')
REKINDLED_BURST_TREASURES = (REKINDLED_TUNING_TABLE, REKINDLED_ICE_COCOON)
REKINDLED_BURST_TARGETS = ('隐迹铁影', '持刃贵族')
REKINDLED_BURST_SUMMON_TARGETS = ('隐迹铁影',)
REKINDLED_BURST_KEEP = frozenset((*REKINDLED_BURST_BODIES, *REKINDLED_BURST_TREASURES,
                                  '欺诈奇藏', '路标刻像', '转运机XE-01', PIG, PUPPET))
REKINDLED_BURST_TUNE_RESERVE = frozenset((REKINDLED_BURST_PRISM, *REKINDLED_BURST_TREASURES,
                                          '持刃贵族', '路标刻像', '转运机XE-01', PIG, PUPPET))
REKINDLED_GOD_KING_MUSICIAN = '奏谕乐师'
REKINDLED_GOD_KING_SUMMONER = '噼啪啪'
REKINDLED_GOD_KING_TREASURES = ('路标刻像', '全息地图', '行猎号角', '储备武器', '角斗装具')
REKINDLED_GOD_KING_KEEP = frozenset({
    REKINDLED_GOD_KING_SUMMONER, REKINDLED_GOD_KING_MUSICIAN, '湮灭棱镜', '振铎乐师',
    PIG, PUPPET, '路标刻像',
})
REKINDLED_DUELISTS = {'千咲': (126, 419), '尤诺': (256, 280), '赞妮': (265, 560)}
REKINDLED_TUNING_PRISM = '湮灭棱镜'
REKINDLED_TUNING_MUSICIAN = '振铎乐师'
REKINDLED_TUNING_SIGNPOST = '路标刻像'
REKINDLED_TUNING_TREASURES = frozenset({REKINDLED_TUNING_SIGNPOST, '弥音调律台'})
REKINDLED_TUNING_KEEP = frozenset({PIG, PUPPET, REKINDLED_TUNING_SIGNPOST, REKINDLED_TUNING_PRISM,
                                   '欺诈奇藏', '裂变幼岩', '重工铁蹄'})
REKINDLED_SUMMON_APE = '嚣风戏猿'
REKINDLED_SUMMON_JUVENILE = '锐爪幼猿'
REKINDLED_SUMMON_PUFFER = '魔王河豚'
REKINDLED_AERO_PRISM = '气动棱镜'
REKINDLED_SUMMON_DOMAIN = '荣光遗迹'
REKINDLED_SUMMON_CORE = '荣耀狮像'
REKINDLED_SUMMON_RECIPE = {
    REKINDLED_SUMMON_DOMAIN: 1, REKINDLED_SUMMON_CORE: 1, REKINDLED_SUMMON_APE: 2,
    '热熔棱镜': 2, '重工铁蹄': 2, '青羽鹭': 2, '锐爪幼猿': 2, '风鬃狼': 2,
    '裂变幼岩': 2, '碎獠猪': 2, '工头布偶': 2, '路标刻像': 1, '转运机XE-01': 1,
}
REKINDLED_SUMMON_UNLOCKS = {REKINDLED_SUMMON_APE: 2000, '重工铁蹄': 600, '锐爪幼猿': 600}
REKINDLED_SUMMON_SUBSTITUTIONS = {'风鬃狼': REKINDLED_SUMMON_PUFFER, '青羽鹭': REKINDLED_AERO_PRISM}
REKINDLED_SUMMON_ENGINE = frozenset({REKINDLED_SUMMON_PUFFER, REKINDLED_SUMMON_JUVENILE, REKINDLED_SUMMON_APE})
REKINDLED_SUMMON_KEEP = frozenset({
    *REKINDLED_SUMMON_ENGINE, '转运机XE-01', PIG, PUPPET,
})
REKINDLED_RECIPES = {
    REKINDLED_BURST_DECK: ({
        REKINDLED_GOD_KING_DOMAIN: 1, REKINDLED_BURST_CORE: 1,
        **dict.fromkeys((*REKINDLED_BURST_BODIES, *REKINDLED_BURST_TARGETS), 2),
        '裂变幼岩': 1, PIG: 2, PUPPET: 2, '欺诈奇藏': 2,
        **dict.fromkeys(REKINDLED_BURST_TREASURES, 1), '转运机XE-01': 1,
    }, {
        '持刃贵族': 2000, '隐迹铁影': 2000, '釉变幼岩': 600,
        '霜鳞蜃甲': 600, '矿岩熊蜂': 600, '寒冰之茧': 600,
    }),
    REKINDLED_SUMMON_DECK: (REKINDLED_SUMMON_RECIPE, REKINDLED_SUMMON_UNLOCKS),
    REKINDLED_TUNING_DECK: ({
        REKINDLED_SUMMON_DOMAIN: 1, REKINDLED_SUMMON_CORE: 1, REKINDLED_TUNING_MUSICIAN: 2,
        '热熔棱镜': 2, '重工铁蹄': 2, REKINDLED_TUNING_PRISM: 2, '裂变幼岩': 2, '碎獠猪': 2,
        '工头布偶': 2, '欺诈奇藏': 1, '融火虫': 2, '弥音调律台': 1, '路标刻像': 1, '转运机XE-01': 1,
    }, {REKINDLED_TUNING_MUSICIAN: 2000, REKINDLED_TUNING_PRISM: 600, '弥音调律台': 600}),
    REKINDLED_WANBIAN_DECK: ({
        '倒转之塔': 1, REKINDLED_WANBIAN_CORE: 1,
        REKINDLED_WANBIAN_BASE: 2, '云海妖精': 2, '先锋幼岩': 2, '裂变幼岩': 2,
        '碎獠猪': 2, '晶螯蝎': 2, '工头布偶': 2, '欺诈奇藏': 2,
        '暗夜骑士': 2, '路标刻像': 1, '转运机XE-01': 1,
    }, {}),
    REKINDLED_GOD_KING_DECK: ({
        REKINDLED_GOD_KING_DOMAIN: 1, REKINDLED_GOD_KING_CORE: 1,
        REKINDLED_GOD_KING_MUSICIAN: 2, REKINDLED_TUNING_MUSICIAN: 2,
        REKINDLED_GOD_KING_SUMMONER: 2, REKINDLED_TUNING_PRISM: 2,
        '裂变幼岩': 2, PIG: 2, PUPPET: 2, '欺诈奇藏': 1,
        '行猎号角': 1, '角斗装具': 1, '路标刻像': 1, '全息地图': 1, '储备武器': 1,
    }, {REKINDLED_GOD_KING_MUSICIAN: 2000, REKINDLED_GOD_KING_SUMMONER: 600,
        '全息地图': 600, '储备武器': 600}),
    REKINDLED_BIPOLAR_DECK: ({
        '倒转之塔': 1, '海维夏': 1, '探隧重机': 2, '矿岩机麋': 2,
        REKINDLED_BIPOLAR_REFORGE: 2, REKINDLED_BIPOLAR_GUN: 2, REKINDLED_FIREPOWER: 2, REKINDLED_IRON_WALL: 2,
        PIG: 2, PUPPET: 2, '欺诈奇藏': 2, '路标刻像': 1, '转运机XE-01': 1,
    }, {REKINDLED_FIREPOWER: 2000, REKINDLED_IRON_WALL: 2000}),
}
REKINDLED_KEEP = frozenset({'探隧重机', '矿岩机麋', '工头布偶', '碎獠猪', REKINDLED_CROCODILE,
                            REKINDLED_FIREPOWER, REKINDLED_SUMMON_APE, '锐爪幼猿', '魔王河豚', '转运机XE-01',
                            REKINDLED_TUNING_PRISM, '重工铁蹄', '热熔棱镜', '弥音调律台'})
REKINDLED_TRANSPORT = re.compile(r'^转运机\s*XE[-－]?\s*01$', re.IGNORECASE)
REKINDLED_TRANSPORT_KEEP = frozenset({*REKINDLED_ENERGY_REFUNDS, PIG, PUPPET, '欺诈奇藏', '转运机XE-01'})
REKINDLED_BIPOLAR_KEEP = REKINDLED_TRANSPORT_KEEP.union(
    REKINDLED_BIPOLAR_ECHOES, {REKINDLED_IRON_WALL, '路标刻像'})
REKINDLED_NEW_CARDS = (.40, .085, .60, .157)
REKINDLED_FINISHED = (.40, .252, .61, .348)
REKINDLED_CARD_CLOSE = (.375, .919, .617, .982)
REKINDLED_TACTIC_GAIN = (.40, .327, .565, .396)
REKINDLED_TACTIC_CONTINUE = (.39, .904, .612, .97)
REKINDLED_MAP_TITLE = (.048, .037, .182, .101)
REKINDLED_CRAFT_HINT = (.60, .744, .905, .811)
REKINDLED_CRAFT_TOGGLE_HINT = (.55, .115, .92, .174)
REKINDLED_CRAFT_INSPECT_HINT = (.245, .54, .57, .621)
REKINDLED_CRAFT_EDITOR_HINT = (.72, .787, .99, .863)
REKINDLED_CRAFT_CARD_TITLE = (.293, .120, .46, .18)
REKINDLED_CRAFT_CARD_OWNED = (.77, .811, .92, .862)
REKINDLED_CRAFT_CARD_QUANTITY = re.compile(r'^可用数量\s*[：:]\s*[1-9]\d*$')
REKINDLED_CRAFT_TOGGLE = re.compile(r'.*是否显示未拥有的卡牌.*')
REKINDLED_CRAFT_INSPECT = re.compile(r'.*查看未拥有卡牌的详细信息.*')
REKINDLED_CARD_TAB = (.70, .923, .80, .991)
REKINDLED_CRAFT_BUTTON = (.80, .89, .985, .97)
REKINDLED_UNLOCK_BUTTON = (.79, .86, .91, .93)
REKINDLED_QUEST_HEADER = (.024, .235, .24, .294)
REKINDLED_QUEST_OBJECTIVE = (.025, .282, .24, .332)
REKINDLED_QUEST_DISTANCE = (.012, .312, .132, .371)
REKINDLED_METER_LABEL = re.compile(r'^(\d{1,2})\s*米$')
REKINDLED_ANITA_QUEST = re.compile(r'^(?:和安妮塔交谈|与安妮塔[决決]斗)$')
REKINDLED_ANITA_ROW = (.123, .696, .24, .75)
REKINDLED_MAP_OPPONENT = (.70, .125, .82, .19)
REKINDLED_MAP_GO = (.76, .89, .94, .965)
REKINDLED_EVENT_TITLE = (.78, .127, .981, .192)
REKINDLED_EVENT_GO = (.78, .875, .982, .957)
REKINDLED_EVENT_ROW = re.compile(r'^荣耀之丘[：:]\s*激斗.*')
# The classic row is clipped in the activity list, so only the prefix survives OCR.
CLASSIC_EVENT_ROW = re.compile(r'^激斗[！!]\s*.*荣耀.*$')
EVENT_HEADER = (.048, .031, .161, .102)
EVENT_HEADER_TEXT = re.compile(r'^(?:推荐|周期|常驻)活动$')
EVENT_ROWS = (.091, .181, .219, .913)
REKINDLED_MAP_ROWS = (.105, .281, .265, .769)
REKINDLED_MAP_LIST = (.055, .219, .192, .256)
REKINDLED_FIRST_WIN = (.70, .672, .82, .745)
REKINDLED_LIST_LABEL = re.compile(r'决斗家列表.*')
REKINDLED_TERMINAL = (.045, .025, .14, .082)
REKINDLED_SPEAKER = (.42, .725, .60, .82)
REKINDLED_INTRO_CHOICE = re.compile(r'^(?:是的[。.]?|当然了[。.]?|提出[决決]斗邀请)$')
REKINDLED_KEYBOARD_INTRO_CHOICES = {
    '乔娜': re.compile(r'^(?:不用不用|我来挑战.*荣耀之丘.*|确实如此|好啊)[。.]?$'),
    '伊温德': re.compile(r'^(?:怎么了|你得罪他们了吗|也不是不能理解|没问题)[。.?？]?$'),
    '伊洛妮': re.compile(r'^(?:这些日灵在说什么呢|难道是在聊.*荣耀之丘.*|听起来挺有趣的|我想试试|没问题)[。.?？]?$'),
    '奥德吉尔': re.compile(r'^(?:你在做什么|听起来很有道理|正是如此)[。.?？]?$'),
    '斯威雷': re.compile(r'^(?:你在这里做研究吗|我能理解|我是来挑战你的)[。.?？]?$'),
    '阿尔多': re.compile(r'^(?:你在这做什么|你对它们很感兴趣吗|听起来很有意思|这个假设很有趣|'
                         r'我是来挑战你的|我想再切磋一下)[。.?？]?$'),
}
REKINDLED_EILONI_SPEAKERS = ('调皮的日灵', '稳重的日灵', '日灵们')
REKINDLED_RECOMMENDED_DECK = (.008, .92, .103, .965)
REKINDLED_RECOMMENDED_TOOLTIP = (.103, .863, .455, .907)
REKINDLED_USE_RECOMMENDED_DECK = (.74, .90, .97, .98)
REKINDLED_INTRO_ADVANCE = re.compile(r'^太好了.*[决決]斗开始[！!]?$')
REKINDLED_RETRY_FIRST = (.65, .533, .84, .602)
REKINDLED_RETRY_SECOND = (.65, .617, .84, .688)
REKINDLED_INVITATION = re.compile(r'.*要来[决決]斗吗[？?]$')
REKINDLED_WORLD_PROMPT = (.665, .485, .83, .55)
REKINDLED_POST_WIN_DIALOGUES = ('绫', '拉格希尔德', '卡塔丽娜', '乔娜', '伊温德', '伊洛妮', '斯威雷', '阿尔多')
REKINDLED_WORLD_OPPONENT = (.18, .285, .82, .455)
REKINDLED_WORLD_APPROACH = (.018, .205, .89, .46)
REKINDLED_WORLD_CENTER_NAME = (.38, .29, .72, .49)
CURRENT_DECK = (.015, .477, .145, .530)
CURRENT_DUELIST = (.018, .208, .18, .275)
CLASSIC_QUEST_TITLE = re.compile(r'^激斗[！!]?\s*向着荣耀之丘$')
CLASSIC_RESULT_DISMISS = re.compile(r'^点击.*(?:退出|关闭|继续|结束)$')
CLASSIC_RESULT_FOOTER = (.30, .83, .70, .993)
SELECTOR_TITLE = (.055, .035, .185, .108)
SELECTOR_CONFIRM = (.805, .88, .985, .97)
KNOWN_DUELIST = (.84, .127, .960, .186)
DOCTRINE_NAME = (.699, .371, .887, .438)
DECK_NAMES = re.compile(r'^(?:双镰坚守|冰火调谐)$')
SKILL_TARGETED = re.compile(r"选择\s*1\s*个目标\s*[（(]\s*1\s*[/／]\s*1\s*[）)]")
SKILL_NO_TARGET = re.compile(r"选择\s*1\s*个目标\s*[（(]\s*0\s*[/／]\s*1\s*[）)]")
REKINDLED_MORPH_CONFIRM = (.54, .868, .67, .958)
REKINDLED_MORPH_CANCEL = (.31, .868, .46, .958)
REKINDLED_REVEAL_DISMISS = (800, 400)
# The domain picker lays its candidates out at fixed columns when cost pips fail.
REKINDLED_PICKER_SLOTS = (527, 703, 886)
# The domain picker's cost dots sit around y≈322 in the 900-tall board space.
REKINDLED_PICKER_ROWS = (178, 292, 322, 400)
# Card centres in the picker row measured at board (527, 292).
REKINDLED_PICKER_CARD_Y = 312
# The picker popup: card band as fractions of the board, and the face brightness
# that separates a real card from the dimmed backdrop.
REKINDLED_PICKER_BAND = (.10, .50, .08, .92)
REKINDLED_PICKER_BRIGHT = 60
REKINDLED_PICKER_MIN_AREA = 8000


@dataclass(frozen=True)
class RekindledPlan:
    opponent_deck: str
    preset: str
    mulligan_machines: bool = False
    recharge_domain: bool = False
    deck_order: tuple[str, ...] = ()
    open_with_transport: bool = False
    trait_marker: str | None = None


REKINDLED_PLANS = {
    '卡利斯': RekindledPlan('同化群列', '战锋重铸'),
    '安妮塔': RekindledPlan('同化群列', '战锋重铸'),
    '绫': RekindledPlan('秘藏奇物', '战锋重铸', mulligan_machines=True, recharge_domain=True,
                         deck_order=('战锋重铸', REKINDLED_WANBIAN_DECK), open_with_transport=True),
    'N.A.N.A.': RekindledPlan('野性本能', '战锋重铸', mulligan_machines=True, recharge_domain=True,
                              deck_order=('战锋重铸', REKINDLED_SUMMON_DECK), open_with_transport=True),
    'I.R.I.S.': RekindledPlan('以巧制胜', '战锋重铸', mulligan_machines=True, recharge_domain=True),
    '扎希拉': RekindledPlan('充盈爆裂', '战锋重铸', mulligan_machines=True, recharge_domain=True,
                          open_with_transport=True),
    '卡塔丽娜': RekindledPlan('同化群列', '战锋重铸', mulligan_machines=True, recharge_domain=True,
                            deck_order=(REKINDLED_GOD_KING_DECK, '战锋重铸', REKINDLED_SUMMON_DECK),
                            open_with_transport=True),
    '拉格希尔德': RekindledPlan('无尽重构', '战锋重铸', mulligan_machines=True, recharge_domain=True,
                             deck_order=(REKINDLED_SUMMON_DECK, '战锋重铸',
                                         REKINDLED_WANBIAN_DECK, REKINDLED_TUNING_DECK),
                             open_with_transport=True),
    '阿尔多': RekindledPlan('野性本能', '战锋重铸', mulligan_machines=True, recharge_domain=True,
                          deck_order=(REKINDLED_BURST_DECK, REKINDLED_BURST_TRIAL_DECK, REKINDLED_BIPOLAR_DECK,
                                      REKINDLED_GOD_KING_DECK, '战锋重铸'),
                          open_with_transport=True, trait_marker='失去的生命-1'),
}
for opponent, deck, trait in (
        ('乔娜', '秘藏奇物', '不屈'),
        ('伊温德', '同化群列', '失去的生命-1'),
        ('伊洛妮', '以巧制胜', '受到的伤害-5'),
        ('奥德吉尔', '无尽重构', '坚韧'),
        ('斯威雷', '充盈爆裂', '失去7点生命'),
):
    REKINDLED_PLANS[opponent] = RekindledPlan(
        deck, '战锋重铸', mulligan_machines=True, recharge_domain=True,
        deck_order=((REKINDLED_BURST_DECK, REKINDLED_BURST_TRIAL_DECK, REKINDLED_BIPOLAR_DECK, '战锋重铸')
                    if opponent == '奥德吉尔' else (REKINDLED_BIPOLAR_DECK, '战锋重铸')),
        open_with_transport=True, trait_marker=trait,
    )


ICE_OPPONENTS = {
    '伊塔洛': ('野性本能', '无特性'),
    '安德鲁': ('以巧制胜', '最大回合数'),
    '峦泉': ('同化群列', '无特性'),
    '兰娜': ('充盈爆裂', '失去5点生命'),
    '乔安娜': ('无尽重构', '受到的伤害-5'),
    '乌苏拉': ('秘藏奇物', '失去66点生命'),
    '布里姆': ('以巧制胜', '随机声骸'),
    '吉尔森': ('充盈爆裂', '只有1点生命'),
    '瓦尔': ('野性本能', '使用主动技能'),
    '威尔艾米娜': ('同化群列', '失去4点生命'),
    '研究员加西亚': ('无尽重构', '失去10点生命'),
    '约翰': ('秘藏奇物', '部署阶段结束时'),
}
for opponent, (deck, trait) in ICE_OPPONENTS.items():
    preset = {'研究员加西亚': REKINDLED_GOD_KING_DECK, '约翰': REKINDLED_BURST_DECK}.get(
        opponent, REKINDLED_BIPOLAR_DECK)
    REKINDLED_PLANS[opponent] = RekindledPlan(
        deck, preset, mulligan_machines=True, recharge_domain=True,
        open_with_transport=True, trait_marker=trait)


def classic_opening_keep(deck, hand):
    """Keep a route to the chosen deck's first developed unit."""
    if deck == RIPPER_PLAN.deck:
        bases = (VANGUARD, PUFFER, HUNTER, PUPPET, TURTLE)
        upgrades = (RIPPER, MACHINE, BEAR, HERON)
    elif deck == FUSION_PLAN.deck:
        bases = (WARRIOR, LIZARD, PUFFER, CHIME, SCORPION, VANGUARD)
        upgrades = (NOBLE, MACHINE, BEAR)
    else:
        return frozenset(range(len(hand)))

    def best_indices(priority, limit):
        positions = [i for i, name in enumerate(hand) if name in priority]
        return sorted(positions, key=lambda i: priority.index(hand[i]))[:limit]

    board_start = best_indices(bases, 2)
    kept = set(board_start)
    kept.update(best_indices(upgrades, 1))
    if board_start:
        kept.update(best_indices((PIG,), 1))
    return frozenset(kept)


def rekindled_card_value(stats, cost):
    """Rank a deployed unit by damage first, because damage is what wins the duel.

    Rules: after combat, the total 伤害 of the units still standing is subtracted from
    the opponent's life, and each tune adds the incoming card's 伤害 on top of the unit
    already there. So 伤害 is the score, 力量 and 耐久 only decide whether that score
    survives long enough to be counted. Ranking by 耐久 first (the previous behaviour)
    picked sturdy bodies that never dealt damage and the opponent sat at full life for
    eight rounds.
    """
    durability = stats.get('耐久') if stats else None
    power = stats.get('力量') if stats else None
    damage = stats.get('伤害') if stats else None
    return (damage or power or cost * 2, durability or cost * 3, power or cost * 2, cost)


def rekindled_drag_sources(x, header_y):
    """Hand heights to lift a card from, most likely first.

    The hand renders at one of two heights: a collapsed row whose header sits at
    y=836, and a raised row whose header moves up to y=676. A drag from the wrong
    height is silently ignored, so a rejected drop retries the other height instead
    of skipping the card. Skipping is what kept every 3-cost card in hand while the
    board filled up with 1-cost units.
    """
    raised, collapsed = (x, 750), (x, HAND_Y)
    return (raised, collapsed) if header_y == 676 else (collapsed, raised)


def rekindled_bonus_damage(image, slot):
    """Read the green damage value in the upper-left corner of a deployed card."""
    x = SLOTS[slot]
    damage = cv2.cvtColor(image[507:531, x - 68:x - 45], cv2.COLOR_BGR2HSV)
    green = cv2.inRange(damage, (31, 35, 142), (85, 255, 255))
    return cv2.countNonZero(green) >= 12


def rekindled_treasure_label(x, header_y):
    return ((x - 79) / WIDTH, (header_y - 12) / HEIGHT,
            (x - 26) / WIDTH, (header_y + 29) / HEIGHT)


class RekindledRecipeUnavailable(RuntimeError):
    """A deck cannot be started with the available cards, currency or space."""


class GloryHillTask(BaseTask):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.name = "荣耀之丘·自动对战（实验）"
        self.description = ("支持从 NPC「选择挑战」、换牌或对局中启动。失败后重新挑战并轮换已保存的出战方案，"
                            "在激斗重燃「选择挑战」或「卡组构筑」界面可自动构筑齐卡预设。"
                            "支持简体中文 16:9 PC 客户端。"
                            "部分点按可在后台，拖牌时请将鸣潮切回前台。运行时请保持窗口未最小化。")
        self.default_config[DECK_CONFIG] = RIPPER_PROFILE
        self.config_type[DECK_CONFIG] = {'type': 'drop_down', 'options': list(DECK_PROFILES)}
        self.default_config[TASK_MODE] = BATTLE_MODE
        self.config_type[TASK_MODE] = {
            'type': 'drop_down', 'options': [BATTLE_MODE, BUILD_MODE, CAMPAIGN_MODE, CLASSIC_CAMPAIGN_MODE],
        }
        self.default_config[PRESET_CONFIG] = AUTO_PRESET
        self.config_type[PRESET_CONFIG] = {
            'type': 'drop_down', 'options': [AUTO_PRESET, *DECK_PRESETS, CROCODILE_PRESET,
                                             *(deck for deck in REKINDLED_RECIPES if deck not in DECK_PRESETS)],
        }
        self.default_config[OPPONENT_CONFIG] = '绫'
        self.config_type[OPPONENT_CONFIG] = {'type': 'drop_down', 'options': [AUTO_OPPONENT, *REKINDLED_PLANS]}
        self.group_name = "Daily Activities"
        self.group_icon = task_icon("category-daily")
        self.supported_languages = ["zh_CN"]
        self._click_input = None
        self._drag_input = None
        self._drag_interrupted = False
        self.fusion_deck = False
        self._rules = CLASSIC_RULES
        self._prepared_profile = None
        self._rekindled_round_hint = None
        self._reset_inspections()

    def _reset_inspections(self):
        self._inspections_round = None
        self._hand_inspections = []
        self._field_inspections = {}
        self._rekindled_stats_round = None
        self._rekindled_stats_cache = ()
        self._rekindled_hand_round = None
        self._rekindled_hand_cache = {}
        self._rekindled_hand_art = None

    def _exact(self, region, text):
        return self._read(region, re.compile(re.escape(text)))[1]

    def _challenge_button(self):
        button = self._exact(CHALLENGE_BUTTON, '前往决斗')
        return button if button and self._exact(CHALLENGE_HEADER, '选择挑战') else None

    def _wait_visible(self, condition, timeout=5):
        return self.wait_until(condition, time_out=timeout)

    def _can_click(self):
        if not self.hwnd or not self.hwnd.exists or win32gui.IsIconic(self.hwnd.hwnd):
            return False
        return isinstance(self._click_input, PostMessageInteraction) or self._drag_input.clickable()

    def _click_visible(self, box, down_time=.01):
        if not box or not self._can_click():
            raise RuntimeError('未能点击已识别的荣耀之丘按钮，请检查鸣潮窗口。')
        self.click_box(box, down_time=down_time, after_sleep=.30)
        self.next_frame()

    def _deck_editor_counts(self):
        if not (self._exact(SELECTOR_TITLE, '卡组构筑')
                and self._exact(DECK_SAVE_BUTTON, '保存卡组')
                and self._exact((.724, .198, .775, .239), '领域')):
            return None
        counts = []
        for region, expected_total in DECK_COUNTERS:
            match, _ = self._read(region, PRESET_INVENTORY)
            if not match or int(match[2]) != expected_total:
                return None
            counts.append(int(match[1]))
        return tuple(counts)

    def _rekindled_editor_click(self, point):
        self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台以操作卡组。')
        self._drag_input.move(*point)
        self.sleep(.15)
        if self._drag_input.clickable():
            self._drag_input.click(*point, down_time=.16)
        self.sleep(.40)
        self.next_frame()

    def _rekindled_catalog_position(self, names, cost_three_only=True):
        """Find named cards and their available copies in the editor."""
        filter_button = (.514, .138, .680, .201)
        filter_name = 'COST3' if cost_three_only else '所有卡牌'
        filter_row = (.51, .292, .65, .334) if cost_three_only else (.51, .201, .65, .249)
        if not self._exact(filter_button, filter_name):
            self._rekindled_editor_click(self._screen_point(947, 150))
            option = self._wait_visible(lambda: self._exact(filter_row, filter_name))
            if not option:
                raise RuntimeError(f'未识别到卡牌目录的「{filter_name}」筛选项。')
            self._rekindled_editor_click(option.center())
            if not self._wait_visible(lambda: self._exact(filter_button, filter_name)):
                raise RuntimeError(f'未确认卡牌目录已切换至「{filter_name}」。')
        page = self._wait_visible(self._rekindled_catalog_page_number)
        if not page:
            raise RuntimeError('未识别到激斗重燃的卡牌目录页码。')
        current, total = page
        found = {}
        for index in (*range(current, total + 1), *range(current - 1, 0, -1)):
            self._rekindled_catalog_page(current, index, total)
            current = index
            for y in (447, 758):
                for x in (220, 436, 652, 867):
                    self._rekindled_editor_click(self._screen_point(x, y))
                    detail = self._wait_visible(
                        lambda: self._exact((.035, .025, .125, .096), '详情'), timeout=1)
                    if not detail:
                        continue
                    name = self._rekindled_catalog_name()
                    stock = self._rekindled_catalog_stock()
                    if name in names:
                        found[name] = (index, x, y, stock)
                    close = self._screen_point(1508, 54)
                    for attempt in range(2):
                        self._rekindled_editor_click(close)
                        if self._wait_visible(lambda: self._rekindled_catalog_page_number() == (index, total)):
                            break
                        if attempt or not self._exact((.035, .025, .125, .096), '详情'):
                            raise RuntimeError('关闭详情后未返回卡牌目录。')
                    if names <= found.keys():
                        return found, (current, total)
        return found, (current, total)

    def _fill_rekindled_recipe(self, recipe, deck_name, unlock_prices=None):
        if self._deck_editor_counts() != (0, 0, 0):
            raise RuntimeError('请在空卡组槽位构筑配方。')
        substitutions = {base: upgrade for base, upgrade in REKINDLED_SUMMON_SUBSTITUTIONS.items()
                         if deck_name == REKINDLED_SUMMON_DECK and base in recipe}
        names = recipe.keys() | substitutions.values()
        entries, (current, total) = self._rekindled_catalog_position(names, cost_three_only=False)
        unlock_prices = unlock_prices or {}
        if recipe.keys() - entries.keys():
            self._rekindled_editor_click(self._screen_point(1152, 54))
            entries, (current, total) = self._rekindled_catalog_position(
                names, cost_three_only=False)
        recipe = dict(recipe)
        for base, upgrade in substitutions.items():
            if upgrade in entries and (entries[upgrade][3] or 0) >= recipe[base]:
                recipe[upgrade] = recipe.pop(base)
        missing = [name for name, copies in recipe.items()
                   if name not in entries
                   or ((entries[name][3] or 0) < copies
                       and (entries[name][3] is not None or name not in unlock_prices))]
        if missing:
            raise RekindledRecipeUnavailable(f'配方库存不足：{"、".join(missing)}。')
        locked = [name for name in recipe if entries[name][3] is None]
        current = self._check_rekindled_unlock_budget(entries, locked, unlock_prices, current, total)
        for name, copies in recipe.items():
            page, x, y, stock = entries[name]
            self._rekindled_catalog_page(current, page, total)
            current = page
            self._rekindled_editor_click(self._screen_point(x, y))
            if not self._wait_visible(lambda: self._rekindled_catalog_name() == name):
                raise RuntimeError(f'未确认待加入的卡牌「{name}」。')
            if stock is None:
                stock = self._unlock_rekindled_catalog_card(name, unlock_prices[name])
                if stock < copies:
                    raise RuntimeError(f'「{name}」的可用数量不足。')
            for remaining in range(stock - 1, stock - copies - 1, -1):
                add = self._exact((.76, .857, .935, .932), '加入')
                if not add:
                    raise RuntimeError(f'「{name}」无法加入卡组。')
                self._rekindled_editor_click(add.center())
                if not self._wait_visible(lambda: self._rekindled_catalog_stock() == remaining, timeout=3):
                    raise RuntimeError(f'未确认「{name}」已加入卡组。')
            self._rekindled_editor_click(self._screen_point(1508, 54))
            if not self._wait_visible(lambda: self._rekindled_catalog_page_number() == (page, total)):
                raise RuntimeError('关闭详情后未返回卡牌目录。')
        self._scroll_rekindled_deck_to_top()
        def recipe_complete():
            counts = self._deck_editor_counts()
            return counts == (1, 1, 20) or (
                self._exact(DECK_SAVE_BUTTON, '保存卡组')
                and self._exact((.10, .139, .26, .206), '卡组已满编')
                and self._exact((.78, .23, .97, .31), REKINDLED_SUMMON_DOMAIN)
                and self._exact((.78, .42, .97, .53), REKINDLED_SUMMON_CORE)
                and self._read((.89, .29, .985, .40), re.compile(r'^6\s*[/／]\s*6$'))[1]
            )

        if not self._wait_visible(recipe_complete):
            raise RuntimeError('未确认配方已填入 1 张领域、1 张核心声骸和 20 张其他卡牌。')
        self._name_deck(deck_name)
        self._click_visible(self._exact(DECK_SAVE_BUTTON, '保存卡组'), down_time=.15)
        if not self._wait_visible(lambda: self._rekindled_named_deck_tile(deck_name)):
            raise RuntimeError(f'保存后未确认「{deck_name}」满编。')
        return deck_name

    def _check_rekindled_unlock_budget(self, entries, locked, prices, current, total):
        unlock_cost = sum(prices[name] for name in locked)
        for name in locked:
            page, x, y, _ = entries[name]
            self._rekindled_catalog_page(current, page, total)
            current = page
            self._rekindled_editor_click(self._screen_point(x, y))
            if not self._wait_visible(lambda: self._rekindled_catalog_name() == name):
                raise RuntimeError(f'未确认「{name}」的卡牌详情。')
            unlock = self._exact((.76, .857, .935, .932), '解锁')
            price = self._number((.81, .80, .94, .868), REKINDLED_CURRENCY)
            balance = self._number(REKINDLED_CURRENCY_REGION, REKINDLED_CURRENCY)
            self._rekindled_editor_click(self._screen_point(1508, 54))
            if not self._wait_visible(lambda: self._rekindled_catalog_page_number() == (page, total)):
                raise RuntimeError('核对解锁条件后未能返回卡牌目录。')
            if not unlock or price != prices[name]:
                raise RekindledRecipeUnavailable(f'未确认「{name}」的活动货币解锁价格。')
            if balance is None:
                raise RekindledRecipeUnavailable(f'配方需 {unlock_cost} 活动货币，未识别到当前余额。')
            if balance < unlock_cost:
                raise RekindledRecipeUnavailable(f'配方需 {unlock_cost} 活动货币，当前余额为 {balance}。')
        return current

    def _build_rekindled_recipe(self, deck_name, *, search_existing=True):
        recipe, prices = REKINDLED_RECIPES[deck_name]
        if self._challenge_button():
            if not self._rekindled_challenge():
                raise RuntimeError(f'「{deck_name}」卡组用于激斗重燃。')
            self._open_deck_selector()
        if self._deck_editor_counts() is None:
            if not self._exact(SELECTOR_TITLE, '卡组构筑'):
                raise RuntimeError('请打开激斗重燃的卡组构筑。')
            if search_existing and self._find_rekindled_named_deck(deck_name):
                return deck_name
            slot = next((i for i in range(len(self._deck_slots())) if self._empty_deck_slot(i)), None)
            if slot is not None:
                self._choose_deck_slot(slot)
            else:
                for _ in range(5):
                    tile = self._rekindled_empty_deck_tile()
                    if tile:
                        self._rekindled_editor_click(tile.center())
                        break
                    self._scroll_rekindled_deck_list(-2)
                else:
                    if deck_name == REKINDLED_BURST_DECK:
                        return self._upgrade_rekindled_burst_trial(prices)
                    raise RekindledRecipeUnavailable('未识别到激斗重燃的空卡组槽位。')
            self._click_visible(self._exact(DECK_EDIT_BUTTON, '卡组构筑'), down_time=.15)
            if not self._wait_visible(lambda: self._deck_editor_counts() == (0, 0, 0)):
                raise RuntimeError('未确认已进入激斗重燃的空卡组。')
        return self._fill_rekindled_recipe(recipe, deck_name, prices)

    def _upgrade_rekindled_burst_trial(self, prices):
        tile = self._find_rekindled_named_deck(REKINDLED_BURST_TRIAL_DECK)
        if not tile:
            raise RekindledRecipeUnavailable('未识别到空卡组槽位或已保存的充盈爆裂试验组。')
        self._rekindled_editor_click(tile.center())
        self._click_visible(self._exact(DECK_EDIT_BUTTON, '卡组构筑'), down_time=.15)
        if not self._wait_visible(lambda: self._deck_editor_counts() == (1, 1, 20)
                                  and self._exact(DECK_EDITOR_NAME, REKINDLED_BURST_TRIAL_DECK)):
            raise RuntimeError('未确认已进入满编的充盈爆裂试验组。')
        names = set(REKINDLED_BURST_TARGETS)
        entries, (current, total) = self._rekindled_catalog_position(names)
        if names - entries.keys():
            self._rekindled_editor_click(self._screen_point(1152, 54))
            entries, (current, total) = self._rekindled_catalog_position(names, cost_three_only=False)
        if names - entries.keys():
            raise RekindledRecipeUnavailable('试验组编辑页未识别到完整配方所需的三费声骸。')
        locked = [name for name in REKINDLED_BURST_TARGETS if entries[name][3] is None]
        try:
            current = self._check_rekindled_unlock_budget(entries, locked, prices, current, total)
        except RekindledRecipeUnavailable:
            if self._upgrade_rekindled_burst_trial_iron_shadows(entries, prices):
                return REKINDLED_BURST_TRIAL_DECK
            raise
        for name in locked:
            page, x, y, _ = entries[name]
            self._rekindled_catalog_page(current, page, total)
            current = page
            self._rekindled_editor_click(self._screen_point(x, y))
            self._unlock_rekindled_catalog_card(name, prices[name])
            self._rekindled_editor_click(self._screen_point(1508, 54))
            if not self._wait_visible(lambda: self._rekindled_catalog_page_number() == (page, total)):
                raise RuntimeError('解锁后未返回卡牌目录。')
        return self._build_deck(REKINDLED_BURST_DECK, replace_burst_trial=True)

    def _upgrade_rekindled_burst_trial_iron_shadows(self, targets, prices):
        incoming, outgoing = '隐迹铁影', '游鳞机枢'
        stock = targets[incoming][3]
        if stock not in (None, 2):
            return False
        if stock is None:
            page_number = self._rekindled_catalog_page_number()
            if not page_number:
                return False
            try:
                self._check_rekindled_unlock_budget(targets, (incoming,), prices, *page_number)
            except RekindledRecipeUnavailable:
                return False
        names = {incoming, outgoing}
        entries, (current, total) = self._rekindled_catalog_position(names, cost_three_only=False)
        if names - entries.keys() or entries[outgoing][3] != 0:
            return False
        page, x, y, stock = entries[incoming]
        if stock is None:
            self._rekindled_catalog_page(current, page, total)
            self._rekindled_editor_click(self._screen_point(x, y))
            stock = self._unlock_rekindled_catalog_card(incoming, prices[incoming])
            self._rekindled_editor_click(self._screen_point(1508, 54))
            if not self._wait_visible(lambda: self._rekindled_catalog_page_number() == (page, total)):
                raise RuntimeError('解锁隐迹铁影后未返回卡牌目录。')
        if stock != 2 or not self._rekindled_replace_cards(outgoing, incoming, 2):
            return False
        self._click_visible(self._exact(DECK_SAVE_BUTTON, '保存卡组'), down_time=.15)
        if not self._wait_visible(lambda: self._rekindled_named_deck_tile(REKINDLED_BURST_TRIAL_DECK)):
            raise RuntimeError('保存后未确认已加入两张隐迹铁影的充盈爆裂试验组。')
        self.log_info('已保存充盈爆裂试验组，两张隐迹铁影替换了游鳞机枢。')
        return True

    def _scroll_rekindled_deck_to_top(self):
        point = self._screen_point(1450, 580)
        self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台以核对卡组。')
        for _ in range(18):
            if self._deck_editor_counts() is not None:
                return
            self._drag_input.scroll(*point, 6)
            self._drag_input.move(*self._screen_point(1100, 120))
            self.sleep(.3)
            self.next_frame()

    def _rekindled_named_deck_tile(self, name):
        if not self._exact(SELECTOR_TITLE, '卡组构筑') or self._exact(DECK_SAVE_BUTTON, '保存卡组'):
            return None
        boxes = self.ocr(.06, .13, .95, .86)
        cards = [box for box in boxes if box.name.strip() == name]
        if len(cards) > 1:
            return None
        if cards:
            tile = cards[0]
            x, y = tile.center()
            left = .512 if x / self.width > .5 else .075
            counters = sorted((box for box in boxes
                               if left + .24 < box.center()[0] / self.width < left + .426
                               and abs(box.center()[1] - y) < .024 * self.height),
                              key=lambda box: box.center()[0])
            counts = ''.join(box.name.replace('□', '') for box in counters)
            if REKINDLED_DECK_COUNTS.search(counts):
                return tile
        for slot in range(len(self._deck_slots())):
            name_box = self._deck_slot_named(slot, name)
            if name_box and self._deck_slot_counts(slot) == (1, 1, 20):
                return name_box
        return None

    def _rekindled_empty_deck_tile(self):
        for label in self.ocr(.073, .15, .72, .865):
            if label.name.strip() != '默认卡组名称':
                continue
            x, y = label.center()
            left = .512 if x / self.width > .5 else .073
            row = y / self.height
            if row < .25:
                continue
            counters = self.ocr(left + .24, row - .021, left + .425, row + .021)
            if any(re.search(r'[/／]', box.name) for box in counters):
                continue
            art = self.frame[round((row - .17) * self.height):round((row - .04) * self.height),
                             round((left + .025) * self.width):round((left + .36) * self.width), :3]
            if art.size and ((art.max(axis=2) - art.min(axis=2)) > 45).mean() < .015:
                return label
        return None

    def _scroll_rekindled_deck_list(self, direction):
        point = self._screen_point(700, 614)
        self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台以查找卡组。')
        self._drag_input.move(*point)
        for _ in range(8):
            self._drag_input.scroll(*point, direction)
            self.sleep(.15)
        self.next_frame()

    def _find_rekindled_named_deck(self, name):
        tile = self._rekindled_named_deck_tile(name)
        if tile:
            return tile
        for direction in (-2, 2):
            for _ in range(5):
                self._scroll_rekindled_deck_list(direction)
                tile = self._rekindled_named_deck_tile(name)
                if tile:
                    return tile
        return None

    def _rekindled_catalog_page_number(self):
        match, _ = self._read((.34, .887, .432, .945), PRESET_INVENTORY)
        if match:
            page, total = map(int, match.groups())
            if 1 <= page <= total:
                return page, total

    def _rekindled_catalog_page(self, current, target, total):
        direction = 1 if target > current else -1
        arrow = self._screen_point(1052 if direction > 0 else 175, 824)
        for expected in range(current + direction, target + direction, direction):
            self._rekindled_editor_click(arrow)
            if not self._wait_visible(lambda: self._rekindled_catalog_page_number() == (expected, total)):
                raise RuntimeError('未确认激斗重燃的卡牌目录翻页。')

    def _rekindled_catalog_stock(self):
        return self._number((.806, .805, .94, .868), re.compile(r'^可用数量\s*[：:]?\s*([0-2])$'))

    def _rekindled_catalog_name(self):
        return ''.join(box.name.strip().replace('・', '·')
                       for box in self.ocr(.292, .125, .594, .18))

    def _dismiss_rekindled_catalog_receipt(self):
        for _ in range(2):
            if not self._exact(REKINDLED_NEW_CARDS, '获得新卡牌'):
                return True
            close = self._wait_visible(lambda: self._read(
                REKINDLED_CARD_CLOSE, re.compile(r'.*位置关闭'))[1])
            if close:
                self._rekindled_editor_click(close.center())
        return not self._exact(REKINDLED_NEW_CARDS, '获得新卡牌')

    def _unlock_rekindled_catalog_card(self, name, price):
        if self._rekindled_catalog_name() != name:
            raise RuntimeError(f'未确认「{name}」的卡牌详情。')
        stock = self._rekindled_catalog_stock()
        if stock is not None:
            return stock
        balance = self._number(REKINDLED_CURRENCY_REGION, REKINDLED_CURRENCY)
        unlock = self._exact((.76, .857, .935, .932), '解锁')
        if (not unlock or self._number((.81, .80, .94, .868), REKINDLED_CURRENCY) != price
                or balance is None or balance < price):
            raise RuntimeError(f'未确认「{name}」解锁价为 {price} 或活动货币不足。')
        self._rekindled_editor_click(unlock.center())
        if (self._wait_visible(lambda: self._exact(REKINDLED_NEW_CARDS, '获得新卡牌'), timeout=5)
                and not self._dismiss_rekindled_catalog_receipt()):
            raise RuntimeError(f'「{name}」的获得新卡牌页面未关闭。')
        stock = self._wait_visible(self._rekindled_catalog_stock, timeout=5)
        if stock not in (1, 2) or self._number(REKINDLED_CURRENCY_REGION, REKINDLED_CURRENCY) != balance - price:
            raise RuntimeError(f'未确认「{name}」到账和更新后的活动货币余额。')
        self.log_info(f'已解锁「{name}」×{stock}，活动货币 {balance}→{balance - price}。')
        return stock

    def _rekindled_replace_cards(self, outgoing, incoming, copies, cost_three_only=False):
        if outgoing == incoming or copies not in (1, 2) or self._deck_editor_counts() != (1, 1, 20):
            raise RuntimeError('替换前须确认完整的激斗重燃卡组与两种不同卡牌。')
        found, (current, total) = self._rekindled_catalog_position(
            {outgoing, incoming}, cost_three_only=cost_three_only)
        if (outgoing not in found or incoming not in found
                or found[outgoing][3] is None or (found[incoming][3] or 0) < copies):
            return False
        for name, button, stock_delta in ((outgoing, '移除', 1), (incoming, '加入', -1)):
            page, x, y, stock = found[name]
            self._rekindled_catalog_page(current, page, total)
            current = page
            self._rekindled_editor_click(self._screen_point(x, y))
            if not self._wait_visible(lambda: self._rekindled_catalog_name() == name):
                raise RuntimeError(f'未确认要{button}的卡牌「{name}」。')
            area = (.57, .857, .756, .932) if button == '移除' else (.76, .857, .935, .932)
            for _ in range(copies):
                control = self._exact(area, button)
                if not control:
                    raise RuntimeError(f'未识别到「{name}」的{button}按钮。')
                self._rekindled_editor_click(control.center())
                stock += stock_delta
                if not self._wait_visible(lambda: self._rekindled_catalog_stock() == stock, timeout=3):
                    raise RuntimeError(f'未确认「{name}」{button}后的可用数量。')
            self._rekindled_editor_click(self._screen_point(1508, 54))
        self._scroll_rekindled_deck_to_top()
        complete = self._deck_editor_counts() == (1, 1, 20)
        if not complete:
            # The right pane scrolls independently. Ordinary card swaps leave the
            # verified domain alone, and can move its row above the viewport.
            rows = ''.join(box.name.strip() for box in self.ocr(.725, .23, .976, .575))
            complete = '核心声骸' in rows and '1/1' in rows and '其他卡牌' in rows and '20/20' in rows
        if not complete:
            raise RuntimeError('单卡替换后未确认完整的 22 张卡组。')
        return True

    def _rekindled_replace_three_cost(self, outgoing, incoming, copies):
        return self._rekindled_replace_cards(outgoing, incoming, copies, cost_three_only=True)

    def _build_rekindled_crocodile_deck(self):
        deck = '战锋重铸'
        from_challenge = bool(self._challenge_button() and self._rekindled_challenge())
        if from_challenge:
            self._open_deck_selector()
        if not self._exact(SELECTOR_TITLE, '卡组构筑') or self._deck_editor_counts() is not None:
            raise RuntimeError('请从激斗重燃的选择挑战或卡组列表启动角鳄构筑。')
        slot = next((slot for slot in range(len(self._deck_slots()))
                     if self._deck_slot_named(slot, deck) and self._deck_slot_counts(slot) == (1, 1, 20)), None)
        if slot is None:
            self._build_in_empty_slot(deck)
            slot = self._selected_deck_slot()
        self._choose_deck_slot(slot)
        edit = self._exact(DECK_EDIT_BUTTON, '卡组构筑') or self._exact(REKINDLED_CRAFT_BUTTON, '卡组构筑')
        self._click_visible(edit, down_time=.15)
        if not self._wait_visible(lambda: self._deck_editor_counts() == (1, 1, 20)):
            raise RuntimeError('未确认战锋重铸已有 22 张卡牌。')

        crocodile = REKINDLED_CROCODILE
        names = {crocodile, '坚岩斗士'}
        cards, (current, total) = self._rekindled_catalog_position(names)
        if crocodile not in cards:
            self._rekindled_editor_click(self._screen_point(1152, 54))
            cards, (current, total) = self._rekindled_catalog_position(names)
        if names - cards.keys():
            raise RuntimeError('COST3 目录未找到角鳄和坚岩斗士。')
        page, x, y, stock = cards[crocodile]
        fighter_stock = cards['坚岩斗士'][3]
        if fighter_stock is None or fighter_stock != 2 - (2 if stock is None else stock):
            raise RuntimeError('现有卡组未确认含两张待替换的牌或已换入的角鳄。')
        copies = 2 - fighter_stock
        if copies and stock is None:
            self._rekindled_catalog_page(current, page, total)
            self._rekindled_editor_click(self._screen_point(x, y))
            self._unlock_rekindled_catalog_card(crocodile, 2000)
            self._rekindled_editor_click(self._screen_point(1508, 54))
        if copies and not self._rekindled_replace_three_cost('坚岩斗士', crocodile, copies):
            raise RuntimeError('未确认有足够的角鳄用于替换坚岩斗士。')
        if copies:
            save = self._exact(DECK_SAVE_BUTTON, '保存卡组')
            if not save:
                raise RuntimeError('未识别到保存卡组按钮。')
            self._rekindled_editor_click(save.center())
        else:
            self._drag_input.send_key('esc', down_time=.14)
        if not self._wait_visible(lambda: self._saved_deck_visible(slot, deck)):
            raise RuntimeError('保存后未确认战锋重铸满编。')
        if from_challenge:
            self._click_visible(self._exact(SELECTOR_CONFIRM, '选择卡组'), down_time=.15)
            if not self._wait_visible(lambda: self._challenge_button()
                                      and self._rekindled_player_deck_complete()
                                      and self._exact(CURRENT_DECK, deck)):
                raise RuntimeError('未确认从挑战界面选用角鳄卡组。')
        return deck

    def _classic_tutorial_visible(self):
        return bool(self._read(CLASSIC_TUTORIAL_TITLE, CLASSIC_TUTORIAL_TEXT)[1])

    def _dismiss_classic_tutorial(self):
        """An empty tile opens the 卡组的构成 explainer; its 叉 sits at a fixed point.

        ESC would also pop the deck list, and the overlay ignores background taps, so
        the measured close point is used with the window forced to the foreground.
        """
        if not self._classic_tutorial_visible():
            return False
        point = self._screen_point(*CLASSIC_TUTORIAL_CLOSE)
        for _ in range(4):
            if not self._drag_input.clickable():
                self._force_foreground()
                self.sleep(.35)
            if self._drag_input.clickable():
                self._drag_input.click(*point, down_time=.18)
            else:
                self._inspection_click(*CLASSIC_TUTORIAL_CLOSE)
            self.sleep(.55)
            self.next_frame()
            if not self._classic_tutorial_visible():
                return True
        self.screenshot('glory_classic_tutorial_stuck')
        return False

    def _classic_deck_editor_counts(self):
        if self._classic_tutorial_visible():
            return None
        if not (self._exact(SELECTOR_TITLE, '卡组构筑')
                and self._read(CLASSIC_DECK_CORE, re.compile(r'^核心声[骸酸]$'))[1]
                and self._read(CLASSIC_DECK_ORDINARY, re.compile(r'^(?:(?:通常|常规)声骸|其他卡牌)$'))[1]):
            return None
        counts = []
        for region, limit in CLASSIC_DECK_COUNTERS:
            match, _ = self._read(region, PRESET_INVENTORY)
            if not match or int(match[2]) != limit:
                return None
            counts.append(int(match[1]))
        return tuple(counts)

    def _classic_catalog_page(self):
        match, _ = self._read(CLASSIC_CATALOG_PAGE, PRESET_INVENTORY)
        if not match:
            return None
        page, total = (int(value) for value in match.groups())
        return (page, total) if 1 <= page <= total <= 12 else None

    def _classic_catalog_turn_page(self, current, target):
        page, total = current
        arrow = CLASSIC_CATALOG_NEXT if target > page else CLASSIC_CATALOG_PREVIOUS
        direction = 1 if target > page else -1
        for expected in range(page + direction, target + direction, direction):
            self.click_relative(*arrow, down_time=.13, after_sleep=.35)
            if not self._wait_visible(lambda: self._classic_catalog_page() == (expected, total)):
                raise RuntimeError('未确认旧版声骸目录翻页。')

    def _classic_catalog_card(self, x, y, names):
        if not self._classic_catalog_page() or self._classic_deck_editor_counts() is None:
            raise RuntimeError('未确认旧版声骸目录和卡组计数。')
        self.click_relative(x, y, down_time=.13, after_sleep=.35)
        title_pattern = re.compile('|'.join(re.escape(name) for name in names))
        add_pattern = re.compile(r'^(?:加入|添加)(?:卡组)?$')
        unlock_pattern = re.compile(r'^(?:解锁|未解锁)$')

        def inspect():
            if not self._exact(CLASSIC_DETAIL_TITLE, '详情'):
                return None
            _, title = self._read(CLASSIC_CATALOG_DETAILS, title_pattern)
            _, add = self._read(CLASSIC_CATALOG_ADD, add_pattern)
            _, locked = self._read(CLASSIC_CATALOG_ADD, unlock_pattern)
            return (title, add) if title or add or locked else None

        return self._wait_visible(inspect, timeout=2)

    def _close_classic_catalog_card(self, counts):
        if not self._wait_visible(lambda: self._exact(CLASSIC_DETAIL_TITLE, '详情'), timeout=3):
            raise RuntimeError('未识别到旧版卡牌详情。')
        # The detail page 叉 sits higher than the deck editor's own 叉; calibrate per screen.
        close = self._screen_point(*CLASSIC_DETAIL_CLOSE)
        for attempt in range(3):
            if attempt == 2:
                self.send_key('esc', down_time=.12, after_sleep=.35)
            elif self._drag_input.clickable():
                self._drag_input.move(*close)
                self.sleep(.20)
                if self._drag_input.clickable():
                    self._drag_input.click(*close, down_time=.16)
            else:
                self._inspection_click(*CLASSIC_DETAIL_CLOSE)
            if self._wait_visible(lambda: not self._exact(CLASSIC_DETAIL_TITLE, '详情'), timeout=3):
                break
        else:
            self.screenshot('glory_classic_detail_not_closed')
            raise RuntimeError('未能关闭旧版卡牌详情。')
        if not self._wait_visible(lambda: self._classic_deck_editor_counts() == counts):
            self.screenshot('glory_classic_counts_unconfirmed')
            raise RuntimeError('关闭旧版卡牌详情后，未确认卡组计数。')

    def _find_classic_recipe_cards(self, names, baseline=(0, 0)):
        _, filter_button = self._read(CLASSIC_CATALOG_FILTER, re.compile(r'^[^\d]{2,5}级声骸$'))
        if filter_button:
            self._click_visible(filter_button, down_time=.14)
            all_echoes = self._wait_visible(lambda: self._exact((.512, .196, .677, .492), '所有声骸'), timeout=3)
            if all_echoes:
                self._click_visible(all_echoes, down_time=.14)
                if not self._wait_visible(lambda: self._exact(CLASSIC_CATALOG_FILTER, '所有声骸')):
                    raise RuntimeError('未确认旧版声骸筛选已切换为「所有声骸」。')
            else:
                self._click_visible(filter_button, down_time=.14)
        current = self._classic_catalog_page()
        if not current:
            raise RuntimeError('未识别到旧版声骸目录页码。')
        _, total = current
        self._classic_catalog_turn_page(current, 1)
        found = {}
        for page in range(1, total + 1):
            for y in CLASSIC_CATALOG_ROWS:
                for x in CLASSIC_CATALOG_COLUMNS:
                    detail = self._classic_catalog_card(x, y, names)
                    if not detail:
                        if self._classic_deck_editor_counts() != baseline:
                            raise RuntimeError('扫描旧版声骸目录时，无法确认原卡组计数。')
                        continue
                    title, add = detail
                    if title and add:
                        found[title.name.strip()] = page, x, y
                    self._close_classic_catalog_card(baseline)
                    if len(found) == len(names):
                        return found
            if page < total:
                self._classic_catalog_turn_page((page, total), page + 1)
        missing = '、'.join(name for name in names if name not in found)
        raise RuntimeError(f'旧版目录未识别到可加入的声骸「{missing}」。')

    def _build_classic_deck(self, deck):
        core, ordinary = CLASSIC_DECK_RECIPES[deck]
        if self._challenge_button():
            self._open_deck_selector()
        counts = self._classic_deck_editor_counts()
        if counts is None and self._exact(SELECTOR_TITLE, '卡组构筑'):
            if self._exact((.074, .16, .94, .825), deck):
                raise RuntimeError(f'卡组列表已存在「{deck}」，请使用已保存的同名卡组。')
            slot = self._classic_empty_slot()
            counts = None
            if slot is not None:
                counts = self._select_classic_slot_and_open(slot)
                if counts is not None and counts != (0, 0):
                    self._close_classic_editor()
                    counts = None
            if counts is None:
                counts = self._open_classic_empty_draft()
            if counts is None:
                raise RuntimeError('未能打开旧版空卡组的编辑页。')
        if counts != (0, 0):
            raise RuntimeError('未确认旧版空卡组。')
        self._fill_classic_deck(core, ordinary, counts)
        self._name_deck(deck)
        self._click_visible(self._exact(DECK_SAVE_BUTTON, '保存卡组'), down_time=.14)
        if not self._wait_visible(lambda: self._classic_saved_deck_visible(deck)):
            raise RuntimeError('未确认保存后的旧版卡组。')
        self.log_info(f'已保存旧版卡组「{deck}」，合计 21 张牌。', notify=True)
        return deck

    def _fill_classic_deck(self, core, ordinary, counts=(0, 0)):
        """Add the recipe on top of whatever the draft already holds."""
        counts = tuple(counts)
        have_core, have_other = counts
        if counts == (1, 20):
            return counts
        locations = self._find_classic_recipe_cards((core, *ordinary), baseline=counts)
        for category, cards in enumerate(((core,), ordinary)):
            for name in cards:
                if category == 0 and have_core >= 1:
                    continue
                if category == 1 and have_other >= 20:
                    continue
                page, x, y = locations[name]
                current = self._classic_catalog_page()
                if not current:
                    raise RuntimeError('加入声骸前未能确认旧版目录页码。')
                self._classic_catalog_turn_page(current, page)
                for _ in range(1 if category == 0 else 2):
                    if category == 0 and have_core >= 1:
                        break
                    if category == 1 and have_other >= 20:
                        break
                    detail = self._classic_catalog_card(x, y, (name,))
                    if not detail or not all(detail):
                        break
                    self._click_visible(detail[1], down_time=.14)
                    after = (have_core + (category == 0), have_other + (category == 1))
                    if not self._wait_visible(lambda: self._classic_deck_editor_counts() == after, timeout=2):
                        self._close_classic_catalog_card(after)
                    have_core, have_other = after
        counts = (have_core, have_other)
        if counts != (1, 20) or self._classic_deck_editor_counts() != counts:
            raise RuntimeError('未确认旧版卡组包含 1 张核心声骸和 20 张通常声骸。')
        return counts

    def _classic_saved_deck_visible(self, deck):
        if not self._exact(SELECTOR_TITLE, '卡组构筑') or self._exact(DECK_SAVE_BUTTON, '保存卡组'):
            return False
        slot = self._selected_deck_slot()
        if slot is None:
            return False
        dx, dy = self._deck_slots()[slot]
        if not self._deck_slot_named(slot, deck):
            return False
        line = ''.join(box.name.replace('□', '') for box in self.ocr(.275 + dx, .332 + dy, .503 + dx, .374 + dy))
        return bool(CLASSIC_SAVED_COUNTS.search(line))

    def _name_deck(self, deck):
        if not self._exact(DECK_NAME_DIALOG, '卡组名称'):
            if self._exact(DECK_EDITOR_NAME, deck):
                return
            # An unfinished draft already carries a name, so any label can be renamed.
            if not self.ocr(*DECK_EDITOR_NAME):
                raise RuntimeError('未识别到新卡组的名称。')
            self.click_relative(.962, .166, down_time=.14, after_sleep=.35)
            if not self._wait_visible(lambda: self._exact(DECK_NAME_DIALOG, '卡组名称')):
                raise RuntimeError('未识别到卡组命名对话框。')
        if not self._exact(DECK_NAME_INPUT, deck):
            self._focus_deck_name_input()
            self.send_key_down('ctrl')
            try:
                self.send_key('a', down_time=.08)
            finally:
                self.send_key_up('ctrl')
            self.next_frame()
            self.input_text(deck)
            self.next_frame()
            if (not self._wait_visible(lambda: self._exact(DECK_NAME_INPUT, deck), timeout=3)
                    and self._drag_input.clickable()):
                from pynput.keyboard import Controller
                self._focus_deck_name_input()
                if self._drag_input.clickable():
                    self._drag_input.send_key_down('ctrl')
                    try:
                        self._drag_input.send_key('a', down_time=.08)
                    finally:
                        self._drag_input.send_key_up('ctrl')
                    Controller().type(deck)
                    self.next_frame()
        if not self._wait_visible(lambda: self._exact(DECK_NAME_INPUT, deck)):
            raise RuntimeError(f'命名框未显示「{deck}」。')
        self._click_visible(self._exact(DECK_NAME_CONFIRM, '确认'), down_time=.14)
        if not self._wait_visible(lambda: self._exact(DECK_EDITOR_NAME, deck)):
            raise RuntimeError(f'未确认卡组名称为「{deck}」。')

    def _focus_deck_name_input(self):
        """Put the caret in the name field; a background tap alone does not focus it."""
        if not self._can_click():
            self._force_foreground()
            self.sleep(.4)
        point = (round(.48 * self.width), round(.472 * self.height))
        if self._drag_input.clickable():
            self._drag_input.click(*point, down_time=.14)
        else:
            self._inspection_click(point[0], point[1])
        self.sleep(.35)
        self.next_frame()

    def _quick_build_open(self):
        return self._exact(QUICK_BUILD_TITLE, '快速构筑')

    def _build_confirmation(self, region, button):
        text = ''.join(box.name for box in self.ocr(*BUILD_DIALOG_TEXT)).replace(' ', '')
        if '所选主题构筑卡组' in text and '覆盖' in text and '当前卡组构筑' in text:
            return self._exact(region, button)
        return None

    def _read_presets(self):
        boxes = self.ocr(.188, .27, .70, .733)
        presets = []
        for name in boxes:
            if name.name.strip() not in DECK_PRESETS:
                continue
            x, y = name.center()
            counts = []
            for box in boxes:
                count_x, count_y = box.center()
                match = PRESET_INVENTORY.fullmatch(box.name.strip())
                if match and abs(count_x - x) < .04 * self.width and .018 < (count_y - y) / self.height < .055:
                    counts.append((box, int(match[1]), int(match[2])))
            if len(counts) == 1:
                count, owned, total = counts[0]
                presets.append((name, count, owned, total))
        return sorted(presets, key=lambda entry: (round(entry[0].center()[1] / self.height * 8),
                                                  entry[0].center()[0]))

    def _preset_selected(self, name, count):
        if not self._quick_build_open():
            return False
        x = round(self.width * (.464 if name.center()[0] < self.width / 2 else .833))
        center = (name.center()[1] + count.center()[1]) / (2 * self.height)
        # The second line can shift inside the OCR crop while the checkbox stays centered.
        row = round((center - .313) / .1245)
        y = round(self.height * (.313 + .1245 * row))
        radius = max(2, round(self.height * .009))
        checkbox = self.frame[y-radius:y+radius, x-radius:x+radius, :3]
        return checkbox.size > 0 and float((checkbox.max(axis=2) < 125).mean()) > .50

    def _build_deck(self, preset, *, replace_burst_trial=False):
        pending = self._build_confirmation(BUILD_DIALOG_CANCEL, '取消')
        if pending:
            self._click_visible(pending, down_time=.12)
            if not self._wait_visible(self._quick_build_open):
                raise RuntimeError('取消提示后未返回快速构筑。')
        if self._quick_build_open():
            if not self._inspection_click(1443, 105) or not self._wait_visible(self._deck_editor_counts):
                raise RuntimeError('无法返回卡组编辑页。')
        slot = None
        counts = self._deck_editor_counts()
        if counts is None and self._exact(SELECTOR_TITLE, '卡组构筑'):
            button = (self._exact(DECK_EDIT_BUTTON, '卡组构筑')
                      or self._exact(REKINDLED_CRAFT_BUTTON, '卡组构筑'))
            if button:
                slot = self._selected_deck_slot()
                if slot is None:
                    raise RuntimeError('请先选中一个空卡组槽位。')
                if self._saved_deck_visible(slot):
                    raise RuntimeError('当前槽位已有完整卡组，请选中空卡组。')
                self._click_visible(button, down_time=.12)
                counts = self._wait_visible(self._deck_editor_counts)
        if replace_burst_trial:
            if (preset != REKINDLED_BURST_DECK or counts != (1, 1, 20)
                    or not self._exact(DECK_EDITOR_NAME, REKINDLED_BURST_TRIAL_DECK)):
                raise RuntimeError('仅可在已核对的充盈爆裂试验组槽位升级该预设。')
        elif counts != (0, 0, 0):
            raise RuntimeError('请在激斗重燃的卡组构筑页选中空卡组。')

        self._click_visible(self._exact(QUICK_BUILD_BUTTON, '快速构筑'), down_time=.12)
        if not self._wait_visible(self._quick_build_open):
            raise RuntimeError('未识别到快速构筑预设。')
        available = [entry for entry in self._read_presets() if entry[2:] == (22, 22)
                     and (preset == AUTO_PRESET or entry[0].name.strip() == preset)]
        if not available:
            if replace_burst_trial:
                if not self._inspection_click(1443, 105) or not self._wait_visible(self._deck_editor_counts):
                    raise RuntimeError('核对预设库存后未能返回试验组编辑页。')
                raise RekindledRecipeUnavailable('充盈爆裂快速构筑尚未显示 22/22。')
            raise RuntimeError('当前没有识别到符合设置且集齐 22 张牌的预设。')

        name, count, _, _ = available[0]
        deck = name.name.strip()
        self._click_visible(name, down_time=.12)
        if not self._wait_visible(lambda: self._preset_selected(name, count), timeout=3):
            raise RuntimeError(f'未确认选中预设「{deck}」。')
        self._click_visible(self._exact(PRESET_CONFIRM, '确认'), down_time=.12)
        self._confirm_quick_build()
        if not self._wait_visible(lambda: self._deck_editor_counts() == (1, 1, 20)):
            raise RuntimeError('未能确认已填入 1 张领域、1 张核心声骸和 20 张其他卡牌。')
        self._name_deck(deck)
        self._click_visible(self._exact(DECK_SAVE_BUTTON, '保存卡组'), down_time=.12)
        if not self._wait_visible(lambda: self._rekindled_named_deck_tile(deck) if replace_burst_trial
                                  else self._saved_deck_visible(slot, deck)):
            self.screenshot('glory_hill_deck_save_unconfirmed')
            raise RuntimeError(f'保存后未识别到完整卡组「{deck}」。')
        self.log_info(f'已构筑并保存「{deck}」预设，合计 22 张牌。', notify=True)
        return deck

    def _confirm_quick_build(self):
        def confirm():
            return self._build_confirmation(BUILD_DIALOG_CONFIRM, '确认')

        self._click_visible(self._wait_visible(confirm), down_time=.12)
        if self._wait_visible(lambda: not confirm(), timeout=2):
            return
        if not self._drag_input.clickable():
            self._force_foreground()
        if not self._wait_visible(self._drag_input.clickable, timeout=10):
            raise RuntimeError('快速构筑确认未响应，请将鸣潮切回前台。')
        button = confirm()
        if button:
            self._drag_input.move(*button.center())
            self.sleep(.24)
            if self._drag_input.clickable():
                self._drag_input.click(*button.center(), down_time=.16)
            self.next_frame()

    def _deck_slots(self):
        # Saving the fourth deck exposes a fifth tile and moves the preceding rows up.
        return DECK_EXPANDED_SLOTS if self.ocr(*DECK_FIFTH_TITLE) else DECK_SLOT_POSITIONS

    def _classic_deck_slots(self):
        """Anchor tiles on their OCR'd name labels; the six-tile list can scroll."""
        return CLASSIC_DECK_SLOTS

    def _settle_classic_screen(self, timeout=6):
        """Screen transitions blur the list; read counts only from a stable frame."""
        previous = None
        for _ in range(max(1, int(timeout / .3))):
            self._dismiss_classic_tutorial()
            image = self.frame
            if image is not None:
                sample = image[round(.28 * self.height):round(.30 * self.height),
                               round(.30 * self.width):round(.46 * self.width), :3]
                if sample.size:
                    current = int(sample.mean())
                    if previous is not None and abs(current - previous) <= 1:
                        return True
                    previous = current
            self.sleep(.30)
            self.next_frame()
        return False

    def _classic_slot_counts(self, slot):
        """Read a classic tile's 核心声骸 / 其他卡牌 counts (the classic list has no 领域)."""
        offset_x, offset_y = self._classic_deck_slots()[slot]
        top = CLASSIC_SLOT_COUNTER_TOP + offset_y
        counts = []
        for left, right, total in CLASSIC_SLOT_COUNTERS:
            match, _ = self._read((left + offset_x, top, right + offset_x, top + .042), PRESET_INVENTORY)
            if not match or int(match[2]) != total:
                return None
            counts.append(int(match[1]))
        return tuple(counts)

    def _classic_slot_counts_settled(self, slot):
        for _ in range(3):
            self._settle_classic_screen(timeout=2)
            counts = self._classic_slot_counts(slot)
            if counts is not None:
                return counts
        return None

    def _classic_slot_named(self, slot, name):
        offset_x, offset_y = self._classic_deck_slots()[slot]
        left, top, right, bottom = CLASSIC_SLOT_LINE
        return self._exact((left + offset_x, top + offset_y, .233 + offset_x, bottom + offset_y), name)

    def _classic_empty_slot(self):
        for slot in range(len(self._classic_deck_slots())):
            counts = self._classic_slot_counts_settled(slot)
            if counts is not None:
                if counts == (0, 0):
                    return slot
                continue
            if self._classic_slot_named(slot, '默认卡组名称'):
                return slot
        return None

    def _classic_select_slot(self, slot):
        offset_x, offset_y = self._classic_deck_slots()[slot]
        x, y = CLASSIC_SLOT_CENTER
        point = (round((x + offset_x) * self.width), round((y + offset_y) * self.height))
        self._inspection_click(*point)
        self.sleep(.5)
        self.next_frame()
        self._dismiss_classic_tutorial()
        return self._classic_slot_selected(slot) or self._selected_deck_slot() == slot

    def _dismiss_classic_tutorial(self):
        """An empty tile can open the 卡组的构成 explainer; close it before reading counts."""
        tutorial = self._read(CLASSIC_TUTORIAL_TITLE, CLASSIC_TUTORIAL_TEXT)[1]
        if not tutorial:
            return False
        for _ in range(3):
            if not self._read(CLASSIC_TUTORIAL_TITLE, CLASSIC_TUTORIAL_TEXT)[1]:
                return True
            if self._drag_input.clickable():
                self._drag_input.click(self._screen_point(*CLASSIC_TUTORIAL_CLOSE), down_time=.16)
            else:
                self._inspection_click(*CLASSIC_TUTORIAL_CLOSE)
            self.sleep(.6)
            self.next_frame()
        return not self._read(CLASSIC_TUTORIAL_TITLE, CLASSIC_TUTORIAL_TEXT)[1]

    def _classic_slot_selected(self, slot):
        """A selected classic tile draws a thin gold outline around the whole card."""
        offset_x, offset_y = self._classic_deck_slots()[slot]
        left, right = .072 + offset_x, .499 + offset_x
        top, bottom = .132 + offset_y, .344 + offset_y
        x1, x2 = round(left * self.width), round(right * self.width)
        y1, y2 = round(top * self.height), round(bottom * self.height)
        band = self.frame[y1:y2, x1:x2, :3]
        if not band.size:
            return False
        blue, green, red = band.transpose(2, 0, 1)
        gold = (blue < 120) & (green > 150) & (red > 200)
        # The outline is a few pixels wide; a fill threshold would never match it.
        return bool(gold.mean() > .012)

    def _select_classic_slot_and_open(self, slot):
        """Select a classic tile and open its editor.

        The tile click can raise the 卡组的构成 explainer over the editor, so every step
        clears the overlay before reading, and the editor is re-read once more after
        the last attempt in case it opened behind the explainer.
        """
        for _ in range(3):
            self._dismiss_classic_tutorial()
            counts = self._classic_deck_editor_counts()
            if counts is not None:
                return counts
            button = self._exact(DECK_EDIT_BUTTON, '卡组构筑') or self._exact(SELECTOR_CONFIRM, '卡组构筑')
            if not button:
                break
            self._classic_select_slot(slot)
            self._dismiss_classic_tutorial()
            button = self._exact(DECK_EDIT_BUTTON, '卡组构筑') or self._exact(SELECTOR_CONFIRM, '卡组构筑')
            if not button:
                continue
            self._click_visible(button, down_time=.14)
            self._dismiss_classic_tutorial()
            counts = self._wait_visible(self._classic_deck_editor_counts, timeout=6)
            if counts is not None:
                return counts
        self._dismiss_classic_tutorial()
        self._settle_classic_screen(timeout=3)
        return self._classic_deck_editor_counts()

    def _close_classic_editor(self):
        """Leave the classic deck editor back to the six-tile list.

        The editor's 叉 does not respond to synthetic clicks, but ESC does.
        """
        self._dismiss_classic_tutorial()
        for _ in range(3):
            if self._classic_deck_editor_counts() is None:
                return True
            if not self._drag_input.clickable():
                self._force_foreground()
                self.sleep(.4)
            self.send_key('esc', down_time=.14, after_sleep=.8)
            self.next_frame()
            self._dismiss_classic_tutorial()
            if self._classic_deck_editor_counts() is None:
                return True
        self.screenshot('glory_classic_editor_not_closed')
        return False

    def _classic_list_visible(self):
        """The six-tile list shows 卡组构筑 with no editor counters and no tutorial."""
        return (self._exact(SELECTOR_TITLE, '卡组构筑')
                and not self._classic_tutorial_visible()
                and self._classic_deck_editor_counts() is None)

    def _open_classic_empty_draft(self):
        """Try every tile until an empty draft editor opens; return its counts."""
        for slot in range(len(self._classic_deck_slots())):
            counts = self._select_classic_slot_and_open(slot)
            if counts == (0, 0):
                return counts
            if counts is not None and not self._close_classic_editor():
                self.log_info('旧版卡组编辑页未能关闭，继续尝试下一个槽位。')
                break
        return None

    def _selected_deck_slot(self):
        selected = []
        for slot, (offset_x, offset_y) in enumerate(self._deck_slots()):
            left, top, right, bottom = DECK_SLOT_BORDER
            x1, x2 = (round((x + offset_x) * self.width) for x in (left, right))
            y1, y2 = (round((y + offset_y) * self.height) for y in (top, bottom))
            blue, green, red = self.frame[y1:y2, x1:x2, :3].transpose(2, 0, 1)
            yellow = (blue < 110) & (green > 160) & (red > 215)
            if (yellow.mean(axis=1) > .65).any():
                selected.append(slot)
        return selected[0] if len(selected) == 1 else None

    def _deck_slot_named(self, slot, name):
        dx, dy = self._deck_slots()[slot]
        return self._exact((.073 + dx, .326 + dy, .233 + dx, .381 + dy), name)

    def _saved_deck_visible(self, previous_slot, expected_name=None):
        if not self._exact(SELECTOR_TITLE, '卡组构筑') or self._exact(DECK_SAVE_BUTTON, '保存卡组'):
            return False
        slot = self._selected_deck_slot()
        if slot is None or (previous_slot is not None and previous_slot != slot):
            return False
        return (self._deck_slot_counts(slot) == (1, 1, 20)
                and (expected_name is None or bool(self._deck_slot_named(slot, expected_name))))

    def _deck_slot_counts(self, slot):
        offset_x, offset_y = self._deck_slots()[slot]
        counts = []
        for left, right, total in DECK_SLOT_COUNTERS:
            region = (left + offset_x, .332 + offset_y, right + offset_x, .374 + offset_y)
            match, _ = self._read(region, PRESET_INVENTORY)
            if not match or int(match[2]) != total:
                return None
            counts.append(int(match[1]))
        return tuple(counts)

    def _open_deck_selector(self):
        if self._rekindled_challenge() and self._exact(REKINDLED_RECOMMENDED_DECK, '推荐卡组'):
            x1, y1, x2, y2 = REKINDLED_RECOMMENDED_TOOLTIP
            tooltip = self.frame[round(y1 * self.height):round(y2 * self.height),
                                 round(x1 * self.width):round(x2 * self.width), :3]
            if tooltip.size and (tooltip.min(axis=2) >= 238).mean() > .5:
                self._rekindled_editor_click(self._screen_point(82, 795))
                if not self._wait_visible(lambda: self._exact(
                        REKINDLED_USE_RECOMMENDED_DECK, '一键使用推荐卡组')):
                    raise RuntimeError('未识别到推荐卡组的引导详情页。')
                self._rekindled_editor_click(self._screen_point(1508, 53))
                if not self._wait_visible(self._challenge_button):
                    raise RuntimeError('未能从推荐卡组返回选择挑战。')
        if not self._inspection_click(552, 449):
            raise RuntimeError('无法打开我方卡组。')
        if not self._wait_visible(lambda: self._exact(SELECTOR_TITLE, '卡组构筑')):
            raise RuntimeError('未识别到卡组选择界面。')

    def _empty_deck_slot(self, slot):
        counts = self._deck_slot_counts(slot)
        if counts is not None:
            return counts == (0, 0, 0)

        offset_x, offset_y = self._deck_slots()[slot]
        if not self._deck_slot_named(slot, '默认卡组名称'):
            return False
        x1, x2 = (round((x + offset_x) * self.width) for x in (.15, .42))
        y1, y2 = (round((y + offset_y) * self.height) for y in (.19, .316))
        art = self.frame[y1:y2, x1:x2, :3]
        return art.size > 0 and float((art.max(axis=2) - art.min(axis=2) > 45).mean()) < .015

    def _build_from_rekindled_challenge(self, preset):
        self._open_deck_selector()
        return self._build_in_empty_slot(preset)

    def _build_in_empty_slot(self, preset):
        slot = next((slot for slot in range(len(self._deck_slots())) if self._empty_deck_slot(slot)), None)
        if slot is None:
            raise RuntimeError('卡组列表中没有识别到空卡组。')
        self._choose_deck_slot(slot)
        return self._build_deck(preset)

    def _choose_deck_slot(self, slot):
        if self._selected_deck_slot() == slot:
            return
        offset_x, offset_y = self._deck_slots()[slot]
        x, y = DECK_SLOT_CENTER
        self._inspection_click(round((x + offset_x) * WIDTH), round((y + offset_y) * HEIGHT))
        if not self._wait_visible(lambda: self._selected_deck_slot() == slot):
            raise RuntimeError('未能确认选中的卡组槽位。')

    def _rekindled_player_deck_complete(self):
        counts = ''.join(box.name.replace('□', '') for box in self.ocr(*REKINDLED_PLAYER_DECK_COUNTS))
        return bool(REKINDLED_DECK_COUNTS.search(counts))

    def _prepare_rekindled_deck(self, preset, build_missing=True):
        have_deck = self._rekindled_player_deck_complete()
        if have_deck and self._exact(CURRENT_DECK, preset):
            return True
        if not self._exact(SELECTOR_TITLE, '卡组构筑'):
            self._open_deck_selector()
        tile = self._find_rekindled_named_deck(preset)
        if not tile and build_missing and preset in REKINDLED_RECIPES:
            try:
                built = self._build_rekindled_recipe(preset, search_existing=False)
                if built == REKINDLED_BURST_TRIAL_DECK and preset == REKINDLED_BURST_DECK:
                    raise RekindledRecipeUnavailable('已保存加入隐迹铁影的试验组，完整配方仍缺牌。')
            except RekindledRecipeUnavailable as error:
                self.log_info(f'暂时无法构筑「{preset}」，尝试其他出战方案。{error}')
                if self._exact(DECK_SAVE_BUTTON, '保存卡组'):
                    self._rekindled_editor_click(self._screen_point(1508, 53))
                    if not self._wait_visible(lambda: self._exact(SELECTOR_TITLE, '卡组构筑')
                                              and not self._exact(DECK_SAVE_BUTTON, '保存卡组')):
                        raise RuntimeError('未能从空卡组编辑页返回卡组列表。') from error
                if not self._inspection_click(1508, 53) or not self._wait_visible(self._challenge_button):
                    raise RuntimeError('未能从卡组列表返回选择挑战。') from error
                return False
            tile = self._wait_visible(lambda: self._rekindled_named_deck_tile(preset))
            if not tile:
                raise RuntimeError(f'未能选用刚保存的「{preset}」。')
        if tile:
            self._rekindled_editor_click(tile.center())
        else:
            if have_deck or not build_missing:
                if not self._inspection_click(1508, 53) or not self._wait_visible(self._challenge_button):
                    raise RuntimeError('未能从卡组列表返回选择挑战。')
                return False
            self._build_in_empty_slot(preset)
        confirm = self._wait_visible(lambda: self._exact(SELECTOR_CONFIRM, '选择卡组'))
        self._click_visible(confirm, down_time=.15)

        def equipped():
            return (self._challenge_button() and self._rekindled_player_deck_complete()
                    and self._exact(CURRENT_DECK, preset))

        if not self._wait_visible(equipped, timeout=3):
            if self._exact(SELECTOR_TITLE, '卡组构筑'):
                self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台确认卡组。')
                confirm = self._exact(SELECTOR_CONFIRM, '选择卡组')
                if confirm:
                    self._rekindled_editor_click(confirm.center())
            if not self._wait_visible(equipped):
                raise RuntimeError('未能确认重新进入准备页并选用完整卡组。')
        self.log_info(f'激斗重燃使用「{preset}」卡组。')
        return True

    def _select_rekindled_duelist(self, name):
        if self._exact(CURRENT_DUELIST, name):
            return True
        if not self._inspection_click(552, 222) or not self._wait_visible(
                lambda: self._exact(SELECTOR_TITLE, '战术选择')):
            raise RuntimeError('未识别到激斗重燃的战术选择界面。')
        self._rekindled_editor_click(self._screen_point(*REKINDLED_DUELISTS[name]))
        confirm = self._wait_visible(lambda: self._exact(KNOWN_DUELIST, name)
                                     and self._exact(SELECTOR_CONFIRM, '确认'), timeout=3)
        if not confirm:
            self._rekindled_editor_click(self._screen_point(1508, 53))
            if not self._wait_visible(self._challenge_button):
                raise RuntimeError('未能从战术选择返回挑战准备。')
            return False
        self._click_visible(confirm, down_time=.15)
        if not self._wait_visible(lambda: self._challenge_button() and self._exact(CURRENT_DUELIST, name)):
            raise RuntimeError(f'未确认激斗重燃已选用「{name}」。')
        return True

    def _select_saved_deck(self, plan):
        self._open_deck_selector()
        candidates = [box for box in self.ocr(.074, .16, .94, .825) if box.name.strip() == plan.deck]
        if not candidates:
            if not self._inspection_click(1508, 53) or not self._wait_visible(self._challenge_button):
                raise RuntimeError('未能从卡组列表返回选择挑战。')
            self.log_info(f'卡组列表中没有识别到「{plan.deck}」，尝试下一套出战方案。')
            return False
        if len(candidates) > 1:
            raise RuntimeError(f'卡组列表中发现多个「{plan.deck}」，请使用唯一的卡组名称。')
        self._click_visible(candidates[0])
        self._click_visible(self._wait_visible(lambda: self._exact(SELECTOR_CONFIRM, '选择卡组')))
        if not self._wait_visible(lambda: self._challenge_button() and self._exact(CURRENT_DECK, plan.deck)):
            raise RuntimeError(f'未能确认已选中「{plan.deck}」。')
        return True

    def _select_duelist(self, plan):
        if not self._inspection_click(552, 222):
            raise RuntimeError('无法打开我方战术选择。')
        if not self._wait_visible(lambda: self._exact(SELECTOR_TITLE, '战术选择')):
            raise RuntimeError('未识别到战术选择界面。')
        if not self._exact(KNOWN_DUELIST, plan.duelist):
            if not self._inspection_click(*plan.duelist_tile) or not self._wait_visible(
                lambda: self._exact(KNOWN_DUELIST, plan.duelist)
            ):
                raise RuntimeError(f'未能确认决斗家「{plan.duelist}」。')
        if not self._exact(DOCTRINE_NAME, plan.doctrine):
            if not self._inspection_click(*plan.doctrine_tile) or not self._wait_visible(
                lambda: self._exact(DOCTRINE_NAME, plan.doctrine)
            ):
                raise RuntimeError(f'未能确认战术「{plan.doctrine}」。')
        self._click_visible(self._wait_visible(lambda: self._exact(SELECTOR_CONFIRM, '确认')))
        if not self._wait_visible(lambda: self._challenge_button() and self._exact(CURRENT_DUELIST, plan.duelist)):
            raise RuntimeError(f'未能确认已选中「{plan.duelist}」。')

    def _opponent_name(self):
        if self._rekindled_challenge():
            name = ''.join(box.name.strip() for box in self.ocr(*REKINDLED_OPPONENT_REGION))
            if re.sub(r'[.．·\s]', '', name).upper() == 'NANA':
                return 'N.A.N.A.'
            return name
        text = ''.join(box.name for box in self.ocr(*OPPONENT_REGION)).replace(' ', '')
        return re.split(r'[·・•]', text)[-1].strip()

    def _rekindled_challenge(self):
        if self._exact((.648, .025, .85, .096), '同好会保卫战'):
            return True
        if not self._read(REKINDLED_TRAIT_LABEL, REKINDLED_TRAIT_TITLE)[1]:
            return False
        deck_line = ''.join(box.name for box in self.ocr(*REKINDLED_OPPONENT_DECK))
        if REKINDLED_DECK_COUNTS.search(deck_line.replace('□', '')):
            return True
        name = ''.join(box.name.strip() for box in self.ocr(*REKINDLED_OPPONENT_REGION))
        return name in ICE_OPPONENTS and ICE_OPPONENTS[name][0] in deck_line

    def _rekindled_core_condition(self):
        for box in self.ocr(*REKINDLED_CORE_CONDITION):
            if re.search(r'核心挑[战戰]', box.name):
                return box.name
        return None

    def _is_rekindled_duel(self):
        if self._rekindled_discover_count() is not None:
            return True
        if (self._exact(REKINDLED_DOMAIN_PICKER, '选择想要召唤的手牌')
                or self._exact(REKINDLED_RETURN_PICKER_TITLE, REKINDLED_RETURN_PICKER)):
            # An interrupted special summon leaves this picker over a dimmed board, so
            # every counter reads empty. Without this the entry guard treats the duel as
            # a broken popup and no run can resume from that screen.
            return True
        if self._rekindled_domain_charge() is not None:
            # 倒转之塔's N/4 meter only exists in this event, so it identifies the new
            # duel even while a banner covers the round counter or the summon label.
            # Resuming a saved run used to fall through to the classic loop (which has
            # no domain meter) and time out on a board it could not read.
            return True
        if self._exact(REKINDLED_SUMMON_LABEL, '已召唤声骸'):
            return True
        if not self._rekindled_round_number():
            return False
        return bool(self._exact(REKINDLED_CORE_PROGRESS, '进行中') or self._rekindled_core_condition()
                    or self._exact(REKINDLED_CORE_NAME, '海维夏')
                    or self._rekindled_deployment())

    def _rekindled_discover_count(self):
        return self._number(REKINDLED_DISCOVER_HEADER, REKINDLED_DISCOVER_COUNT)

    def _rekindled_stat_duelist(self):
        """Read the skill title when resuming a duel without a preparation page."""
        def read_duelist():
            if self._rekindled_yuno_tooltip_visible():
                return '尤诺'
            if self._exact((.645, .455, .83, .61), '强制加班'):
                return '赞妮'

        duelist = read_duelist()
        if duelist:
            return duelist
        if not self._start_button() or not self._drag_input.clickable():
            return None
        self._drag_input.move(*self._screen_point(*REKINDLED_YUNO_HOVER))
        try:
            return self._wait_visible(read_duelist, timeout=1.5)
        finally:
            self._drag_input.move(*self._screen_point(*BOARD_NEUTRAL))
            self.next_frame()

    def _rekindled_health(self):
        """Read both duelists' life, so the task can tell whether it is winning."""
        player = self._number(REKINDLED_PLAYER_HP, HP_RE)
        opponent = self._number(REKINDLED_OPPONENT_HP, HP_RE)
        return player, opponent

    def _rekindled_deployment(self):
        if (not self._start_button() or not self._rekindled_start_enabled()
                or not self._exact(REKINDLED_SUMMON_LABEL, '已召唤声骸')):
            return None
        round_number = self._rekindled_round_number()
        count = self._number(COUNT_REGION, COUNT_RE)
        energy = self._number(ENERGY_REGION, ENERGY_RE)
        if round_number is None or count is None or energy is None:
            return None
        return round_number, count, energy

    def _rekindled_round_number(self):
        turn = self._number(ROUND_REGION, CLASSIC_RULES.round_pattern)
        if turn is None:
            # The HUD sometimes renders the counter as a bare "3/8" with no 回合 prefix,
            # which the shared pattern rejects; without this the whole deployment read
            # comes back empty and the round looks unrecognisable.
            turn = self._number(ROUND_REGION, re.compile(r'^([1-8])\s*[/／]\s*8$'))
        if turn is None:
            # Andrew's Icefield duel ends after one round.
            turn = self._number(ROUND_REGION, re.compile(r'^(?:回合\s*[:：]?\s*)?(1)\s*[/／]\s*1$'))
        hint = self._rekindled_round_hint
        if hint is not None and turn is not None and turn >= hint:
            # The counter caught up with the guess, so stop standing in for it.
            self._rekindled_round_hint = None
            return turn
        if hint is not None and self._read(REKINDLED_ROUND_END, re.compile(r'.*[/／]\s*8$'))[1]:
            # A six-card opposing hand slides over the round badge and leaves only a
            # sliver of the first digit, so round 2 comes back as "1/8" and the duel
            # looks like it rewinded — the battle wait then never saw the round
            # advance and gave up at the timer. The "/8" suffix stays visible and a
            # round never moves backwards, so trust the counter read before the battle.
            return hint
        return turn

    def _rekindled_start_enabled(self):
        image = board_image(self.frame)
        if image is None:
            return False
        label = image[425:473, 55:151, :3]
        return bool((label.min(axis=2) > 210).mean() > .06)

    def _rekindled_hand_costs(self):
        image = board_image(self.frame)
        if image is None:
            return ()
        rows = []
        for y in (676, 836):
            raw = self._rekindled_cost_pips(image, y, 105, 1495)
            costs = [(x, cost) for x, cost in raw if 1 <= cost <= 4]
            if costs:
                # A zero-cost domain can have bright artwork in the pip band. Use
                # the dominant half-step offset of the centered card row to exclude it.
                # 1-6 cards sit on a 162.5px grid; 7-8 cards compress into the same
                # [394, 1206] span and overlap the rightmost pip of 3-cost cards (3->2).
                step = 162.5
                grids = []
                for offset in (WIDTH / 2, WIDTH / 2 + step / 2):
                    grids.append([(x, y, cost) for x, cost in costs
                                  if abs(x - offset - round((x - offset) / step) * step) <= 8])
                for total in (7, 8):
                    cstep = 812.5 / (total - 1)
                    compressed = [(x, y, 3 if cost == 2 else cost) for x, cost in costs
                                  if 375 <= x <= 1225
                                  and abs(x - 393.75 - round((x - 393.75) / cstep) * cstep) <= 14]
                    if len(compressed) >= 6:
                        grids.append(compressed)
                rows.extend(grids)
        best = tuple(max(rows, key=lambda cards: (sum(cost in (1, 3) for _, _, cost in cards), len(cards)),
                         default=()))
        # A 1..5 card hand never reaches x>=1190 (5-card max is 1125). Seeing a card at
        # x>=1190 with <=4 visible pips means a 7-card compressed hand buried the single
        # top-right pips of the 1-cost cards on the left under their right neighbors.
        if best and len(best) <= 4 and any(card[0] >= 1190 for card in best):
            y_row = best[0][1]
            raw = self._rekindled_cost_pips(image, y_row, 105, 1495)
            detected = [(x, 3 if cost == 2 else cost) for x, cost in raw if 1 <= cost <= 4]
            slots_7 = (387, 523, 663, 798, 934, 1064, 1206)
            rebuilt = []
            for sx in slots_7:
                near = [item for item in detected if abs(item[0] - sx) <= 28]
                if near:
                    cx, cc = min(near, key=lambda item: abs(item[0] - sx))
                    rebuilt.append((cx, y_row, cc))
                else:
                    rebuilt.append((sx, y_row, 1))
            return tuple(rebuilt)
        return best

    @staticmethod
    def _rekindled_cost_pips(image, y, left, right, radius=5):
        blue, green, red = cv2.split(image[y-radius:y+radius+1, left:right, :3])
        gold = (red >= 185) & (green >= 165) & (red > blue + 25.0) & (green > blue + 20.0)
        _, _, sizes, centers = cv2.connectedComponentsWithStats(gold.astype('uint8'))
        pips = sorted(round(x) + left
                      for (x, py), (_, _, width, height, area) in zip(centers[1:], sizes[1:])
                      if 13 <= area <= 65 and 4 <= width <= 9 and 4 <= height <= 9 and abs(py - radius) < radius - 3)
        groups = []
        for x in pips:
            if not groups or not 9 <= x - groups[-1][-1] <= 13:
                groups.append([])
            groups[-1].append(x)
        return [(round(sum(group) / len(group)) - 55, len(group)) for group in groups]

    def _choose_rekindled_treasure(self, preferred_name=None):
        selected = self._rekindled_discover_count()
        confirm = self._exact(REKINDLED_DISCOVER_CONFIRM, '确定')
        if selected not in (0, 1) or not confirm:
            return False
        if selected == 1:
            self._click_visible(confirm, down_time=.14)
            return bool(self._wait_visible(lambda: self._rekindled_discover_count() is None))
        if preferred_name:
            cards = [(x, y) for x, y, _ in self._rekindled_picker_cards()]
            for index, (x, y) in enumerate(cards):
                point = self._screen_point(x, y)
                self._rekindled_editor_click(point)
                if not self._wait_visible(lambda: self._rekindled_discover_count() == 1, timeout=2):
                    continue
                matched = (self._read(OPENING_DETAIL, REKINDLED_TRANSPORT)[1] if preferred_name == '转运机XE-01'
                           else self._exact(OPENING_DETAIL, preferred_name))
                if matched:
                    self.log_info(f'激斗重燃检索选取「{preferred_name}」。')
                    return self._choose_rekindled_treasure()
                if index + 1 == len(cards):
                    return self._choose_rekindled_treasure()
                self._rekindled_editor_click(point)
                if not self._wait_visible(lambda: self._rekindled_discover_count() == 0, timeout=2):
                    return self._choose_rekindled_treasure()
        candidates = [box for box in self.ocr(.21, .322, .79, .373) if box.name.strip() == '奇藏']
        choices = []
        for box in candidates:
            x, _ = box.center()
            center = x + round(.084 * self.width)
            radius = round(.007 * self.width)
            badge = self.frame[round(.359 * self.height):round(.385 * self.height), center-radius:center+radius]
            glyph = cv2.cvtColor(badge, cv2.COLOR_BGR2GRAY)
            _, glyph = cv2.threshold(glyph, 145, 255, cv2.THRESH_BINARY_INV)
            glyph = cv2.resize(glyph, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
            glyph = cv2.copyMakeBorder(glyph, 20, 20, 32, 32, cv2.BORDER_CONSTANT, value=255)
            digits = [text.name.strip() for text in self.ocr(frame=cv2.cvtColor(glyph, cv2.COLOR_GRAY2BGR))]
            if len(digits) == 1 and digits[0] in tuple('0123456789'):
                choices.append((int(digits[0]), x))
        if not candidates:
            # 召集 may offer several echoes with no 奇藏 label. Locate their
            # costs on the upper edge of the card row.
            frame = board_image(self.frame)
            visible = self._rekindled_cost_pips(frame, 307, 360, 1250) if frame is not None else ()
            positions = [self._screen_point(x, 432) for x, _ in visible]
            if not positions:
                positions = [self._screen_point(x, 432) for x in (800, 685, 915)]
        elif len(choices) == len(candidates):
            _, x = min(choices)
            positions = [(x + round(.041 * self.width), round(.48 * self.height))]
        else:
            return False
        for point in positions:
            self._rekindled_editor_click(point)
            if self._wait_visible(lambda: self._rekindled_discover_count() == 1, timeout=2):
                break
        else:
            return False
        confirm = self._exact(REKINDLED_DISCOVER_CONFIRM, '确定')
        if not confirm:
            return False
        self._rekindled_editor_click(confirm.center())
        return bool(self._wait_visible(lambda: self._rekindled_discover_count() is None))

    def _mulligan_rekindled_machines(self, keep=REKINDLED_KEEP):
        self.sleep(.8)
        self.next_frame()
        if not self._mulligan() or not self._drag_input.clickable():
            return

        def marked(x):
            return self._exact((x - .044, .54, x + .044, .625), '替换')

        if any(marked(x) for x in OPENING_CARDS):
            return
        kept = []
        for x in OPENING_CARDS:
            if not self._mulligan() or not self._drag_input.clickable():
                return
            point = (round(x * self.width), round(.48 * self.height))
            self._drag_input.click(*point, down_time=.14)
            if not self._wait_visible(lambda: marked(x), timeout=2):
                continue
            names = [box.name.strip() for box in self.ocr(*OPENING_DETAIL)
                     if re.search(r'[\u4e00-\u9fff]{2}', box.name)]
            name = names[0] if names else ''
            # 攻略A：起手要留下机械造物（换卡引擎）、工头布偶（刷牌）和碎獠猪（攒能量），
            # 其余一律替换。读不出名字时保守保留，避免把好牌换掉。
            if name in kept and (
                    keep == REKINDLED_TRANSPORT_KEEP and name in (PIG, '欺诈奇藏')
                    or keep == REKINDLED_BIPOLAR_KEEP and name in (*REKINDLED_BIPOLAR_ECHOES, REKINDLED_IRON_WALL)):
                continue
            if not name or name in keep:
                self._drag_input.click(*point, down_time=.14)
                if not self._wait_visible(lambda: not marked(x), timeout=2):
                    raise RuntimeError('未能确认起手卡牌取消替换。')
                if name:
                    kept.append(name)
        self.log_info(f'激斗重燃起手保留「{"、".join(kept) or "无"}」。')

    def _read_rekindled_turn(self, core_name='海维夏', opening_keep=REKINDLED_KEEP):
        opening = self._mulligan()
        if opening:
            if not self._drag_input.clickable():
                self._force_foreground()
            if self._drag_input.clickable():
                if core_name == REKINDLED_WANBIAN_CORE:
                    self._mulligan_rekindled_machines(keep={REKINDLED_WANBIAN_BASE, '全息地图', '碎獠猪', '工头布偶'})
                elif opening_keep != REKINDLED_KEEP:
                    self._mulligan_rekindled_machines(keep=opening_keep)
                else:
                    self._mulligan_rekindled_machines()
                opening = self._mulligan()
                if opening:
                    self._drag_input.click(*opening.center(), down_time=.16)
                self.sleep(.65)
                self.next_frame()
            return None
        if self._dismiss_rekindled_picker():
            return self._rekindled_deployment()
        condition = self._rekindled_core_condition()
        reveal = self._exact(REKINDLED_CORE_NAME, core_name)
        if condition or reveal:
            if condition:
                self.log_info(condition)
            if not self._drag_input.clickable():
                self._force_foreground()
            if not self._drag_input.clickable():
                return None
            for point in REKINDLED_CORE_DISMISS:
                self._drag_input.click(*self._screen_point(*point), down_time=.16)
                self.sleep(.8)
                self.next_frame()
                if not (self._rekindled_core_condition()
                        or self._exact(REKINDLED_CORE_NAME, core_name)):
                    break
            else:
                # ESC is the last resort: the overlay is informational, so one key press
                # should always take it away without leaving the deployment screen.
                self._drag_input.send_key('esc', down_time=.12)
                self.sleep(.8)
                self.next_frame()
                if self._rekindled_core_condition() or self._exact(REKINDLED_CORE_NAME, core_name):
                    self.screenshot('glory_rekindled_core_stuck')
                    return None
        if self._exact(REKINDLED_DOMAIN_TOOLTIP, '倒转之塔') and not self._close_rekindled_domain_tooltip():
            return None
        if self._exact(REKINDLED_YUNO_TOOLTIP, '时刻将至'):
            if not self._drag_input.clickable():
                return None
            self._drag_input.move(*self._screen_point(*BOARD_NEUTRAL))
            if not self._wait_visible(lambda: not self._exact(REKINDLED_YUNO_TOOLTIP, '时刻将至'), timeout=3):
                return None
        deployment = self._rekindled_deployment()
        if deployment:
            return deployment
        if self._rekindled_discover_count() is not None:
            if not self._choose_rekindled_treasure():
                raise RuntimeError('未能确认召集或奇藏选牌结果。')
            self.log_info('已确认选牌，继续对局。')
        return self._rekindled_deployment()

    def _rekindled_occupied(self):
        """Which summon slots hold a card.

        Two things previously fooled this: the shared `occupied_slots` header row also
        crosses background decoration, and 尤诺's skill tooltip floats over slots 5-6.
        Clear the tooltip first, then require dark pixels through the card body.
        """
        self._close_rekindled_yuno_tooltip()
        image = board_image(self.frame)
        if image is None:
            return ()
        occupied = []
        for x in SLOTS:
            band = image[REKINDLED_SLOT_TOP:REKINDLED_SLOT_BOTTOM, x - 52:x + 52, :3]
            if not band.size:
                occupied.append(False)
                continue
            dark = (band.max(axis=2) < 100).mean()
            occupied.append(bool(dark > REKINDLED_SLOT_DARK))
        return tuple(occupied)

    def _close_rekindled_yuno_tooltip(self):
        """Clear 尤诺's skill tooltip so it stops covering slots 5-6.

        Moving the cursor off the button hides it; a click on neutral board also works.
        The return value reflects the tooltip actually being gone.
        """
        if not self._rekindled_yuno_tooltip_visible():
            return False
        for _ in range(2):
            self._drag_input.move(*self._screen_point(*BOARD_NEUTRAL))
            self.sleep(.25)
            if self._drag_input.clickable():
                self._drag_input.click(*self._screen_point(*BOARD_NEUTRAL), down_time=.16)
            else:
                self._inspection_click(*BOARD_NEUTRAL)
            self.sleep(.45)
            self.next_frame()
            if not self._rekindled_yuno_tooltip_visible():
                return True
        return False

    def _rekindled_yuno_tooltip_visible(self):
        return bool(self._exact(REKINDLED_YUNO_TOOLTIP, '时刻将至'))

    def _rekindled_field_cost(self, image, slot):
        x = SLOTS[slot]
        # The pip row is not pinned to y=505: on real boards it lands on 502/504 for a
        # fully tuned unit and near 480/510 for others, and a single fixed row read a
        # bare 1-3 px offset as "no pips". That returned None for every occupied slot,
        # the tune loop then skipped all of them, and 3 费 cards never left the hand.
        # Sweep the band and take the count most rows agree on, so a row that cuts a
        # pip at the edge cannot be mistaken for a cheaper unit.
        votes = {}
        for y in range(496, 516):
            for _, count in self._rekindled_cost_pips(image, y, x + 10, x + 69, radius=7):
                if 1 <= count <= 3:
                    votes[count] = votes.get(count, 0) + 1
        if not votes:
            return None
        return max(votes.items(), key=lambda item: (item[1], item[0]))[0]

    def _rekindled_tune(self, deployment, tuned, reserve=frozenset(), protect_field=frozenset()):
        turn, count, energy = deployment
        cards = self._rekindled_hand_costs()
        if count < 1 or energy < 1 or not any(card[2] == 3 for card in cards):
            return False
        image = board_image(self.frame)
        occupied = self._rekindled_occupied()
        # 奇藏 also occupy a slot without counting towards the four summon places, so an
        # exact equality with the counter would refuse to tune on any board holding one.
        if image is None or not occupied or sum(occupied) < count:
            return False
        targets = []
        for slot in REKINDLED_SUMMON_ORDER:
            if not occupied[slot]:
                tuned.pop(slot, None)
                continue
            if sum(occupied) > count and self._exact(rekindled_treasure_label(SLOTS[slot], 504), '奇藏'):
                continue
            cost_now = self._rekindled_field_cost(image, slot)
            if cost_now == 3:
                tuned.pop(slot, None)
                continue
            if cost_now is None or protect_field:
                details = self._read_card_details(SLOTS[slot], SLOT_Y)
                if self._rekindled_deployment() != deployment:
                    return False
                # Core echoes have no ordinary cost pips and reject tune fodder.
                if details and (details[0] in protect_field
                                or details[0] in ('海维夏', REKINDLED_WANBIAN_CORE, REKINDLED_SUMMON_CORE)):
                    continue
            # R4 showed a tuned 1-cost card with its original pip and green damage 2.
            already_tuned = (cost_now == 2
                             or cost_now == 1 and rekindled_bonus_damage(image, slot)
                             or same_card_art(tuned.get(slot),
                                              card_fingerprint(image, SLOTS[slot], 499, field=True)))
            cost = 3 if already_tuned else 1
            if cost <= energy:
                targets.append((cost, slot))
        for cost in (3, 1):
            slots = [slot for required, slot in targets if required == cost]
            if not slots:
                continue
            candidates = self._rekindled_tune_candidates(deployment, cards, cost)
            if reserve:
                candidates = [card for card in candidates if card[1] not in reserve]
            # Every occupied slot is a candidate for the same step, not just the first:
            # picking one slot meant that a single wrong guess about its tune level ended
            # tuning for the whole round while the other two bodies were still open.
            for slot in slots:
                target = (SLOTS[slot], SLOT_Y)
                for x, name in candidates:
                    observed = next((card for card in self._rekindled_hand_costs()
                                     if abs(card[0] - x) <= 4 and card[2] == cost), None)
                    if observed is None:
                        continue
                    if not self._drag((x, 750 if observed[1] == 676 else HAND_Y), target):
                        # A drag the client refuses says the guess about this slot's tune
                        # level was wrong; a 1 费 dropped on an already tuned body does
                        # nothing at all.
                        self.log_info(f'调谐「{name}」的拖动未被接受（{slot} 号位，{cost} 费）。')
                        break
                    def applied():
                        current = self._rekindled_deployment()
                        if not current or current[:2] != deployment[:2] or current[2] >= energy:
                            return None
                        after = board_image(self.frame)
                        if after is None:
                            return None
                        step = 3 if cost == 3 else 2
                        visible_step = self._rekindled_field_cost(after, slot)
                        if visible_step == step or len(self._rekindled_hand_costs()) < len(cards):
                            return current
                        expected = energy - cost + REKINDLED_ENERGY_REFUNDS.get(name, 0)
                        if visible_step is None and current[2] == expected:
                            return current

                    result = self._wait_visible(applied, timeout=4)
                    if result:
                        if cost == 1:
                            tuned[slot] = card_fingerprint(
                                board_image(self.frame), SLOTS[slot], 499, field=True)
                        else:
                            tuned.pop(slot, None)
                        self.log_info(f'激斗重燃第 {turn} 回合 {slot} 号位调谐「{name}」（{cost} 费），'
                                      f'能量 {energy}→{result[2]}。')
                        return True
                    if self._rekindled_deployment() != deployment or self._rekindled_occupied() != occupied:
                        # The tune went through but its result could not be read; the
                        # board is still playable, so report it and let the caller re-read.
                        self.screenshot('glory_rekindled_tune_unconfirmed')
                        self.log_info('调谐后未能确认槽位和能量，按新棋盘继续本回合。')
                        return True
                    # Nothing moved at all, which is what a wrong guess about this slot
                    # looks like. Move on to the next slot rather than ending the method:
                    # returning here is how a whole round spent its energy on 尤诺 while
                    # three 3 费 sat unplayable in hand.
                    self.log_info(f'「{name}」没能叠上 {slot} 号位，继续检查其他调谐组合。')
        return False

    def _rekindled_tune_candidates(self, deployment, cards, cost):
        candidates = []
        for x, header, card_cost in cards:
            if card_cost != cost:
                continue
            details = self._read_card_details(x, 750 if header == 676 else HAND_Y, hand=True)
            if self._rekindled_deployment() != deployment:
                self.log_info('查牌时激斗重燃的调谐状态已变化，跳过这次调谐。')
                return ()
            name = details[0] if details else ''
            if not name:
                # A blank detail page used to drop the card from the tune list entirely,
                # which is how a hand holding three 3 费 still produced no tune at all:
                # the chain needs a named 3 费 to stack and every name came back empty.
                # The deck only holds twelve cards, so its own number table names most of
                # them without the detail page.
                stats = self._rekindled_hand_stats(x, card_cost, header)
                name = (rekindled_deck_identify(stats, card_cost)
                        or rekindled_identify(stats, card_cost)
                        or '')
                if name:
                    self.log_info(f'第 {x} 位手牌（{card_cost} 费）按卡面数值判定为「{name}」。')
                else:
                    # Even an unnamed card can be tuned: its cost pip already proved what
                    # it is worth in the chain, and the only thing the name feeds is the
                    # refund and junk tables, where an unknown card is the safe answer.
                    name = f'{card_cost} 费手牌'
            if name == PIG:
                continue
            if (name in REKINDLED_TREASURES or name in REKINDLED_BURST_TREASURES
                    or name in REKINDLED_GOD_KING_TREASURES):
                # 奇藏 are not 声骸: the client refuses to tune anything onto them and
                # they cannot be tuned onto a body either, so listing one here only put
                # an impossible drag at the head of the queue every single round.
                self.log_info(f'「{name}」是奇藏，不能作为调谐素材。')
                continue
            candidates.append((x, name))
            if name in REKINDLED_ENERGY_REFUNDS:
                break
        # The card dragged onto a unit is spent, and the first tune only ever adds one
        # damage, so the cheapest 1 费 is the right fuel — a body worth summoning later
        # must not be burned as a tune. 3 费 are spent too, so the weak ones go first.
        return sorted(candidates,
                      key=lambda card: (card[1].endswith('费手牌'),
                                        card[1] in REKINDLED_BODY_BASES,
                                        card[1] in REKINDLED_RECYCLE_TOPS,
                                        -REKINDLED_ENERGY_REFUNDS.get(card[1], 0)))
    def _rekindled_special_hand_cards(self, cards):
        if not cards:
            return ()
        centers = tuple(card[0] for card in cards)
        if len(centers) >= 6:
            diffs = [b - a for a, b in zip(centers, centers[1:]) if b - a > 80]
            if diffs and min(diffs) < 150:
                step = min(diffs)
                left = min(centers[0], WIDTH - centers[-1])
                span = WIDTH - 2 * left
                gaps = round(span / step)
                if not 5 < gaps < 9:
                    return ()
                expected = (round(left + i * span / gaps) for i in range(gaps + 1))
                return tuple(x for x in expected if all(abs(x - center) > 14 for center in centers))
        left = min(centers[0], WIDTH - centers[-1])
        span = WIDTH - 2 * left
        gaps = round(span / 162.5)
        if not 0 < gaps < 8 or abs(span - gaps * 162.5) > 8:
            return ()
        expected = (round(left + i * span / gaps) for i in range(gaps + 1))
        return tuple(x for x in expected if all(abs(x - center) > 4 for center in centers))

    def _retry_rekindled_from_raised_hand(self, x, target, cost=None):
        cards = self._rekindled_hand_costs()
        if not cards or cards[0][1] != 676:
            self._inspection_click(x, HAND_Y)
            cards = self._rekindled_hand_costs()
        if not cards or cards[0][1] != 676:
            return False
        centers = (self._rekindled_special_hand_cards(cards) if cost is None
                   else (center for center, _, actual_cost in cards if actual_cost == cost))
        return any(abs(x - center) <= 4 for center in centers) and self._drag((x, 750), target)

    def _play_rekindled_special_card(self, deployment, summon_deck=False, core_name='海维夏', play_core=True,
                                     protect_field=()):
        god_king = core_name == REKINDLED_GOD_KING_CORE
        use_crownless_domain = core_name in (REKINDLED_GOD_KING_CORE, REKINDLED_BURST_CORE)
        domain_name = (REKINDLED_GOD_KING_DOMAIN if use_crownless_domain
                       else REKINDLED_SUMMON_DOMAIN if summon_deck else '倒转之塔')
        cards = self._rekindled_hand_costs()
        special_xs = list(self._rekindled_special_hand_cards(cards))
        if not special_xs and play_core and len(cards) >= 7:
            found_core = self._find_rekindled_tuning_card(core_name, 1, cards)
            if found_core:
                special_xs.append(found_core[0])
        for x in special_xs:
            if not self._drag_input.clickable():
                return False
            for height in (HAND_Y, 750) if cards[0][1] != 676 else (750,):
                point = self._screen_point(x, height)
                self._drag_input.move(*point)
                self.sleep(.24)
                if not self._drag_input.clickable():
                    return False
                self._drag_input.click(*point, down_time=.16)
                self.sleep(.48)
                self.next_frame()
            core = self._exact(REKINDLED_SPECIAL_DETAIL, core_name)
            domain = self._exact(REKINDLED_SPECIAL_DETAIL, domain_name)
            self._inspection_click(*BOARD_NEUTRAL)
            if core and not play_core:
                continue
            if not (core or domain):
                continue
            if self._rekindled_deployment() != deployment:
                # Opening a card detail page can settle a pending morph or refund, so the
                # counters drift for a frame. The caller re-reads the board after False.
                self.log_info('检查领域或核心声骸时部署读数发生变化，本回合继续其他操作。')
                return False
            turn, count, energy = deployment
            target = MORPH
            if core:
                occupied = self._rekindled_occupied()
                # A 奇藏 sits in one of the six slots without counting towards the four
                # summon places, so demanding an exact match here aborted the round
                # whenever one was on the board. Only fewer cards than the counter
                # claims is a real inconsistency.
                if sum(occupied) < count:
                    self.log_info('核心声骸召唤前占用的槽位少于召唤数量，本回合继续其他操作。')
                    return False
                if count == 4 or (core_name == REKINDLED_BURST_CORE and count == 3
                                   and all(occupied[slot] for slot in REKINDLED_HAND_SLOTS)):
                    recycled = self._recycle_rekindled_weakest(
                        deployment, 3, protect_field, prefer_front=bool(protect_field))
                    if recycled or count == 4:
                        return recycled
                slot = next((slot for slot in REKINDLED_SUMMON_ORDER if not occupied[slot]), None)
                if slot is None:
                    return False
                target = SLOTS[slot], SLOT_Y
            current_cards = self._rekindled_hand_costs()
            if not current_cards or not any(abs(x - center) <= 4
                                            for center in self._rekindled_special_hand_cards(current_cards)):
                self.log_info('操作前无法重新确认核心声骸或领域的手牌位置，本回合继续其他操作。')
                return False
            source_y = 750 if current_cards[0][1] == 676 else HAND_Y
            if not self._drag((x, source_y), target):
                return False
            if core:
                def core_summoned():
                    if god_king:
                        state = self._rekindled_deployment()
                        # The core reconstructs the other echoes. With a crowded
                        # hand, the remaining cost markers can stay obscured.
                        return (state == (turn, 1, energy) and self._rekindled_occupied()[slot]
                                and (count > 1
                                     or len(self._rekindled_special_hand_cards(self._rekindled_hand_costs()))
                                     < len(self._rekindled_special_hand_cards(current_cards))))
                    return (self._rekindled_deployment() == (turn, count + 1, energy)
                            and self._rekindled_occupied()[slot])

                accepted = self._wait_visible(core_summoned, timeout=4)
                if (not accepted and self._rekindled_deployment() == (turn, count, energy)
                        and self._retry_rekindled_from_raised_hand(x, target)):
                    accepted = self._wait_visible(core_summoned, timeout=5)
            else:
                def domain_active():
                    if self._rekindled_deployment() != deployment:
                        return False
                    if use_crownless_domain:
                        return self._exact(REKINDLED_DOMAIN_METER, '0/2')
                    if summon_deck:
                        return self._exact(REKINDLED_DOMAIN_METER, '0/1')
                    return self._rekindled_domain_charge() is not None

                accepted = self._wait_visible(domain_active, timeout=8)
                if (not accepted and self._rekindled_deployment() == deployment
                        and self._retry_rekindled_from_raised_hand(x, target)):
                    accepted = self._wait_visible(domain_active, timeout=10)
            name = core_name if core else domain_name
            if not accepted:
                # A stalled special summon used to abort the whole duel. The card is
                # still in hand, so the round can carry on with ordinary plays and
                # try again next round.
                self.screenshot('glory_rekindled_special_unconfirmed')
                self.log_info(f'「{name}」未能确认生效，本回合继续其他操作。')
                return False
            self.log_info(f'激斗重燃第 {turn} 回合打出「{name}」。')
            return True
        return False

    def _rekindled_domain_charge(self):
        return self._number(REKINDLED_DOMAIN_METER, REKINDLED_DOMAIN_COST)

    def _rekindled_domain_ready(self):
        image = board_image(self.frame)
        if image is None or self._rekindled_domain_charge() is None:
            return False
        blue, green, red = cv2.split(image[782:804, 91:115])
        gold = (red > 140) & (green > 92) & (red > blue + 48.0) & (green > blue + 25.0)
        return bool(gold.mean() > .17)

    def _rekindled_deployment_settled(self, preferred_discover=None, *, core_name=None):
        """Read the deployment counters, dismissing a summon animation that covers them."""
        def advance_picker():
            if self._rekindled_discover_count() is not None:
                if preferred_discover:
                    return self._choose_rekindled_treasure(preferred_name=preferred_discover)
                return self._choose_rekindled_treasure()
            if (self._exact(REKINDLED_DOMAIN_PICKER, REKINDLED_REFORGE_PICKER)
                    or self._exact(REKINDLED_DOMAIN_PICKER, '选择想要召唤的手牌')
                    or self._exact(REKINDLED_RETURN_PICKER_TITLE, REKINDLED_RETURN_PICKER)):
                return self._dismiss_rekindled_picker()
            return False

        for _ in range(4):
            if not advance_picker():
                break
        if core_name and self._exact(REKINDLED_CORE_NAME, core_name):
            return self._wait_visible(lambda: self._read_rekindled_turn(core_name), timeout=10)
        deployment = self._rekindled_deployment()
        if deployment is None and not self._start_confirmation():
            self._wait_rekindled_reveal(timeout=8, advance_picker=advance_picker)
            deployment = self._rekindled_deployment()
        return deployment

    def _charge_rekindled_domain(self, deployment, recharge_early=False, preserve_transport_search=False,
                                domain_checks=None, recycle_spares=False, recycle_machines=False,
                                recycle_duplicate_threes=False):
        charge = self._rekindled_domain_charge()
        if charge is None or charge >= 4 or self._rekindled_domain_ready():
            return False
        cards = self._rekindled_hand_costs()
        threes = [card for card in cards if card[2] == 3]
        junk = [card for card in cards if card[2] in (1, 3)]
        early = recharge_early and deployment[1] >= 1 and len(cards) >= 2 and threes
        # Ahead-of-schedule charging: recycle every junk 3-cost we can identify, since
        # the guide's route needs the domain online by the second round.
        if junk and (early or len(threes) >= 2):
            early = True
        if not early and (len(cards) < 4 or len(threes) < 2):
            return False
        # Retain at least one three-cost card for the special summon.
        candidates = list(reversed(threes)) if len(threes) >= 2 else []
        if early:
            candidates.extend(card for card in reversed(cards) if card[2] < 3)
        duplicate_threes = set()
        inspected_threes = {}
        bricked_threes = (
            recycle_duplicate_threes and deployment[1] < 4
            and (deployment[2] < 3 or deployment[1] < 3 or charge == 3)
            and len(cards) == len(threes)
            and (len(threes) >= 3 or (charge == 3 and len(threes) >= 2))
        )
        if recycle_duplicate_threes and (len(threes) >= 3 or bricked_threes):
            seen = set()
            for x, header_y, cost in threes:
                details = self._read_card_details(x, 750 if header_y == 676 else HAND_Y, hand=True)
                if self._rekindled_deployment() != deployment:
                    return False
                if details and details[0]:
                    inspected_threes[(x, header_y, cost)] = details[0]
                    if details[0] in seen:
                        duplicate_threes.add((x, details[0]))
                    seen.add(details[0])
        selected = None
        for x, header_y, cost in candidates:
            name = inspected_threes.get((x, header_y, cost))
            if not name:
                details = self._read_card_details(x, 750 if header_y == 676 else HAND_Y, hand=True)
                if not details:
                    continue
                name = details[0]
            if ((preserve_transport_search and name == '欺诈奇藏')
                    or (recycle_duplicate_threes and name == '路标刻像')
                    or (recycle_duplicate_threes and deployment[0] <= 2 and charge < 3
                        and name == REKINDLED_IRON_WALL and (x, name) not in duplicate_threes)):
                continue
            if recycle_spares:
                spare_machine = (recycle_machines and name in REKINDLED_ENERGY_REFUNDS
                                 and (len(threes) >= 3 or (len(threes) >= 2 and not preserve_transport_search)))
                if name not in REKINDLED_TOWER_FUEL and not spare_machine and (x, name) not in duplicate_threes:
                    continue
            elif (x, name) not in duplicate_threes and (
                    recharge_early and name not in REKINDLED_JUNK and name != '欺诈奇藏'
                    or name in REKINDLED_ENERGY_REFUNDS or name in REKINDLED_BODY_BASES
                    or name in (REKINDLED_CROCODILE, REKINDLED_FIREPOWER, REKINDLED_IRON_WALL)
                    or REKINDLED_TRANSPORT.fullmatch(name)):
                continue
            selected = (x, cost, name)
            break
        if selected is None and bricked_threes and inspected_threes:
            # All cards in hand are unplayable 3-costs; sacrifice the least critical surplus
            # card so the Inverted Tower keeps charging instead of stalling the turn.
            def brick_rank(item):
                (cx, _, _), cname = item
                if cname in REKINDLED_ENERGY_REFUNDS:
                    tier = 0
                elif cname == REKINDLED_FIREPOWER and (deployment[0] <= 2 or deployment[1] < 3):
                    tier = 1
                elif cname in REKINDLED_BIPOLAR_ECHOES:
                    tier = 2
                elif (cname == REKINDLED_IRON_WALL and (charge == 3 or deployment[0] >= 3)
                      and len(threes) == 2 and deployment[0] >= 3 and deployment[1] >= 3):
                    tier = 3
                elif cname == REKINDLED_FIREPOWER:
                    tier = 4 if len(threes) == 2 and deployment[0] >= 3 and deployment[1] >= 3 else 3
                elif cname == REKINDLED_IRON_WALL and (charge == 3 or deployment[0] >= 3):
                    tier = 4
                else:
                    tier = 9
                return (tier, -cx)

            ranked = sorted(inspected_threes.items(), key=brick_rank)
            best_entry, best_name = ranked[0]
            if brick_rank((best_entry, best_name))[0] < 9:
                selected = (best_entry[0], best_entry[2], best_name)
        if selected is not None:
            x, cost, name = selected
            current = next((entry for entry in self._rekindled_hand_costs()
                            if abs(entry[0] - x) <= 4 and entry[2] == cost), None)
            if current is None or self._rekindled_deployment() != deployment:
                return False
            if current[1] != 676 and not self._inspection_click(x, HAND_Y):
                return False
            if self._rekindled_deployment() != deployment:
                raise RuntimeError('重构前部署状态已变化。')
            if not any(abs(entry[0] - x) <= 4 and entry[1:] == (676, cost)
                       for entry in self._rekindled_hand_costs()):
                return False
            # Approach from the right of the board so the dragged card clears the
            # summon slots before entering the recycle area.
            if not self._drag((x, 750), RECYCLE, via=(1480, 680)):
                return False

            def charged():
                return (self._rekindled_deployment() == deployment
                        and (self._rekindled_domain_charge() == charge + 1
                             or charge == 3 and self._rekindled_domain_ready()))

            if not self._wait_visible(charged, timeout=4):
                state = self._rekindled_deployment()
                if state == deployment and self._rekindled_domain_charge() == charge:
                    refreshed = self._rekindled_hand_costs()
                    if len(refreshed) == len(cards):
                        self.log_info(f'重构「{name}」未生效，继续当前回合。')
                        return False
                if (state == (deployment[0], deployment[1] + 1, deployment[2] - cost)
                        and sum(self._rekindled_occupied()) >= state[1]
                        and len(self._rekindled_hand_costs()) < len(cards)):
                    self.log_info(f'重构操作落入召唤区，已按新棋盘继续第 {state[0]} 回合。')
                    return True
                raise RuntimeError('激斗重燃重构后未确认倒转之塔充能。')
            if charge == 3:
                # Once charged, the HUD can return to 0/4. That is a new activation,
                # even if this round already used the opening 0/4 activation.
                if domain_checks is not None:
                    domain_checks.difference_update((deployment[0], meter) for meter in range(5))
                self.log_info(f'重构「{name}」，倒转之塔已达到再次使用的充能。')
            else:
                self.log_info(f'重构「{name}」，倒转之塔充能达到 {charge + 1}/4。')
            return True
        return False

    def _use_rekindled_domain(self, deployment, domain_checks, preferred_name=None, minimum_cost=1,
                              priority_names=(), *, check_tooltip=False):
        turn, count, energy = deployment
        charge = self._rekindled_domain_charge()
        if count >= 4 or charge is None or (turn, charge) in domain_checks or not self._drag_input.clickable():
            return False
        # The opening activation appears at 0/4. Later activations come from recycling.
        opening_ready = charge == 0 and not domain_checks
        if not check_tooltip and charge < 4 and not self._rekindled_domain_ready() and not opening_ready:
            return False
        hand = self._rekindled_hand_costs()
        if not any(cost in (1, 3) and cost >= minimum_cost for _, _, cost in hand):
            return False
        if preferred_name and not self._find_rekindled_tuning_card(preferred_name, 1, hand):
            return False
        if preferred_name and self._rekindled_deployment() != deployment:
            return False
        if priority_names and priority_names[0] != REKINDLED_FIREPOWER and all(name in priority_names for name in REKINDLED_BIPOLAR_ECHOES):
            resolved = self._rekindled_bipolar_summon_priority()
            if self._rekindled_deployment() != deployment:
                return False
            prefix = tuple(name for name in priority_names
                           if name not in REKINDLED_BIPOLAR_ECHOES and name not in resolved)
            priority_names = prefix + resolved
        domain_checks.add((turn, charge))
        self._drag_input.click(round(.079 * self.width), round(.825 * self.height), down_time=.16)
        button = self._wait_visible(lambda: self._exact(REKINDLED_DOMAIN_USE, '使用领域技能'), timeout=2)
        if not button:
            if not self._close_rekindled_domain_tooltip():
                raise RuntimeError('未能关闭倒转之塔说明。')
            return False
        self._drag_input.click(*button.center(), down_time=.16)
        if not self._wait_visible(lambda: self._exact(REKINDLED_DOMAIN_PICKER, '选择想要召唤的手牌')):
            if check_tooltip and self._close_rekindled_domain_tooltip():
                return False
            raise RuntimeError('倒转之塔发动后未出现手牌选择页。')
        return self._confirm_rekindled_special_summon(
            deployment, '倒转之塔', preferred_name=preferred_name, priority_names=priority_names)

    def _reset_rekindled_tower(self, deployment, domain_checks):
        turn, count, energy = deployment
        charge = self._rekindled_domain_charge()
        if count >= 4 or energy < 3 or charge is None or self._rekindled_domain_ready():
            return False
        cards = self._rekindled_hand_costs()
        if sum(cost == 3 for _, _, cost in cards) < 2:
            return False
        card = self._find_rekindled_tuning_card(REKINDLED_IRON_WALL, 3, cards)
        if not card or self._rekindled_deployment() != deployment:
            return False
        x, header_y, cost = card
        if not self._drag(rekindled_drag_sources(x, header_y)[0], MORPH):
            return False

        def reset():
            return (self._rekindled_deployment() == (turn, count, energy - 3)
                    and self._rekindled_domain_ready())

        accepted = self._wait_visible(reset, timeout=4)
        if (not accepted and self._rekindled_deployment() == deployment
                and self._retry_rekindled_from_raised_hand(x, MORPH, cost)):
            accepted = self._wait_visible(reset, timeout=5)
        if not accepted:
            current = self._rekindled_deployment()
            if current == (turn, count, energy - 3):
                self.screenshot('glory_rekindled_iron_wall_hand_reset_unconfirmed')
                self.log_info(f'激斗重燃第 {turn} 回合「{REKINDLED_IRON_WALL}」消耗 3 能量，未确认倒转之塔重置。')
            return current != deployment
        domain_checks.difference_update((turn, meter) for meter in range(5))
        self.log_info(f'激斗重燃第 {turn} 回合变幻「{REKINDLED_IRON_WALL}」，倒转之塔恢复可用。')
        return True

    def _reset_rekindled_tower_from_field(self, deployment, domain_checks):
        turn, count, energy = deployment
        charge = self._rekindled_domain_charge()
        tower_can_fire_now = count < 4 and self._rekindled_domain_ready() and (turn, charge) not in domain_checks
        if (count < 2 or charge is None or tower_can_fire_now
                or not any(cost == 3 for _, _, cost in self._rekindled_hand_costs())):
            return False
        occupied = self._rekindled_occupied()
        for slot in REKINDLED_SUMMON_ORDER:
            if not occupied[slot]:
                continue
            x = SLOTS[slot]
            details = self._read_card_details(x, SLOT_Y)
            if self._rekindled_deployment() != deployment:
                return True
            if not details or details[0] != REKINDLED_IRON_WALL:
                continue
            if not self._drag((x, SLOT_Y), MORPH):
                return False

            def morphed():
                return (self._rekindled_deployment() == (turn, count - 1, energy)
                        and not self._rekindled_occupied()[slot])

            if not self._wait_visible(morphed, timeout=5):
                if not (self._rekindled_deployment() == deployment
                        and self._rekindled_occupied()[slot]
                        and self._drag((x, SLOT_Y), MORPH)
                        and self._wait_visible(morphed, timeout=5)):
                    return self._rekindled_deployment() != deployment
            domain_checks.difference_update((turn, meter) for meter in range(5))
            if self._rekindled_domain_ready():
                self.log_info(f'激斗重燃第 {turn} 回合从场上变幻「{REKINDLED_IRON_WALL}」，倒转之塔恢复可用。')
                return True
            if self._use_rekindled_domain((turn, count - 1, energy), domain_checks, minimum_cost=3,
                                          priority_names=REKINDLED_BIPOLAR_ECHOES, check_tooltip=True):
                self.log_info(f'激斗重燃第 {turn} 回合从场上变幻「{REKINDLED_IRON_WALL}」后，确认倒转之塔再次特召。')
            else:
                self.screenshot('glory_rekindled_iron_wall_field_reset_unconfirmed')
                self.log_info(f'激斗重燃第 {turn} 回合场上「{REKINDLED_IRON_WALL}」离场，未确认倒转之塔重置。')
            return True
        return False

    def _make_room_for_rekindled_domain(self, deployment, domain_checks, summon_names=REKINDLED_ENERGY_REFUNDS,
                                        allow_non_core_machines=False):
        turn, count, _ = deployment
        charge = self._rekindled_domain_charge()
        if count != 4 or charge is None or (turn, charge) in domain_checks:
            return False
        if not self._rekindled_domain_ready():
            return False
        for x, header_y, cost in self._rekindled_hand_costs():
            if cost != 3:
                continue
            details = self._read_card_details(x, 750 if header_y == 676 else HAND_Y, hand=True)
            if not details or details[0] not in summon_names:
                continue
            image = board_image(self.frame)
            if image is None or self._rekindled_deployment() != deployment:
                return False
            occupied = self._rekindled_occupied()
            for slot in REKINDLED_SUMMON_ORDER:
                if not occupied[slot] or self._rekindled_field_cost(image, slot) != 1:
                    continue
                unit = self._read_card_details(SLOTS[slot], SLOT_Y)
                if not unit or unit[0] not in REKINDLED_BODY_BASES:
                    continue
                if self._rekindled_deployment() != deployment or self._rekindled_domain_charge() != charge:
                    return False
                if not self._drag((SLOTS[slot], SLOT_Y), RECYCLE, via=(1480, 680)):
                    return False
                if not self._wait_visible(lambda: (self._rekindled_deployment() or ())[:2] == (turn, 3)):
                    return False
                self.log_info(f'第 {turn} 回合重构 1 费「{unit[0]}」，为倒转之塔预留特召位置。')
                return True
            if allow_non_core_machines:
                field_names = {}
                for slot in (4, 5, 6, 0, 1, 2):
                    if not occupied[slot] or self._exact(rekindled_treasure_label(SLOTS[slot], 504), '奇藏'):
                        continue
                    unit = self._read_card_details(SLOTS[slot], SLOT_Y)
                    if not unit:
                        continue
                    field_names[slot] = unit[0]
                    if unit[0] not in REKINDLED_ENERGY_REFUNDS:
                        continue
                    if self._rekindled_deployment() != deployment or self._rekindled_domain_charge() != charge:
                        return False
                    if not self._drag((SLOTS[slot], SLOT_Y), RECYCLE, via=(1480, 680)):
                        return False
                    if not self._wait_visible(lambda: (self._rekindled_deployment() or ())[:2] == (turn, 3)):
                        return False
                    self.log_info(f'第 {turn} 回合重构非核心「{unit[0]}」，为倒转之塔预留特召位置。')
                    return True
                if details[0] in (REKINDLED_FIREPOWER, REKINDLED_IRON_WALL):
                    front_names = {field_names.get(slot) for slot in (0, 1, 2)}
                    for slot in (4, 5, 6):
                        name = field_names.get(slot)
                        if name not in REKINDLED_BIPOLAR_ECHOES or name not in front_names:
                            continue
                        if self._rekindled_deployment() != deployment or self._rekindled_domain_charge() != charge:
                            return False
                        if not self._drag((SLOTS[slot], SLOT_Y), RECYCLE, via=(1480, 680)):
                            return False
                        if not self._wait_visible(lambda: (self._rekindled_deployment() or ())[:2] == (turn, 3)):
                            return False
                        self.log_info(f'第 {turn} 回合重构后排重复「{name}」，为倒转之塔特召「{details[0]}」腾位。')
                        return True
            return False
        return False

    def _close_rekindled_domain_tooltip(self):
        if not self._drag_input.clickable():
            return False
        point = self._screen_point(*BOARD_NEUTRAL)
        self._drag_input.move(*point)
        self.sleep(.22)
        self._drag_input.click(*point, down_time=.16)
        closed = self._wait_visible(
            lambda: (not self._exact(REKINDLED_DOMAIN_TOOLTIP, '倒转之塔')
                     and not self._exact(REKINDLED_DOMAIN_TOOLTIP, REKINDLED_GOD_KING_DOMAIN)
                     and not self._exact(REKINDLED_DOMAIN_USE, '使用领域技能')),
            timeout=3)
        self.sleep(.2)
        self.next_frame()
        return closed

    def _rekindled_picker_costs(self):
        """Read the domain picker's candidate cards.

        In the full-size picker the cost dots are at y=178 in board coordinates.
        Alternate picker layouts are tried if that row does not contain the dots.
        """
        image = board_image(self.frame)
        if image is None:
            return ()
        for y in REKINDLED_PICKER_ROWS:
            costs = self._rekindled_cost_pips(image, y, 200, 1500, radius=7)
            if costs and all(1 <= cost <= 4 for _, cost in costs):
                return tuple((x, cost) for x, cost in costs)
        return ()

    def _rekindled_picker_cards(self):
        """Locate the picker's candidate cards by their bright card faces.

        Fixed coordinates kept drifting between patches, so the cards are found by
        contrast against the dimmed backdrop instead.
        """
        image = board_image(self.frame)
        if image is None:
            return ()
        height, width = image.shape[:2]
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        top, bottom = int(REKINDLED_PICKER_BAND[0] * height), int(REKINDLED_PICKER_BAND[1] * height)
        left, right = int(REKINDLED_PICKER_BAND[2] * width), int(REKINDLED_PICKER_BAND[3] * width)
        band = gray[top:bottom, left:right]
        if not band.size:
            return ()
        mask = (band > REKINDLED_PICKER_BRIGHT).astype('uint8')
        count, _, stats, centers = cv2.connectedComponentsWithStats(mask)
        cards = []
        for index in range(1, count):
            x, y, box_w, box_h, area = stats[index]
            if area < REKINDLED_PICKER_MIN_AREA or box_h < 60:
                continue
            cards.append((round(centers[index][0]) + left, round(centers[index][1]) + top, area))
        return tuple(sorted(cards, key=lambda card: -card[2]))

    def _confirm_rekindled_special_summon(self, deployment, source_name, preferred_name=None, priority_names=()):
        if not self._exact(REKINDLED_DOMAIN_PICK_COUNT, '0/1'):
            # A picker that already holds a selection cannot be driven from here; close
            # it and let the next round try again instead of ending the duel.
            self.screenshot('glory_rekindled_picker_preselected')
            self.log_info(f'「{source_name}」的选牌器状态不是 0/1，先关闭本次特殊召唤。')
            self._dismiss_rekindled_picker()
            return False
        cards = self._rekindled_picker_costs()
        candidates = sorted(((x, cost) for x, cost in cards if cost in (1, 3)), key=lambda card: -card[1])
        centers = {}
        if not candidates:
            # Prefer cards found on screen over fixed coordinates, which drift.
            detected = self._rekindled_picker_cards()
            if detected:
                candidates = [(x, 3) for x, _, _ in detected]
                # Keep the real centre: the row sits at a different height in each
                # layout, and clicking the fixed y misses the card entirely.
                centers = {x: cy for x, cy, _ in detected}
                self.log_info(f'「{source_name}」候选手牌费用未读出，按检测到的 {len(detected)} 张卡选择。')
            else:
                fallback = [(x, 3) for x in REKINDLED_PICKER_SLOTS]
                if not self._exact(REKINDLED_DOMAIN_PICK_COUNT, '0/1'):
                    self.screenshot('glory_rekindled_picker_unrecognized')
                    raise RuntimeError(f'无法读取「{source_name}」候选手牌的费用。')
                self.log_info(f'未能读出「{source_name}」候选手牌费用，按固定位置选择。')
                candidates = fallback

        try:
            selected_name = self._select_rekindled_summon_candidate(
                candidates, source_name, centers, preferred_name, priority_names)
        except RuntimeError as error:
            # Losing one picker should not end the duel: the card stays in hand and
            # the next round simply tries again.
            self.screenshot('glory_rekindled_picker_select_failed')
            self.log_info(f'{error}跳过本次特殊召唤。')
            self._dismiss_rekindled_picker()
            return False
        button = self._exact(REKINDLED_DOMAIN_PICK_CONFIRM, '确定')
        if not button or not self._drag_input.clickable():
            self.screenshot('glory_rekindled_picker_no_confirm')
            self.log_info(f'未能确认「{source_name}」的召唤按钮，跳过本次特殊召唤。')
            return False
        self._drag_input.click(*button.center(), down_time=.16)
        turn, count, energy = deployment
        occupied = self._wait_visible(lambda: self._rekindled_special_summon_result(turn, count))
        if not occupied:
            # A summon animation can cover the counters for several seconds.
            self._wait_rekindled_reveal()
            occupied = self._rekindled_special_summon_result(turn, count)
        if not occupied:
            self.screenshot('glory_rekindled_special_summon_unconfirmed')
            self.log_info(f'「{source_name}」发动后未确认召唤数量和能量，继续当前回合。')
            return False
        target = f'「{selected_name}」' if selected_name else ''
        self.log_info(f'「{source_name}」特殊召唤{target}成功，场上 {count + 1}/4，能量 {energy}→{occupied[2]}。')
        return True

    def _wait_rekindled_reveal(self, timeout=18, advance_picker=None):
        """Wait out a full-screen summon animation that hides the deployment counters."""
        started = monotonic()
        clicks = 0
        while monotonic() - started < timeout:
            if self._rekindled_deployment() is not None:
                return True
            if advance_picker and advance_picker():
                continue
            # The animation card covers the summon count; it closes on a click inside it.
            if clicks < 4 and self._start_button():
                clicks += 1
                self._inspection_click(*REKINDLED_REVEAL_DISMISS)
            self.sleep(.45)
            self.next_frame()
        return self._rekindled_deployment() is not None

    def _select_rekindled_summon_candidate(self, candidates, source_name, centers=None, preferred_name=None,
                                          priority_names=()):
        centers = centers or {}
        best_cost = candidates[0][1]
        prefer_iron_wall = bool(priority_names and priority_names[0] == REKINDLED_IRON_WALL)
        # A partly obscured three-pip card can be read as one pip. Confirm Iron
        # Wall by its title and keep other fallbacks in the highest-cost group.
        preferred = [(x, cost) for x, cost in candidates if preferred_name or prefer_iron_wall or cost == best_cost]

        def select(x):
            if not self._drag_input.clickable():
                raise RuntimeError(f'请将鸣潮切回前台以选择「{source_name}」的召唤对象。')
            rows = [centers[x]] if x in centers else []
            rows += [REKINDLED_PICKER_CARD_Y, REKINDLED_PICKER_CARD_Y + 20, REKINDLED_PICKER_CARD_Y - 20]
            for dy in rows:
                self._drag_input.click(*self._screen_point(x, dy), down_time=.16)
                if self._wait_visible(lambda: self._exact(REKINDLED_DOMAIN_PICK_COUNT, '1/1'), timeout=2):
                    return
            raise RuntimeError(f'无法确认「{source_name}」已选中召唤对象。')

        select(preferred[0][0])
        if best_cost != 3 and not (preferred_name or prefer_iron_wall):
            return
        selected = preferred[0][0]
        fallback = selected
        fallback_name = None
        priorities = (*priority_names, *REKINDLED_ENERGY_REFUNDS, REKINDLED_SUMMON_APE, REKINDLED_CROCODILE)
        fallback_rank = len(priorities)
        names_seen = set()

        def switch_to(x):
            nonlocal selected
            if not self._drag_input.clickable():
                return False
            self._drag_input.click(
                *self._screen_point(selected, centers.get(selected, REKINDLED_PICKER_CARD_Y)), down_time=.16)
            if not self._wait_visible(lambda: self._exact(REKINDLED_DOMAIN_PICK_COUNT, '0/1'), timeout=2):
                if self._exact(REKINDLED_DOMAIN_PICK_COUNT, '1/1'):
                    return False
                raise RuntimeError(f'无法确认「{source_name}」已取消原召唤对象。')
            select(x)
            selected = x
            return True

        for index, (x, cost) in enumerate(preferred):
            if index and not switch_to(x):
                if preferred_name:
                    raise RuntimeError(f'「{source_name}」未能切换到其他召唤对象。')
                break
            raw_names = {box.name.replace(' ', '').replace('・', '·').strip()
                         for box in self.ocr(*REKINDLED_PICKER_CARD_NAME)}
            names_seen.update(name for name in raw_names if re.search(r'[\u4e00-\u9fff]{2}', name))
            names = {REKINDLED_CARD_OCR_ALIASES.get(name, name) for name in raw_names}
            if preferred_name:
                if preferred_name in names:
                    return preferred_name
                continue
            if prefer_iron_wall and REKINDLED_IRON_WALL in names:
                return REKINDLED_IRON_WALL
            if cost != best_cost:
                continue
            for rank, name in enumerate(priorities):
                if name in names and rank < fallback_rank:
                    fallback, fallback_name, fallback_rank = selected, name, rank
                    if rank == 0 or not priority_names and name != REKINDLED_CROCODILE:
                        return name
                    break
        if preferred_name:
            raise RuntimeError(f'「{source_name}」未识别到「{preferred_name}」。')
        if prefer_iron_wall:
            self.screenshot('glory_rekindled_iron_wall_picker')
            self.log_info(f'「{source_name}」未读到「{REKINDLED_IRON_WALL}」，'
                          f'识别到位置和费用 {candidates}，候选读数「{"、".join(sorted(names_seen)) or "无"}」。')
        if fallback != selected:
            if not switch_to(fallback):
                return None
        return fallback_name

    def _use_rekindled_transport(self, deployment, transport_checks, priority_names=()):
        turn, count, energy = deployment
        if count == 4 or not self._drag_input.clickable():
            return False
        cards = self._rekindled_hand_costs()
        if not any(cost == 3 for _, _, cost in cards):
            return False
        occupied = self._rekindled_occupied()
        if not occupied or sum(occupied) < count:
            return False
        if sum(occupied) > count:
            for slot in REKINDLED_SUMMON_ORDER:
                x = SLOTS[slot]
                if (not occupied[slot] or (turn, slot) in transport_checks
                        or not self._exact(rekindled_treasure_label(x, 504), '奇藏')):
                    continue
                if not self._inspection_click(x, SLOT_Y):
                    return False
                _, transport_name = self._read((.12, .043, .375, .107), REKINDLED_TRANSPORT)
                if transport_name and self._rekindled_deployment() == deployment:
                    transport_checks.add((turn, slot))
                    return self._activate_rekindled_transport(x, deployment, priority_names)
                self._inspection_click(*BOARD_NEUTRAL)

        if not energy:
            return False
        for x, y, cost in cards:
            if cost != 1:
                continue
            if not self._exact(rekindled_treasure_label(x, y), '奇藏'):
                continue
            if y != 676 and not self._inspection_click(x, HAND_Y):
                return False
            if not self._inspection_click(x, 750):
                return False
            _, name = self._read((.12, .043, .375, .107), REKINDLED_TRANSPORT)
            self._inspection_click(*BOARD_NEUTRAL)
            if not name:
                continue
            if self._rekindled_deployment() != deployment:
                return False
            current = next((card for card in self._rekindled_hand_costs()
                            if abs(x - card[0]) <= 4 and card[2] == cost), None)
            if current is None:
                return False
            slot = next((slot for slot in REKINDLED_SUMMON_ORDER if not occupied[slot]), None)
            if slot is None:
                return False
            target = (SLOTS[slot], SLOT_Y)
            if not self._drag(rekindled_drag_sources(x, current[1])[0], target):
                return False

            def placed():
                if self._rekindled_deployment() != (turn, count, energy - 1):
                    return None
                slots = self._rekindled_occupied()
                added = [index for index, present in enumerate(slots) if present and not occupied[index]]
                if sum(slots) == sum(occupied) + 1 and len(added) == 1:
                    return (added[0],)
                return None

            accepted = self._wait_visible(placed, timeout=4)
            if (not accepted and current[1] != 676
                    and self._rekindled_deployment() == deployment
                    and self._rekindled_occupied() == occupied
                    and self._retry_rekindled_from_raised_hand(x, target, cost)):
                accepted = self._wait_visible(placed, timeout=4)
            if not accepted:
                if self._rekindled_deployment() == deployment and self._rekindled_occupied() == occupied:
                    return False
                raise RuntimeError('未能确认转运机的位置和费用。')
            placed_slot, = accepted
            self.log_info(f'激斗重燃第 {turn} 回合放置「转运机XE-01」到 {placed_slot} 号位，'
                          f'能量 {energy}→{energy - 1}。')
            transport_checks.add((turn, placed_slot))
            self._activate_rekindled_transport(SLOTS[placed_slot], (turn, count, energy - 1), priority_names)
            return True
        return False

    def _activate_rekindled_transport(self, x, deployment, priority_names=()):
        def picker():
            return self._exact(REKINDLED_DOMAIN_PICKER, '选择想要召唤的手牌')

        if priority_names and priority_names[0] != REKINDLED_FIREPOWER and all(name in priority_names for name in REKINDLED_BIPOLAR_ECHOES):
            resolved = self._rekindled_bipolar_summon_priority()
            if self._rekindled_deployment() != deployment:
                return False
            prefix = tuple(name for name in priority_names
                           if name not in REKINDLED_BIPOLAR_ECHOES and name not in resolved)
            priority_names = prefix + resolved
        skill = self._screen_point(x, 664)
        for attempt in range(2):
            if not self._drag_input.clickable():
                raise RuntimeError('请切回鸣潮以使用已放置的转运机。')
            if attempt and (self._rekindled_deployment() != deployment
                            or not self._read((.12, .04, .375, .107), REKINDLED_TRANSPORT)[1]):
                break
            self._drag_input.move(*skill)
            self.sleep(.60)
            if not self._drag_input.clickable():
                raise RuntimeError('请切回鸣潮以使用已放置的转运机。')
            self._drag_input.click(*skill, down_time=.20)
            if self._wait_visible(picker, timeout=3):
                return self._confirm_rekindled_special_summon(
                    deployment, '转运机XE-01', priority_names=priority_names)
        self.screenshot('glory_rekindled_transport_picker_unconfirmed')
        self.log_info('转运机发动后未识别到手牌选择，继续当前回合。')
        return False

    def _rekindled_bipolar_summon_priority(self):
        present = set()
        occupied = self._rekindled_occupied()
        if not occupied:
            return REKINDLED_BIPOLAR_ECHOES
        full_row = next((row for row in ((0, 1, 2), (4, 5, 6))
                         if all(occupied[slot] for slot in row)), ())
        assimilation = set()
        for slot, used in enumerate(occupied):
            if not used or self._exact(rekindled_treasure_label(SLOTS[slot], 504), '奇藏'):
                continue
            details = self._read_card_details(SLOTS[slot], SLOT_Y)
            if not details:
                continue
            name = details[0]
            if name in REKINDLED_BIPOLAR_ECHOES:
                present.add(name)
            if name in REKINDLED_ASSIMILATION and slot in full_row:
                assimilation.add(slot)
            if not full_row and len(present) == len(REKINDLED_BIPOLAR_ECHOES):
                break
        partners = tuple(sorted(REKINDLED_BIPOLAR_ECHOES, key=present.__contains__))
        if len(assimilation) == 3:
            return (REKINDLED_FIREPOWER, *partners)
        return partners

    def _dismiss_any_details(self):
        """Close a card detail overlay left over from an interrupted inspection."""
        if self._detail_open():
            self._inspection_click(*REKINDLED_REVEAL_DISMISS)

    def _dismiss_rekindled_picker(self):
        """Resolve the visible one-card picker and confirm that it closed."""
        summon_title = '选择想要召唤的手牌'
        picker = next(((region, title) for region, title in (
            (REKINDLED_DOMAIN_PICKER, REKINDLED_REFORGE_PICKER),
            (REKINDLED_DOMAIN_PICKER, summon_title),
            (REKINDLED_RETURN_PICKER_TITLE, REKINDLED_RETURN_PICKER),
        ) if self._exact(region, title)), None)
        if not picker:
            return False
        if not self._drag_input.clickable():
            return False
        _, title = picker
        prefer_low_cost = title != summon_title
        if not self._exact(REKINDLED_DOMAIN_PICK_COUNT, '1/1'):
            cards = self._rekindled_picker_costs()
            candidates = sorted(((x, cost) for x, cost in cards if cost in (1, 3)),
                                key=lambda card: card[1] if prefer_low_cost else -card[1])
            if prefer_low_cost and not candidates:
                return False
            if not candidates:
                candidates = [(x, 3) for x, _, _ in self._rekindled_picker_cards()]
            if not candidates:
                candidates = [(x, 3) for x in REKINDLED_PICKER_SLOTS]
            for x, _cost in candidates:
                self._drag_input.click(*self._screen_point(x, REKINDLED_PICKER_CARD_Y), down_time=.16)
                if self._wait_visible(lambda: self._exact(REKINDLED_DOMAIN_PICK_COUNT, '1/1'), timeout=2):
                    break
            else:
                return False
        button = self._exact(REKINDLED_DOMAIN_PICK_CONFIRM, '确定')
        if not button:
            self.screenshot('glory_rekindled_picker_stuck')
            return False
        self._drag_input.click(*button.center(), down_time=.16)
        if not self._wait_visible(lambda: not self._exact(*picker), timeout=4):
            self.screenshot('glory_rekindled_picker_stuck')
            return False
        self.log_info(f'已确认并关闭「{title}」页面。')
        return True

    def _rekindled_special_summon_result(self, turn, count):
        deployment = self._rekindled_deployment()
        if deployment is None:
            # A summon animation can hide the counters for a few seconds; clear it and
            # read again instead of reporting the summon as failed.
            if self._wait_rekindled_reveal(timeout=6):
                deployment = self._rekindled_deployment()
        if (deployment and deployment[:2] == (turn, count + 1)
                and sum(self._rekindled_occupied()) >= count + 1):
            return deployment
        return None

    def _morph_rekindled_glory_herald(self, deployment):
        turn, count, energy = deployment
        if count != 4 or not self._drag_input.clickable():
            return False
        occupied = self._rekindled_occupied()
        if sum(occupied) != count:
            return False
        slots = [slot for slot, present in enumerate(occupied) if present]
        names = {}
        for slot in slots:
            details = self._read_card_details(SLOTS[slot], SLOT_Y)
            if self._rekindled_deployment() != deployment:
                # The board moved under us while a detail panel was open; the caller
                # re-reads the deployment, so skipping is enough.
                self.log_info('查牌时棋盘已变化，跳过本次荣光节使变幻。')
                return False
            if details:
                names[slot] = details[0]
        source = next((slot for slot in slots if names.get(slot) == '荣光节使'), None)
        if source is None:
            return False
        target = next((slot for slot in slots if names.get(slot) == '海维夏'), None)
        if target is None:
            target = next((slot for slot in slots if names.get(slot) in REKINDLED_ENERGY_REFUNDS), None)
        image = board_image(self.frame)
        if target is None or image is None:
            return False
        target_art = card_fingerprint(image, SLOTS[target], 499, field=True)
        if not self._drag((SLOTS[source], SLOT_Y), MORPH):
            return False
        if not self._wait_visible(lambda: self._read(SKILL_TARGET_REGION, SKILL_NO_TARGET)[1], timeout=4):
            # The drag can be swallowed (focus loss, wrong drop zone). Recover instead of
            # aborting the duel so the rest of the turn still gets played.
            if self._start_confirmation() or not self._start_button():
                raise RuntimeError('荣光节使变幻期间离开了部署页。')
            current = self._rekindled_deployment()
            if current is not None and current != deployment:
                self.log_info('荣光节使变幻使部署状态变化，按新读数继续。')
                return True
            self._wait_rekindled_reveal(timeout=4)
            self._dismiss_any_details()
            self.log_info('未打开荣光节使的变幻选目标界面，跳过本次变幻继续当前回合。')
            return False
        # This prompt compacts the active cards from left to right.
        target_x = SLOTS[slots.index(target)]
        image = board_image(self.frame)
        if image is None or not same_card_art(target_art, card_fingerprint(image, target_x, 499, field=True)):
            self._click_visible(self._exact(REKINDLED_MORPH_CANCEL, '取消'), down_time=.15)
            if not self._wait_visible(lambda: self._rekindled_deployment() == deployment, timeout=4):
                raise RuntimeError('未确认荣光节使的变幻选择已取消。')
            return False
        self._inspection_click(target_x, SLOT_Y)
        if not self._wait_visible(lambda: self._read(SKILL_TARGET_REGION, SKILL_TARGETED)[1], timeout=3):
            raise RuntimeError('未确认荣光节使的变幻目标。')
        self._click_visible(self._exact(REKINDLED_MORPH_CONFIRM, '确认'), down_time=.15)
        if not self._wait_visible(lambda: self._rekindled_deployment() == (turn, count - 1, energy)
                                  and not self._rekindled_occupied()[source], timeout=6):
            raise RuntimeError('未确认荣光节使变幻后腾出槽位。')
        self.log_info(f'激斗重燃第 {turn} 回合变幻「荣光节使」，强化「{names[target]}」并腾出槽位。')
        return True

    def _recycle_rekindled_card(self, deployment, x, cost, name):
        """Send a hand card to the recycle area.

        攻略A 的废牌处理: 幻昼骑士 / 荣光节使 / 赦罪节使 are recycled on sight rather than
        left to clog the hand. The refund is one energy and the card goes back into the
        deck, so this is also how the route pays for the second tune.
        """
        turn, _, energy = deployment
        cards = self._rekindled_hand_costs()
        observed = next((card for card in cards
                         if abs(card[0] - x) <= 4 and card[2] == cost), None)
        if observed is None:
            self.log_info(f'重构「{name}」时第 {x} 位手牌已不在原位，跳过本次重构。')
            return False
        before_img = board_image(getattr(self, 'frame', None))
        before_art = card_fingerprint(before_img, x, observed[1]) if before_img is not None else None
        card_index = cards.index(observed)
        for source in rekindled_drag_sources(x, observed[1]):
            if not self._drag(source, RECYCLE):
                continue

            def recycled():
                now_cards = self._rekindled_hand_costs()
                if len(now_cards) < len(cards):
                    return True
                after_dep = self._rekindled_deployment()
                if after_dep and after_dep[0] == turn and after_dep[2] > energy:
                    return True
                if before_art is not None and len(now_cards) == len(cards):
                    after_img = board_image(getattr(self, 'frame', None))
                    if after_img is not None:
                        cx, cy, _ = now_cards[card_index]
                        if not same_card_art(before_art, card_fingerprint(after_img, cx, cy)):
                            return True
                return False

            if self._wait_visible(recycled, timeout=4):
                after = self._rekindled_deployment()
                self.log_info(f'激斗重燃第 {turn} 回合重构「{name}」，能量 {energy}→'
                              f'{after[2] if after else "?"}。')
                return True
        self.log_info(f'「{name}」拖到重构区后手牌没有减少，本次重构未生效。')
        return False

    def _rekindled_needs_a_base(self, occupied):
        """True when some front slot can still take a 1-cost body."""
        return any(not occupied[slot] for slot in REKINDLED_HAND_SLOTS)

    def _clear_rekindled_front_treasure(self, deployment, occupied):
        for slot in REKINDLED_HAND_SLOTS:
            x = SLOTS[slot]
            if not self._exact(rekindled_treasure_label(x, 504), '奇藏'):
                continue
            details = self._read_card_details(x, SLOT_Y)
            if not details or details[0] != '欺诈奇藏':
                continue
            if self._rekindled_deployment() != deployment or self._rekindled_occupied() != occupied:
                return False
            if not self._drag((x, SLOT_Y), RECYCLE):
                return False
            if self._wait_visible(lambda: self._rekindled_deployment() == deployment
                                  and not self._rekindled_occupied()[slot], timeout=4):
                self.log_info(f'激斗重燃第 {deployment[0]} 回合重构前排「欺诈奇藏」，腾出声骸位。')
                return True
            return False
        return False

    def _recycle_rekindled_weakest(self, deployment, incoming_cost, protect_field=(), *, prefer_front=False):
        """Send the weakest deployed unit back to the recycle area to free a slot.

        Only a 3-cost is worth evicting for. A 1-cost base is never worth it: the board
        caps at four units and every one of them can host a 3-cost through tuning, so
        trading a real unit for another flimsy base only loses the stats already built
        up. Recycling also refunds one energy, which is why the full-board case still
        comes through here.
        """
        turn, count, energy = deployment
        if incoming_cost < 3:
            return False
        stats = self._rekindled_field_stats()
        occupied = self._rekindled_occupied() or ()
        units = [(durability or 0, power or 0, slot) for slot, power, durability in stats]
        if not units:
            units = [(0, 0, slot) for slot, used in enumerate(occupied) if used]
        units = [item for item in units if item[2] < len(occupied) and occupied[item[2]]]
        weakest = None
        for durability, _, slot in sorted(units, key=lambda unit: (prefer_front and unit[2] >= 4, unit)):
            if incoming_cost * 3 <= durability:
                continue
            if protect_field:
                details = self._read_card_details(SLOTS[slot], SLOT_Y)
                if self._rekindled_deployment() != deployment:
                    return False
                if not details or not details[0] or details[0] in protect_field:
                    continue
            weakest = slot
            break
        if weakest is None:
            return False
        if not self._drag((SLOTS[weakest], SLOT_Y), RECYCLE, via=(1480, 680)):
            self.log_info(f'第 {turn} 回合把 {weakest} 号位拖向重构区的拖动未生效。')
            return False
        def recycled():
            current = self._rekindled_deployment()
            return current and current[:2] == (turn, count - 1)

        if not self._wait_visible(recycled, timeout=4):
            self.log_info(f'第 {turn} 回合未确认 {weakest} 号位声骸重构后召唤数减少。')
            return False
        self.log_info(f'激斗重燃第 {turn} 回合把 {weakest} 号位最弱声骸送回重构区，'
                      f'为 {incoming_cost} 费手牌腾出位置。')
        return True

    def _rekindled_summon(self, deployment, keep_slot=False, use_yuno=False, replenish_hand=False,
                          tuning_deck=False, wanbian_deck=False, search_transport=False, summon_deck=False,
                          only_card=None, bipolar_deck=False, *, search_treasure=None, reserve=()):
        turn, count, energy = deployment
        if not energy:
            return False
        occupied = self._rekindled_occupied()
        # The counter counts 声骸 only, while 奇藏 sit in the same six slots without
        # occupying one of the four summon places. Requiring the two to match therefore
        # rejected every board holding a 奇藏, and the round went to battle with an
        # affordable 3-cost still in hand. Only fewer cards than the counter claims is
        # a real inconsistency (a special summon that half-landed).
        if not occupied or sum(occupied) < count:
            # A special summon that half-landed (or a picker we just dismissed) leaves
            # the slot detector and the counter disagreeing for a frame. Raising here
            # aborted the whole action chain exactly when energy had just been raised,
            # which is when the expensive cards finally become affordable, so the round
            # ended without deploying them. Re-read once, then give up on this action
            # instead of on the duel.
            self.log_info(f'召唤数量 {count}/4 与场上槽位 {sum(occupied)} 不一致，重新读取场上效果。')
            settled = self._rekindled_deployment_settled()
            if not settled:
                return False
            occupied = self._rekindled_occupied()
            if not occupied or sum(occupied) < settled[1]:
                return False
            turn, count, energy = settled
            if not energy:
                return False
        # 攻略A：3 费声骸不能直接召唤。规则要求一个已召唤的声骸最多调谐两次，第一次
        # 只能用 1 费，第二次只能用 3 费，所以 3 费只能叠进场上已有的 1 费底座 ——
        # 直接把它拖到空槽会被游戏拒绝。此前这里把 3 费当普通牌拖，562 局里 3 费成功
        # 上场 0 次，每回合都耗在「在空槽 … 都未能落牌」上，最后带着满手 3 费开战。
        # 召唤只负责铺 1 费底座，3 费交给 _rekindled_tune 叠上去。
        hand = self._rekindled_hand_costs()
        fuel = [card for card in hand if card[2] == 1 and card[2] <= energy]
        transport_target_available = search_transport and any(cost == 3 for _, _, cost in hand)
        engine_opening = wanbian_deck or tuning_deck or search_transport or summon_deck
        min_draw_units = 0 if engine_opening else 2

        def rank(card):
            value = rekindled_card_value(self._rekindled_hand_stats(card[0], card[2], card[1]), card[2])
            return tuple(-part for part in value) + (card[0],)

        if only_card:
            selected = self._find_rekindled_tuning_card(only_card, 1, fuel)
            if not selected or self._rekindled_deployment() != deployment:
                return False
            cards = [selected]
        else:
            cards = sorted(fuel, key=rank)
        for x, header_y, cost in cards:
            source = (x, 750 if header_y == 676 else HAND_Y)
            name = only_card
            if not name:
                details = self._read_card_details(*source, hand=True)
                name = details[0] if details else None
            if not name:
                # Putting a card down only needs its cost and a free slot, so an
                # unreadable detail page must not disqualify it. The name still matters
                # though — the junk filter and the morph branch both key off it — so it
                # is recovered from the printed numbers via the codex table before the
                # card is treated as anonymous.
                name = rekindled_deck_identify(
                    self._rekindled_hand_stats(x, cost, header_y), cost)
                if not name:
                    name = rekindled_identify(
                        self._rekindled_hand_stats(x, cost, header_y), cost)
                if name:
                    self.log_info(f'第 {x} 位手牌（{cost} 费）详情页未读出名字，按卡面数值判定为「{name}」。')
                else:
                    self.log_info(f'第 {x} 位手牌（{cost} 费）详情页未打开，按普通召唤处理。')
            if self._rekindled_deployment() != deployment:
                # Opening a card's detail panel lets an in-flight animation finish and
                # change the board. Aborting the whole duel over that is far too harsh;
                # the caller re-reads the deployment and plays on.
                self.log_info(f'查「{name or cost}」时棋盘已变化，重新读取场上效果。')
                return False
            # Closing the detail can reflow the hand. Verify the original card position
            # before using its name to choose between summoning and morphing.
            costs_now = self._rekindled_hand_costs()
            observed = next((card for card in costs_now
                             if abs(card[0] - x) <= 4 and card[2] == cost), None)
            if observed is None:
                self.log_info(f'第 {x} 位手牌（{cost} 费）已不在手牌中，跳过。')
                continue
            x, header_y, cost = observed
            source = (x, 750 if header_y == 676 else HAND_Y)
            if wanbian_deck and name in (REKINDLED_WANBIAN_BASE, *REKINDLED_WANBIAN_TUNE):
                continue
            if summon_deck and name == REKINDLED_SUMMON_PUFFER:
                continue
            preferred = None
            if name in ('裂变幼岩', '欺诈奇藏') and (wanbian_deck or (tuning_deck and turn <= 2)):
                preferred = (REKINDLED_WANBIAN_BASE if wanbian_deck and name == '裂变幼岩'
                             else REKINDLED_TUNING_SIGNPOST)
            elif name in ('欺诈奇藏', '裂变幼岩') and search_treasure:
                preferred = search_treasure
            elif name == '欺诈奇藏' and transport_target_available and 1 <= count < 4 and energy >= 2:
                preferred = '转运机XE-01'
            if preferred:
                if not self._drag(source, MORPH):
                    return False
                def picker_open():
                    return self._rekindled_discover_count() is not None

                opened = self._wait_visible(picker_open, timeout=4)
                if (not opened and self._rekindled_deployment() == deployment
                        and self._retry_rekindled_from_raised_hand(x, MORPH, cost)):
                    opened = self._wait_visible(picker_open, timeout=5)
                if opened:
                    return self._choose_rekindled_treasure(preferred_name=preferred)
                if self._rekindled_deployment() != deployment:
                    return True
                continue
            if name == '欺诈奇藏' and (search_transport or (bipolar_deck and not only_card)):
                continue
            if name in reserve:
                continue
            if not name and self._exact(rekindled_treasure_label(x, header_y), '奇藏'):
                continue
            if bipolar_deck and name == '路标刻像':
                if self._place_rekindled_tuning_treasure(deployment, source, occupied, name, slots=(6, 5, 4)):
                    return True
                continue
            if (tuning_deck and name in REKINDLED_TUNING_TREASURES) or (wanbian_deck and name == '路标刻像'):
                if self._place_rekindled_tuning_treasure(deployment, source, occupied, name):
                    return True
                continue
            if name in REKINDLED_RECYCLE_TOPS:
                # 攻略A 的舍弃: 荣光节使 / 幻昼骑士 的 3 费数字比卡组里其他 3 费更差，留着
                # 只是占手牌。这个分支现在只有在手牌费用读数把一张 3 费误判成 1 费时才会
                # 命中（召唤循环本身只走 1 费底座）。
                self.log_info(f'「{name}」是换卡流废牌，送去重构。')
                return self._recycle_rekindled_card(deployment, x, cost, name)
            if name in REKINDLED_TREASURES:
                # 奇藏 places like a 声骸 but never fights, and the front row only has
                # three slots that a 1 费 base and its two tunes need. Spending one on a
                # card that deals no damage is what kept the board at half strength.
                self.log_info(f'「{name}」是奇藏，不占用前排的声骸位。')
                continue
            can_benefit_from_morph = (use_yuno and count >= 2
                                      or energy < 3 and any(card[2] == 3 for card in hand))
            draw_cards = (replenish_hand and name == PUPPET and count >= min_draw_units
                          and len(hand) <= (5 if engine_opening else 3))
            gain_energy = name == PIG and (can_benefit_from_morph or engine_opening)
            if not only_card and cost == 1 and (gain_energy or draw_cards):
                return self._morph_rekindled_draw_or_energy(deployment, observed, name, len(hand))
            if (keep_slot or transport_target_available) and count == 3:
                continue
            if count >= 4:
                return False
            # The burst route uses a spare rear slot to cycle 釉变幼岩 while keeping
            # its front row intact. Other routes only search front slots for bases.
            summon_order = REKINDLED_SUMMON_ORDER if only_card == REKINDLED_BURST_PRISM else REKINDLED_HAND_SLOTS
            targets = [slot for slot in summon_order if not occupied[slot]]
            if not targets:
                if name in REKINDLED_BODY_BASES and sum(occupied) > count:
                    return self._clear_rekindled_front_treasure(deployment, occupied)
                prism_slot = (self._make_room_for_rekindled_tuning_prism(deployment, hand)
                              if tuning_deck and name == REKINDLED_TUNING_PRISM else None)
                if prism_slot is None:
                    self.log_info(f'前排已满，没有位置再放下「{name or cost}」这张 1 费底座。')
                    continue
                deployment = self._rekindled_deployment_settled()
                if not deployment or deployment[0] != turn or deployment[1] != count - 1:
                    return True
                turn, count, energy = deployment
                prism = self._find_rekindled_tuning_card(REKINDLED_TUNING_PRISM, 1, self._rekindled_hand_costs())
                if not prism or self._rekindled_deployment() != deployment:
                    return True
                x, header_y, cost = prism
                occupied = self._rekindled_occupied()
                if not occupied or occupied[prism_slot]:
                    return True
                targets = [prism_slot]
            preferred_discover = {
                REKINDLED_TUNING_PRISM: REKINDLED_TUNING_MUSICIAN,
                REKINDLED_GOD_KING_SUMMONER: REKINDLED_GOD_KING_MUSICIAN,
            }.get(name)
            if summon_deck and name == REKINDLED_SUMMON_JUVENILE:
                preferred_discover = REKINDLED_SUMMON_PUFFER
            for target in targets:
                def summoned(target=target):
                    current = self._rekindled_deployment()
                    if preferred_discover and self._rekindled_discover_count() is not None:
                        return 'picker'
                    # Only the target slot turning occupied proves the card landed. The
                    # summon counter counts 声骸 only, so a 奇藏 that drops into an empty
                    # slot raises nothing and the old count+1 test reported every such
                    # card as "未能落牌" — after which the loop burned the rest of the
                    # round retrying cards that had already been played.
                    return bool(current and self._rekindled_occupied()[target])

                accepted = False
                for source_point in rekindled_drag_sources(x, header_y):
                    if not self._drag(source_point, (SLOTS[target], SLOT_Y)):
                        break
                    accepted = self._wait_visible(summoned, timeout=4)
                    if accepted:
                        break
                    current = self._rekindled_deployment()
                    # The drop was accepted but the counters moved on their own, or the
                    # board changed: retrying another height would only make it worse.
                    if current and current[:2] == (turn, count + 1):
                        break
                    if current != deployment or self._rekindled_occupied() != occupied:
                        break
                if (not accepted and self._rekindled_deployment() == deployment
                        and self._retry_rekindled_from_raised_hand(x, (SLOTS[target], SLOT_Y), cost)):
                    accepted = self._wait_visible(summoned, timeout=5)
                if accepted == 'picker':
                    self._rekindled_deployment_settled(preferred_discover=preferred_discover)
                    accepted = summoned() is True
                    if not accepted:
                        return self._rekindled_deployment() != deployment
                if accepted:
                    after = self._rekindled_deployment()
                    self.log_info(f'激斗重燃第 {turn} 回合召唤「{name or cost}」，'
                                  f'落到 {target} 号位，能量 {energy}→{after[2] if after else "?"}。')
                    return True
                current = self._rekindled_deployment()
                if current and current[:2] == (turn, count + 1):
                    updated_hand = self._rekindled_hand_costs()
                    if sum(card[2] == cost for card in updated_hand) < sum(card[2] == cost for card in cards):
                        self.log_info(f'「{name or cost}」已消耗，重新读取场上效果。')
                        return True
                if current != deployment or self._rekindled_occupied() != occupied:
                    # A drop whose result cannot be read used to abort the whole duel.
                    # The board is still playable in whatever state it settled into, so
                    # report it and let the caller re-read and carry on.
                    self.screenshot('glory_rekindled_summon_unconfirmed')
                    self.log_info(f'「{name or cost}」落牌结果无法确认，按新棋盘继续本回合。')
                    return False
            self.log_info(f'「{name or cost}」在空槽 {targets} 都未能落牌，继续检查其他可用手牌。')
        return False

    def _rekindled_drag_sources(self, x, header_y):
        return rekindled_drag_sources(x, header_y)

    def _start_rekindled_battle(self, deployment):
        def transitioned():
            return self._start_confirmation() or self._rekindled_deployment() != deployment

        self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台再开始战斗。')
        current = self._rekindled_deployment()
        if current and current != deployment:
            # The counters drift for a frame after a morph or a domain refund, and the
            # stale tuple used to abort the round right before the battle — the one step
            # that actually damages the opponent. Fight with whatever the board reads now.
            self.log_info(f'开战前部署从 {deployment} 变为 {current}，按当前棋盘开始战斗。')
            deployment = current
        self.log_info(f'激斗重燃第 {deployment[0]} 回合开始战斗，场上 {deployment[1]}/4。')
        self._drag_input.send_key('g', down_time=.13)
        if self._wait_visible(transitioned, timeout=2):
            return
        button = self._start_button()
        if button and self._rekindled_deployment() == deployment and self._drag_input.clickable():
            self._drag_input.click(*button.center(), down_time=.16)
        if not self._wait_visible(transitioned, timeout=5):
            self.screenshot('glory_rekindled_start_unconfirmed')
            raise RuntimeError('激斗重燃的开始战斗按键未生效。')

    def _use_rekindled_stat_tactic(self, deployment, duelist):
        """Use the verified duelist's stat boost with the remaining energy."""
        turn, count, energy = deployment
        skill, cost = REKINDLED_STAT_TACTICS[duelist]
        if count < 1 or energy < cost:
            return False
        self._wait_for_input(self._drag_input.clickable, f'等待鸣潮回到前台以使用{duelist}技能。')
        if not self._drag_input.clickable():
            return False
        spent = 0
        expected = energy
        for _ in range(energy // cost):
            current = self._wait_visible(self._rekindled_deployment, timeout=3)
            if not current or current[0] != turn or current[2] < cost:
                break
            expected = current[2]
            self._drag_input.send_key(*REKINDLED_TACTIC_KEY)

            def energy_spent():
                current = self._rekindled_deployment()
                return current and current[0] == turn and current[2] == expected - cost

            # The summon count can settle a frame after the energy counter.
            if not self._wait_visible(energy_spent, timeout=3):
                break
            expected -= cost
            spent += 1
        if spent:
            self.log_info(f'激斗重燃第 {turn} 回合使用{duelist}「{skill}」{spent} 次，能量 {energy}→{expected}。')
        else:
            self.log_info(f'激斗重燃第 {turn} 回合{duelist}技能未响应，剩余能量 {energy}。')
        return bool(spent)

    def _morph_rekindled_firepower(self, deployment):
        turn, count, energy = deployment
        if count < 3 or energy < 3:
            return False
        occupied = self._rekindled_occupied()
        front, back = (0, 1, 2), (4, 5, 6)
        full_rows = [row for row in (front, back) if all(occupied[slot] for slot in row)]
        if not full_rows:
            return False
        for x, header_y, cost in self._rekindled_hand_costs():
            if cost != 3:
                continue
            details = self._read_card_details(x, 750 if header_y == 676 else HAND_Y, hand=True)
            if not details or details[0] != REKINDLED_FIREPOWER:
                continue
            assimilated = 0
            for row in full_rows:
                for slot in row:
                    unit = self._read_card_details(SLOTS[slot], SLOT_Y)
                    if unit and unit[0] in REKINDLED_ASSIMILATION:
                        assimilated += 1
            if assimilated < 2 or self._rekindled_deployment() != deployment:
                return False
            observed = next((card for card in self._rekindled_hand_costs()
                             if abs(card[0] - x) <= 4 and card[2] == cost), None)
            if not observed or not self._drag(rekindled_drag_sources(*observed[:2])[0], MORPH):
                return False

            def morphed():
                return self._rekindled_deployment() == (turn, count, energy - 3)

            accepted = self._wait_visible(morphed, timeout=4)
            if (not accepted and self._rekindled_deployment() == deployment
                    and self._retry_rekindled_from_raised_hand(x, MORPH, cost)):
                accepted = self._wait_visible(morphed, timeout=5)
            if not accepted:
                return False
            self.log_info(f'激斗重燃第 {turn} 回合变幻「{REKINDLED_FIREPOWER}」，'
                          f'{assimilated} 只同排声骸，能量 {energy}→{energy - 3}。')
            return True
        return False

    def _morph_rekindled_field_firepower(self, deployment):
        turn, count, energy = deployment
        if count != 4:
            return False
        occupied = self._rekindled_occupied()
        if not occupied:
            return False
        rows = ((0, 1, 2), (4, 5, 6))
        for formation, support in (rows, rows[::-1]):
            if not all(occupied[slot] for slot in formation):
                continue
            for slot in support:
                if not occupied[slot] or self._exact(rekindled_treasure_label(SLOTS[slot], 504), '奇藏'):
                    continue
                details = self._read_card_details(SLOTS[slot], SLOT_Y)
                if not details or details[0] != REKINDLED_FIREPOWER:
                    continue
                allies = [self._read_card_details(SLOTS[ally], SLOT_Y) for ally in formation]
                if not all(ally and ally[0] in REKINDLED_ASSIMILATION for ally in allies):
                    return False
                if self._rekindled_deployment() != deployment or self._rekindled_occupied() != occupied:
                    return False
                if not self._drag((SLOTS[slot], SLOT_Y), MORPH):
                    return False

                def morphed():
                    if self._rekindled_deployment() != (turn, count - 1, energy):
                        return False
                    current = self._rekindled_occupied()
                    return bool(current and not current[slot] and all(current[ally] for ally in formation))

                if not self._wait_visible(morphed, timeout=5):
                    if not (self._rekindled_deployment() == deployment
                            and self._rekindled_occupied() == occupied
                            and self._drag((SLOTS[slot], SLOT_Y), MORPH)
                            and self._wait_visible(morphed, timeout=5)):
                        return False
                self.log_info(f'激斗重燃第 {turn} 回合从场上变幻「{REKINDLED_FIREPOWER}」，'
                              f'保留三只同排声骸和 {energy} 点能量。')
                return True
        return False

    def _align_rekindled_bipolar_front(self, deployment):
        turn, count, _ = deployment
        if count < 3:
            return False
        core_group = {'海维夏', *REKINDLED_BIPOLAR_ECHOES}
        occupied = self._rekindled_occupied()
        if not occupied or not any(occupied[slot] for slot in (4, 5, 6)):
            return False
        names = {}
        for slot in REKINDLED_SUMMON_ORDER:
            if occupied[slot] and not self._exact(rekindled_treasure_label(SLOTS[slot], 504), '奇藏'):
                details = self._read_card_details(SLOTS[slot], SLOT_Y)
                if details and details[0]:
                    names[slot] = details[0]
        front_group = {names[slot] for slot in (0, 1, 2) if names.get(slot) in core_group}
        non_core_front = [slot for slot in (0, 1, 2) if names.get(slot) not in core_group]
        firepower_front = next((slot for slot in (0, 1, 2) if names.get(slot) == REKINDLED_FIREPOWER), None)
        # Prefer moving 海维夏, then a missing 双极 partner, then any back-row 双极 echo,
        # or an assimilation echo when 极致火力 is trapped in the front row at 4/4.
        source = next((slot for slot in (4, 5, 6) if names.get(slot) == '海维夏'), None)
        if source is None:
            source = next((slot for slot in (4, 5, 6) if names.get(slot) in core_group - front_group), None)
        if source is None and non_core_front:
            source = next((slot for slot in (4, 5, 6) if names.get(slot) in REKINDLED_BIPOLAR_ECHOES), None)
        if source is None and count == 4 and firepower_front is not None:
            source = next((slot for slot in (4, 5, 6) if names.get(slot) in REKINDLED_ASSIMILATION), None)
        if source is None:
            return False
        target = firepower_front
        if target is None and non_core_front:
            target = non_core_front[0]
        if target is None and names.get(source) not in front_group:
            # Keep one copy of each front-row partner when the third slot is a duplicate.
            target = next((slot for slot in (2, 1)
                           if any(names[slot] == names[earlier] for earlier in range(slot))), None)
        if target is None or (occupied[target] and target not in names):
            return False
        if not self._move_rekindled_echo(deployment, occupied, source, target):
            return False
        self.log_info(f'激斗重燃第 {turn} 回合将「{names[source]}」移至前排，与海维夏和双极同排。')
        return True

    def _move_rekindled_echo(self, deployment, occupied, source, target):
        if self._rekindled_deployment() != deployment or self._rekindled_occupied() != occupied:
            return False
        image = board_image(self.frame)
        if image is None:
            return False
        source_art = card_fingerprint(image, SLOTS[source], 499, field=True)
        target_art = card_fingerprint(image, SLOTS[target], 499, field=True) if occupied[target] else None
        if source_art is None or (occupied[target] and target_art is None):
            return False
        if not self._drag((SLOTS[source], SLOT_Y), (SLOTS[target], SLOT_Y)):
            return False

        def moved():
            if self._rekindled_deployment() != deployment:
                return False
            current = self._rekindled_occupied()
            image = board_image(self.frame)
            if image is None or not current or not current[target]:
                return False
            if not same_card_art(source_art, card_fingerprint(image, SLOTS[target], 499, field=True)):
                return False
            if not current[source]:
                return not occupied[target]
            replacement = card_fingerprint(image, SLOTS[source], 499, field=True)
            # The client can slide a neighboring treasure into a vacated rear slot.
            return (same_card_art(target_art, replacement) if occupied[target]
                    else replacement is not None and not same_card_art(source_art, replacement))

        if self._wait_visible(moved, timeout=4):
            return True
        if self._rekindled_deployment() != deployment or self._rekindled_occupied() != occupied:
            return False
        if not self._drag((SLOTS[source], SLOT_Y), (SLOTS[target], SLOT_Y)):
            return False
        return self._wait_visible(moved, timeout=4)

    def _move_rekindled_god_king_to_front(self, deployment):
        occupied = self._rekindled_occupied()
        if not occupied or not any(occupied[4:]):
            return False
        target = next((slot for slot in REKINDLED_HAND_SLOTS if not occupied[slot]), None)
        if target is None:
            return False
        for source, power, _ in self._rekindled_field_stats():
            if source < 4 or not occupied[source] or (power or 0) < 6:
                continue
            details = self._read_card_details(SLOTS[source], SLOT_Y)
            if details and details[0] == REKINDLED_GOD_KING_CORE:
                if not self._move_rekindled_echo(deployment, occupied, source, target):
                    return False
                self.log_info(f'激斗重燃第 {deployment[0]} 回合将「{REKINDLED_GOD_KING_CORE}」移至前排。')
                return True
        return False

    def _use_rekindled_bipolar_reforge(self, deployment, checked):
        turn, count, _ = deployment
        if count != 4 or turn in checked:
            return False
        if not self._rekindled_domain_ready() and self._rekindled_domain_charge() != 3:
            return False
        hand = self._rekindled_hand_costs()
        reforge_targets = frozenset((REKINDLED_BIPOLAR_GUN, REKINDLED_BIPOLAR_REFORGE,
                                     REKINDLED_IRON_WALL, REKINDLED_FIREPOWER))
        has_target = False
        for x, header_y, cost in hand:
            if cost != 3:
                continue
            details = self._read_card_details(x, 750 if header_y == 676 else HAND_Y, hand=True)
            if self._rekindled_deployment() != deployment:
                return False
            if details and details[0] in reforge_targets:
                has_target = True
                break
        if not has_target:
            return False
        checked.add(turn)
        source = None
        targets = []
        for slot, power, durability in self._rekindled_field_stats():
            details = self._read_card_details(SLOTS[slot], SLOT_Y)
            if not details:
                continue
            if details[0] == REKINDLED_BIPOLAR_REFORGE:
                source = slot
            elif details[0] in (PIG, PUPPET, *REKINDLED_ENERGY_REFUNDS) and durability is not None:
                targets.append((durability, power or 0, slot))
        if source is None or not targets or self._rekindled_deployment() != deployment:
            return False
        target = min(targets)[2]
        before = board_image(self.frame)
        if before is None or not self._click_rekindled_field_skill(source):
            return False
        if not self._wait_visible(lambda: self._read(SKILL_TARGET_REGION, SKILL_NO_TARGET)[1], timeout=3):
            self._dismiss_any_details()
            return False
        x = SLOTS[target]
        selecting = board_image(self.frame)
        # The target stays in its original position in this skill's picker.
        same_target = selecting is not None and same_card_art(
            card_fingerprint(before, x, 499, field=True),
            card_fingerprint(selecting, x, 499, field=True))
        selected = (same_target and self._inspection_click(x, SLOT_Y)
                    and self._wait_visible(lambda: self._read(SKILL_TARGET_REGION, SKILL_TARGETED)[1], timeout=3))
        button = self._exact(REKINDLED_MORPH_CONFIRM if selected else REKINDLED_MORPH_CANCEL,
                             '确认' if selected else '取消')
        self._click_visible(button, down_time=.15)
        if not selected:
            return False

        def reforged():
            current = self._rekindled_deployment()
            return (current and current[:2] == (turn, count - 1)
                    and not self._rekindled_occupied()[target])

        if not self._wait_visible(reforged, timeout=5):
            return False
        self.log_info(f'激斗重燃第 {turn} 回合用「{REKINDLED_BIPOLAR_REFORGE}」重构 {target} 号位并腾位。')
        return True

    def _use_rekindled_chisa(self, deployment):
        turn, count, energy = deployment
        hand_count = len(self._rekindled_hand_costs())
        self._drag_input.send_key(*REKINDLED_TACTIC_KEY)
        if not self._wait_visible(lambda: self._rekindled_deployment() == (turn, count, energy - 1)
                                  and len(self._rekindled_hand_costs()) > hand_count, timeout=4):
            return False
        self.log_info(f'激斗重燃第 {turn} 回合使用千咲「视限解明」抽牌。')
        return True

    def _draw_with_rekindled_god_king_domain(self, deployment, checked):
        turn, count, energy = deployment
        hand_count = len(self._rekindled_hand_costs())
        if turn in checked or hand_count > 6 or not self._drag_input.clickable():
            return False
        meter, _ = self._read(REKINDLED_DOMAIN_METER, REKINDLED_GOD_KING_METER)
        if not meter:
            return False
        checked.add(turn)
        self._drag_input.click(round(.079 * self.width), round(.825 * self.height), down_time=.16)
        button = self._wait_visible(lambda: self._exact(REKINDLED_DOMAIN_USE, '使用领域技能'), timeout=2)
        if not button:
            self._close_rekindled_domain_tooltip()
            return False
        self._drag_input.click(*button.center(), down_time=.16)

        def drawn():
            current = self._rekindled_deployment()
            return (current and current[:2] == (turn, count) and current[2] >= energy
                    and len(self._rekindled_hand_costs()) > hand_count)

        if not self._wait_visible(drawn, timeout=4):
            self.log_info(f'无冠之心第 {turn} 回合抽牌未确认（充能 {meter}，手牌 {hand_count} 张）。')
            self._close_rekindled_domain_tooltip()
            return False
        self.log_info(f'激斗重燃第 {turn} 回合使用「无冠之心」抽牌。')
        return True

    def _use_rekindled_hunting_horn(self, deployment, checked):
        turn, count, _ = deployment
        occupied = self._rekindled_occupied()
        if not count or sum(occupied) <= count:
            return False
        for slot in (6, 5, 4):
            if not occupied[slot] or (turn, slot) in checked:
                continue
            card = self._read_card_details(SLOTS[slot], SLOT_Y)
            if not card or card[0] != '行猎号角':
                continue
            front_stats = {target: (power or 0, durability or 0)
                           for target, power, durability in self._rekindled_field_stats()
                           if target in REKINDLED_HAND_SLOTS}
            front = sorted(front_stats, key=front_stats.__getitem__, reverse=True)
            checked.add((turn, slot))
            if self._rekindled_deployment() != deployment or not self._click_rekindled_field_skill(slot):
                return False
            if not self._wait_visible(lambda: self._read(SKILL_TARGET_REGION, SKILL_NO_TARGET)[1], timeout=2):
                self._dismiss_any_details()
                return False
            # Aim for a front-line echo first. The picker can keep the card in
            # its original slot even when the slots to the left are empty.
            candidates = [SLOTS[target] for target in (*front, *REKINDLED_SUMMON_ORDER)
                          if occupied[target] and target != slot]
            if self._confirm_rekindled_field_target(deployment, (*candidates, *SLOTS[:3])):
                self.log_info(f'激斗重燃第 {turn} 回合使用「行猎号角」强化前排声骸。')
                return True
            return False
        return False

    def _confirm_rekindled_field_target(self, deployment, candidates):
        selected = False
        for x in dict.fromkeys(candidates):
            if (self._inspection_click(x, SLOT_Y)
                    and self._wait_visible(lambda: self._read(SKILL_TARGET_REGION, SKILL_TARGETED)[1], timeout=.65)):
                selected = True
                break
        button = self._exact(REKINDLED_MORPH_CONFIRM if selected else REKINDLED_MORPH_CANCEL,
                             '确认' if selected else '取消')
        self._click_visible(button, down_time=.15)
        if not self._wait_visible(lambda: self._rekindled_deployment() == deployment, timeout=4):
            raise RuntimeError('确认奇藏技能目标后未回到部署页。')
        return selected

    def _reset_rekindled_landmark_with_map(self, deployment, checked, confirmed):
        turn = deployment[0]
        if not confirmed:
            return False
        occupied = self._rekindled_occupied()
        landmarks = sorted(slot for used_turn, slot in confirmed if used_turn == turn and occupied and occupied[slot])
        if not landmarks:
            return False
        for slot in (6, 5, 4):
            if not occupied[slot] or (turn, slot) in checked:
                continue
            card = self._read_card_details(SLOTS[slot], SLOT_Y)
            if not card or card[0] != '全息地图':
                continue
            landmark = landmarks[0]
            target = self._read_card_details(SLOTS[landmark], SLOT_Y)
            if not target or target[0] != '路标刻像':
                return False
            checked.add((turn, slot))
            if self._rekindled_deployment() != deployment or not self._click_rekindled_field_skill(slot):
                return False
            if not self._wait_visible(lambda: self._read(SKILL_TARGET_REGION, SKILL_NO_TARGET)[1], timeout=2):
                self._dismiss_any_details()
                return False
            if not self._confirm_rekindled_field_target(deployment, (SLOTS[landmark],)):
                return False
            checked.discard((turn, landmark))
            confirmed.discard((turn, landmark))
            self.log_info(f'激斗重燃第 {turn} 回合确认「全息地图」以「路标刻像」为目标。')
            return True
        return False

    def _reset_rekindled_landmark_with_musician(self, deployment, checked, confirmed):
        turn = deployment[0]
        if not any(used_turn == turn for used_turn, _ in confirmed):
            return False
        occupied = self._rekindled_occupied()
        image = board_image(self.frame)
        if not occupied or image is None:
            return False
        landmarks = sorted(slot for used_turn, slot in confirmed if used_turn == turn and occupied[slot])
        if not landmarks:
            return False
        for musician in (1, 2, 5, 6):
            left = musician - 1
            if (not occupied[musician] or (turn, musician) in checked
                    or (occupied[left] and left not in landmarks)
                    or self._rekindled_field_cost(image, musician) != 3):
                continue
            details = self._read_card_details(SLOTS[musician], SLOT_Y)
            if not details or details[0] != REKINDLED_TUNING_MUSICIAN:
                continue
            landmark = left if left in landmarks else landmarks[0]
            details = self._read_card_details(SLOTS[landmark], SLOT_Y)
            if not details or details[0] != '路标刻像' or self._rekindled_deployment() != deployment:
                return False
            if landmark != left:
                if not self._drag((SLOTS[landmark], SLOT_Y), (SLOTS[left], SLOT_Y)):
                    return False

                def moved():
                    current = self._rekindled_occupied()
                    return (current and current[left] and not current[landmark]
                            and self._rekindled_deployment() == deployment)

                if not self._wait_visible(moved, timeout=4):
                    return False
                checked.discard((turn, landmark))
                checked.add((turn, left))
                confirmed.remove((turn, landmark))
                confirmed.add((turn, left))
                self.log_info(f'激斗重燃第 {turn} 回合将「路标刻像」移到振铎乐师左侧。')
            checked.add((turn, musician))
            if not self._click_rekindled_field_skill(musician):
                return False
            if not self._wait_visible(lambda: self._read(SKILL_TARGET_REGION, SKILL_NO_TARGET)[1], timeout=2):
                self._dismiss_any_details()
                return False
            if not self._confirm_rekindled_field_target(deployment, (SLOTS[left],)):
                return False
            checked.discard((turn, left))
            confirmed.discard((turn, left))
            self.log_info(f'激斗重燃第 {turn} 回合以振铎乐师重置左邻「路标刻像」。')
            return True
        return False

    def _play_rekindled_god_king_step(self, deployment, domain_checks, field_checks, draw_with_chisa, confirmed, tuned,
                                     paid_summon_attempts):
        turn, count, energy = deployment
        opening_needs_body = turn <= 2 and count < 2

        def summon_base():
            for name in (REKINDLED_GOD_KING_SUMMONER, REKINDLED_TUNING_PRISM):
                if self._rekindled_summon(deployment, only_card=name):
                    return True
            return (opening_needs_body or not count) and self._rekindled_summon(
                deployment, reserve=REKINDLED_GOD_KING_TREASURES)

        meter, _ = self._read(REKINDLED_DOMAIN_METER, REKINDLED_GOD_KING_METER)
        if not meter and self._play_rekindled_special_card(
                deployment, core_name=REKINDLED_GOD_KING_CORE, play_core=False):
            return True
        if self._draw_with_rekindled_god_king_domain(deployment, domain_checks):
            return True
        if self._use_rekindled_tuning_field(deployment, field_checks, active_names=('路标刻像',), confirmed=confirmed):
            return True
        if opening_needs_body and energy and summon_base():
            return True
        if turn >= 3 and self._move_rekindled_god_king_to_front(deployment):
            return True
        if self._use_rekindled_hunting_horn(deployment, field_checks):
            return True
        if self._reset_rekindled_landmark_with_map(deployment, field_checks, confirmed):
            return True
        if self._reset_rekindled_landmark_with_musician(deployment, field_checks, confirmed):
            return True
        occupied = self._rekindled_occupied()
        if energy and occupied and any(not occupied[slot] for slot in (6, 5, 4)):
            if self._place_rekindled_god_king_treasure(deployment, occupied):
                return True
        if count >= 2 and self._play_rekindled_special_card(deployment, core_name=REKINDLED_GOD_KING_CORE):
            return True
        # A paid summon replaces its base without increasing the field count.
        # At full opening life, allow one payment and keep the rest for battle.
        minimum_hp = 42 if turn == 1 else 28 if turn <= 3 else 36
        for summoner, musician in ((REKINDLED_GOD_KING_SUMMONER, REKINDLED_GOD_KING_MUSICIAN),
                                   (REKINDLED_TUNING_PRISM, REKINDLED_TUNING_MUSICIAN)):
            if count and self._use_rekindled_tuning_prism(
                    deployment, summoner, musician, minimum_hp=minimum_hp, attempted=paid_summon_attempts):
                return True
        if energy:
            hand = self._rekindled_hand_costs()
            for name in (PIG, PUPPET):
                if name == PUPPET and len(hand) > 5:
                    continue
                card = self._find_rekindled_tuning_card(name, 1, hand)
                if card and self._rekindled_deployment() == deployment:
                    if self._morph_rekindled_draw_or_energy(deployment, card, name, len(hand)):
                        return True
            if not opening_needs_body and count < 3 and summon_base():
                return True
            if turn >= 3 and self._rekindled_tune(
                    deployment, tuned, reserve=REKINDLED_GOD_KING_TREASURES,
                    protect_field={REKINDLED_GOD_KING_CORE}):
                return True
            if len(hand) < 5 and draw_with_chisa():
                return True
        return False

    def _play_rekindled_burst_step(self, deployment, domain_checks, field_checks, transport_checks, tuned):
        turn, count, energy = deployment
        meter, _ = self._read(REKINDLED_DOMAIN_METER, REKINDLED_GOD_KING_METER)
        if not meter and self._play_rekindled_special_card(
                deployment, core_name=REKINDLED_BURST_CORE, play_core=False):
            return True
        if self._play_rekindled_special_card(
                deployment, core_name=REKINDLED_BURST_CORE,
                protect_field={*REKINDLED_BURST_TARGETS}):
            return True
        occupied = self._rekindled_occupied()
        if any(occupied) and self._use_rekindled_tuning_field(
                deployment, field_checks,
                active_names=('路标刻像', REKINDLED_BURST_SEARCHER, REKINDLED_BURST_PRISM)):
            return True
        has_treasure = bool(occupied and sum(occupied) > count)
        # At 1 energy with units already on board, cycle 釉变幼岩 or morph 碎獠猪 BEFORE
        # spending the last energy on a treasure (which would stall the whole combo).
        if count >= 1 and energy == 1:
            if count < 4 and self._rekindled_summon(deployment, only_card=REKINDLED_BURST_PRISM):
                return True
            hand_one = self._rekindled_hand_costs()
            if isinstance(hand_one, (tuple, list)):
                pig_card = self._find_rekindled_tuning_card(PIG, 1, hand_one)
                if pig_card and self._rekindled_deployment() == deployment:
                    if self._morph_rekindled_draw_or_energy(deployment, pig_card, PIG, len(hand_one)):
                        return True
        # Keep one rear slot for 釉变幼岩 once the three front slots fill.
        if occupied and energy and sum(not occupied[slot] for slot in (6, 5, 4)) >= 2:
            if self._place_rekindled_god_king_treasure(
                    deployment, occupied, (*REKINDLED_BURST_TREASURES, '路标刻像')):
                return True
            if (energy >= 2 and (turn, 'burst_treasure') not in domain_checks):
                domain_checks.add((turn, 'burst_treasure'))
                desired_treasure = REKINDLED_ICE_COCOON if has_treasure else REKINDLED_TUNING_TABLE
                if self._rekindled_summon(deployment, only_card='欺诈奇藏', search_treasure=desired_treasure):
                    return True
        # Once the infinite engine builds >=4 energy, spend surplus energy on 持刃贵族
        # direct burn (leaving >=1 energy to keep cycling 釉变幼岩 -> OTK in one turn!).
        # 变幻 consumes the card for the duel, so stop scanning after both copies morph.
        blade_noble_done = sum(1 for item in domain_checks
                               if isinstance(item, tuple) and item[0] == 'blade_noble_morph')
        if energy >= 4 and blade_noble_done < 2 and self._morph_rekindled_blade_noble(deployment):
            domain_checks.add(('blade_noble_morph', blade_noble_done))
            return True
        if energy and count < 4:
            hand_preview = self._rekindled_hand_costs()
            if (isinstance(hand_preview, (tuple, list)) and len(hand_preview) >= 5
                    and self._rekindled_summon(deployment, only_card=REKINDLED_BURST_PRISM)):
                return True
        meter_text = meter.group(0) if hasattr(meter, 'group') else meter
        if (has_treasure or turn == 1) and meter_text != '0/2' and self._draw_with_rekindled_god_king_domain(
                deployment, domain_checks):
            return True
        def has_iron_shadow():
            hand_now = self._rekindled_hand_costs()
            return bool(isinstance(hand_now, (tuple, list))
                        and any(cost == 3 for _, _, cost in hand_now)
                        and self._find_rekindled_tuning_card('隐迹铁影', 3, hand_now))

        if count < 3 and has_iron_shadow() and self._use_rekindled_transport(
                deployment, transport_checks, REKINDLED_BURST_SUMMON_TARGETS):
            return True
        if not energy:
            return self._charge_rekindled_ice_cocoon(deployment)
        # When down to our last energy with a unit already on board, cycle 釉变幼岩 first
        # so we gain energy/draw before spending it on a static front-row body.
        if count >= 1 and energy == 1 and count < 4 and self._rekindled_summon(
                deployment, only_card=REKINDLED_BURST_PRISM):
            return True
        if count < 3 and self._rekindled_summon(deployment, only_card=REKINDLED_BURST_SEARCHER):
            return True
        if count < 2 and self._rekindled_summon(deployment, only_card='霜鳞蜃甲'):
            return True
        if count < 4 and self._rekindled_summon(deployment, only_card=REKINDLED_BURST_PRISM):
            return True
        if count == 4 and self._find_rekindled_tuning_card(
                REKINDLED_BURST_PRISM, 1, self._rekindled_hand_costs()):
            if self._rekindled_deployment() != deployment:
                return False
            if self._recycle_rekindled_weakest(
                    deployment, 3, {REKINDLED_BURST_CORE, REKINDLED_BURST_PRISM, *REKINDLED_BURST_TARGETS}):
                return True
        if count and self._rekindled_summon(
                deployment, only_card='裂变幼岩', search_treasure=REKINDLED_BURST_PRISM):
            return True
        hand = self._rekindled_hand_costs()
        for name in (PIG, PUPPET):
            if name == PUPPET and len(hand) > 6:
                continue
            card = self._find_rekindled_tuning_card(name, 1, hand)
            if card and self._rekindled_deployment() == deployment:
                if self._morph_rekindled_draw_or_energy(deployment, card, name, len(hand)):
                    return True
        if blade_noble_done < 2 and self._morph_rekindled_blade_noble(deployment):
            domain_checks.add(('blade_noble_morph', blade_noble_done))
            return True
        acted = (self._rekindled_tune(
                     deployment, tuned, reserve=REKINDLED_BURST_TUNE_RESERVE,
                     protect_field={REKINDLED_BURST_CORE, REKINDLED_BURST_PRISM, '霜鳞蜃甲', *REKINDLED_BURST_TARGETS})
                 or (count == 2 and self._rekindled_summon(deployment, only_card='霜鳞蜃甲'))
                 or (count < 2 and self._rekindled_summon(deployment, search_transport=True))
                 or self._charge_rekindled_ice_cocoon(deployment))
        if not acted and energy and (turn, 'burst_diag') not in domain_checks:
            domain_checks.add((turn, 'burst_diag'))
            cached = sorted({entry[2] for entry in (getattr(self, '_rekindled_hand_art', None) or ())})
            self.log_info(f'充盈爆裂第 {turn} 回合剩余能量 {energy} 未继续行动，槽位 {occupied}，手牌 {hand}，缓存 {cached}。')
        return acted

    def _morph_rekindled_blade_noble(self, deployment):
        turn, count, energy = deployment
        if energy < 3 or (count < 3 and turn < 3 and energy < 4):
            return False
        hand = self._rekindled_hand_costs()
        if not isinstance(hand, (tuple, list)):
            return False
        card = self._find_rekindled_tuning_card('持刃贵族', 3, hand)
        if not card and len(hand) >= 7:
            card = self._find_rekindled_tuning_card('持刃贵族', 1, hand)
        if not card or self._rekindled_deployment() != deployment:
            return False
        x, header, cost = card
        if not self._drag((x, 750 if header == 676 else HAND_Y), MORPH):
            return False

        def morphed():
            if self._result():
                return (turn, count, max(0, energy - 3))
            current = self._rekindled_deployment()
            return current if current and current[:2] == (turn, count) and current[2] < energy else None

        accepted = self._wait_visible(morphed, timeout=4)
        if (not accepted and self._rekindled_deployment() == deployment
                and self._retry_rekindled_from_raised_hand(x, MORPH, cost)):
            accepted = self._wait_visible(morphed, timeout=5)
        if not accepted:
            return self._rekindled_deployment() != deployment
        self.log_info(f'激斗重燃第 {turn} 回合变幻「持刃贵族」直伤，能量 {energy}→{accepted[2]}。')
        return True

    def _charge_rekindled_ice_cocoon(self, deployment):
        _, count, energy = deployment
        hand = self._rekindled_hand_costs()
        threes = [(x, header, cost) for x, header, cost in hand if cost == 3]
        occupied = self._rekindled_occupied()
        rear_full = bool(occupied and sum(not occupied[slot] for slot in (6, 5, 4)) <= 1)
        can_recycle_surplus = count >= 3 and len(hand) >= 2 and (energy >= 1 or len(hand) >= 4)
        if (len(threes) < 2 and not can_recycle_surplus) or not occupied or sum(occupied) <= count:
            return False
        for slot in (6, 5, 4):
            if not occupied[slot] or not self._exact(rekindled_treasure_label(SLOTS[slot], 504), '奇藏'):
                continue
            details = self._read_card_details(SLOTS[slot], SLOT_Y)
            if details and details[0] == REKINDLED_ICE_COCOON:
                break
        else:
            return False
        seen = set()
        for x, header, cost in threes:
            details = self._read_card_details(x, 750 if header == 676 else HAND_Y, hand=True)
            if self._rekindled_deployment() != deployment:
                return False
            if details and details[0] in ('游鳞机枢', '毒冠贵族', *REKINDLED_BURST_TARGETS):
                name = details[0]
                if name in seen:
                    return self._recycle_rekindled_card(deployment, x, cost, name)
                seen.add(name)
        if not can_recycle_surplus:
            return False
        surplus_names = {REKINDLED_BURST_SEARCHER, '霜鳞蜃甲', '转运机XE-01'}
        if rear_full:
            surplus_names.update((*REKINDLED_BURST_TREASURES, '欺诈奇藏', '路标刻像'))
        if energy < 3:
            surplus_names.add('隐迹铁影')
        for x, header, cost in hand:
            details = self._read_card_details(x, 750 if header == 676 else HAND_Y, hand=True)
            if self._rekindled_deployment() != deployment:
                return False
            if details and details[0] in surplus_names:
                return self._recycle_rekindled_card(deployment, x, cost, details[0])
        return False

    def _place_rekindled_god_king_treasure(self, deployment, occupied, names=REKINDLED_GOD_KING_TREASURES):
        treasures = {}
        for x, header, cost in self._rekindled_hand_costs():
            if cost != 1:
                continue
            card = self._read_card_details(x, 750 if header == 676 else HAND_Y, hand=True)
            if card and card[0] in names:
                treasures.setdefault(card[0], x)
                if card[0] == names[0]:
                    break
        for name in names:
            if name not in treasures:
                continue
            x = treasures[name]
            current = next((card for card in self._rekindled_hand_costs()
                            if abs(card[0] - x) <= 4 and card[2] == 1), None)
            if self._rekindled_deployment() != deployment or self._rekindled_occupied() != occupied:
                return False
            if current:
                source = rekindled_drag_sources(*current[:2])[0]
                if self._place_rekindled_tuning_treasure(deployment, source, occupied, name, slots=(6, 5, 4)):
                    return True
        return False

    def _place_rekindled_tuning_treasure(self, deployment, source, occupied, name, slots=(0, 1, 2)):
        turn, count, energy = deployment
        free = [slot for slot in slots if not occupied[slot]]
        if not free:
            return False
        slot = free[0]
        target = (SLOTS[slot], SLOT_Y)
        if not self._drag(source, target):
            return False

        def placed():
            if self._rekindled_deployment() != (turn, count, energy - 1):
                return False
            current = self._rekindled_occupied()
            # The client can snap the treasure into a different free slot.
            return sum(current) == sum(occupied) + 1 and any(current[index] for index in free)

        if not self._wait_visible(placed, timeout=4):
            if (self._rekindled_deployment() != deployment or self._rekindled_occupied() != occupied
                    or not self._retry_rekindled_from_raised_hand(source[0], target, cost=1)
                    or not self._wait_visible(placed, timeout=4)):
                self.log_info(f'激斗重燃第 {turn} 回合未确认「{name}」落到 {slot} 号位。')
                return False
        self.log_info(f'激斗重燃第 {turn} 回合布置「{name}」。')
        return True

    def _click_rekindled_field_skill(self, slot):
        x = SLOTS[slot]
        if not self._inspection_click(x, SLOT_Y):
            return False
        self._rekindled_editor_click(self._screen_point(x, 675))
        self._drag_input.move(*self._screen_point(*BOARD_NEUTRAL))
        return True

    def _use_rekindled_tuning_field(self, deployment, checked, active_names=('热熔棱镜', '路标刻像'), *, confirmed=None):
        turn, count, energy = deployment
        for slot, occupied in enumerate(self._rekindled_occupied()):
            if not occupied or (turn, slot) in checked:
                continue
            details = self._read_card_details(SLOTS[slot], SLOT_Y)
            if not details or details[0] not in active_names:
                continue
            name = details[0]
            checked.add((turn, slot))
            reconstructs_self = name in ('热熔棱镜', REKINDLED_AERO_PRISM, REKINDLED_BURST_PRISM)
            hand_count = len(self._rekindled_hand_costs()) if name == REKINDLED_BURST_SEARCHER else 0
            if self._rekindled_deployment() != deployment or not self._click_rekindled_field_skill(slot):
                return False
            if name == REKINDLED_BURST_SEARCHER:
                if self._wait_visible(lambda: len(self._rekindled_hand_costs()) > hand_count, timeout=5):
                    self.log_info(f'激斗重燃第 {turn} 回合使用「{name}」，将釉变幼岩加入手牌。')
                    return True
                self._dismiss_any_details()
                return False

            def skill_applied():
                after = self._rekindled_deployment()
                if not after or after[0] != turn:
                    return None
                if reconstructs_self:
                    # The slot can empty a frame before the counter catches up.
                    if after[1] == count - 1 and (
                            after[2] > energy or not self._rekindled_occupied()[slot]):
                        return after
                elif after[1] == count and after[2] > energy:
                    return after
                return None

            after = self._wait_visible(skill_applied, timeout=10 if name == REKINDLED_BURST_PRISM else 4)
            if not after and name == REKINDLED_BURST_PRISM:
                self._rekindled_deployment_settled(core_name=REKINDLED_BURST_CORE)
                after = skill_applied()
                if not after:
                    occ_now = self._rekindled_occupied()
                    if not occ_now or not occ_now[slot]:
                        checked.discard((turn, slot))
                    elif (turn, slot, 'prism_retry') not in checked:
                        checked.add((turn, slot, 'prism_retry'))
                        checked.discard((turn, slot))
            if not after and confirmed is not None and (
                    self._rekindled_deployment() is None or self._exact(REKINDLED_CORE_NAME, REKINDLED_GOD_KING_CORE)):
                self._wait_visible(lambda: self._read_rekindled_turn(REKINDLED_GOD_KING_CORE), timeout=8)
                after = skill_applied()
            if after:
                self.log_info(f'激斗重燃第 {turn} 回合使用「{name}」主动技能，能量 {energy}→{after[2]}。')
                if confirmed is not None:
                    confirmed.add((turn, slot))
                if reconstructs_self:
                    checked.discard((turn, slot))
                return True
            self._dismiss_any_details()
            return False
        return False

    def _find_rekindled_tuning_card(self, name, required_cost, hand):
        entries = list(enumerate(hand))
        if name == REKINDLED_BURST_PRISM:
            entries.reverse()
        for index, (x, y, cost) in entries:
            if cost != required_cost:
                continue
            details = self._read_card_details(x, 750 if y == 676 else HAND_Y, hand=True)
            if details and details[0] == name:
                updated = self._rekindled_hand_costs()
                exact = next((card for card in updated
                              if abs(card[0] - x) <= 4 and card[2] == cost), None)
                if exact is not None:
                    return exact
                if len(updated) == len(hand) and updated[index][2] == cost:
                    return updated[index]
                nearby = [card for card in updated if abs(card[0] - x) <= 32 and card[2] == cost]
                if nearby:
                    return min(nearby, key=lambda card: abs(card[0] - x))
                return None

    def _rekindled_tuning_musician_ready(self, hand, musician=REKINDLED_TUNING_MUSICIAN, *, minimum_hp=8):
        hp, _ = self._rekindled_health()
        if hp is not None and hp > minimum_hp and self._find_rekindled_tuning_card(musician, 3, hand):
            return hp

    def _make_room_for_rekindled_tuning_prism(self, deployment, hand):
        turn, count, _ = deployment
        if not self._rekindled_tuning_musician_ready(hand):
            return None
        readings = self._rekindled_field_stats()
        image = board_image(self.frame)
        if image is None:
            return None
        weak_front = [(durability, power, slot) for slot, power, durability in readings
                      if slot in REKINDLED_HAND_SLOTS and power is not None and 0 < (durability or 0) <= 4
                      and self._rekindled_field_cost(image, slot) == 1]
        if not weak_front:
            return None
        _, _, slot = min(weak_front)
        unit = self._read_card_details(SLOTS[slot], SLOT_Y)
        if not unit or unit[0] not in ('工头布偶', '重工铁蹄', '融火虫', '碎獠猪', '裂变幼岩'):
            return None
        if self._rekindled_deployment() != deployment or not self._drag((SLOTS[slot], SLOT_Y), RECYCLE):
            return None
        if not self._wait_visible(lambda: (self._rekindled_deployment() or ())[:2] == (turn, count - 1)):
            return None
        self.log_info(f'激斗重燃第 {turn} 回合重构「{unit[0]}」，为湮灭棱镜和振铎乐师腾出位置。')
        return slot

    def _use_rekindled_tuning_prism(self, deployment, summoner=REKINDLED_TUNING_PRISM,
                                   musician=REKINDLED_TUNING_MUSICIAN, *, minimum_hp=8, attempted=None):
        turn, count, _ = deployment
        if count >= 4 or (attempted is not None and turn in attempted):
            return False
        hand = self._rekindled_hand_costs()
        hp = self._rekindled_tuning_musician_ready(hand, musician, minimum_hp=minimum_hp)
        if hp is None:
            return False
        three_costs = sum(card[2] == 3 for card in hand)
        occupied = self._rekindled_occupied()
        for slot in REKINDLED_SUMMON_ORDER:
            if not occupied[slot]:
                continue
            x = SLOTS[slot]
            details = self._read_card_details(x, SLOT_Y)
            if not details or details[0] != summoner:
                continue
            if self._rekindled_deployment() != deployment or not self._click_rekindled_field_skill(slot):
                return False
            if attempted is not None:
                # A delayed field count can hide a completed payment. Do not make
                # another paid summon in the same round after firing this skill.
                attempted.add(turn)
            after = self._rekindled_deployment_settled()
            hp_after, _ = self._rekindled_health()
            if (after and after[:2] == (turn, count) and hp_after == hp - 8
                    and (sum(card[2] == 3 for card in self._rekindled_hand_costs()) < three_costs
                         or not self._rekindled_occupied()[slot])):
                self.log_info(f'激斗重燃第 {turn} 回合以「{summoner}」特召「{musician}」，生命 {hp}→{hp_after}。')
                return True
            self._dismiss_any_details()
            return False
        return False

    def _morph_rekindled_draw_or_energy(self, deployment, card, name, hand_count):
        turn, count, energy = deployment
        x, header, cost = card
        if not self._drag((x, 750 if header == 676 else HAND_Y), MORPH):
            return False

        def morphed():
            current = self._rekindled_deployment()
            if not current or current[:2] != (turn, count):
                return None
            if name == PIG:
                return current if current[2] > energy else None
            return current if (len(self._rekindled_hand_costs()) > hand_count or current[2] < energy) else None

        accepted = self._wait_visible(morphed, timeout=4)
        if not accepted and self._rekindled_deployment() is None:
            self._wait_rekindled_reveal()
            accepted = morphed()
        if (not accepted and self._rekindled_deployment() == deployment
                and self._retry_rekindled_from_raised_hand(x, MORPH, cost)):
            accepted = self._wait_visible(morphed, timeout=5)
        if not accepted:
            self.screenshot('glory_rekindled_morph_unconfirmed')
            self.log_info(f'未确认「{name}」变幻后的能量或手牌，重新读取当前棋盘。')
            return self._rekindled_deployment() != deployment
        self.log_info(f'激斗重燃第 {turn} 回合变幻「{name}」，能量 {energy}→{accepted[2]}。')
        return True

    def _draw_for_rekindled_tower(self, deployment, *, need_second_target=False):
        _, count, energy = deployment
        if count >= 4 or not energy or self._rekindled_domain_charge() is None:
            return False
        hand = self._rekindled_hand_costs()
        if len(hand) > 5:
            return False
        if need_second_target and (energy < 2 or sum(cost == 3 for _, _, cost in hand) != 1):
            return False
        puppet = self._find_rekindled_tuning_card(PUPPET, 1, hand)
        return bool(puppet and self._rekindled_deployment() == deployment
                    and self._morph_rekindled_draw_or_energy(deployment, puppet, PUPPET, len(hand)))

    def _fund_rekindled_transport_search(self, deployment):
        _, count, energy = deployment
        if energy != 1 or not 1 <= count < 4:
            return False
        hand = self._rekindled_hand_costs()
        if not any(cost == 3 for _, _, cost in hand):
            return False
        if not self._find_rekindled_tuning_card('欺诈奇藏', 1, hand):
            return False
        hand = self._rekindled_hand_costs()
        pig = self._find_rekindled_tuning_card(PIG, 1, hand)
        return bool(pig and self._rekindled_deployment() == deployment
                    and self._morph_rekindled_draw_or_energy(deployment, pig, PIG, len(hand)))

    def _summon_rekindled_puffer(self, deployment):
        turn, count, energy = deployment
        if count > 2 or not energy:
            return False
        hp, _ = self._rekindled_health()
        if hp is None or hp <= 8:
            return False
        occupied = self._rekindled_occupied()
        if not occupied:
            return False
        target = next((slot for slot in REKINDLED_HAND_SLOTS if not occupied[slot]), None)
        if target is None:
            return False
        hand = self._rekindled_hand_costs()
        card = self._find_rekindled_tuning_card(REKINDLED_SUMMON_PUFFER, 1, hand)
        if not card or self._rekindled_deployment() != deployment:
            return False
        x, header, cost = card
        destination = (SLOTS[target], SLOT_Y)
        if not self._drag(rekindled_drag_sources(x, header)[0], destination):
            return False

        def summoned():
            current = self._rekindled_deployment()
            return bool(current and current[0] == turn and current[1] > count
                        and self._rekindled_occupied()[target])

        def summon_started():
            if summoned():
                return 'placed'
            if (self._rekindled_discover_count() is not None
                    or self._exact(REKINDLED_DOMAIN_PICKER, '选择想要召唤的手牌')):
                return 'picker'

        started = self._wait_visible(summon_started, timeout=5)
        if (not started and self._rekindled_deployment() == deployment
                and self._retry_rekindled_from_raised_hand(x, destination, cost)):
            started = self._wait_visible(summon_started, timeout=5)
        if started == 'picker':
            self._rekindled_deployment_settled(preferred_discover=REKINDLED_SUMMON_PUFFER)
            started = 'placed' if summoned() else None
        if started == 'placed':
            self.log_info(f'激斗重燃第 {turn} 回合召唤「{REKINDLED_SUMMON_PUFFER}」。')
            return True
        return self._rekindled_deployment() != deployment

    def _tune_rekindled_wanbian(self, deployment, rejected):
        turn, count, energy = deployment
        if not energy or not count:
            return False
        occupied = self._rekindled_occupied()
        target = None
        opening_tune = False
        for slot in REKINDLED_SUMMON_ORDER:
            if not occupied or not occupied[slot]:
                continue
            details = self._read_card_details(SLOTS[slot], SLOT_Y)
            if details and '万变' in details[1]:
                target = (SLOTS[slot], SLOT_Y)
                opening_tune = False
                break
            if details and details[0] == REKINDLED_WANBIAN_BASE and target is None:
                target = (SLOTS[slot], SLOT_Y)
                opening_tune = True
        if target is None or self._rekindled_deployment() != deployment:
            return False
        hand = self._rekindled_hand_costs()
        candidates = []
        morphs = []
        for x, y, cost in hand:
            if (cost > energy or (opening_tune and cost != 1)
                    or self._exact(rekindled_treasure_label(x, y), '奇藏')):
                continue
            details = self._read_card_details(x, 750 if y == 676 else HAND_Y, hand=True)
            if self._rekindled_deployment() != deployment:
                return False
            if not details:
                continue
            name = details[0]
            if cost == 1 and (name == PIG or name == PUPPET and len(hand) <= 5):
                morphs.append((name != PIG, x, cost, name))
            if name in REKINDLED_WANBIAN_TUNE:
                candidates.append((REKINDLED_WANBIAN_TUNE.index(name), x, cost, name))
        for _, x, cost, name in sorted(morphs):
            card = next((card for card in self._rekindled_hand_costs()
                         if abs(card[0] - x) <= 4 and card[2] == cost), None)
            if card and self._morph_rekindled_draw_or_energy(deployment, card, name, len(hand)):
                return True
        for _, x, cost, name in sorted(candidates):
            card = next((card for card in self._rekindled_hand_costs()
                         if abs(card[0] - x) <= 4 and card[2] == cost), None)
            if not card:
                continue
            attempt = (deployment, hand, card, name, target)
            if attempt in rejected or not self._drag(rekindled_drag_sources(*card[:2])[0], target):
                continue
            def tuned():
                observed = self._rekindled_deployment()
                return observed and observed[:2] == (turn, count) and observed[2] < energy

            if self._wait_visible(tuned, timeout=4):
                self.log_info(f'激斗重燃第 {turn} 回合用「{name}」进行万变调谐。')
                return True
            if self._rekindled_deployment() != deployment:
                return True
            if self._rekindled_hand_costs() == hand:
                rejected.add(attempt)
                self.log_info(f'激斗重燃第 {turn} 回合未确认「{name}」的万变调谐，继续检查其他牌。')
        return False

    def _use_rekindled_unit_skill(self, deployment, card_name, only_slot=None):
        """Use a deployed card's active skill and verify its visible result."""
        image = board_image(self.frame)
        if image is None or not self._drag_input.clickable():
            return False
        occupied = self._rekindled_occupied()
        if not occupied:
            return False
        slots = [slot for slot in REKINDLED_SUMMON_ORDER if occupied[slot]]
        stat_gain = 1 if card_name == REKINDLED_SUMMON_PUFFER else 2
        used = False

        def values():
            result = {}
            for slot in slots:
                x = SLOTS[slot]
                numbers = tuple(int(box.name.strip()) for box in self.ocr(
                    (x + 30) / WIDTH, 511 / HEIGHT, (x + 73) / WIDTH, 570 / HEIGHT)
                    if box.name.strip().isdecimal())
                if len(numbers) == 2:
                    result[slot] = numbers
            return result

        for slot in slots:
            if only_slot is not None and slot != only_slot:
                continue
            cost = self._rekindled_field_cost(image, slot)
            if cost != 3 and not (card_name == REKINDLED_SUMMON_PUFFER and cost in (1, 2)):
                continue
            x = SLOTS[slot]
            details = self._read_card_details(x, SLOT_Y)
            if not details or details[0] != card_name:
                continue
            if self._rekindled_deployment() != deployment:
                break
            before = values()
            opponent_hp = self._rekindled_health()[1] if card_name == REKINDLED_SUMMON_APE else None
            if not self._inspection_click(x, SLOT_Y):
                break
            point = self._screen_point(x, 675)
            self._drag_input.move(*point)
            self.sleep(.30)
            if not self._drag_input.clickable():
                break
            self._drag_input.click(*point, down_time=.16)
            self._drag_input.move(*self._screen_point(*BOARD_NEUTRAL))
            self.sleep(.45)
            self.next_frame()
            self._dismiss_any_details()
            if card_name == REKINDLED_SUMMON_PUFFER:
                self._wait_visible(lambda: self._rekindled_deployment() != deployment, timeout=3)
                settled = self._rekindled_deployment_settled(preferred_discover=REKINDLED_SUMMON_PUFFER)
                if settled and settled[0] == deployment[0] and settled[1] > deployment[1]:
                    self.log_info(f'激斗重燃第 {deployment[0]} 回合使用魔王河豚的主动技能并完成召集。')
                    return True
            after = {}

            def skill_applied():
                nonlocal after
                after = values()
                damaged = opponent_hp is not None and self._rekindled_health()[1] == max(0, opponent_hp - 2)
                return damaged or any(after.get(target) == (power + stat_gain, durability + stat_gain)
                                      for target, (power, durability) in before.items())

            # The ape's stat animation can briefly hide the updated numbers.
            applied = (self._wait_visible(skill_applied, timeout=2)
                       if card_name == REKINDLED_SUMMON_APE else skill_applied())
            if applied:
                self.log_info(f'激斗重燃第 {deployment[0]} 回合使用 {slot} 号位{card_name}的主动技能。')
                used = True
            else:
                self.log_info(f'第 {deployment[0]} 回合未确认 {slot} 号位{card_name}主动技能，'
                              f'场上数值 {before}→{after}。')
        return used

    def _recycle_rekindled_summon_pair(self, deployment, puffer_skill_confirmed):
        turn, count, energy = deployment
        hp, _ = self._rekindled_health()
        if count < 3 or not energy or hp is None or hp <= 8:
            return 0
        occupied = self._rekindled_occupied()
        if not occupied:
            return 0
        names = {}
        for slot in REKINDLED_SUMMON_ORDER:
            if not occupied[slot]:
                continue
            details = self._read_card_details(SLOTS[slot], SLOT_Y)
            if self._rekindled_deployment() != deployment:
                return 0
            if details:
                names[slot] = details[0]
        puffers = [slot for slot, name in names.items() if name == REKINDLED_SUMMON_PUFFER]
        apes = [slot for slot, name in names.items() if name == REKINDLED_SUMMON_APE]
        if len(puffers) != 1 or len(apes) != 2:
            return 0
        if not any(not occupied[slot] or slot in (puffers[0], apes[-1]) for slot in REKINDLED_HAND_SLOTS):
            return 0
        puffer_slot, ape_slot = puffers[0], apes[-1]
        if not puffer_skill_confirmed and not self._use_rekindled_unit_skill(
                deployment, REKINDLED_SUMMON_PUFFER, only_slot=puffer_slot):
            return 0
        if (self._rekindled_deployment() != deployment
                or not self._use_rekindled_unit_skill(deployment, REKINDLED_SUMMON_APE, only_slot=ape_slot)):
            return 0
        hand = self._rekindled_hand_costs()
        if (not self._find_rekindled_tuning_card(REKINDLED_SUMMON_PUFFER, 1, hand)
                or self._rekindled_deployment() != deployment):
            return 0
        recycled = 0
        for slot in (ape_slot, puffer_slot):
            if not self._drag((SLOTS[slot], SLOT_Y), RECYCLE, via=(1480, 680)):
                break
            expected = (turn, count - recycled - 1)

            def slot_cleared():
                slots = self._rekindled_occupied()
                return bool(slots and not slots[slot] and (self._rekindled_deployment() or ())[:2] == expected)

            if not self._wait_visible(slot_cleared, timeout=5):
                break
            recycled += 1
            self.log_info(f'激斗重燃第 {turn} 回合重构「{names[slot]}」，继续热熔召集。')
        return recycled

    def _play_rekindled(self, opponent=None, use_yuno=False, summon_deck=False, tuning_deck=False,
                        wanbian_deck=False, god_king_deck=False, bipolar_deck=False, use_zani=False,
                        burst_deck=False):
        self._wait_for_input(self._drag_input.clickable, '激斗重燃出牌需要鸣潮处于前台。')
        if opponent == '瓦尔':
            use_zani = False
        stat_duelist = '赞妮' if use_zani else ('尤诺' if use_yuno else None)
        tuned = {}
        domain_checks = set()
        transport_checks = set()
        herald_checked = set()
        tuning_checks = set()
        confirmed_treasures = set()
        paid_summon_attempts = set()
        bipolar_reforge_checks = set()
        chisa_checked = set()
        puffer_opened = False
        plan = REKINDLED_PLANS.get(opponent)
        replenish_hand = bool(plan and plan.mulligan_machines)
        summon_deck = summon_deck or tuning_deck
        summon_loop = summon_deck and not tuning_deck
        bipolar_echoes = REKINDLED_BIPOLAR_ECHOES if bipolar_deck else ()
        swire_opening = opponent == '斯威雷' and bipolar_deck
        tune_reserve = REKINDLED_SUMMON_KEEP if summon_loop else frozenset()
        protected_field = REKINDLED_SUMMON_ENGINE if summon_loop else frozenset(bipolar_echoes)
        if bipolar_deck:
            tune_reserve = frozenset((*bipolar_echoes, REKINDLED_FIREPOWER, REKINDLED_IRON_WALL, '欺诈奇藏'))
        transport_opening = bool(plan and plan.open_with_transport
                                 and not (summon_deck or wanbian_deck or god_king_deck or burst_deck))
        tower_opening = transport_opening and (
            opponent in ('绫', 'N.A.N.A.', '拉格希尔德', '卡塔丽娜') or bool(plan.trait_marker))
        opening_keep = REKINDLED_TUNING_KEEP if tuning_deck else REKINDLED_KEEP
        if summon_loop:
            opening_keep = REKINDLED_SUMMON_KEEP
        if wanbian_deck:
            opening_keep = REKINDLED_WANBIAN_KEEP
        if transport_opening:
            opening_keep = REKINDLED_TRANSPORT_KEEP
        if bipolar_deck:
            opening_keep = REKINDLED_BIPOLAR_KEEP
        core_name = REKINDLED_WANBIAN_CORE if wanbian_deck else (
            REKINDLED_SUMMON_CORE if summon_deck else '海维夏')
        if god_king_deck:
            opening_keep = REKINDLED_GOD_KING_KEEP
            core_name = REKINDLED_GOD_KING_CORE
        if burst_deck:
            opening_keep = REKINDLED_BURST_KEEP
            core_name = REKINDLED_BURST_CORE
        if self._start_confirmation():
            result = self._wait_battle(None, confirm_start=True, rekindled=True, core_name=core_name)
            if isinstance(result, str):
                return result
        for _ in range(8):
            deployment = self._wait_visible(lambda: self._read_rekindled_turn(core_name, opening_keep), timeout=45)
            if not deployment:
                settlement = self._result()
                if settlement:
                    return settlement.name
                if opponent in ICE_OPPONENTS and self._rekindled_reward_stage():
                    return '挑战成功'
                self.screenshot('glory_rekindled_deployment_unrecognized')
                raise RuntimeError('未识别到激斗重燃的部署页。')
            self.log_info(f'激斗重燃第 {deployment[0]} 回合开局，生命 {self._rekindled_health()}，'
                          f'能量 {deployment[2]}，场上 {deployment[1]}/4。')
            stats = self._rekindled_field_stats()
            if stats:
                # The opponent only loses life in rounds where our units survive the
                # exchange, so this line is the one that explains the result.
                self.log_info('我方场上数值 ' + '，'.join(
                    f'{slot}号位 力量{power or "?"}/耐久{durability or "?"}'
                    for slot, power, durability in stats))
            hand_costs = [cost for _, _, cost in self._rekindled_hand_costs()]
            # Energy is capped near 2 at round start, so any 3-cost still in hand is a
            # card the domain or a morph has to cheat out. Recording this makes it
            # obvious whether the bottleneck is the cap or the card choice.
            self.log_info(f'激斗重燃第 {deployment[0]} 回合手牌费用 {hand_costs}，'
                          f'其中 3 费 {hand_costs.count(3)} 张。')
            wanbian_rejected = set()
            hand_art = []
            puffer_skill_confirmed = False
            cycle_checked = False

            def draw_with_chisa():
                turn, _, energy = deployment
                if not energy or turn in chisa_checked:
                    return False
                if self._use_rekindled_chisa(deployment):
                    return True
                chisa_checked.add(turn)
                return False

            def open_with_puffer():
                nonlocal puffer_opened, puffer_skill_confirmed, cycle_checked
                if puffer_opened or not self._summon_rekindled_puffer(deployment):
                    return False
                puffer_opened = True
                cycle_checked = False
                current = self._rekindled_deployment_settled(preferred_discover=REKINDLED_SUMMON_PUFFER)
                if current and current[1] < 4:
                    puffer_skill_confirmed = self._use_rekindled_unit_skill(current, REKINDLED_SUMMON_PUFFER)
                return True

            def recycle_summon_pair():
                nonlocal cycle_checked, puffer_opened
                if not puffer_opened or cycle_checked or deployment[1] < 3:
                    return False
                cycle_checked = True
                recycled = self._recycle_rekindled_summon_pair(deployment, puffer_skill_confirmed)
                if recycled == 2:
                    puffer_opened = False
                return bool(recycled)

            step_limit = 140 if burst_deck else 24 if wanbian_deck else 12
            if opponent == '约翰' and deployment[0] >= 4:
                step_limit = 12
            for _ in range(step_limit):
                self._drag_interrupted = False
                try:
                    if not self._drag_input.clickable():
                        self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台后重新读取棋盘。')
                        deployment = self._rekindled_deployment_settled(core_name=core_name)
                        if not deployment:
                            break
                    if self._exact(REKINDLED_CORE_NAME, core_name):
                        deployment = self._wait_visible(lambda: self._read_rekindled_turn(core_name), timeout=8)
                        if not deployment:
                            break
                    if god_king_deck or burst_deck:
                        self._rekindled_hand_art = hand_art
                        try:
                            if burst_deck:
                                acted = self._play_rekindled_burst_step(
                                    deployment, domain_checks, tuning_checks, transport_checks, tuned)
                            else:
                                acted = self._play_rekindled_god_king_step(
                                    deployment, domain_checks, tuning_checks, draw_with_chisa, confirmed_treasures,
                                    tuned, paid_summon_attempts)
                        finally:
                            self._rekindled_hand_art = None
                        if self._drag_interrupted or not self._drag_input.clickable():
                            self._drag_interrupted = True
                            self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台后重新读取棋盘。')
                        current = self._rekindled_deployment_settled(core_name=core_name)
                        if not current:
                            deployment = None
                            break
                        if not acted and current == deployment and not self._drag_interrupted:
                            break
                        deployment = current
                        continue
                    draw_for_tower = tower_opening and deployment[0] <= 2
                    bipolar_setup = bipolar_deck and draw_for_tower
                    search_transport = transport_opening and deployment[0] <= 2 and not transport_checks
                    special_priority = bipolar_echoes if deployment[1] >= 1 else ()
                    if bipolar_deck and deployment[:2] == (1, 0):
                        special_priority = (REKINDLED_BIPOLAR_GUN, REKINDLED_BIPOLAR_REFORGE)
                    transport_priority = special_priority
                    if (bipolar_deck and 1 <= deployment[1] < 4
                            and sum(cost == 3 for _, _, cost in self._rekindled_hand_costs()) >= 2):
                        if not self._rekindled_domain_ready():
                            transport_priority = (REKINDLED_IRON_WALL, *special_priority)
                        else:
                            special_priority = (REKINDLED_IRON_WALL, *special_priority)
                    if opponent == '威尔艾米娜' and special_priority:
                        special_priority = transport_priority = (
                            REKINDLED_FIREPOWER, REKINDLED_BIPOLAR_GUN, REKINDLED_IRON_WALL, REKINDLED_BIPOLAR_REFORGE)
                    if opponent == '绫' and deployment[1] == 4 and deployment[0] not in herald_checked:
                        herald_checked.add(deployment[0])
                        if self._morph_rekindled_glory_herald(deployment):
                            deployment = self._rekindled_deployment_settled()
                            if not deployment:
                                break
                            continue
                    if not ((bipolar_setup and deployment[:2] == (1, 0)
                             and self._draw_for_rekindled_tower(deployment, need_second_target=True))
                            or (special_priority and self._use_rekindled_domain(
                                deployment, domain_checks, minimum_cost=3, priority_names=special_priority))
                            or (special_priority and opponent != '威尔艾米娜' and self._make_room_for_rekindled_domain(
                                deployment, domain_checks,
                                summon_names=((*special_priority, REKINDLED_FIREPOWER, REKINDLED_IRON_WALL)
                                              if bipolar_deck else special_priority),
                                allow_non_core_machines=bipolar_deck))
                            or (bipolar_deck and deployment[1] == 4
                                and self._morph_rekindled_field_firepower(deployment))
                            or self._play_rekindled_special_card(deployment, summon_deck=summon_deck,
                                                              core_name=core_name, protect_field=bipolar_echoes)
                            or (bipolar_deck
                                and self._reset_rekindled_tower_from_field(deployment, domain_checks))
                            or (summon_loop and open_with_puffer())
                            or (summon_loop and recycle_summon_pair())
                            or (summon_loop and deployment[1] > 0
                                and self._use_rekindled_tuning_field(
                                    deployment, tuning_checks, active_names=(REKINDLED_AERO_PRISM, '热熔棱镜')))
                            or (summon_loop and not puffer_opened and deployment[1] < 2
                                and self._rekindled_summon(deployment, summon_deck=True,
                                                          only_card=REKINDLED_SUMMON_JUVENILE))
                            or (not summon_deck and self._use_rekindled_domain(
                                deployment, domain_checks, preferred_name=REKINDLED_WANBIAN_BASE if wanbian_deck else None,
                                minimum_cost=3 if search_transport or draw_for_tower else 1,
                                priority_names=special_priority))
                            or (bipolar_setup and (
                                (opponent != '瓦尔' and sum(self._rekindled_occupied()) > deployment[1]
                                 and self._use_rekindled_tuning_field(
                                     deployment, tuning_checks, active_names=('路标刻像',)))
                                or self._use_rekindled_transport(deployment, transport_checks, transport_priority)
                                or (search_transport and 1 <= deployment[1] < 4 and deployment[2] >= 2
                                    and any(cost == 3 for _, _, cost in self._rekindled_hand_costs())
                                    and self._rekindled_summon(deployment, only_card='欺诈奇藏', search_transport=True))
                                or (search_transport and deployment[2] == 1
                                    and self._fund_rekindled_transport_search(deployment))))
                            or (swire_opening and deployment == (1, 1, 1)
                                and self._rekindled_summon(deployment, only_card=PIG, bipolar_deck=True))
                            or (draw_for_tower and self._draw_for_rekindled_tower(deployment))
                            or (draw_for_tower and self._charge_rekindled_domain(
                                deployment, recharge_early=True, domain_checks=domain_checks, recycle_spares=True,
                                preserve_transport_search=search_transport and (bipolar_setup or deployment[2] >= 2),
                                recycle_machines=(opponent == '绫' or (bipolar_setup and (
                                    deployment[1] <= 2 or self._rekindled_domain_charge() == 3))),
                                recycle_duplicate_threes=bipolar_deck))
                            or ((tuning_deck or wanbian_deck)
                                and self._use_rekindled_tuning_field(deployment, tuning_checks))
                            or (bipolar_deck and not bipolar_setup and opponent != '瓦尔'
                                and sum(self._rekindled_occupied()) > deployment[1]
                                and self._use_rekindled_tuning_field(
                                    deployment, tuning_checks, active_names=('路标刻像',)))
                            or (wanbian_deck and self._tune_rekindled_wanbian(deployment, wanbian_rejected))
                            or (not bipolar_setup
                                and self._use_rekindled_transport(deployment, transport_checks, transport_priority))
                            or (bipolar_deck and self._use_rekindled_bipolar_reforge(
                                deployment, bipolar_reforge_checks))
                            or (tuning_deck and self._use_rekindled_tuning_prism(deployment))
                            or (not summon_deck and not wanbian_deck and plan and plan.recharge_domain
                                and ((not bipolar_deck
                                      and self._reset_rekindled_tower(deployment, domain_checks))
                                     or (opponent != '威尔艾米娜' and self._make_room_for_rekindled_domain(deployment, domain_checks))
                                     or (not draw_for_tower and deployment[0] <= 2 and self._charge_rekindled_domain(
                                         deployment, recharge_early=True,
                                         preserve_transport_search=search_transport, domain_checks=domain_checks))))
                            # Once the opening summon engines are spent, a one-energy
                            # Boar fills an early slot even if one summon was missed.
                            or (swire_opening and deployment == (1, 2, 1)
                                and self._rekindled_summon(deployment, only_card=PIG, bipolar_deck=True))
                            # 攻略A：底座 → 1 费调谐 → 3 费调谐是一条链，调谐必须先于召唤。
                            # 召唤排在前面时，它每腾出一个空前排槽就立刻铺一张 1 费底座并
                            # 返回 True，下一轮循环又轮到召唤，3 费牌永远等不到自己的回合 ——
                            # 实机整局手牌 3–4 张 3 费，`调谐` 日志一次都没出现。
                            or (not search_transport and not tuning_deck and not wanbian_deck
                                and self._rekindled_tune(deployment, tuned, reserve=tune_reserve,
                                                         protect_field=protected_field))
                            or self._rekindled_summon(deployment, keep_slot=draw_for_tower, use_yuno=use_yuno,
                                                      replenish_hand=replenish_hand, tuning_deck=tuning_deck,
                                                      wanbian_deck=wanbian_deck, search_transport=search_transport,
                                                      summon_deck=summon_loop, bipolar_deck=bipolar_deck)
                            or (search_transport and self._rekindled_tune(
                                deployment, tuned, reserve=tune_reserve, protect_field=protected_field))
                            or (tuning_deck and self._rekindled_tune(
                                deployment, tuned, reserve=REKINDLED_TUNING_TREASURES | {
                                    '热熔棱镜', REKINDLED_TUNING_PRISM, REKINDLED_TUNING_MUSICIAN,
                                }))
                            or ((tuning_deck or wanbian_deck) and not use_yuno and draw_with_chisa())
                            or (not summon_deck and not wanbian_deck and not draw_for_tower
                                and self._charge_rekindled_domain(
                                    deployment, recharge_early=bool(plan and plan.recharge_domain),
                                    preserve_transport_search=search_transport, domain_checks=domain_checks,
                                    recycle_spares=bipolar_deck,
                                    recycle_machines=bipolar_deck,
                                    recycle_duplicate_threes=bipolar_deck))):
                        if self._drag_interrupted or not self._drag_input.clickable():
                            self._drag_interrupted = True
                            self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台后重新读取棋盘。')
                        settled = self._rekindled_deployment_settled(core_name=core_name)
                        if not settled or (settled == deployment and not self._drag_interrupted):
                            break
                        deployment = settled
                    else:
                        deployment = self._rekindled_deployment_settled(core_name=core_name)
                except RuntimeError as error:
                    # One unconfirmed move used to abort the whole duel, which meant a
                    # single mis-click ended the run and left the board in a state no
                    # later run could resume. End the round's edits and fight instead:
                    # the board is still valid, so the battle result stays meaningful.
                    self.screenshot('glory_rekindled_round_interrupted')
                    self.log_info(f'激斗重燃第 {deployment[0]} 回合操作中断（{error}），直接开始战斗。')
                    deployment = self._rekindled_deployment_settled() or deployment
                    break
                if not deployment:
                    break
            if not deployment:
                settlement = self._result()
                if settlement:
                    return settlement.name
                if opponent in ICE_OPPONENTS and self._rekindled_reward_stage():
                    return '挑战成功'
                raise RuntimeError('激斗重燃的部署读数在回合中丢失。')
            if plan and plan.recharge_domain and not (summon_deck or wanbian_deck or god_king_deck or burst_deck):
                if bipolar_deck:
                    for step in range(2):
                        if not self._align_rekindled_bipolar_front(deployment):
                            break
                        deployment = self._rekindled_deployment_settled(core_name=core_name) or deployment
                        if step == 0 and sum(self._rekindled_occupied()[4:]) < 2:
                            break
                field_morphed = bipolar_deck and self._morph_rekindled_field_firepower(deployment)
                if bipolar_deck:
                    deployment = self._rekindled_deployment_settled(core_name=core_name) or deployment
                if not field_morphed and self._morph_rekindled_firepower(deployment):
                    deployment = self._rekindled_deployment_settled() or deployment
            if stat_duelist and self._use_rekindled_stat_tactic(deployment, stat_duelist):
                deployment = self._rekindled_deployment_settled() or deployment
            if replenish_hand and opponent != '瓦尔' and not (tuning_deck or wanbian_deck or god_king_deck or burst_deck):
                if summon_deck:
                    self._use_rekindled_unit_skill(deployment, REKINDLED_SUMMON_PUFFER)
                    deployment = self._rekindled_deployment_settled() or deployment
                self._use_rekindled_unit_skill(
                    deployment, REKINDLED_SUMMON_APE if summon_deck else REKINDLED_CROCODILE)
                deployment = self._rekindled_deployment_settled() or deployment
            if opponent == '乌苏拉':
                for _ in range(5):
                    if not any(cost == 1 for _, _, cost in self._rekindled_hand_costs()):
                        break
                    if deployment[1] >= 4:
                        if not self._recycle_rekindled_weakest(deployment, 3):
                            break
                        deployment = self._rekindled_deployment_settled()
                    if not deployment or not self._rekindled_summon(deployment, bipolar_deck=True):
                        break
                    deployment = self._rekindled_deployment_settled()
                    if not deployment:
                        break
                if not deployment:
                    if self._rekindled_reward_stage():
                        return '挑战成功'
                    raise RuntimeError('乌苏拉上阵后未识别到棋盘或结算。')
            self.log_info(f'激斗重燃第 {deployment[0]} 回合开战，生命 {self._rekindled_health()}，'
                          f'场上 {deployment[1]}/4，剩余能量 {deployment[2]}。')
            self._start_rekindled_battle(deployment)
            result = self._wait_battle(deployment[0], confirm_start=True, rekindled=True, core_name=core_name)
            if isinstance(result, str):
                self.log_info(f'激斗重燃结算 {result}，生命 {self._rekindled_health()}。', notify=True)
                return result
        raise RuntimeError('未在激斗重燃第 8 回合后识别到结算。')

    def _rekindled_reward_stage(self):
        if self._exact(REKINDLED_FINISHED, '挑战结束'):
            return 'settlement'
        if self._exact(REKINDLED_NEW_CARDS, '获得新卡牌'):
            return 'cards'
        if self._exact(REKINDLED_TACTIC_GAIN, '获得战术'):
            return 'tactic'
        return None

    def _finish_rekindled_victory(self, opponent=None):
        result = self._result()
        if opponent in ICE_OPPONENTS and not result and self._rekindled_reward_stage():
            self._claim_rekindled_rewards()
            self._ice_dialogue(opponent, after_win=True)
            return
        if not result or result.name != '挑战成功':
            raise RuntimeError('未识别到激斗重燃胜利页。')
        self.click_relative(.50, .80, down_time=.15, after_sleep=.7)
        if not self._wait_visible(self._rekindled_reward_stage, timeout=3):
            self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台领取决斗奖励。')
            self._drag_input.send_key_down('lalt')
            try:
                self.sleep(.25)
                self._drag_input.click(round(.50 * self.width), round(.80 * self.height), down_time=.16)
            finally:
                self._drag_input.send_key_up('lalt')
        self._claim_rekindled_rewards()
        if opponent in ICE_OPPONENTS:
            self._ice_dialogue(opponent, after_win=True)
        elif opponent in REKINDLED_POST_WIN_DIALOGUES:
            self._finish_rekindled_post_win_dialogue(opponent)

    def _finish_rekindled_post_win_dialogue(self, opponent):
        def opponent_speaking():
            return (self._exact(REKINDLED_SPEAKER, opponent)
                    or (opponent == '伊洛妮' and self._read(REKINDLED_SPEAKER, re.compile(r'.*日灵.*'))[1]))

        if not self._wait_visible(lambda: opponent_speaking() or self._rekindled_world_hud(), timeout=6):
            return
        for _ in range(24):
            if not opponent_speaking():
                return
            self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台继续胜利对白。')
            if not opponent_speaking():
                return
            choice = self._exact((.64, .53, .87, .60), '这也太夸张了吧。') if opponent == '绫' else None
            if choice:
                self._rekindled_editor_click(choice.center())
            elif opponent == '卡塔丽娜' and self._exact((.64, .54, .88, .60), '还真被你猜到了。'):
                self._drag_input.send_key('f', down_time=.18)
            elif opponent == '乔娜' and self._exact((.64, .61, .89, .68), '我会努力的。'):
                self._drag_input.send_key('f', down_time=.18)
            elif opponent == '伊洛妮' and (self._exact((.64, .61, .89, .68), '它们在说什么？')
                                          or self._exact((.64, .54, .89, .61), '你们已经很厉害了。')):
                self._drag_input.send_key('f', down_time=.18)
            elif opponent == '伊温德' and self._exact((.64, .54, .88, .60), '加油。'):
                self._drag_input.send_key('f', down_time=.18)
            elif opponent == '斯威雷' and self._exact((.642, .622, .89, .67), '我还是第一次听人这么说。'):
                self._drag_input.send_key('f', down_time=.18)
            elif opponent == '阿尔多' and self._exact((.64, .54, .88, .60), '承让了。'):
                self._drag_input.send_key('f', down_time=.18)
            else:
                self._drag_input.send_key('space', down_time=.14)
            self.sleep(.65)
            self.next_frame()

    def _claim_rekindled_rewards(self):
        for _ in range(6):
            stage = self._wait_visible(self._rekindled_reward_stage, timeout=12)
            if stage == 'settlement':
                break
            if stage == 'cards':
                self.screenshot('glory_rekindled_unlocked_cards')
                dismiss = self._wait_visible(lambda: self._read(
                    REKINDLED_CARD_CLOSE, re.compile(r'.*位置关闭'))[1])
            elif stage == 'tactic':
                self.screenshot('glory_rekindled_unlocked_tactic')
                dismiss = self._wait_visible(lambda: self._exact(REKINDLED_TACTIC_CONTINUE, '点击空白处继续'))
            else:
                raise RuntimeError('未识别到激斗重燃奖励画面。')
            if not dismiss:
                raise RuntimeError('未识别到激斗重燃奖励关闭提示。')
            self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台关闭决斗奖励。')
            if self._rekindled_reward_stage() != stage:
                continue
            self._drag_input.send_key_down('lalt')
            try:
                self._rekindled_editor_click(dismiss.center())
            finally:
                self._drag_input.send_key_up('lalt')
        if not self._wait_visible(lambda: self._exact(REKINDLED_FINISHED, '挑战结束'), timeout=12):
            raise RuntimeError('未识别到激斗重燃的奖励确认页。')
        button = self._wait_visible(lambda: self._exact(RESULT_CONFIRM, '确认'), timeout=8)
        self._click_visible(button, down_time=.15)
        closed = lambda: not self._exact(REKINDLED_FINISHED, '挑战结束')
        if self._wait_visible(closed, timeout=3):
            return
        self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台确认决斗奖励。')
        button = self._exact(RESULT_CONFIRM, '确认')
        if button:
            self._drag_input.send_key_down('lalt')
            try:
                self._rekindled_editor_click(button.center())
            finally:
                self._drag_input.send_key_up('lalt')
        if not self._wait_visible(closed, timeout=12):
            raise RuntimeError('激斗重燃的奖励确认页未关闭。')

    def _rekindled_craft_tutorial_visible(self):
        return bool(self._exact(REKINDLED_MAP_TITLE, '决斗家搜寻')
                    and self._read(REKINDLED_CRAFT_HINT, re.compile(r'.*已解锁构建卡牌功能.*'))[1])

    def _rekindled_craft_tutorial_step(self):
        if self._rekindled_craft_tutorial_visible():
            return 'map'
        if self._exact(SELECTOR_TITLE, '卡组构筑'):
            if self._exact(REKINDLED_CRAFT_EDITOR_HINT, '点击此处前往卡组构筑界面'):
                return 'overview'
            if self._read(REKINDLED_CRAFT_TOGGLE_HINT, REKINDLED_CRAFT_TOGGLE)[1]:
                return 'toggle'
            if self._read(REKINDLED_CRAFT_INSPECT_HINT, REKINDLED_CRAFT_INSPECT)[1]:
                return 'inspect'
        return None

    def _rekindled_craft_tutorial(self):
        step = self._rekindled_craft_tutorial_step()
        if step == 'map':
            self._click_visible(self._exact(REKINDLED_CARD_TAB, '卡牌'), down_time=.16)
            step = self._wait_visible(self._rekindled_craft_tutorial_step)
        if step == 'overview':
            self._click_visible(self._wait_visible(lambda: self._exact(REKINDLED_CRAFT_BUTTON, '卡组构筑')),
                                down_time=.16)
            step = self._wait_visible(self._rekindled_craft_tutorial_step)
        if step == 'toggle':
            self._inspection_click(1152, 52)
            if not self._wait_visible(lambda: self._rekindled_craft_tutorial_step() == 'inspect'):
                raise RuntimeError('未识别到查看未获得卡牌的教学提示。')
            step = 'inspect'
        if step != 'inspect':
            raise RuntimeError('未识别到查看未获得卡牌的教学提示。')
        self._inspection_click(650, 448)
        if not self._wait_visible(lambda: self._exact(REKINDLED_CRAFT_CARD_TITLE, '创生密室')):
            raise RuntimeError('未识别到教程指定卡牌「创生密室」。')
        self._click_visible(self._exact(REKINDLED_UNLOCK_BUTTON, '解锁'), down_time=.14)
        if not self._wait_visible(lambda: self._exact(REKINDLED_NEW_CARDS, '获得新卡牌')):
            raise RuntimeError('未识别到「创生密室」解锁反馈。')
        self.click_relative(.50, .90, down_time=.14, after_sleep=.6)
        if not self._wait_visible(self._rekindled_craft_reward_owned):
            raise RuntimeError('未确认「创生密室」已加入卡库。')
        return '创生密室'

    def _rekindled_craft_reward_owned(self):
        return bool(self._exact(SELECTOR_TITLE, '详情')
                    and self._exact(REKINDLED_CRAFT_CARD_TITLE, '创生密室')
                    and self._exact(REKINDLED_UNLOCK_BUTTON, '加入')
                    and self._read(REKINDLED_CRAFT_CARD_OWNED, REKINDLED_CRAFT_CARD_QUANTITY)[1])

    def _return_to_rekindled_map_from_tutorial(self):
        if not self._rekindled_craft_reward_owned():
            raise RuntimeError('未确认激斗重燃构筑教学已完成。')
        for _ in range(3):
            if not self._inspection_click(1508, 53):
                break
            screen = self._wait_visible(lambda: self._exact(REKINDLED_MAP_TITLE, '决斗家搜寻')
                                        or self._exact(SELECTOR_TITLE, '卡组构筑'))
            if screen and screen.name == '决斗家搜寻':
                return
            if not screen or self._exact(SELECTOR_TITLE, '详情'):
                break
        raise RuntimeError('未确认构筑教学已返回决斗家搜寻。')

    def _rekindled_anita_objective(self):
        text = ''.join(box.name for box in self.ocr(*REKINDLED_QUEST_HEADER)).replace(' ', '')
        return bool('荣耀之丘' in text and '激斗重燃' in text
                    and self._read(REKINDLED_QUEST_OBJECTIVE, REKINDLED_ANITA_QUEST)[1])

    def _track_rekindled_anita(self):
        if not self._exact(REKINDLED_MAP_OPPONENT, '安妮塔'):
            entry = self._exact(REKINDLED_ANITA_ROW, '安妮塔')
            if not entry:
                _, list_button = self._read((.055, .219, .192, .256), re.compile(r'决斗家列表.*'))
                self._click_visible(list_button, down_time=.14)
                entry = self._wait_visible(lambda: self._exact(REKINDLED_ANITA_ROW, '安妮塔'))
            self._click_visible(entry, down_time=.14)
        if not self._wait_visible(lambda: self._exact(REKINDLED_MAP_OPPONENT, '安妮塔')
                                  and self._exact(REKINDLED_FIRST_WIN, '首胜奖励')):
            raise RuntimeError('未确认安妮塔的未完成挑战或首胜奖励。')
        self._click_visible(self._exact(REKINDLED_MAP_GO, '前往'), down_time=.15)
        if not self._wait_visible(self._rekindled_anita_objective, timeout=35):
            raise RuntimeError('前往后未识别到「和安妮塔交谈」任务。')
        return self._approach_rekindled_anita()

    def _rekindled_quest_marker_x(self):
        image = board_image(self.frame)
        if image is None:
            return None
        field = image[110:540, 320:1328]
        amber = cv2.inRange(cv2.cvtColor(field, cv2.COLOR_BGR2HSV), (2, 120, 170), (16, 255, 255))
        _, _, boxes, centers = cv2.connectedComponentsWithStats(amber)
        candidates = [x + 320 for (x, _), (_, _, width, height, area) in zip(centers[1:], boxes[1:])
                      if 18 <= width <= 34 and 18 <= height <= 34 and .75 <= width / height <= 1.25
                      and 105 <= area <= 420]
        return candidates[0] if len(candidates) == 1 else None

    def _approach_rekindled_anita(self):
        self._wait_for_input(self._drag_input.clickable, '激斗重燃任务寻路需要鸣潮处于前台。')
        best_distance = 26
        stagnant = 0
        for _ in range(25):
            if not self._rekindled_anita_objective() or not self._drag_input.clickable():
                break
            if self._exact((.62, .44, .84, .716), '安妮塔'):
                self._drag_input.send_key('f', down_time=.14)
                return bool(self._wait_visible(lambda: self._challenge_button()
                                               or self._exact((.43, .72, .57, .81), '安妮塔'), timeout=10))
            distance = self._number(REKINDLED_QUEST_DISTANCE, REKINDLED_METER_LABEL)
            x = self._rekindled_quest_marker_x()
            if distance is None or distance > 25:
                break
            if distance < best_distance:
                best_distance = distance
                stagnant = 0
            else:
                stagnant += 1
            if x is None and distance > 7:
                break
            if stagnant >= 3:
                direction = ('a', 'w', 'w', 'd', 'w', 's')[min(stagnant - 3, 5)]
                if stagnant >= 9:
                    break
            elif distance <= 7 and stagnant < 2:
                direction = 'w'
            else:
                direction = 'd' if x and x > .55 * WIDTH else 'a' if x and x < .45 * WIDTH else 'w'
            self._drag_input.send_key(direction, down_time=.24 if distance <= 3 else .44)
            self.sleep(.20)
            self.next_frame()
        self.screenshot('glory_rekindled_anita_route_unconfirmed')
        return False

    def _open_classic_event(self):
        """Reach the classic 激斗！向着荣耀之丘 challenge page from anywhere."""
        if self._challenge_button() and not self._rekindled_challenge():
            return True
        if self._exact(REKINDLED_TERMINAL, '终端'):
            activity = self._wait_visible(lambda: self._exact((.445, .256, .545, .34), '活动'), timeout=8)
            if not activity or not self._inspection_click(794, 171):
                raise RuntimeError('未识别到终端的活动入口。')
        if not self._wait_visible(lambda: self._read(EVENT_HEADER, EVENT_HEADER_TEXT)[1], timeout=8):
            raise RuntimeError('请打开鸣潮的常驻活动列表。')
        if not self._exact(EVENT_HEADER, '常驻活动'):
            self.click_relative(.039, .485, down_time=.15, after_sleep=.6)
            self.next_frame()
        entry = self._read(EVENT_ROWS, CLASSIC_EVENT_ROW)[1]
        if not entry:
            self.screenshot('glory_classic_event_row_unrecognized')
            raise RuntimeError('常驻活动列表中未识别到「激斗！向着荣耀之丘」。')
        self._click_visible(entry, down_time=.15)
        if not self._wait_visible(lambda: self._exact(REKINDLED_EVENT_GO, '前往') or self._challenge_button(),
                                  timeout=10):
            raise RuntimeError('未能打开「激斗！向着荣耀之丘」的活动页。')
        if not self._challenge_button():
            go = self._wait_visible(lambda: self._read(REKINDLED_EVENT_GO, re.compile(r'^前往.*$'))[1], timeout=8)
            self._click_visible(go, down_time=.16)
        if not self._wait_visible(lambda: self._challenge_button() and not self._rekindled_challenge(), timeout=15):
            raise RuntimeError('未能进入「激斗！向着荣耀之丘」的选择挑战页。')
        self.log_info('已打开旧版「激斗！向着荣耀之丘」的选择挑战页。')
        return True

    def _rekindled_map_visible(self):
        return (self._exact(REKINDLED_MAP_TITLE, '决斗家搜寻')
                or self._read(REKINDLED_MAP_LIST, REKINDLED_LIST_LABEL)[1])

    def _open_rekindled_map(self):
        if self._rekindled_map_visible():
            return
        if self._rekindled_world_hud() or self._exact(REKINDLED_WORLD_PROMPT, '提出决斗邀请'):
            if not self._open_rekindled_terminal():
                raise RuntimeError('未能从大世界打开终端以查找决斗家。')
        if self._exact(REKINDLED_TERMINAL, '终端'):
            activity = self._wait_visible(lambda: self._exact((.445, .256, .545, .34), '活动'), timeout=8)
            if not activity:
                raise RuntimeError('未识别到终端的活动入口。')
            self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台以打开活动。')
            for point in (self._screen_point(794, 171), activity.center()):
                self._drag_input.move(*point)
                self.sleep(.30)
                if self._drag_input.clickable():
                    self._drag_input.click(*point, down_time=.20)
                if self._wait_visible(lambda: not self._exact(REKINDLED_TERMINAL, '终端'), timeout=3):
                    break
            else:
                raise RuntimeError('点击活动后仍停留在终端。')
        if self._wait_visible(lambda: self._read(EVENT_HEADER, EVENT_HEADER_TEXT)[1], timeout=8):
            if not self._exact(EVENT_HEADER, '常驻活动'):
                self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台以打开常驻活动。')
                point = self._screen_point(.039 * WIDTH, .485 * HEIGHT)
                self._drag_input.move(*point)
                self.sleep(.30)
                for _ in range(2):
                    if self._drag_input.clickable():
                        self._drag_input.click(*point, down_time=.16)
                    if self._wait_visible(lambda: self._exact(EVENT_HEADER, '常驻活动'), timeout=4):
                        break
                else:
                    raise RuntimeError('点击常驻活动后未识别到该列表。')
        event_name = '荣耀之丘：激斗重燃'
        if not self._exact(REKINDLED_EVENT_TITLE, event_name):
            if not self._exact(EVENT_HEADER, '常驻活动'):
                raise RuntimeError('请打开荣耀之丘活动页或决斗家搜寻。')
            for _ in range(2):
                entry = self._wait_visible(lambda: self._read(EVENT_ROWS, REKINDLED_EVENT_ROW)[1], timeout=8)
                if not entry:
                    self.screenshot('glory_rekindled_event_row_unrecognized')
                    raise RuntimeError('常驻活动列表中未识别到「荣耀之丘：激斗重燃」。')
                self._rekindled_editor_click(entry.center())
                if self._wait_visible(lambda: self._exact(REKINDLED_EVENT_TITLE, event_name), timeout=4):
                    break
            else:
                raise RuntimeError('点击活动列表后未打开「荣耀之丘：激斗重燃」。')
        entry = self._wait_visible(lambda: self._exact(REKINDLED_EVENT_TITLE, event_name)
                                   and self._exact(REKINDLED_EVENT_GO, '前往赛区挑战'), timeout=8)
        self._click_visible(entry, down_time=.16)
        if not self._wait_visible(self._rekindled_map_visible, timeout=15):
            raise RuntimeError('未能打开激斗重燃的决斗家搜寻。')

    def _go_to_rekindled_opponent(self, opponent):
        self._open_rekindled_map()
        if not self._exact(REKINDLED_MAP_OPPONENT, opponent):
            row = self._exact(REKINDLED_MAP_ROWS, opponent)
            if not row:
                self._open_rekindled_roster()
                row = self._wait_visible(lambda: self._exact(REKINDLED_MAP_ROWS, opponent), timeout=5)
            self._click_visible(row, down_time=.15)
        go = self._wait_visible(lambda: self._exact(REKINDLED_MAP_OPPONENT, opponent)
                               and self._exact(REKINDLED_MAP_GO, '前往'), timeout=8)
        self._click_visible(go, down_time=.15)
        if not self._wait_visible(lambda: not self._rekindled_map_visible()
                                  and (self._rekindled_near_opponent(opponent)
                                       or self._rekindled_world_name(opponent)), timeout=35):
            approach = {'兰娜': (('s', .45), ('a', .45), ('s', .45), ('d', .45), ('w', .45)),
                        '威尔艾米娜': (('s', .8), ('a', .7))}
            for key, duration in approach.get(opponent, ()):
                if not self._rekindled_world_hud():
                    break
                self._wait_for_input(self._drag_input.clickable, '靠近冰原决斗家。')
                self._drag_input.send_key(key, down_time=duration)
                self.sleep(.4)
                self.next_frame()
                if self._rekindled_near_opponent(opponent) or self._rekindled_world_name(opponent):
                    return
            self.screenshot('glory_rekindled_arrival_unconfirmed')
            raise RuntimeError(f'前往后未识别到激斗重燃对手「{opponent}」。')

    def _rekindled_map_candidates(self):
        candidates = {}
        for box in self.ocr(*REKINDLED_MAP_ROWS):
            name = box.name.strip()
            if name in REKINDLED_PLANS:
                candidates[name] = box
        return candidates

    def _open_rekindled_roster(self):
        candidates = self._rekindled_map_candidates()
        if candidates:
            return candidates
        button = self._read(REKINDLED_MAP_LIST, REKINDLED_LIST_LABEL)[1]
        if not button:
            return {}
        self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台以打开决斗家列表。')
        point = self._screen_point(281, 216)
        self._drag_input.move(*point)
        self.sleep(.20)
        if self._drag_input.clickable():
            self._drag_input.click(*point, down_time=.18)
        return self._wait_visible(self._rekindled_map_candidates, timeout=5) or {}

    def _rekindled_row_completed(self, row):
        # The completion check is on the portrait, to the right of chapters I–III.
        y = row.center()[1]
        x1, x2 = round(.094 * self.width), round(.114 * self.width)
        y1, y2 = round(y - .028 * self.height), round(y - .007 * self.height)
        portrait_corner = self.frame[y1:y2, x1:x2, :3]
        if not portrait_corner.size:
            return False
        hsv = cv2.cvtColor(portrait_corner, cv2.COLOR_BGR2HSV)
        green = cv2.inRange(hsv, (30, 32, 115), (87, 255, 255))
        return cv2.countNonZero(green) / green.size >= .18

    def _next_rekindled_opponent(self, defeated):
        self._open_rekindled_map()
        candidates = self._open_rekindled_roster()
        pending = [name for name in REKINDLED_PLANS
                   if name not in defeated and name in candidates
                   and not self._rekindled_row_completed(candidates[name])]
        for name in pending:
            if not self._exact(REKINDLED_MAP_OPPONENT, name):
                row = self._exact(REKINDLED_MAP_ROWS, name)
                self._click_visible(row, down_time=.15)
            if self._wait_visible(lambda: self._exact(REKINDLED_MAP_OPPONENT, name)
                                  and self._exact(REKINDLED_FIRST_WIN, '首胜奖励')
                                  and self._exact(REKINDLED_MAP_GO, '前往'), timeout=3):
                return name
        return None

    def _rekindled_world_name(self, opponent):
        name = (self._exact(REKINDLED_WORLD_CENTER_NAME, opponent)
                or self._exact(REKINDLED_WORLD_APPROACH, opponent))
        if not name and opponent == 'I.R.I.S.':
            return self._exact(REKINDLED_WORLD_APPROACH, '智能检索与索引系统')
        return name

    def _interact_with_rekindled_opponent(self, opponent):
        self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台与决斗家交谈。')
        def in_dialogue():
            return self._exact(REKINDLED_SPEAKER, opponent) or self._challenge_button()

        def vendor_invitation():
            if opponent == '扎希拉' and self._exact((.65, .38, .89, .71), '购买食材'):
                return self._read((.65, .38, .89, .71), re.compile(r'^提出[决決]斗邀请$'))[1]

        for _ in range(8):
            if in_dialogue():
                return
            invitation = vendor_invitation()
            if invitation:
                self._drag_input.send_key_down('lalt')
                try:
                    self.sleep(.32)
                    if self._drag_input.clickable():
                        self._rekindled_editor_click(invitation.center())
                finally:
                    self._drag_input.send_key_up('lalt')
                if self._wait_visible(in_dialogue, timeout=6):
                    return
                continue
            if self._rekindled_near_opponent(opponent):
                self._drag_input.send_key('f', down_time=.15)
                if self._wait_visible(lambda: self._exact(REKINDLED_SPEAKER, opponent)
                                      or self._challenge_button() or self._rekindled_retry_choice(), timeout=3):
                    return
                if vendor_invitation():
                    continue
                if not self._rekindled_near_opponent(opponent) and not self._rekindled_world_name(opponent):
                    return
                if self._rekindled_near_opponent(opponent):
                    continue
            name = self._wait_visible(lambda: in_dialogue() or self._rekindled_world_name(opponent), timeout=3)
            if in_dialogue():
                return
            if not name:
                break
            x = name.center()[0] / self.width
            if opponent == '乔娜' and .42 <= x < .46:
                # The teleport can put another NPC directly in the forward path.
                self._drag_input.send_key('a', down_time=.24)
            else:
                key = 'a' if x < .42 else 'd' if x > .60 else 'w'
                self._drag_input.send_key(key, down_time=.14)
            self.sleep(.55)
            self.next_frame()
        raise RuntimeError(f'未确认已经到达决斗家「{opponent}」的交互范围。')

    def _ice_dialogue(self, opponent, after_win=False):
        for _ in range(110):
            self.next_frame()
            if self._challenge_button():
                if self._opponent_name() != opponent:
                    raise RuntimeError(f'准备页与目标「{opponent}」不符。')
                if not after_win:
                    return
                self._wait_for_input(self._drag_input.clickable, '返回冰原赛区。')
                self._drag_input.send_key('esc', down_time=.16)
            elif self._rekindled_world_hud():
                if after_win:
                    self.sleep(1.2)
                    self.next_frame()
                    if self._rekindled_world_hud():
                        return
            else:
                choices = any(len(box.name.strip()) >= 2 for box in self.ocr(.65, .38, .94, .73))
                if choices or self.ocr(*REKINDLED_SPEAKER):
                    self._wait_for_input(self._drag_input.clickable, '推进冰原决斗对白。')
                    self._drag_input.send_key('f' if choices else 'space', down_time=.14)
            self.sleep(.75)
        raise RuntimeError(f'「{opponent}」的决斗对白或场景转换超时。')

    def _follow_rekindled_intro(self, opponent):
        if opponent in ICE_OPPONENTS:
            return self._ice_dialogue(opponent)
        keyboard_choice = REKINDLED_KEYBOARD_INTRO_CHOICES.get(opponent)

        def prepared():
            return self._challenge_button() and self._rekindled_challenge() and self._opponent_name() == opponent

        def known_speaker():
            return self._exact(REKINDLED_SPEAKER, opponent) or (
                opponent == '伊洛妮' and any(self._exact(REKINDLED_SPEAKER, name)
                                            for name in REKINDLED_EILONI_SPEAKERS))

        def dialogue_visible():
            if known_speaker():
                return True
            return (opponent in ('卡塔丽娜', '拉格希尔德', '伊温德') and bool(self.ocr(*REKINDLED_SPEAKER))
                    and bool(self.ocr(.32, .79, .68, .875)) and not self._rekindled_world_hud())

        def accepted_choice():
            if not known_speaker():
                return None
            retry = self._rekindled_retry_choice()
            if retry:
                return retry
            if opponent == 'I.R.I.S.':
                for box in self.ocr(.61, .50, .91, .685):
                    if any(fragment in box.name for fragment in (
                            '切换了人格', '有点耳熟', '梦幻决斗家小姐', '事不宜迟', '开始吧')):
                        return box
            if opponent == '卡塔丽娜':
                choice = self._read((.63, .455, .93, .72), re.compile(
                    r'^(?:不太像|是.*大竞技场.*吧|确实如此|我就是为了这个来的|好啊)[。.]?$'))[1]
                if choice:
                    return choice
            if opponent == '拉格希尔德':
                choice = self._read((.63, .455, .93, .72), re.compile(
                    r'^(?:我听说你是位决斗家|你很喜欢.*荣耀之丘.*吗|可以和我切磋吗|没问题)[。.?？]?$'))[1]
                if choice:
                    return choice
            if opponent == '扎希拉':
                choice = self._read((.63, .455, .93, .72), re.compile(r'^(?:原来如此|好的)[。.]?$'))[1]
                if choice:
                    return choice
            if keyboard_choice:
                choice = self._read((.64, .50, .89, .685), keyboard_choice)[1]
                if choice:
                    return choice
            return self._read((.65, .455, .85, .70), REKINDLED_INTRO_CHOICE)[1]

        for step in range(20):
            dialogue = self._wait_visible(lambda: prepared() or dialogue_visible(),
                                          timeout=35 if step == 0 else 8)
            if prepared():
                return
            if not dialogue:
                break
            self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台确认决斗邀请。')
            choice = accepted_choice()
            if choice:
                point = choice.center()
                self._drag_input.move(*point)
                self.sleep(.20)
                if self._drag_input.clickable():
                    if keyboard_choice and keyboard_choice.fullmatch(choice.name.strip()):
                        self._drag_input.send_key('f', down_time=.18)
                    else:
                        self._drag_input.click(*point, down_time=.16)
            elif (self._read((.25, .80, .75, .87), REKINDLED_INTRO_ADVANCE)[1]
                  or not any(re.search(r'[\u4e00-\u9fff]{3}', box.name)
                             for box in self.ocr(.65, .455, .85, .70))):
                self._drag_input.send_key('space', down_time=.14)
            else:
                break
            self.sleep(.60)
            self.next_frame()
        raise RuntimeError(f'未识别到「{opponent}」的选择挑战界面。')

    def _run_rekindled_campaign(self, opponent):
        if opponent == AUTO_OPPONENT:
            return self._advance_rekindled_campaign()
        if opponent not in REKINDLED_PLANS:
            raise RuntimeError('请在设置中选择已支持的激斗重燃对手。')
        if self._rekindled_reward_stage():
            self._claim_rekindled_rewards()
            if opponent in ICE_OPPONENTS:
                self._ice_dialogue(opponent, after_win=True)
            elif opponent in REKINDLED_POST_WIN_DIALOGUES:
                self._finish_rekindled_post_win_dialogue(opponent)
            return '挑战成功'
        if opponent == '安妮塔':
            if self._rekindled_craft_tutorial_step():
                self._rekindled_craft_tutorial()
            if self._rekindled_craft_reward_owned():
                self._return_to_rekindled_map_from_tutorial()
        if not self._challenge_button():
            eiloni_intro = opponent == '伊洛妮' and any(
                self._exact(REKINDLED_SPEAKER, name) for name in REKINDLED_EILONI_SPEAKERS)
            if not (self._exact(REKINDLED_SPEAKER, opponent) or eiloni_intro or self._rekindled_retry_choice()):
                if self._rekindled_near_opponent(opponent) or self._rekindled_world_name(opponent):
                    self._interact_with_rekindled_opponent(opponent)
                elif opponent == '安妮塔':
                    if self._rekindled_anita_objective():
                        approached = self._approach_rekindled_anita()
                    else:
                        self._open_rekindled_map()
                        approached = self._track_rekindled_anita()
                    if not approached:
                        raise RuntimeError('未确认已到达激斗重燃的安妮塔。')
                else:
                    self._go_to_rekindled_opponent(opponent)
                    self._interact_with_rekindled_opponent(opponent)
            self._follow_rekindled_intro(opponent)
        return self._run_rekindled_challenge(opponent)

    def _ice_progress(self):
        match, _ = self._read((.77, .10, .94, .18), re.compile(r'冰原地表\s*(\d+)\s*/\s*12'))
        return int(match[1]) if match else None

    def _advance_ice_map(self, count):
        while count < 12:
            if not self._exact(REKINDLED_FIRST_WIN, '首胜奖励'):
                self._rekindled_editor_click((self.width // 2, self.height // 2))
            def pending():
                name = ''.join(box.name.strip() for box in self.ocr(*REKINDLED_MAP_OPPONENT))
                if (name in ICE_OPPONENTS and self._exact(REKINDLED_FIRST_WIN, '首胜奖励')
                        and self._exact(REKINDLED_MAP_GO, '前往')):
                    return name
            name = self._wait_visible(pending, timeout=5)
            if not name:
                name = self._next_rekindled_opponent(set())
            if name not in ICE_OPPONENTS:
                raise RuntimeError(f'冰原 {count}/12，未识别到可前往的首胜对手。')
            self._go_to_rekindled_opponent(name)
            self._interact_with_rekindled_opponent(name)
            self._follow_rekindled_intro(name)
            result = self._run_rekindled_challenge(name)
            if result != '挑战成功':
                return result
            self._open_rekindled_map()
            if not self._wait_visible(lambda: self._ice_progress() == count + 1, timeout=10):
                raise RuntimeError(f'「{name}」获胜后未确认冰原首胜计数增加。')
            count += 1
            self.log_info(f'冰原地表 {count}/12，「{name}」首胜已确认。')
        self.log_info('冰原地表 12/12。')
        return '挑战成功'

    def _advance_rekindled_campaign(self):
        resumed_win = bool(self._rekindled_reward_stage())
        if resumed_win:
            self._claim_rekindled_rewards()
            if not self._wait_visible(self._rekindled_campaign_entry, timeout=12):
                self.log_info('已领取胜利奖励，等待后续剧情或决斗家搜寻。', notify=True)
                return '挑战成功'
        attempted = set()
        defeated = set()
        while len(attempted) < len(REKINDLED_PLANS):
            if self._rekindled_craft_tutorial_step() or self._rekindled_craft_reward_owned():
                opponent = '安妮塔'
            elif self._rekindled_anita_objective():
                opponent = '安妮塔'
            elif self._challenge_button() and self._rekindled_challenge():
                opponent = self._opponent_name()
            else:
                self._open_rekindled_map()
                count = self._ice_progress()
                if isinstance(count, int):
                    return self._advance_ice_map(count)
                opponent = self._next_rekindled_opponent(attempted)
            if not opponent or opponent in attempted:
                break
            result = self._run_rekindled_campaign(opponent)
            attempted.add(opponent)
            if result == '挑战失败':
                if not self._open_rekindled_terminal_after_defeat(opponent):
                    return result
                self.log_info(f'「{opponent}」挑战失败，继续检查其他可挑战的决斗家。', notify=True)
                continue
            if result != '挑战成功':
                return result
            defeated.add(opponent)
            if opponent in ICE_OPPONENTS:
                self._open_rekindled_map()
                count = self._ice_progress()
                if count is None:
                    raise RuntimeError('胜利后未读到冰原赛区计数。')
                return self._advance_ice_map(count)
            entry = self._wait_visible(lambda: self._rekindled_campaign_entry()
                                       or ('nearby' if self._rekindled_near_opponent(opponent) else None),
                                       timeout=12)
            if entry == 'nearby':
                if not self._open_rekindled_terminal():
                    raise RuntimeError('胜利后未识别到终端，无法前往下一位决斗家。')
            elif not entry:
                self.log_info('已确认本场胜利，等待后续剧情或决斗家搜寻。', notify=True)
                break
        if attempted - defeated:
            return '挑战失败'
        if defeated or resumed_win:
            return '挑战成功'
        raise RuntimeError('未识别到已解锁且有出战方案的未通关对手。')

    def _open_rekindled_terminal_after_defeat(self, opponent):
        speakers = (opponent, *REKINDLED_EILONI_SPEAKERS) if opponent == '伊洛妮' else (opponent,)

        def talking():
            return any(self._exact(REKINDLED_SPEAKER, speaker) for speaker in speakers)

        self._dismiss_defeat(extra_exit=lambda: talking() or self._rekindled_world_hud())
        # A brief flash of the HUD can precede the opponent's retry dialogue.
        for _ in range(2):
            if talking():
                self._follow_rekindled_intro(opponent)
            if self._challenge_button():
                if not self._rekindled_challenge() or self._opponent_name() != opponent:
                    return False
                self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台以返回赛区。')
                self._drag_input.send_key('esc', down_time=.18)
                if not self._wait_visible(self._rekindled_world_hud, timeout=12):
                    return False
            if self._open_rekindled_terminal():
                return True
        return False

    def _rekindled_campaign_entry(self):
        return (self._rekindled_map_visible()
                or self._exact(REKINDLED_TERMINAL, '终端')
                or self._rekindled_craft_tutorial_step()
                or self._rekindled_craft_reward_owned()
                or self._rekindled_anita_objective())

    def _open_rekindled_terminal(self):
        def terminal():
            return self._exact(REKINDLED_TERMINAL, '终端')

        if terminal():
            return True
        for _ in range(3):
            if not (self._rekindled_world_hud()
                    or self._exact(REKINDLED_WORLD_PROMPT, '提出决斗邀请')):
                return False
            self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台以打开终端。')
            self._drag_input.send_key('esc', down_time=.18)
            if self._wait_visible(terminal, timeout=4):
                return True
        return False

    def _return_to_challenge(self):
        result = self._result()
        if result and result.name.endswith('失败'):
            self._dismiss_defeat()
        if not self._wait_visible(lambda: self._challenge_button() or self._exact(DUEL_PROMPT, '来决斗吧')
                                  or self._rekindled_invited(), timeout=45):
            self.screenshot('glory_hill_retry_entry_unrecognized')
            raise RuntimeError('返回后未识别到选择挑战或「来决斗吧」。')
        if not self._challenge_button():
            # The invitation runs through a short cutscene ("太好了，那么——决斗开始！")
            # before the preparation page appears, and only the first of those lines is an
            # invitation. Pressing once and giving up on the rest left the run parked in
            # the dialogue, so keep advancing until the page actually shows up.
            for _ in range(12):
                if self._challenge_button():
                    break
                self.send_key('f', down_time=.14, after_sleep=.55)
                self.next_frame()
            if not self._challenge_button() and not self._wait_visible(self._challenge_button, timeout=6):
                self.log_info('等待鸣潮回到前台，以重新与对手交互。')
                if not self._wait_visible(self._drag_input.clickable, timeout=60):
                    raise RuntimeError('请将鸣潮切回前台，再继续挑战当前对手。')
        if not self._wait_visible(lambda: self._challenge_button() and self._opponent_name(), timeout=15):
            raise RuntimeError('未能重新进入可识别的荣耀之丘准备页。')

    def _defeat_action(self):
        result = self._result()
        if not result or not result.name.endswith('失败'):
            return None
        button = self._read(RESULT_CONFIRM, CONFIRM)[1]
        if button:
            return button.center()
        if self._read(RESULT_RANK, RESULT_RANK_TITLE)[1]:
            return self._screen_point(800, 720)
        return None

    def _classic_victory_action(self):
        result = self._result()
        if not result or result.name != '挑战成功':
            return None
        button = self._read(RESULT_CONFIRM, CONFIRM)[1]
        if button:
            return button.center()
        prompt = self._read(CLASSIC_RESULT_FOOTER, CLASSIC_RESULT_DISMISS)[1]
        if prompt:
            return prompt.center()
        return None

    def _claim_classic_victory(self):
        self._wait_for_input(self._can_click, '等待鸣潮窗口恢复，以处理旧版胜利结算。')
        point = self._wait_visible(self._classic_victory_action, timeout=12)
        if not point:
            self.screenshot('glory_classic_victory_action_unrecognized')
            raise RuntimeError('旧版胜利结算仍在屏幕上，未识别到可确认的结算按钮。')
        self._click_input.click(*point, down_time=.14)
        if self._wait_visible(lambda: not self._result(), timeout=4):
            return
        self._wait_for_input(self._drag_input.clickable, '等待鸣潮回到前台确认旧版胜利结算。')
        point = self._classic_victory_action()
        if point:
            self._drag_input.send_key_down('lalt')
            try:
                self.sleep(.30)
                if self._drag_input.clickable():
                    self._drag_input.click(*point, down_time=.16)
            finally:
                from pynput import keyboard
                keyboard.Controller().release(keyboard.Key.alt_l)
        if not self._wait_visible(lambda: not self._result(), timeout=12):
            self.screenshot('glory_classic_victory_not_closed')
            raise RuntimeError('未能确认旧版胜利结算已关闭。')

    def _run_classic_campaign(self):
        result = self._result()
        if result and result.name == '挑战成功' and self._read(RESULT_RANK, RESULT_RANK_TITLE)[1]:
            self._claim_classic_victory()
            return '挑战成功'
        if not self._challenge_button() and self._read(REKINDLED_QUEST_HEADER, CLASSIC_QUEST_TITLE)[1]:
            if self._exact(DUEL_PROMPT, '来决斗吧'):
                self._return_to_challenge()
        if not self._challenge_button() or self._rekindled_challenge():
            self._open_classic_event()
        if not self._challenge_button() or self._rekindled_challenge():
            raise RuntimeError('请打开「激斗！向着荣耀之丘」的选择挑战页。')
        opponent = self._opponent_name()
        if not opponent:
            raise RuntimeError('未能识别旧版荣耀之丘当前对手。')
        result = self.run(expected_opponent=opponent)
        if result == '挑战成功':
            self._claim_classic_victory()
        return result

    def _rekindled_invited(self):
        """True once the opponent is talking to us, whatever line they are on.

        The result page can hand straight over to the duelist's dialogue, and that
        screen is a finished exit even though it shows neither the challenge button
        nor 来决斗吧. Matching only the invitation line was too narrow: the same
        conversation continues through lines like 「太好了，那么——决斗开始！」 and
        the run then fell through to the classic loop on a screen it could not read.
        """
        if any(REKINDLED_INVITATION.fullmatch(box.name.strip())
               for box in self.ocr(.25, .80, .75, .87)):
            return True
        return any(self._exact(REKINDLED_SPEAKER, name) for name in REKINDLED_PLANS)

    def _dismiss_defeat(self, extra_exit=None):
        def returned():
            return (self._challenge_button() or self._exact(DUEL_PROMPT, '来决斗吧')
                    or self._rekindled_invited()
                    or extra_exit and extra_exit())

        for _ in range(3):
            if returned():
                return
            self._wait_for_input(self._can_click, '等待鸣潮窗口恢复，以处理失败结算。')
            point = self._wait_visible(self._defeat_action, timeout=8)
            if point:
                self._click_input.click(*point, down_time=.09)
            if self._wait_visible(returned, timeout=4):
                return
            self._wait_for_input(self._drag_input.clickable, '结算等待鸣潮回到前台。')
            point = self._defeat_action()
            if point:
                # The game can still capture the mouse after combat ends.
                from pynput import keyboard
                self._drag_input.send_key_down('lalt')
                try:
                    self.sleep(.32)
                    if self._drag_input.clickable():
                        self._drag_input.move(*point)
                        self.sleep(.24)
                        self._drag_input.click(*point, down_time=.16)
                finally:
                    keyboard.Controller().release(keyboard.Key.alt_l)
            if self._wait_visible(returned, timeout=12):
                return
            # The result page can hand over to the opponent's retry dialogue in one step.
            for _ in range(4):
                if returned():
                    return
                self.send_key('f', down_time=.14, after_sleep=.55)
                self.next_frame()
            if self._wait_visible(returned, timeout=6):
                return
        self.screenshot('glory_hill_defeat_unrecognized')
        raise RuntimeError('未能确认失败结算已退出，保留当前画面。')

    def _rekindled_retry_choice(self):
        first = self._exact(REKINDLED_RETRY_FIRST, '再次挑战')
        if first and self._exact(REKINDLED_RETRY_SECOND, '离开'):
            return first
        first = self._read(REKINDLED_RETRY_FIRST, re.compile(r'^是的[。.]?$'))[1]
        if first and self._exact(REKINDLED_RETRY_SECOND, '还是算了吧'):
            return first
        lines = self.ocr(.25, .80, .75, .87)
        if any(REKINDLED_INVITATION.fullmatch(box.name.strip()) for box in lines):
            return self._exact(REKINDLED_RETRY_SECOND, '当然了。')
        return None

    def _rekindled_near_opponent(self, name):
        prompt = self._exact((.63, .465, .85, .56), name)
        if prompt:
            return prompt
        invitation = self._read(REKINDLED_WORLD_PROMPT, re.compile(r'^提出[决決]斗邀请$'))[1]
        if not invitation:
            return None
        if not (self._exact(REKINDLED_WORLD_OPPONENT, name)
                or self._exact(REKINDLED_WORLD_CENTER_NAME, name)
                or self._exact((.59, .465, .66, .555), name)):
            return None
        return invitation

    def _open_rekindled_retry(self, name):
        if self._exact(REKINDLED_SPEAKER, name) or (name == '伊洛妮' and any(
                self._exact(REKINDLED_SPEAKER, speaker) for speaker in REKINDLED_EILONI_SPEAKERS)):
            self._follow_rekindled_intro(name)
            return
        if self._rekindled_world_hud():
            if not (self._rekindled_near_opponent(name) or self._rekindled_world_name(name)):
                if not self._open_rekindled_terminal():
                    if self._exact(REKINDLED_SPEAKER, name):
                        self._follow_rekindled_intro(name)
                        return
                    if not self._rekindled_near_opponent(name):
                        raise RuntimeError('未识别到终端，无法重新前往决斗家。')
                else:
                    self._go_to_rekindled_opponent(name)
            self._interact_with_rekindled_opponent(name)
        elif self._rekindled_near_opponent(name):
            self._interact_with_rekindled_opponent(name)
        self._follow_rekindled_intro(name)

    def _rekindled_world_hud(self):
        return self.find_one('world_earth_icon', threshold=.55) and bool(
            self._read((.885, .058, .99, .122), re.compile(r'^\d+\s*ms$', re.IGNORECASE))[1])

    def _prepare_rekindled_loadout(self, plan, previous_deck):
        decks = plan.deck_order or (plan.preset,)
        if previous_deck in decks:
            decks = tuple(deck for deck in decks if deck != previous_deck) + (previous_deck,)
        for deck in decks:
            build_missing = deck == plan.preset or (previous_deck is None and deck == decks[0])
            if not self._prepare_rekindled_deck(deck, build_missing=build_missing):
                continue
            if deck in REKINDLED_RECIPES or deck == REKINDLED_BURST_TRIAL_DECK:
                if deck in (REKINDLED_BIPOLAR_DECK, REKINDLED_BURST_DECK, REKINDLED_BURST_TRIAL_DECK):
                    duelist = '赞妮'
                elif deck in (REKINDLED_TUNING_DECK, REKINDLED_WANBIAN_DECK, REKINDLED_GOD_KING_DECK):
                    duelist = '千咲'
                else:
                    duelist = '尤诺'
                if not self._select_rekindled_duelist(duelist):
                    self.log_info(f'未解锁决斗家「{duelist}」，尝试其他出战方案。')
                    continue
            elif plan.mulligan_machines and not self._select_rekindled_duelist('尤诺'):
                self.log_info('未能选用决斗家「尤诺」，使用当前已选决斗家。')
            return deck
        if self._rekindled_player_deck_complete() and not any(
                self._exact(CURRENT_DECK, deck) for deck in REKINDLED_RECIPES):
            self.log_info(f'未找到已保存的「{plan.preset}」，沿用当前完整卡组。')
            return plan.preset
        raise RuntimeError('未确认完整卡组与所需决斗家。')

    def _rekindled_trait_matches(self, plan):
        if plan.trait_marker is None:
            return bool(self._exact((.648, .496, .80, .551), '无特性'))
        text = ''.join(box.name for box in self.ocr(*REKINDLED_TRAIT_DESCRIPTION))
        normalized = re.sub(r'\s+', '', text).translate(str.maketrans('－−–５７１', '---571'))
        return plan.trait_marker in normalized

    def _run_rekindled_challenge(self, name):
        def prepared():
            return self._challenge_button() and self._rekindled_challenge() and self._opponent_name() == name

        previous_deck = None
        for attempt in range(2):
            if not self._wait_visible(prepared, timeout=15):
                raise RuntimeError(f'未确认激斗重燃的准备页仍是「{name}」。')
            plan = REKINDLED_PLANS.get(name)
            if plan is None or not self._wait_visible(
                    lambda: prepared() and plan.opponent_deck in ''.join(
                        box.name for box in self.ocr(*REKINDLED_OPPONENT_DECK))
                    and self._rekindled_trait_matches(plan), timeout=6):
                raise RuntimeError(f'激斗重燃的对手「{name}」尚无已验证的出战方案。')
            previous_deck = self._prepare_rekindled_loadout(plan, previous_deck)
            if name in ICE_OPPONENTS and not self._exact(CURRENT_DECK, previous_deck):
                raise RuntimeError(f'准备页未确认冰原出战卡组「{previous_deck}」。')
            if not prepared():
                raise RuntimeError(f'出战配置后未能确认对手仍为「{name}」。')
            tuning_deck = previous_deck == REKINDLED_TUNING_DECK
            summon_deck = previous_deck in (REKINDLED_SUMMON_DECK, REKINDLED_TUNING_DECK)
            wanbian_deck = previous_deck == REKINDLED_WANBIAN_DECK
            god_king_deck = previous_deck == REKINDLED_GOD_KING_DECK
            self.log_info(f'激斗重燃对手「{name}」，第 {attempt + 1} 次挑战，方案「{previous_deck}」。')
            self._rekindled_round_hint = None
            use_yuno = bool(self._exact(CURRENT_DUELIST, '尤诺'))
            use_zani = bool(self._exact(CURRENT_DUELIST, '赞妮'))
            self._start_duel(name)
            result = self._play_rekindled(name, use_yuno=use_yuno, summon_deck=summon_deck, tuning_deck=tuning_deck,
                                          wanbian_deck=wanbian_deck, god_king_deck=god_king_deck,
                                          bipolar_deck=previous_deck == REKINDLED_BIPOLAR_DECK, use_zani=use_zani,
                                          burst_deck=previous_deck in (REKINDLED_BURST_DECK, REKINDLED_BURST_TRIAL_DECK))
            if result == '挑战成功':
                self._finish_rekindled_victory(name)
                return result
            if result != '挑战失败' or attempt == 1:
                return result
            self.screenshot('glory_rekindled_first_defeat')
            self._dismiss_defeat(extra_exit=lambda: self._rekindled_retry_choice()
                                 or self._rekindled_near_opponent(name) or self._rekindled_world_hud())
            if not prepared():
                self._open_rekindled_retry(name)

    def _prepare_duel(self, attempt, expected_opponent, plans):
        if not self._can_click() and not self._wait_visible(self._can_click, timeout=8):
            raise RuntimeError('请恢复鸣潮窗口以配置并开始决斗。')
        self.next_frame()
        if not self._challenge_button():
            raise RuntimeError('决斗准备页已变化。')
        name = self._opponent_name()
        if not name or expected_opponent and name != expected_opponent:
            raise RuntimeError(f'重新挑战时未能确认原对手「{expected_opponent or name}」。')
        clues = ''.join(box.name for box in self.ocr(.645, .452, .995, .672))
        event_title = ''.join(box.name for box in self.ocr(.646, .027, .875, .085))
        event = 'rekindled' if self._rekindled_challenge() else detect_duel_event(event_title + name + clues)
        rules = RULES_BY_EVENT.get(event)
        if rules is None:
            if event == 'rekindled':
                raise RuntimeError(f'已识别《荣耀之丘：激斗重燃》的对手「{name}」。该活动的自动出牌仍待实测。')
            raise RuntimeError('当前挑战规则未确认，请检查活动和对手的胜利条件。')
        self._rules = rules
        current = self._read(CURRENT_DECK, DECK_NAMES)[0]
        plans = plans or challenge_plans(name, current[0] if current else '')
        if not plans:
            raise RuntimeError(f'「{name or "当前对手"}」没有已验证的出战方案，请先选用双镰坚守或冰火调谐。')
        for offset in range(len(plans)):
            plan_index = (attempt + offset) % len(plans)
            plan = plans[plan_index]
            if (current and current[0] == plan.deck) or self._select_saved_deck(plan):
                break
        else:
            plan_index = attempt % len(plans)
            plan = plans[plan_index]
            self._build_classic_deck(plan.deck)
            button = self._wait_visible(lambda: self._exact(SELECTOR_CONFIRM, '选择卡组'))
            self._click_visible(button, down_time=.15)
            if not self._wait_visible(lambda: self._challenge_button() and self._exact(CURRENT_DECK, plan.deck)):
                raise RuntimeError(f'未确认选用新构筑的旧版卡组「{plan.deck}」。')
        self.log_info(f'荣耀之丘对手 {name}，使用 {plan.deck} / {plan.duelist} / {plan.doctrine}')
        self._select_duelist(plan)
        if not self._exact(CURRENT_DECK, plan.deck):
            raise RuntimeError('出战配置变化，未确认当前卡组。')
        self._start_duel(name)
        return name, plan, plan_index, plans

    def _start_duel(self, opponent):
        self._click_visible(self._challenge_button(), down_time=.09)
        if not self._wait_visible(lambda: not self._challenge_button(), timeout=5):
            self.log_info('「前往决斗」未响应，切到前台重试。')
            if not self._drag_input.clickable():
                self._force_foreground()
            if not self._wait_visible(self._drag_input.clickable, timeout=15):
                raise RuntimeError('「前往决斗」未响应，请将鸣潮切回前台再启动任务。')
            button = self._challenge_button()
            if button and self._opponent_name() == opponent:
                self._drag_input.move(*button.center())
                self.sleep(.24)
                if self._drag_input.clickable():
                    self._drag_input.click(*button.center(), down_time=.16)
        if not self._wait_visible(lambda: self._mulligan() or self._read_board(require_hand=False), timeout=30):
            if self._challenge_button():
                raise RuntimeError('「前往决斗」未生效，游戏仍在选择挑战页。')
            raise RuntimeError('离开选择挑战页后，未识别到换牌或部署界面。')

    def _read(self, region, pattern):
        for box in self.ocr(*region):
            match = pattern.fullmatch(box.name.strip())
            if match:
                return match, box
        return None, None

    def _number(self, region, pattern):
        match, _ = self._read(region, pattern)
        return int(match[1]) if match else None

    def _start_button(self):
        return self._read(START_REGION, START)[1]

    def _result(self):
        # The compact combat-phase banner also uses bare labels such as 平局.
        return self._read((.405, .175, .595, .36), RESULT)[1]

    def _mulligan(self):
        if self._read((.39, .13, .61, .24), MULLIGAN)[1]:
            return self._read((.41, .77, .59, .855), CONFIRM)[1]
        return None

    def _mulligan_classic(self, plan):
        if not self._mulligan() or not self._drag_input.clickable():
            return

        def marked(x):
            return self._exact((x - .044, .54, x + .044, .625), '替换')

        if any(marked(x) for x in OPENING_CARDS):
            return
        allowed = DECK_PROFILES[plan.profile]
        cards = []
        for x in OPENING_CARDS:
            if not self._mulligan() or not self._drag_input.clickable():
                return
            point = (round(x * self.width), round(.48 * self.height))
            self._drag_input.click(*point, down_time=.14)
            if not self._wait_visible(lambda: marked(x), timeout=2):
                # Settle the layout before deciding whether the click marked a card.
                self.next_frame()
                if not marked(x):
                    return
            name = next((box.name.strip().replace('(', '（').replace(')', '）')
                         for box in self.ocr(*OPENING_DETAIL)
                         if box.name.strip().replace('(', '（').replace(')', '）') in allowed), None)
            self._drag_input.click(*point, down_time=.14)
            if not self._wait_visible(lambda: not marked(x), timeout=2):
                raise RuntimeError('未确认旧版起手牌已取消替换。')
            if not name:
                return
            cards.append(name)
        keep = classic_opening_keep(plan.deck, cards)
        for index, x in enumerate(OPENING_CARDS):
            if index in keep:
                continue
            if not self._mulligan() or not self._drag_input.clickable():
                raise RuntimeError('旧版起手页在换牌期间发生变化。')
            self._drag_input.click(round(x * self.width), round(.48 * self.height), down_time=.14)
            if not self._wait_visible(lambda: marked(x), timeout=2):
                raise RuntimeError(f'未确认替换「{cards[index]}」。')
        kept = '、'.join(name for index, name in enumerate(cards) if index in keep)
        self.log_info(f'旧版荣耀之丘起手保留「{kept or "无"}」。')

    def _confirm_opening(self, plan=None):
        # The confirmation label appears before the initial dealing animation finishes.
        self.sleep(1.2)
        self.next_frame()
        if plan is not None:
            self._mulligan_classic(plan)
        for _ in range(2):
            if not self._mulligan():
                break
            if not self._inspection_click(800, 732):
                raise RuntimeError('未能确认起手，请检查鸣潮窗口。')
            if self._wait_visible(lambda: not self._mulligan(), timeout=2):
                break
        if not self._wait_visible(lambda: self._read_board(require_hand=False) or self._core_reveal(), timeout=15):
            raise RuntimeError('确认起手后未识别到第一回合棋盘。')

    def _start_confirmation(self):
        if any(START_PROMPT.search(box.name) for box in self.ocr(*START_PROMPT_REGION)):
            return self._read(START_CONFIRM_REGION, CONFIRM)[1]
        return None

    def _cost(self, image, x, y):
        for box in self.ocr(frame=cost_image(image, x, y), threshold=.65):
            numeral = box.name.strip('.· ')
            if len(numeral) == 1 and numeral in '0123456789':
                return int(numeral)
        return None

    def _speed(self):
        match, box = self._read(SPEED_REGION, SPEED_RE)
        if match and self._read(TIMER_REGION, TIMER)[0]:
            return float(match[1].replace('．', '.')), box
        return None, None

    def _read_board(self, require_hand=True, read_stages=False):
        image = board_image(self.frame)
        if image is None or not self._start_button():
            return None
        turn = self._number(ROUND_REGION, self._rules.round_pattern)
        count = self._number(COUNT_REGION, COUNT_RE)
        energy = self._number(ENERGY_REGION, ENERGY_RE)
        if turn is None or count is None or energy is None:
            return None
        occupied = occupied_slots(image)
        if count != sum(occupied):
            return None
        if not require_hand:
            stages = tuple(self._cost(image, x, 499) if active else None for x, active in zip(SLOTS, occupied)) if read_stages else ()
            return Board(turn, count, energy, occupied, (), stages)
        headers = hand_headers(image)
        if not headers and not hand_is_empty(image):
            return None
        cards = tuple(Card(x, self._cost(image, x, y), damage_pips(image, x, y)) for x, y in headers)
        stages = tuple(self._cost(image, x, 499) if active else None for x, active in zip(SLOTS, occupied))
        return Board(turn, count, energy, occupied, cards, stages)

    def _detail_open(self):
        labels = {box.name.strip() for box in self.ocr(*CARD_DETAIL_REGION)}
        if sum(bool(CARD_LABELS.fullmatch(label)) for label in labels) >= 2:
            return True
        return bool('耐久度' in labels and any(
            box.name.strip() in (*REKINDLED_GOD_KING_TREASURES, *REKINDLED_BURST_TREASURES)
            for box in self.ocr(.129, .052, .370, .105)
        ))

    def _inspection_click(self, x, y):
        if not self._can_click():
            return False
        self._click_input.click(*self._screen_point(x, y), down_time=.07)
        self.sleep(.42)
        self.next_frame()
        return True

    def _close_details(self):
        if self._core_reveal():
            return False
        if self._detail_open() and not self._inspection_click(*BOARD_NEUTRAL):
            return False
        if not self._detail_open():
            return True
        return self._inspection_click(*BOARD_NEUTRAL) and not self._detail_open()

    def _read_card_details(self, x, y, hand=False):
        hand_art = None
        hand_cost = None
        cache = self._rekindled_hand_art if hand else None
        if cache is not None:
            header = 676 if y == 750 else 836
            hand_cost = next((cost for center, row, cost in self._rekindled_hand_costs()
                              if abs(center - x) <= 4 and row == header), None)
            image = board_image(self.frame)
            if image is not None and hand_cost is not None:
                hand_art = card_fingerprint(image, x, header)
                names = {name for art, cost, name in cache
                         if hand_cost == cost and same_card_art(art, hand_art)}
                if len(names) == 1:
                    return names.pop(), set()
        if not self._inspection_click(x, y) or self._core_reveal():
            return None
        if hand and not self._detail_open():
            # A collapsed hand first expands, then accepts clicks on the card face.
            # Which height actually lands varies with the hand's current offset, and a
            # miss is silent, so every known height is tried before giving up: a card
            # whose detail never opened could not be judged and was skipped entirely.
            opened = False
            for height in (750, HAND_Y, 800):
                if not self._inspection_click(x, height) or self._core_reveal():
                    return None
                if self._detail_open():
                    opened = True
                    break
            if not opened:
                return None
        if not self._detail_open():
            if hand:
                self._inspection_click(*BOARD_NEUTRAL)
            return None
        names = [box.name.replace('(', '（').replace(')', '）').replace(' ', '').replace('・', '·')
                 for box in self.ocr(.129, .052, .370, .105)]
        names = [REKINDLED_CARD_OCR_ALIASES.get(name, name) for name in names]
        name = next((name for name in names
                     if name in (*REKINDLED_CARD_NAMES, *rekindled_deck_names(),
                                 *RIPPER_CARDS, *FUSION_CARDS, *CARD_NAMES)), '')
        if not name:
            name = next((name for name in names if re.search(r'[\u4e00-\u9fff]{2}', name)), '')
        skills = set()
        if not hand:
            text = ''.join(box.name for box in self.ocr(.125, .29, .375, .69))
            skills = {skill for skill in ('翼守', '嘲讽', '坚韧')
                      if re.search(rf'{skill}[】\]]\s*[-—－]', text)}
            if re.search(r'万变[】\]](?:[（(]已激活[）)])?\s*[-—－]', text):
                skills.add('万变')
        if not self._close_details():
            return None
        if hand_art is not None and name in (*REKINDLED_RECIPES[REKINDLED_BURST_DECK][0],
                                             *REKINDLED_RECIPES[REKINDLED_GOD_KING_DECK][0],
                                             '游鳞机枢', '毒冠贵族', '路标刻像'):
            cache.append((hand_art, hand_cost, name))
        return name, skills

    def _rekindled_hand_stats(self, x, cost, header_y):
        """Read one hand card's 力量/耐久, cached for the current round.

        Selection used to rank purely by cost, so every affordable card looked equal and
        the round came down to hand order. The battle only damages the opponent in
        rounds where our units survive the exchange, so durability is the attribute that
        matters. Reading is lazy: only cards the round might actually play get inspected.
        """
        deployment = self._rekindled_deployment()
        if not deployment:
            return {}
        if self._rekindled_hand_round != deployment[0]:
            self._rekindled_hand_round = deployment[0]
            self._rekindled_hand_cache = {}
        key = (x, cost)
        if key in self._rekindled_hand_cache:
            return self._rekindled_hand_cache[key]
        stats = self._read_card_stats(x, 750 if header_y == 676 else HAND_Y, hand=True) or {}
        source = (x, 750 if header_y == 676 else HAND_Y)
        if not stats and self._read_card_details(*source, hand=True):
            # The detail page opened but its numbers did not parse; retry the stats read
            # once from the reopened panel rather than treating the card as unknown.
            stats = self._read_card_stats(*source, hand=True) or {}
        if not stats.get('伤害'):
            # 伤害 is the score the play ranks by. A card whose 伤害 did not parse ranked
            # as if it were an ordinary body of its cost, so a 伤害 8 card looked like a
            # 伤害 2 one. The codex knows what the page failed to say.
            name = rekindled_deck_identify(stats, cost) or rekindled_identify(stats, cost)
            if name:
                stats = rekindled_fill_stats(name, stats)
        self._rekindled_hand_cache[key] = stats
        return stats

    def _rekindled_card_value(self, stats, cost):
        return rekindled_card_value(stats, cost)

    def _rekindled_field_stats(self):
        """Read 力量 / 耐久 of every unit on our side, cached per board state.

        The battle only damages the opponent in rounds where our units survive the
        exchange, so the numbers on our own board — not the play order — decide the
        outcome. Reading them is what makes that correlation visible in the log.

        The cache is keyed on the occupied slots as well as the round. Caching on the
        round alone returned an empty tuple on every second call, and 换卡 asks for the
        numbers right after the counters have moved, so the swap decision was made
        against a blank board: every 1-cost card then looked strong enough to displace
        whatever stood in slot 0.
        """
        deployment = self._rekindled_deployment()
        occupied = self._rekindled_occupied() or ()
        if not deployment:
            return ()
        key = (deployment[0], occupied)
        if self._rekindled_stats_round == key:
            return self._rekindled_stats_cache
        self._rekindled_stats_round = key
        readings = []
        for slot, active in enumerate(occupied):
            if not active:
                continue
            stats = self._read_card_stats(SLOTS[slot], SLOT_Y)
            if not stats:
                continue
            readings.append((slot, stats.get('力量'), stats.get('耐久')))
        self._rekindled_stats_cache = tuple(readings)
        return self._rekindled_stats_cache

    def _read_card_stats(self, x, y, hand=False):
        """Read a card's 伤害 / 力量 / 耐久 from its detail page.

        The card face renders the numbers too small to trust, so the detail page is
        used: it prints the three labels in a row with each value directly beneath
        its own label.
        """
        if not self._inspection_click(x, y) or self._core_reveal():
            return None
        if hand and not self._detail_open():
            if not self._inspection_click(x, 750) or self._core_reveal():
                return None
        if not self._detail_open():
            if hand:
                self._inspection_click(*BOARD_NEUTRAL)
            return None
        labels = []
        digits = []
        for box in self.ocr(*CARD_STAT_BAND):
            text = box.name.strip()
            label = next((name for name in CARD_STAT_LABELS
                          if name in text or text in name), None)
            if label is not None:
                labels.append((label, box))
            elif text.isdecimal():
                digits.append((int(text), box))
        stats = {}
        for label, box in labels:
            # The value sits directly below its own label, one row down, so pair by
            # column instead of by line: reading the same line only ever found nothing.
            column = [item for item in digits
                      if abs(item[1].center()[0] - box.center()[0])
                      <= max(box.width, item[1].width) * .6 + .012 * self.width]
            below = [item for item in column if item[1].center()[1] > box.center()[1]]
            if below:
                stats[label] = min(below, key=lambda item: item[1].center()[1])[0]
        if not self._close_details():
            return None
        return stats or None

    def _name_board(self, board):
        if self._inspections_round != board.round:
            # Combat can change on-field skills. Hand names still require matching art and stats.
            self._field_inspections.clear()
            self._inspections_round = board.round
        image = board_image(self.frame)
        if image is None:
            return None
        named = []
        hand_entries = []
        for card, (x, y) in zip(board.hand, hand_headers(image)):
            art = card_fingerprint(image, x, y)
            matches = {name for old_art, cost, damage, name in self._hand_inspections
                       if (cost, damage) == (card.cost, card.damage) and same_card_art(old_art, art)}
            if len(matches) == 1:
                name = matches.pop()
            else:
                details = self._read_card_details(card.x, HAND_Y, hand=True)
                if details is None:
                    return None
                name = details[0]
            hand_entries.append((art, card.cost, card.damage, name))
            named.append(replace(card, name=name))
        if len(named) != len(board.hand):
            return None
        field_names = [''] * len(SLOTS)
        field_entries = {}
        skills = {skill: set() for skill in ('翼守', '嘲讽', '坚韧')}
        for slot, (x, active) in enumerate(zip(SLOTS, board.occupied)):
            if not active:
                continue
            art = card_fingerprint(image, x, 504, field=True)
            cached = self._field_inspections.get(slot)
            if cached and cached[1] == board.stages[slot] and same_card_art(cached[0], art):
                details = cached[2]
            else:
                details = self._read_card_details(x, SLOT_Y)
                if details is None:
                    return None
            field_entries[slot] = art, board.stages[slot], details
            field_names[slot], active_skills = details
            for skill in active_skills:
                skills[skill].add(slot)
        if self._core_reveal() or self._detail_open():
            return None
        fresh = self._read_board()
        # Recheck both board state and card art after interacting with details.
        if not fresh or (fresh.round, fresh.energy, fresh.count, fresh.stages, fresh.occupied) != (
            board.round, board.energy, board.count, board.stages, board.occupied
        ) or len(fresh.hand) != len(board.hand) or any(
            abs(a.x - b.x) > 3 or (a.cost, a.damage) != (b.cost, b.damage) for a, b in zip(fresh.hand, board.hand)
        ):
            return None
        fresh_image = board_image(self.frame)
        fresh_headers = hand_headers(fresh_image)
        if len(fresh_headers) != len(hand_entries) or any(
            not same_card_art(entry[0], card_fingerprint(fresh_image, x, y))
            for entry, (x, y) in zip(hand_entries, fresh_headers)
        ):
            return None
        self._hand_inspections = [entry for entry in hand_entries if entry[3]]
        self._field_inspections = {slot: entry for slot, entry in field_entries.items() if entry[2][0]}
        return replace(fresh, hand=tuple(replace(card, name=known.name) for card, known in zip(fresh.hand, named)),
                       field_names=tuple(field_names), wing_guard=frozenset(skills['翼守']),
                       taunt=frozenset(skills['嘲讽']), tough=frozenset(skills['坚韧']))

    def _invalidate_after_move(self, move):
        if move.kind in ('morph', 'core'):
            self._field_inspections.clear()
        elif move.slot is not None:
            self._field_inspections.pop(move.slot, None)

    def _screen_point(self, x, y):
        return round(x * self.width / WIDTH), round(y * self.height / HEIGHT)

    def _expanded_source(self, card):
        if not self._inspection_click(card.x, HAND_Y):
            return None
        image = board_image(self.frame)
        if image is not None and not self._detail_open():
            for x, y in hand_headers(image, header_y=666):
                if abs(x - card.x) <= 4 and self._cost(image, x, y) == card.cost:
                    return x, 750
        self._close_details()
        return None

    def _drag(self, source, target, *, via=None):
        interaction = self._drag_input
        if not interaction.clickable():
            self._drag_interrupted = True
            self._wait_for_input(interaction.clickable, '出牌需要鸣潮回到前台，任务等待窗口切换。')
            return False  # Reread the board after focus changes.

        sx, sy = source
        steps = 8 if via else 12
        interaction.move(*self._screen_point(sx, sy))
        self.sleep(.24)
        if not interaction.clickable():
            self._drag_interrupted = True
            return False
        interaction.mouse_down(*self._screen_point(sx, sy))
        try:
            self.sleep(.14)
            for tx, ty in (via, target) if via else (target,):
                for step in range(1, steps + 1):
                    if not interaction.clickable():
                        self._drag_interrupted = True
                        return False
                    interaction.move(*self._screen_point(sx + (tx - sx) * step / steps,
                                                        sy + (ty - sy) * step / steps))
                    self.sleep(.036)
                sx, sy = tx, ty
            self.sleep(.23)
        finally:
            if interaction.clickable():
                interaction.mouse_up()
            else:
                self._drag_interrupted = True
                from pynput import mouse
                mouse.Controller().release(mouse.Button.left)
        if self._drag_interrupted and not interaction.clickable():
            return False
        interaction.move(*self._screen_point(540, 445))
        self.sleep(.65)
        self.next_frame()
        return True

    def _wait_for_input(self, ready, message):
        if not ready():
            self.log_info(message)
            while not ready():
                self._force_foreground()
                self.sleep(.5)
            self.next_frame()

    def _force_foreground(self):
        """The captured window can lose the foreground lock to the helper UI.

        Plain ``bring_to_front`` is ignored in that state, so release the lock by
        attaching to the target thread and posting a synthetic Alt press.
        """
        if not self.hwnd or not self.hwnd.exists or win32gui.IsIconic(self.hwnd.hwnd):
            return False
        if win32gui.GetForegroundWindow() == self.hwnd.hwnd:
            return True
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        target = user32.GetWindowThreadProcessId(self.hwnd.hwnd, None)
        current = kernel32.GetCurrentThreadId()
        try:
            user32.ShowWindow(self.hwnd.hwnd, 9)
            user32.AttachThreadInput(current, target, True)
            try:
                user32.keybd_event(0x12, 0, 0, 0)
                user32.keybd_event(0x12, 0, 2, 0)
                user32.BringWindowToTop(self.hwnd.hwnd)
                user32.SetForegroundWindow(self.hwnd.hwnd)
                user32.SetFocus(self.hwnd.hwnd)
            finally:
                user32.AttachThreadInput(current, target, False)
        except Exception:
            return False
        self.sleep(.2)
        self.next_frame()
        return win32gui.GetForegroundWindow() == self.hwnd.hwnd

    def _use_fatal_weakness(self, board):
        if not board.count or board.energy < 2 or not self._drag_input.clickable():
            return False
        image = board_image(self.frame)
        if image is None:
            return False
        targets = []
        enemy_occupied = occupied_slots(image, header_y=190)
        for slot, x in enumerate(SLOTS):
            if slot == 3 or not enemy_occupied[slot]:
                continue
            power = self._cost(image, x - 42, 184)
            if power is not None and power >= 2:
                stage = self._cost(image, x, 184) or 0
                targets.append((power, stage, -slot))
        if not targets:
            return False

        previous_power, _, negative_slot = max(targets)
        x = SLOTS[-negative_slot]
        self._drag_input.send_key('e', down_time=.12)
        if not self.wait_until(self._fatal_weakness_prompt, time_out=4):
            if self._start_button():
                return False
            raise RuntimeError('未能识别致命弱点的选目标界面，已暂停当前对局。')
        return self._confirm_fatal_weakness(board.round, board.energy, x, previous_power)

    def _fatal_weakness_prompt(self):
        return (self._read(SKILL_TITLE_REGION, SKILL_TITLE)[1] and
                any('个目标' in box.name for box in self.ocr(*SKILL_TARGET_REGION)))

    def _confirm_fatal_weakness(self, turn, energy_before, x, previous_power):
        if not self._inspection_click(x, 282):
            raise RuntimeError('无法选择致命弱点的目标，已暂停当前对局。')
        if not any(SKILL_TARGETED.search(box.name) for box in self.ocr(*SKILL_TARGET_REGION)):
            if not self._inspection_click(650, 840):
                raise RuntimeError('决斗家技能界面未关闭，已暂停当前对局。')
            return False
        if not self._inspection_click(948, 840):
            raise RuntimeError('无法确认致命弱点，已暂停当前对局。')
        energy = self.wait_until(lambda: self._start_button() and
                                 self._number(ENERGY_REGION, ENERGY_RE) == energy_before - 2, time_out=5)
        if not energy:
            raise RuntimeError('致命弱点的能量消耗未得到确认，已暂停当前对局。')
        updated = board_image(self.next_frame())
        power = self._cost(updated, x - 42, 184) if updated is not None else None
        self.log_info(f'荣耀之丘第 {turn} 回合致命弱点，敌方槽位 {SLOTS.index(x) + 1}，'
                      f'力量 {previous_power}→{power if power is not None else "未读到"}，'
                      f'能量 {energy_before}→{energy_before - 2}')
        return True

    def _use_survival(self, board, protect_ripper=False):
        if board.energy < 3 or not self._drag_input.clickable():
            return False
        targets = [slot for slot in RIPPER_FRONT
                   if board.field_names[slot] in (MACHINE, APE, BEAR) or slot in board.taunt]
        rippers = [slot for slot in RIPPER_BACK if board.field_names[slot] == RIPPER]
        if protect_ripper or not targets:
            targets = rippers or targets
        if not targets:
            return False

        self._drag_input.send_key('e', down_time=.12)
        if not self.wait_until(lambda: self._read(SKILL_TITLE_REGION, SURVIVAL_TITLE)[1], time_out=4):
            if self._start_button():
                return False
            raise RuntimeError('未能识别适者生存的选目标界面，已暂停当前对局。')
        slot = targets[0]
        if not self._inspection_click(SLOTS[slot], SLOT_Y):
            raise RuntimeError('无法选择适者生存的目标，已暂停当前对局。')
        if not any(SKILL_TARGETED.search(box.name) for box in self.ocr(*SKILL_TARGET_REGION)):
            if not self._inspection_click(650, 840) or not self.wait_until(self._start_button, time_out=4):
                raise RuntimeError('适者生存界面未关闭，已暂停当前对局。')
            return False
        if not self._inspection_click(948, 840) or not self.wait_until(
            lambda: self._start_button() and self._number(ENERGY_REGION, ENERGY_RE) == board.energy - 3,
            time_out=8,
        ):
            raise RuntimeError('适者生存的能量消耗未得到确认，已暂停当前对局。')
        self.log_info(f'荣耀之丘第 {board.round} 回合适者生存，目标 {board.field_names[slot]}，'
                      f'能量 {board.energy}→{board.energy - 3}')
        return True

    def _ripper_move(self, board, used_turtle, prioritize_rippers=False):
        life = self._number((.874, .947, .948, .983), re.compile(r'^(\d{1,2})\s*[/／]\s*30$'))
        deck_count = self._number((.067, .953, .119, .998), re.compile(r'^(\d{1,2})$'))
        return choose_ripper_move(board, life, deck_count, used_turtle, prioritize_rippers)

    def _max_speed(self):
        current, _ = self._speed()
        if current is None or current >= MAX_SPEED or not self._drag_input.clickable():
            return current
        # The speed button only accepts clicks with the battle cursor displayed.
        from pynput import keyboard
        self._drag_input.send_key_down('lalt')
        try:
            self.sleep(.28)
            for _ in range(2):
                current, _ = self._speed()
                if current is None or current >= MAX_SPEED or not self._drag_input.clickable():
                    break
                self._drag_input.click(*self._screen_point(1380, 51), down_time=.06)
                self.sleep(.42)
                self.next_frame()
                observed, _ = self._speed()
                if observed is None or observed <= current:
                    return observed
            return self._speed()[0]
        finally:
            keyboard.Controller().release(keyboard.Key.alt_l)

    def _core_reveal(self):
        return (self._read((.43, .735, .58, .805), KNOWN_CORE)[1]
                if self._number(ROUND_REGION, self._rules.round_pattern) is not None else None)

    def _dismiss_core_reveal(self):
        if not self._core_reveal() or not self._can_click():
            return False
        self.click_relative(.50, .53, after_sleep=.85)
        self.next_frame()
        return True

    def _stable_board(self):
        first = self._read_board()
        if not first or any(card.cost is None for card in first.hand):
            return None
        self.sleep(.20)
        self.next_frame()
        second = self._read_board()
        return second if self._same_board_reading(first, second) else None

    @staticmethod
    def _same_board_reading(before, after):
        if after is None or (before.round, before.count, before.energy, before.occupied, before.stages) != (
            after.round, after.count, after.energy, after.occupied, after.stages,
        ):
            return False
        return len(before.hand) == len(after.hand) and all(
            abs(first.x - second.x) <= 3 and (first.cost, first.damage) == (second.cost, second.damage)
            for first, second in zip(before.hand, after.hand)
        )

    def _ready_board(self):
        self._dismiss_core_reveal()
        if self._core_reveal():
            return None
        if self._detail_open() and not self._close_details():
            return None
        board = self._stable_board()
        if not board and self._can_click() and self._read_board(require_hand=False):
            self._inspection_click(*BOARD_NEUTRAL)
        return board

    def _wait_battle(self, previous_round, confirm_start=False, rekindled=False, core_name='海维夏'):
        started = monotonic()
        deadline = started + 120
        speed_checked = False
        saw_battle = False
        start_transition = False
        retried_start = False
        while monotonic() < deadline:
            self.next_frame()
            result = self._result()
            if result:
                return result.name
            if rekindled and self._rekindled_reward_stage() == 'settlement':
                return '挑战成功'
            if confirm_start:
                confirmation = self._start_confirmation()
                if confirmation:
                    if self._can_click():
                        if rekindled and self._drag_input.clickable():
                            self._drag_input.click(*confirmation.center(), down_time=.16)
                        else:
                            self._inspection_click(1074, 562)
                        confirm_start = rekindled and not self._wait_visible(
                            lambda: not self._start_confirmation(), timeout=2)
                        start_transition = True
                    self.sleep(.45)
                    continue
            if not speed_checked:
                speed, _ = self._speed()
                saw_battle = saw_battle or speed is not None
                if speed == MAX_SPEED or speed is not None and self._drag_input.clickable():
                    actual_speed = self._max_speed()
                    if actual_speed == MAX_SPEED:
                        self.log_info(f"荣耀之丘实战倍率：{actual_speed}×")
                    speed_checked = True
            if rekindled:
                # A large opposing hand can cover the round number, but not the /8 suffix.
                # The guess has to be armed before the first read, not after the speed
                # probe: a battle whose round badge is already occluded read 1/8 forever
                # and the wait timed out on a duel that was advancing normally.
                if previous_round is not None and previous_round < 8:
                    self._rekindled_round_hint = previous_round + 1
                deployment = self._read_rekindled_turn(core_name)
                turn = deployment[0] if deployment else None
                if (deployment and turn == previous_round and not retried_start and not speed_checked
                        and monotonic() - started >= 7):
                    self._start_rekindled_battle(deployment)
                    confirm_start = True
                    retried_start = True
                    continue
            else:
                self._dismiss_core_reveal()
                board = self._read_board(require_hand=False)
                turn = board.round if board else None
            if turn is None:
                saw_battle = saw_battle or not self._start_button()
            elif (previous_round is not None and turn > previous_round or
                  previous_round is None and (not start_transition or saw_battle)):
                return turn
            self.sleep(.7)
        if rekindled:
            self.screenshot('glory_rekindled_battle_unconfirmed')
            raise RuntimeError(f'激斗重燃战斗后未识别到下一回合，当前部署读数为 {self._rekindled_deployment()}。')
        raise RuntimeError("战斗后未识别到下一回合或结算界面。")

    def run(self, expected_opponent=None):
        self._rules = CLASSIC_RULES
        self._rekindled_round_hint = None
        self.next_frame()
        if not self.hwnd or not self.hwnd.exists or board_image(self.frame) is None:
            raise RuntimeError("请使用 16:9 Windows PC 客户端打开荣耀之丘 NPC 对局。")
        self._click_input = self.executor.interaction
        self._drag_input = PynputInteraction(self.executor.device_manager.capture_method, self.hwnd)
        if expected_opponent is None and self.config.get(TASK_MODE) == CLASSIC_CAMPAIGN_MODE:
            return self._run_classic_campaign()
        if expected_opponent is None and self.config.get(TASK_MODE) == CAMPAIGN_MODE:
            return self._run_rekindled_campaign(self.config.get(OPPONENT_CONFIG, '绫'))
        if expected_opponent is None and self.config.get(TASK_MODE) == BUILD_MODE:
            preset = self.config.get(PRESET_CONFIG, AUTO_PRESET)
            if preset == CROCODILE_PRESET:
                return self._build_rekindled_crocodile_deck()
            if preset in REKINDLED_RECIPES:
                return self._build_rekindled_recipe(preset)
            if self._challenge_button():
                if self._rekindled_challenge():
                    return self._build_from_rekindled_challenge(preset)
                clues = ''.join(box.name for box in self.ocr(.645, .452, .995, .672))
                if detect_duel_event(clues) != 'classic':
                    raise RuntimeError('当前挑战页未识别为荣耀之丘的已知活动。')
                current = self._read(CURRENT_DECK, DECK_NAMES)[0]
                plans = challenge_plans(self._opponent_name(), current[0] if current else '')
                if not plans:
                    raise RuntimeError('当前旧版对手没有已记录的构筑方案。')
                return self._build_classic_deck(plans[0].deck)
            if self._classic_deck_editor_counts() is not None:
                deck = FUSION_PLAN.deck if self.config.get(DECK_CONFIG) == FUSION_PROFILE else RIPPER_PLAN.deck
                return self._build_classic_deck(deck)
            if self._exact(SELECTOR_TITLE, '卡组构筑') and self._exact(SELECTOR_CONFIRM, '选择卡组'):
                return self._build_in_empty_slot(preset)
            return self._build_deck(preset)
        if expected_opponent is None and self._rekindled_craft_tutorial_step():
            return self._rekindled_craft_tutorial()
        if expected_opponent is None and (self._exact(REKINDLED_MAP_TITLE, '决斗家搜寻')
                                          or self._exact(REKINDLED_MAP_OPPONENT, '安妮塔')
                                          and self._exact(REKINDLED_MAP_GO, '前往')):
            count = self._ice_progress()
            if isinstance(count, int):
                return self._advance_ice_map(count)
            if not self._track_rekindled_anita():
                raise RuntimeError('未确认已到达激斗重燃的安妮塔。')
            return '安妮塔'
        if expected_opponent is None and self._rekindled_anita_objective():
            if not self._approach_rekindled_anita():
                raise RuntimeError('未确认已到达激斗重燃的安妮塔。')
            return '安妮塔'
        profile = (FUSION_PROFILE if self.fusion_deck else
                   self._prepared_profile or self.config.get(DECK_CONFIG, RIPPER_PROFILE))
        if profile not in DECK_PROFILES:
            raise RuntimeError("无法识别卡组策略，请重新选择。")
        attempt = 0
        plan = None
        plans = ()
        settlement = self._result()
        result = settlement.name if settlement else None
        try:
            while True:
                if result:
                    self.log_info(f'荣耀之丘结算：{result}', notify=True)
                    if not result.endswith('失败'):
                        return result
                    self.screenshot('glory_hill_defeat')
                    attempt += 1
                    self._return_to_challenge()
                elif not self._challenge_button() and self._mulligan():
                    # Both events share this dialog. Only commit the visible hand until
                    # the domain, summon counter, or classic core identifies the board.
                    self._click_visible(self._mulligan(), down_time=.16)
                    if not self._wait_visible(lambda: not self._mulligan() and (
                            self._is_rekindled_duel() or self._core_reveal()
                            or self._read_board(require_hand=False)), timeout=15):
                        raise RuntimeError('确认起手后未识别到荣耀之丘棋盘。')
                elif not self._challenge_button() and (self._rekindled_invited()
                                                       or self._exact(DUEL_PROMPT, '来决斗吧')):
                    # After a settlement the game drops back beside the duelist, whose
                    # invitation is the only entry point. Falling through to _play_duel
                    # there aborted the whole task because no board was on screen.
                    self._return_to_challenge()

                if self._challenge_button():
                    if self._rekindled_challenge():
                        name = self._opponent_name()
                        if expected_opponent and expected_opponent != name:
                            raise RuntimeError(f'重新挑战时未能确认原对手「{expected_opponent}」。')
                        return self._run_rekindled_challenge(name)
                    expected_opponent, plan, attempt, plans = self._prepare_duel(attempt, expected_opponent, plans)
                    profile = self._prepared_profile = plan.profile
                elif self._is_rekindled_duel():
                    # Entering straight into a live duel used to drop the plan and the
                    # duelist, so 尤诺 was never cast and her mulligan/domain rules never
                    # applied. The opponent is only configurable here, because the
                    # challenge panel is gone once the board is on screen.
                    configured = self.config.get(OPPONENT_CONFIG, '')
                    name = expected_opponent or (configured if configured in REKINDLED_PLANS else None)
                    duelist = self._rekindled_stat_duelist()
                    if name in ICE_OPPONENTS:
                        deck = REKINDLED_PLANS[name].preset
                        return self._play_rekindled(
                            name, bipolar_deck=deck == REKINDLED_BIPOLAR_DECK,
                            god_king_deck=deck == REKINDLED_GOD_KING_DECK,
                            burst_deck=deck == REKINDLED_BURST_DECK, use_zani=duelist == '赞妮')
                    return self._play_rekindled(name, use_yuno=duelist == '尤诺', use_zani=duelist == '赞妮')
                result = self._play_duel(profile, plan)
        finally:
            self._prepared_profile = None

    def _play_duel(self, profile, plan):
        self._reset_inspections()
        opening = self._mulligan()
        if not opening and self._start_button() and not self._read_board(require_hand=False):
            opening = self.wait_until(self._mulligan, time_out=3)
        if opening:
            self._confirm_opening(plan)
        if self._start_confirmation():
            # A prior explicit Start click is awaiting the game confirmation.
            result = self._wait_battle(self._number(ROUND_REGION, self._rules.round_pattern), confirm_start=True)
            if isinstance(result, str):
                return result
        elif not self._start_button():
            if self._speed()[0] is None and not self._core_reveal():
                raise RuntimeError("请进入荣耀之丘 NPC 对局的出牌或实战界面，并关闭弹窗。")
            if not self._core_reveal():
                result = self._wait_battle(None)
                if isinstance(result, str):
                    return result
        # Bounded both per round and across the whole duel.
        for _ in range(self._rules.round_limit):
            used_turtle = False
            retry_available = True
            rejected_tunes = set()
            rejected_cards = set()
            rejected_core_slots = set()
            inspection_retries = 0
            last_brant_state = None
            for _ in range(18):
                board = self._ready_board() or self.wait_until(self._ready_board, time_out=15)
                if not board or any(card.cost is None for card in board.hand):
                    self.screenshot('glory_hill_board_unrecognized')
                    raise RuntimeError("未能完整识别荣耀之丘手牌或棋盘，已停在当前回合。")
                if not self._can_click():
                    self._wait_for_input(self._can_click, '等待鸣潮窗口恢复，以继续出牌。')
                    continue
                board = self._name_board(board)
                if board is None:
                    inspection_retries += 1
                    if inspection_retries >= 3:
                        raise RuntimeError("查牌时棋盘状态变化，已停在当前回合。")
                    continue
                inspection_retries = 0
                unknown = unsupported_cards(board, DECK_PROFILES[profile])
                if unknown:
                    names = '、'.join(sorted(name or '（无法识别牌名）' for name in unknown))
                    raise RuntimeError(f"当前卡牌没有已验证的策略：{names}。已停在出牌阶段。")
                playable = replace(board, hand=tuple(card for card in board.hand if card not in rejected_cards))
                if profile in (RIPPER_PROFILE, BRANT_PROFILE):
                    move = self._ripper_move(playable, used_turtle, prioritize_rippers=profile == BRANT_PROFILE)
                elif profile == FUSION_PROFILE:
                    move = choose_fusion_move(playable, rejected_tunes)
                else:
                    move = choose_move(playable)
                if move and move.kind == 'core' and move.slot in rejected_core_slots:
                    slot = next((slot for slot in FRONT_FIRST
                                 if not board.occupied[slot] and slot not in rejected_core_slots), None)
                    if slot is None:
                        rejected_cards.add(move.card)
                        continue
                    move = replace(move, slot=slot)
                if profile == BRANT_PROFILE:
                    front = tuple((board.field_names[slot], board.stages[slot]) for slot in RIPPER_FRONT)
                    rear = tuple((board.field_names[slot], board.stages[slot]) for slot in RIPPER_BACK)
                    hand_rippers = sum(card.name == RIPPER for card in board.hand)
                    hand_ape = int(any(card.name == APE for card in board.hand))
                    brant_state = (board.round, board.energy, hand_rippers, hand_ape, front, rear)
                    if brant_state != last_brant_state:
                        self.log_info(f'荣耀之丘第 {board.round} 回合布兰特，能量 {board.energy}，'
                                      f'手牌车刃镰 {hand_rippers}，飞廉之猩 {hand_ape}，前排 {front}，后排 {rear}')
                        last_brant_state = brant_state
                if move is None:
                    break
                if move.kind == 'recycle_board':
                    source, target = (SLOTS[move.slot], SLOT_Y), RECYCLE
                else:
                    source = (move.card.x, HAND_Y)
                    target = MORPH if move.kind == 'morph' else (
                        RECYCLE if move.slot is None else (SLOTS[move.slot], SLOT_Y))
                if move.card and not retry_available:
                    expanded_source = self._expanded_source(move.card)
                    if expanded_source:
                        source = expanded_source
                        self.log_info(f'荣耀之丘第 {board.round} 回合展开手牌重试 {move.card.name}。')
                    elif not self._same_board_reading(board, self._read_board()):
                        raise RuntimeError('无法重新确认展开后的手牌和棋盘，已停在当前回合。')
                self.log_debug(f"荣耀之丘动作 {move.kind}，源 {source}，目标 {target}")
                if not self._drag(source, target):
                    self.next_frame()
                    continue
                def accepted():
                    after = self._read_board(require_hand=False, read_stages=move.kind == 'tune')
                    return after if self._rules.verify_move(board, move, after) else None

                after = accepted() or self.wait_until(accepted, time_out=3)
                if not after:
                    self._dismiss_core_reveal()
                    observed = self._read_board()
                    if observed is None and not retry_available:
                        observed = self._ready_board() or self._wait_visible(self._ready_board, timeout=3)
                    unchanged = self._same_board_reading(board, observed)
                    if unchanged and retry_available:
                        retry_available = False
                        continue
                    if unchanged and move.kind == 'core':
                        rejected_core_slots.add(move.slot)
                        self.log_info(f'核心声骸在槽位 {move.slot + 1} 未落牌，重新读盘后尝试其他空槽。')
                        retry_available = True
                        continue
                    if unchanged and profile == FUSION_PROFILE and move.kind == 'tune':
                        rejected_tunes.add((move.card.name, move.slot))
                        self.log_info(f'调谐两次未生效，场面与手牌读数一致，跳过 {move.card.name} → 槽位 {move.slot + 1}。')
                        retry_available = True
                        continue
                    if unchanged and move.card and move.kind != 'core':
                        rejected_cards.add(move.card)
                        self.log_info(f'{move.card.name}两次操作后棋盘和手牌均未变化，本回合尝试其他牌。')
                        retry_available = True
                        continue
                    after = accepted() or self.wait_until(accepted, time_out=2)
                if not after:
                    self.screenshot('glory_hill_move_unconfirmed')
                    raise RuntimeError(f"荣耀之丘操作未得到确认（{move.kind}），已停在当前回合。")
                retry_available = True
                rejected_cards.clear()
                rejected_core_slots.clear()
                self._invalidate_after_move(move)
                if move.kind == 'morph' and move.card.name == TURTLE:
                    used_turtle = True
                self.log_info(f"荣耀之丘第 {board.round} 回合 {move.kind}，能量 {board.energy}→{after.energy}，{move.card.name if move.card else board.field_names[move.slot]}")
            else:
                raise RuntimeError("荣耀之丘本回合操作超过上限。")
            if profile in (RIPPER_PROFILE, BRANT_PROFILE) and (not plan or plan.doctrine == '适者生存'):
                self._use_survival(board, protect_ripper=profile == BRANT_PROFILE)
            elif profile == FUSION_PROFILE:
                self._use_fatal_weakness(board)
            start = self._start_button()
            if not self._can_click():
                raise RuntimeError("鸣潮窗口不可操作，已停在出牌阶段。")
            if not start:
                raise RuntimeError("荣耀之丘开战按钮已消失。")
            self.click_box(start, down_time=.07, after_sleep=.55)
            result = self._wait_battle(board.round, confirm_start=True)
            if isinstance(result, str):
                return result
        raise RuntimeError(f"荣耀之丘已完成 {self._rules.round_limit} 轮等待，但未识别到结算。")
