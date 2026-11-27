"""Card identities read from the game's own 卡牌图鉴 (codex).

During a duel a card is identified by opening its detail page and reading the name, but
that page frequently comes back blank — the OCR then guesses, and a guessed name
corrupts every decision built on it (废牌 filtering, morph targets, tune order). The
codex prints the same 伤害/力量/耐久 panel on a static screen, and those numbers read
reliably, so the codex table is the authority: a card whose name could not be read can
still be pinned down by its numbers.

Cost is not printed on the codex face, but it follows 伤害 exactly — every 1-cost card
prints 伤害 1, and both 3-cost tiers print 伤害 3 or 伤害 8. That relationship is what
lets a stat triple identify a card's cost without a second reading.
"""

# name -> (伤害, 力量, 耐久), transcribed from the 卡牌图鉴 scan (62 of 109 unlocked).
REKINDLED_CARD_STATS = {
    '异构武装': (8, 6, 12),
    '辉萤军势': (8, 4, 18),
    '游鳞机枢': (3, 3, 8),
    '毒冠贵族': (3, 4, 6),
    '持刃贵族': (3, 2, 6),
    '寒霜陆龟': (1, 1, 4),
    '咕咕河豚': (1, 2, 4),
    '釉变幼岩': (1, 1, 4),
    '霜鳞蜃甲': (1, 1, 4),
    '霜鬃狼': (1, 3, 3),
    '叮咚咚': (1, 2, 4),
    '燎照之骑': (8, 6, 12),
    '荣耀狮像': (8, 6, 12),
    '绿熔蜥': (3, 4, 6),
    '蚀脊龙': (3, 4, 6),
    '鸣泣战士': (1, 2, 3),
    '咔嚓嚓': (1, 3, 3),
    '绿熔蜥（稚形）': (1, 2, 4),
    '火鬃狼': (1, 3, 3),
    '热熔棱镜': (1, 2, 2),
    '重工铁蹄': (1, 1, 4),
    '云闪之鳞': (8, 6, 12),
    '伪作的神王': (8, 6, 12),
    '紫羽鹭': (3, 4, 6),
    '琉璃刀伶': (3, 3, 8),
    '巡游骑士': (3, 3, 8),
    '探隧重机': (3, 3, 6),
    '矿岩机麋': (3, 2, 8),
    '奏谕乐师': (3, 2, 8),
    '惊蛰猎手': (1, 3, 2),
    '雷鬃狼': (1, 2, 3),
    '噼啪啪': (1, 1, 4),
    '飞廉之猩': (8, 6, 12),
    '青羽鹭': (3, 3, 6),
    '车刃镰': (3, 0, 10),
    '传道者的遗形': (3, 2, 8),
    '颶力熊': (3, 5, 5),
    '嚣风戏猿': (3, 3, 6),
    '巡徊猎手': (1, 3, 2),
    '拋石幼猿': (1, 3, 2),
    '风鬃狼': (1, 2, 2),
    '锐爪幼猿': (1, 2, 3),
    '魔王河豚': (1, 1, 4),
    '无归的谬误': (8, 6, 12),
    '海维夏': (8, 6, 12),
    '荣光节使': (3, 2, 8),
    '幻昼骑士': (3, 2, 8),
    '踏光兽': (3, 3, 8),
    '云海妖精': (1, 3, 3),
    '寂寞小姐': (1, 2, 4),
    '赦罪节使': (1, 3, 2),
    '通行灯偶': (1, 1, 4),
}


def rekindled_cost_of(stats):
    """Infer a card's summon cost from its printed 伤害.

    With no cost pip to read, 伤害 is the only face number that separates the tiers:
    every 1-cost card prints 伤害 1, and 3-cost cards print 3 or 8. An unreadable
    伤害 leaves the cost unknown rather than guessing a tier.
    """
    damage = (stats or {}).get('伤害')
    if damage is None:
        return None
    if damage <= 1:
        return 1
    return 3


def rekindled_identify(stats, cost=None):
    """Name a card from its printed numbers when its name could not be read.

    Returns the name only when exactly one codex entry carries the same
    伤害/力量/耐久 at the expected cost — an ambiguous match is worse than none, because
    a wrong name silently reroutes the card into the 废牌 or the morph branch. Use
    `rekindled_candidates` when the question is only whether a card is junk.
    """
    matches = rekindled_candidates(stats, cost)
    return matches[0] if len(matches) == 1 else None


def rekindled_candidates(stats, cost=None):
    """Every codex card whose printed numbers match, at the expected cost.

    Two junk cards (幻昼骑士 and 荣光节使) share 伤害 3 / 力量 2 / 耐久 8, so their
    numbers cannot tell them apart — but both are junk, and that is all the 废牌 check
    needs to know. That is why this returns the whole set instead of a single guess.
    """
    if not stats or stats.get('伤害') is None:
        return []
    damage = stats['伤害']
    matches = [name for name, (d, power, durability) in REKINDLED_CARD_STATS.items()
               if d == damage
               and stats.get('力量') in (None, power)
               and stats.get('耐久') in (None, durability)]
    if cost is not None:
        matches = [name for name in matches
                   if rekindled_cost_of(dict(zip(('伤害', '力量', '耐久'),
                                                 REKINDLED_CARD_STATS[name]))) == cost]
    return matches


def rekindled_junk_like(stats, cost=None, junk=frozenset()):
    """True when every card these numbers could be is a card the play throws away.

    Note this is rarely true in practice: 荣光节使 and 幻昼骑士 (both junk) print the same
    伤害 3 / 力量 2 / 耐久 8 as 矿岩机麋 and 奏谕乐师, which the play keeps. Numbers
    therefore cannot certify a card as junk — only a read name can — so this returns
    True only for a stat triple that no keeper shares.
    """
    matches = rekindled_candidates(stats, cost)
    return bool(matches) and all(name in junk for name in matches)


# Every card the codex lists, for use as the OCR whitelist when reading a card face.
# The shared card-name tuples only cover the other two events, so this event's own
# cards never matched and every unreadable detail page left the play guessing.
REKINDLED_CARD_NAMES = tuple(REKINDLED_CARD_STATS)


def rekindled_damage_of(name, stats=None):
    """Best known 伤害 for a card: the live reading wins, the codex fills the gap."""
    damage = (stats or {}).get('伤害')
    if damage is not None:
        return damage
    entry = REKINDLED_CARD_STATS.get(name or '')
    return entry[0] if entry else None


def rekindled_fill_stats(name, stats=None):
    """Complete a card's numbers from the codex when its face could not be read.

    A live reading always wins — the unit on the board may have gained damage from a
    tune. The codex only supplies the fields that came back empty, which is what keeps a
    half-read card from being ranked as if it were an ordinary card of its cost.
    """
    entry = REKINDLED_CARD_STATS.get(name or '')
    filled = dict(stats or {})
    if entry:
        for label, value in zip(('伤害', '力量', '耐久'), entry):
            if filled.get(label) is None:
                filled[label] = value
    return filled
