"""The play this event is won with, written down as data instead of being implied by code.

Everything here comes from three sources that were read off the live game rather than
guessed:

* the deck 战锋重铸 was transcribed card by card out of the deck editor (12 distinct
  cards, 20 copies, the deck is full at 20/20),
* the printed 伤害/力量/耐久 of most of those cards came from the 卡牌图鉴 scan,
* the duel rules were checked against the in-game rule text and three independent
  guides.

The rules that shape the whole play:

* A 3-cost 声骸 cannot be summoned. It only enters by tuning onto an already tuned unit,
  so one unit is built as base (1 费) → first tune with a 1 费 → second tune with a 3 费.
* A tune inherits and **adds** the tuned card's 伤害, so a finished unit carries
  1 + 1 + 3 = 5 伤害, and 力量/耐久 become the tuned card's own numbers.
* After a battle only the units still standing deal their 伤害 to the opponent, which is
  why a strong body is worth more than an extra cheap one.

The last point is the reason this play still loses to 绫: every 3 费 in the current deck
prints 伤害 3 with 力量 2–3 / 耐久 6–8, while 绫's units print 伤害 8 / 力量 6 / 耐久 12.
The deck — not the play order — is the ceiling, which is what the replacement list below
is for.
"""

# The deck as it actually is: name -> (copies, (伤害, 力量, 耐久) or None when the codex
# has not unlocked the card yet). The deck editor splits the list into 核心声骸 1/1 and
# 其他卡牌 20/20, so the twenty-one copies below are the whole deck, 海维夏 included.
# 坚岩斗士, 碎獠猪, 工头布偶, 欺诈奇藏, 路标刻像 and 转运机XE-01 are among the cards the
# codex still hides, so their numbers are unknown and they are never named by numbers alone.
REKINDLED_DECK = {
    '海维夏': (1, (8, 6, 12)),
    '探隧重机': (2, (3, 3, 6)),
    '矿岩机麋': (2, (3, 2, 8)),
    '荣光节使': (2, (3, 2, 8)),
    '幻昼骑士': (2, (3, 2, 8)),
    '坚岩斗士': (2, None),
    '赦罪节使': (2, (1, 3, 2)),
    '碎獠猪': (2, None),
    '工头布偶': (2, None),
    '欺诈奇藏': (2, None),
    '路标刻像': (1, None),
    '转运机XE-01': (1, None),
}

# 1 费 bodies. Only these can be summoned straight into a free front slot, and only these
# can perform the first tune. 赦罪节使 belongs here on measurement: the deck editor prints
# no cost pip beside it and the codex says 伤害 1, so it costs 1 despite 攻略A calling it a
# throwaway. It is the strongest 1 费 in the deck (力量 3) and nothing else can be
# summoned early, so recycling it would trade the only early body for one energy.
REKINDLED_BASES = frozenset({'碎獠猪', '工头布偶', '赦罪节使'})

# 奇藏 look like 1 费 cards in the hand and do land in the summon area, but they never
# fight and they are not 声骸, so a tune cannot use them and they must not take one of the
# three front slots a unit needs. Leaving them in REKINDLED_BASES made the tune loop drag
# them onto a body over and over (the client always refuses) while their summons filled
# the front row with cards that deal no damage.
REKINDLED_TREASURES = frozenset({'路标刻像', '转运机XE-01'})

# 3 费 bodies, best first. These ride the second tune onto a unit that already had its
# first tune, and their 力量/耐久 become the standing unit's.
REKINDLED_TOPS = ('矿岩机麋', '探隧重机', '坚岩斗士', '荣光节使', '幻昼骑士')

# 3 费 cards whose numbers are worse than the deck's other 3 费 and which exist to be
# recycled into the one energy the second tune is short of. 坚岩斗士 is not here because
# its numbers are unread, and a card that might be a keeper must not be thrown away.
REKINDLED_RECYCLE_TOPS = frozenset({'荣光节使', '幻昼骑士'})

# 攻略A asks for a replacement: the current 3 费 top out at 伤害 3, while the codex shows a
# whole tier of 3 费 at 伤害 8 / 力量 6 / 耐久 12 that 绫 fields. Trading three of the
# weak 3 费 for three of these is the single change that raises a finished unit from
# 伤害 5 / 力量 3 to 伤害 11 / 力量 6.
REKINDLED_UPGRADE_CANDIDATES = ('异构武装', '云闪之鳞', '燎照之骑', '荣耀狮像',
                                '伪作的神王', '飞廉之猩', '无归的谬误')
REKINDLED_UPGRADE_FOR = ('荣光节使', '幻昼骑士', '坚岩斗士')

# What a finished front unit should look like: base 伤害 1, first tune +1, second tune +3.
REKINDLED_TARGET_DAMAGE = 5
REKINDLED_FRONT_SLOTS = 3


def rekindled_deck_stats(name):
    """The codex numbers of a deck card, or None when the codex still hides it."""
    entry = REKINDLED_DECK.get(name or '')
    return entry[1] if entry else None


def rekindled_deck_names():
    """Every card the deck can contain, for OCR whitelists that must stay narrow."""
    return tuple(REKINDLED_DECK)


def rekindled_deck_identify(stats, cost=None):
    """Name a card using only the twelve cards this deck can hold.

    The full codex cannot tell several cards apart by numbers: five entries share
    伤害 3 / 力量 2 / 耐久 8, and nine share 伤害 8 / 力量 6 / 耐久 12. Inside one deck that
    ambiguity mostly disappears — the deck holds three of those five and none of the
    nine — so restricting the search to the deck turns an unreadable detail page into a
    usable name far more often than the whole-codex search does.

    Returns the name only when exactly one deck card matches; `rekindled_deck_candidates`
    answers the "is everything it could be junk?" question.
    """
    matches = rekindled_deck_candidates(stats, cost)
    return matches[0] if len(matches) == 1 else None


def rekindled_deck_candidates(stats, cost=None):
    """Every deck card whose printed numbers match, at the expected cost."""
    from src.task.rekindled_cards import rekindled_cost_of

    if not stats or stats.get('伤害') is None:
        return []
    damage = stats['伤害']
    matches = []
    for name, (_, numbers) in REKINDLED_DECK.items():
        if numbers is None:
            continue
        card_damage, card_power, card_durability = numbers
        if card_damage != damage:
            continue
        if stats.get('力量') not in (None, card_power):
            continue
        if stats.get('耐久') not in (None, card_durability):
            continue
        if cost is not None and rekindled_cost_of(
                dict(zip(('伤害', '力量', '耐久'), numbers))) != cost:
            continue
        matches.append(name)
    return matches


def rekindled_is_base(name):
    """True for the 1 费 bodies that can be summoned and can start a tune chain."""
    return (name or '') in REKINDLED_BASES


def rekindled_is_treasure(name):
    """True for 奇藏: placeable in the summon area, but never a tune partner."""
    return (name or '') in REKINDLED_TREASURES


def rekindled_is_top(name):
    """True for the 3 费 bodies that ride the second tune."""
    return (name or '') in REKINDLED_TOPS
